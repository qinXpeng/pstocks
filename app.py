"""
pstocks — A股多周期涨幅筛选器
数据源: 同花顺问财 (www.iwencai.com) AI 选股

功能:
  - 5 个周期 tab（3/5/10/30/60 日累计涨幅），阈值可调
  - 自然语言查询，返回丰富的股票数据（行业、市值、成交额等）
  - 一键导出 AI 分析 prompt（含共振分析、热点板块、TOP 股票分析指令）
"""

import json
import logging
import time
import threading
from typing import Optional

import pywencai
from flask import Flask, jsonify, request, send_from_directory

# --- 屏蔽 TLS/HTTPS 探测引起的 werkzeug "Bad request version" 日志噪音 ---
class _SuppressTLSLogs(logging.Filter):
    def filter(self, record):
        msg = record.getMessage()
        return not ("Bad request version" in msg or "code 400" in msg)

logging.getLogger("werkzeug").addFilter(_SuppressTLSLogs())

app = Flask(__name__, static_folder="static", static_url_path="")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
DEFAULT_THRESHOLDS = {3: 18, 5: 33, 10: 50, 30: 50, 60: 80}

# ---------------------------------------------------------------------------
# Wencai Service — 封装同花顺问财 AI 选股
# ---------------------------------------------------------------------------

class WencaiService:
    """Wrap pywencai to query iwencai.com and return normalized stock data."""

    def __init__(self):
        self._lock = threading.Lock()

    def query(self, period: int, min_pct: float) -> dict:
        """
        Query iwencai for stocks with N-day cumulative return >= threshold.
        Returns {"ok": True, "data": [...], "total": N} or {"ok": False, "error": ...}
        """
        # Format threshold cleanly: integer if no fractional part, else 1 decimal
        if min_pct == int(min_pct):
            pct_str = str(int(min_pct))
        else:
            pct_str = f"{min_pct:.1f}"

        question = (f"{period}日累计涨幅>={pct_str}%的股票，"
                     f"市值，成交额，所属行业，换手率，所属概念，个股热度")
        try:
            with self._lock:
                df = pywencai.get(query=question, loop=False)
        except Exception as e:
            return {"ok": False, "error": f"问财查询失败: {str(e)}"}

        if df is None or len(df) == 0:
            return {"ok": True, "data": [], "total": 0}

        try:
            data = [self._normalize(row) for _, row in df.iterrows()]
        except Exception as e:
            return {"ok": False, "error": f"数据解析失败: {str(e)}"}

        return {"ok": True, "data": data, "total": len(data)}

    def _normalize(self, row) -> dict:
        """Convert a DataFrame row to frontend-compatible dict."""
        # Map Chinese column names to English keys
        col_map = {
            "股票代码": "stockCode",
            "股票简称": "name",
            "最新价": "price",
            "最新涨跌幅": "changeRatio",
            "market_code": "marketCode",
            "code": "code",
            "所属同花顺行业": "sector",
            "所属概念": "concepts",
        }

        result = {}
        for cn, en in col_map.items():
            val = row.get(cn, "")
            result[en] = str(val) if val is not None else ""

        # Clean stockCode: strip exchange suffix (688549.SH → 688549)
        raw_code = result.get("stockCode", "")
        if "." in raw_code:
            result["stockCode"] = raw_code.split(".")[0]
        else:
            result["stockCode"] = raw_code

        # Find cumulative-return column (区间涨跌幅:前复权[...])
        for col_name in row.index:
            if "区间涨跌幅" in str(col_name):
                result["cumulativeChange"] = row.get(col_name, "")
                break
        else:
            result["cumulativeChange"] = ""

        # Market cap (总市值[date])
        for col_name in row.index:
            if "总市值" in str(col_name):
                result["markcap"] = self._fmt_big(row.get(col_name, ""))
                break
        else:
            result["markcap"] = ""

        # Volume / turnover (成交额[date])
        for col_name in row.index:
            if "成交额" in str(col_name):
                result["volume"] = self._fmt_big(row.get(col_name, ""))
                break
        else:
            result["volume"] = ""

        # Turnover rate (换手率[date])
        for col_name in row.index:
            if "换手率" in str(col_name):
                val = row.get(col_name, "")
                result["turnover"] = f"{float(val):.2f}%" if val and val != "nan" else "--"
                break
        else:
            result["turnover"] = "--"

        # Stock heat (个股热度[date])
        for col_name in row.index:
            if "个股热度" in str(col_name) and "排名" not in str(col_name):
                val = row.get(col_name, "")
                result["heat"] = self._fmt_num(val)
                break
        else:
            result["heat"] = "--"

        # Sector & concepts
        result["sector"] = str(row.get("所属同花顺行业", "")) if "所属同花顺行业" in row.index else ""
        result["concepts"] = str(row.get("所属概念", "")) if "所属概念" in row.index else ""

        return result

    @staticmethod
    def _fmt_num(val) -> str:
        """Format a numeric value into a readable string."""
        if val is None or val == "" or val == "nan":
            return "--"
        try:
            n = float(val)
        except (ValueError, TypeError):
            return str(val)
        if n >= 1e8:
            return f"{n / 1e8:.1f}亿"
        if n >= 1e4:
            return f"{n / 1e4:.1f}万"
        return f"{n:.0f}"

    @staticmethod
    def _fmt_big(val) -> str:
        """Format large numbers into readable strings (e.g., 3.70亿, 1.48亿)."""
        if val is None or val == "" or val == "nan":
            return "--"
        try:
            n = float(val)
        except (ValueError, TypeError):
            return str(val)
        if n >= 1e12:
            return f"{n / 1e12:.2f}万亿"
        if n >= 1e8:
            return f"{n / 1e8:.2f}亿"
        if n >= 1e4:
            return f"{n / 1e4:.2f}万"
        return f"{n:.2f}"


wencai = WencaiService()

# ---------------------------------------------------------------------------
# Cache helpers
# ---------------------------------------------------------------------------
_cache: dict[str, tuple[float, object]] = {}
_cache_lock = threading.Lock()
CACHE_TTL = 120  # seconds


def _cache_key(period: int, min_pct: float) -> str:
    return f"screener:{period}:{min_pct}"


def cached_get(period: int, min_pct: float) -> Optional[dict]:
    key = _cache_key(period, min_pct)
    now = time.time()
    with _cache_lock:
        if key in _cache and now - _cache[key][0] < CACHE_TTL:
            return _cache[key][1]
    return None


def cached_set(period: int, min_pct: float, data: dict):
    key = _cache_key(period, min_pct)
    with _cache_lock:
        _cache[key] = (time.time(), data)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


# ---- Screener (single period) -----------------------------------------------

@app.route("/api/screener")
def api_screener():
    period = request.args.get("period", 5, type=int)
    min_pct = request.args.get("min", 33, type=float)
    force = request.args.get("force", "0") == "1"

    if period not in (3, 5, 10, 30, 60):
        return jsonify({"ok": False, "error": "period 仅支持 3/5/10/30/60"}), 400

    # Check cache
    if not force:
        cached = cached_get(period, min_pct)
        if cached is not None:
            cached["cached"] = True
            return jsonify(cached)

    # Fetch
    result = wencai.query(period, min_pct)
    if result.get("ok"):
        cached_set(period, min_pct, result)

    result["cached"] = False
    result["period"] = period
    result["min"] = min_pct
    return jsonify(result)


# ---- Fetch all periods ------------------------------------------------------

@app.route("/api/fetch-all")
def api_fetch_all():
    """Fetch screener data for all 5 periods concurrently. Accepts ?min_3=18&min_5=33&..."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    thresholds = {}
    for p in [3, 5, 10, 30, 60]:
        val = request.args.get(f"min_{p}", type=float)
        thresholds[p] = val if val is not None else DEFAULT_THRESHOLDS[p]

    results = {}
    errors = []

    def _fetch_one(period, min_pct):
        cached = cached_get(period, min_pct)
        if cached:
            return period, cached
        result = wencai.query(period, min_pct)
        if result.get("ok"):
            cached_set(period, min_pct, result)
        return period, result

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(_fetch_one, p, m): p for p, m in thresholds.items()}
        for f in as_completed(futures):
            period, result = f.result()
            if result.get("ok"):
                results[str(period)] = result
            else:
                errors.append({str(period): result.get("error")})

    return jsonify({
        "ok": len(errors) == 0,
        "data": results,
        "errors": errors if errors else None,
        "thresholds": thresholds,
    })


# ---- Export -----------------------------------------------------------------

@app.route("/api/export", methods=["POST"])
def api_export():
    """
    Accept thresholds and optionally pre-fetched data;
    return formatted markdown text with AI analysis prompt.
    """
    body = request.get_json(silent=True) or {}
    thresholds = body.get("thresholds", {})
    prefetched = body.get("data", {})

    # If no pre-fetched data, fetch now
    if not prefetched:
        from concurrent.futures import ThreadPoolExecutor, as_completed

        for p in [3, 5, 10, 30, 60]:
            if str(p) not in thresholds:
                thresholds[str(p)] = DEFAULT_THRESHOLDS[p]

        results = {}

        def _fetch(p, m):
            cached = cached_get(p, m)
            if cached:
                return str(p), cached
            r = wencai.query(p, m)
            if r.get("ok"):
                cached_set(p, m, r)
            return str(p), r

        with ThreadPoolExecutor(max_workers=5) as pool:
            fs = {pool.submit(_fetch, p, m): p for p, m in thresholds.items()}
            for f in as_completed(fs):
                period, result = f.result()
                if result.get("ok"):
                    results[period] = result
        prefetched = results

    # Build the export text
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    lines = []
    lines.append("📊 **A股多周期累计涨幅筛选报告**")
    lines.append(f"⏰ 生成时间: {now}")
    lines.append("📡 数据来源: 同花顺问财 (www.iwencai.com) AI 选股")
    lines.append("")

    period_names = {"3": "3日", "5": "5日", "10": "10日", "30": "30日", "60": "60日"}

    all_stocks = []

    for period_key in ["3", "5", "10", "30", "60"]:
        pdata = prefetched.get(period_key)
        if not pdata or not pdata.get("ok"):
            continue

        stocks = pdata.get("data", [])
        threshold = thresholds.get(period_key, DEFAULT_THRESHOLDS.get(int(period_key), 0))
        pname = period_names.get(period_key, f"{period_key}日")

        lines.append(f"## {pname}累计涨幅 >= {threshold}% 的股票（共 {len(stocks)} 只）")
        lines.append("")
        if stocks:
            lines.append("| # | 代码 | 名称 | 现价 | 当日涨幅 | 市值 | 成交额 | 行业 |")
            lines.append("|---|------|------|------|----------|------|--------|------|")
            for i, s in enumerate(stocks, 1):
                lines.append(
                    f"| {i} | {s.get('stockCode', '')} | {s.get('name', '')} | "
                    f"{s.get('price', '')} | {s.get('changeRatio', '')}% | "
                    f"{s.get('markcap', '')} | {s.get('volume', '')} | "
                    f"{s.get('sector', '')} |"
                )
            for s in stocks:
                all_stocks.append({**s, "_period": period_key})
        else:
            lines.append("（无符合条件的股票）")
        lines.append("")

    # ---- Cross-period resonance analysis ----
    stock_info: dict[str, dict] = {}  # code -> {name, periods: set}
    for period_key in ["3", "5", "10", "30", "60"]:
        pdata = prefetched.get(period_key)
        if not pdata or not pdata.get("ok"):
            continue
        for s in pdata.get("data", []):
            code = s.get("stockCode", "")
            if not code:
                continue
            if code not in stock_info:
                stock_info[code] = {"name": s.get("name", ""), "periods": set()}
            stock_info[code]["periods"].add(period_key)

    # Short-term multi-period (>=2 of 3/5/10)
    short_keys = {"3", "5", "10"}
    multi_short = []
    for code, info in stock_info.items():
        overlap = info["periods"] & short_keys
        if len(overlap) >= 2:
            multi_short.append((code, info["name"], overlap))
    multi_short.sort(key=lambda x: (-len(x[2]), x[0]))

    # Medium-term multi-period (>=2 of 10/30/60)
    mid_keys = {"10", "30", "60"}
    multi_mid = []
    for code, info in stock_info.items():
        overlap = info["periods"] & mid_keys
        if len(overlap) >= 2:
            multi_mid.append((code, info["name"], overlap))
    multi_mid.sort(key=lambda x: (-len(x[2]), x[0]))

    if multi_short:
        lines.append("---")
        lines.append("")
        lines.append("## 🔥 短周期共振股票（3/5/10日同时出现 ≥2 个）")
        lines.append("")
        lines.append(f"以下 {len(multi_short)} 只股票在多个短周期中同时满足涨幅阈值，")
        lines.append("说明上涨具有持续性而非一日脉冲，值得重点关注：")
        lines.append("")
        lines.append("| # | 代码 | 名称 | 出现周期 |")
        lines.append("|---|------|------|----------|")
        for i, (code, name, periods) in enumerate(multi_short, 1):
            p_str = "、".join(f"{p}日" for p in sorted(periods, key=int))
            lines.append(f"| {i} | {code} | {name} | {p_str} |")
        lines.append("")

    if multi_mid:
        lines.append("---")
        lines.append("")
        lines.append("## 📈 中长期趋势共振（10/30/60日同时出现 ≥2 个）")
        lines.append("")
        lines.append(f"以下 {len(multi_mid)} 只股票在中长期周期中持续走强：")
        lines.append("")
        lines.append("| # | 代码 | 名称 | 出现周期 |")
        lines.append("|---|------|------|----------|")
        for i, (code, name, periods) in enumerate(multi_mid, 1):
            p_str = "、".join(f"{p}日" for p in sorted(periods, key=int))
            lines.append(f"| {i} | {code} | {name} | {p_str} |")
        lines.append("")

    # Hot sector summary
    names_by_period = {}
    for period_key in ["3", "5", "10", "30", "60"]:
        pdata = prefetched.get(period_key)
        if pdata and pdata.get("ok"):
            names_by_period[period_key] = [s.get("name", "") for s in pdata.get("data", [])]

    lines.append("---")
    lines.append("")
    lines.append("## 🤖 AI 分析提示 (Prompt)")
    lines.append("")
    lines.append("请从以下角度对上述股票数据进行深度分析：")
    lines.append("")
    lines.append("1. **热点板块/概念归因**：这些涨幅领先的股票主要集中在哪些行业或概念板块？")
    lines.append("   请结合近期市场热点（如 AI、半导体、新能源、医药、消费等）进行归类。")
    lines.append("")
    lines.append("2. **市场趋势判断**：从多周期数据看（3日 → 60日），当前市场整体趋势如何？")
    lines.append("   哪些板块在持续走强？哪些是短期脉冲？")
    lines.append("")
    lines.append("3. **多周期共振股票重点分析**：重点关注上方「短周期共振」和「中长期趋势共振」列表中的股票。")
    lines.append("   这些股票在多个时间维度上同时满足涨幅条件，上涨更具持续性和研究价值。")
    lines.append("   请逐一分析这些股票上涨的驱动因素（政策驱动 / 业绩改善 / 行业景气度 / 资金面 / 事件催化等）。")
    lines.append("")
    lines.append("4. **TOP 股票深度分析**：若共振股票不足 10 只，再从各周期涨幅最突出的股票中补齐，")
    lines.append("   逐一分析其上涨原因。")
    lines.append("")
    lines.append("5. **共性与规律**：这些涨幅领先的股票之间是否存在共性特征？")
    lines.append("   例如：市值区间、上市板块（主板/创业板/科创板）、机构持仓变化等。")
    lines.append("")
    lines.append("6. **风险提示**：后续需要关注哪些风险点？")
    lines.append("   例如：高位回调风险、板块轮动、政策变化、解禁压力等。")
    lines.append("")
    lines.append("---")
    lines.append(f"*报告由 pstocks 自动生成 · {now}*")

    export_text = "\n".join(lines)

    return jsonify({
        "ok": True,
        "text": export_text,
        "stock_count": len(all_stocks),
        "periods_with_data": list(prefetched.keys()),
    })


# ---- No-cache headers (dev) -------------------------------------------------

@app.after_request
def add_no_cache(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("🔥 pstocks — A股多周期涨幅筛选器", flush=True)
    print("   数据源: 同花顺问财 (www.iwencai.com) AI 选股", flush=True)
    print("   访问地址: http://localhost:5000", flush=True)
    app.run(host="0.0.0.0", port=5000, debug=True)
