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
import os
import re
import time
import threading
from typing import Optional

import pywencai
from flask import Flask, jsonify, request, send_from_directory

import requests as _requests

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
# Industry Chain Service — 产业链数据 (akshare + 韭研公社)
# ---------------------------------------------------------------------------
CONSTITUENT_CACHE_TTL = 600     # 成分股缓存 10 分钟
JIUYAN_PAGE_SIZE = 500
JIUYAN_MAX_PAGES = 10
JIUYAN_PAGE_SLEEP = 1.2
BOARD_PAGE_SLEEP = 0.8
INDUSTRY_CACHE_FILE = os.path.join(os.path.dirname(__file__), "data", "industry_chains_cache.json")
JIUXIAN_DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "jiuyan_industry.json")


class IndustryChainService:
    """产业链数据服务: akshare 东方财富板块 (主) + 韭研公社 (辅)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._jiuyan_data: Optional[list] = None
        self._jiuyan_remote_items: dict[str, dict] = {}
        self._akshare_boards: Optional[list] = None
        self._akshare_boards_time: float = 0
        self._constituent_cache: dict[str, tuple[float, dict]] = {}
        self._background_refresh_started = False
        self._get_jiuyan_data()
        self._load_akshare_board_cache()
        self._start_background_refresh()

    # ---- Public API ----

    def get_all_chains(self, source: str = "all", search: Optional[str] = None,
                       keyword: Optional[str] = None) -> list[dict]:
        """返回合并后的产业链列表。keyword 参数调韭研公社 API 远程搜索."""
        results: list[dict] = []
        # keyword 搜索：优先调韭研公社 API
        if keyword and keyword.strip():
            remote = self._search_jiuyan_api(keyword.strip())
            if remote:
                self._cache_jiuyan_items(remote)
                results.extend(self._parse_jiuyan_chains(remote))
        # 补充本地缓存（有 keyword 时也按关键词过滤）
        if source in ("all", "jiuyan"):
            jiuyan = self._get_jiuyan_data()
            if jiuyan:
                local = self._parse_jiuyan_chains(jiuyan)
                seen = {r["id"] for r in results}
                for item in local:
                    if item["id"] not in seen:
                        # 有 keyword 时本地结果也要匹配
                        if keyword and keyword.strip():
                            kw = keyword.strip().lower()
                            if kw in item.get("name", "").lower() or kw in item.get("_searchText", ""):
                                results.append(item)
                        else:
                            results.append(item)
        if source in ("all", "akshare"):
            results.extend(self._get_akshare_boards())
        # search 参数：本地过滤
        if search:
            s = search.lower()
            results = [r for r in results
                       if s in r.get("name", "").lower()
                       or s in r.get("_searchText", "")]
        return results

    def _start_background_refresh(self) -> None:
        """Refresh large industry libraries in the background after file caches load."""
        if self._background_refresh_started:
            return
        if os.environ.get("PSTOCKS_DISABLE_BACKGROUND_REFRESH") == "1":
            return
        self._background_refresh_started = True
        thread = threading.Thread(
            target=self._background_refresh_industry_libraries,
            name="industry-library-refresh",
            daemon=True,
        )
        thread.start()

    def _background_refresh_industry_libraries(self) -> None:
        try:
            self._refresh_jiuyan_cache()
        except Exception as e:
            logging.getLogger(__name__).warning("background jiuyan refresh failed: %s", e)
        try:
            self._refresh_board_cache()
        except Exception as e:
            logging.getLogger(__name__).warning("background board refresh failed: %s", e)

    def _search_jiuyan_api(self, keyword: str) -> Optional[list]:
        """调韭研公社 API 搜索产业链 — 优先尝试直连，失败回退本地."""
        # 尝试方案1: 直接用 token 调 API
        result = self._try_direct_api(keyword, start=1, limit=30)
        if result is not None:
            return result
        # 方案2: 通过本地缓存匹配
        return None

    def _try_direct_api(self, keyword: str, start: int = 1, limit: int = 30) -> Optional[list]:
        data = self._request_jiuyan_api(keyword=keyword, start=start, limit=limit)
        if data is None:
            return None
        result = data.get("result", [])
        if isinstance(result, list):
            logging.getLogger(__name__).info(
                "jiuyan API search '%s' page=%s limit=%s: %d results",
                keyword, start, limit, len(result))
            return result
        return None

    def _request_jiuyan_api(self, keyword: str, start: int = 1, limit: int = 30) -> Optional[dict]:
        import urllib.request, hashlib
        url = "https://app.jiuyangongshe.com/jystock-app/api/v1/industry/list"
        body = json.dumps({"keyword": keyword, "start": start, "limit": limit}).encode("utf-8")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        timestamp = str(int(time.time() * 1000))
        token = hashlib.md5(f"Uu0KfOB8iUP69d3c:{timestamp}".encode()).hexdigest()
        req = urllib.request.Request(url, data=body, headers={
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "token": token,
            "platform": "3",
            "timestamp": timestamp,
            "Origin": "https://www.jiuyangongshe.com",
            "Referer": "https://www.jiuyangongshe.com/",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36",
        })
        try:
            with opener.open(req, timeout=10) as resp:
                data = json.loads(resp.read())
            if data.get("errCode") == "0":
                payload = data.get("data", {})
                return payload if isinstance(payload, dict) else {}
            else:
                logging.getLogger(__name__).warning("jiuyan API errCode=%s: %s",
                    data.get("errCode"), data.get("msg", ""))
        except Exception as e:
            logging.getLogger(__name__).warning("jiuyan API failed: %s", e)
        return None

    def _fetch_jiuyan_live_data(self) -> Optional[list]:
        """Fetch the live Jiuyan industry-chain list page by page."""
        items: list[dict] = []
        seen: set[str] = set()
        page = 1

        for _ in range(JIUYAN_MAX_PAGES):
            payload = self._request_jiuyan_api(keyword="", start=page, limit=JIUYAN_PAGE_SIZE)
            if payload is None:
                break

            page_items = payload.get("result", [])
            if not isinstance(page_items, list) or not page_items:
                break

            for item in page_items:
                if not isinstance(item, dict):
                    continue
                key = str(item.get("industry_id") or item.get("title") or "")
                if key and key in seen:
                    continue
                if key:
                    seen.add(key)
                items.append(item)

            if not payload.get("hasNext"):
                break
            next_page = payload.get("nextPage")
            page = int(next_page) if next_page else page + 1
            time.sleep(JIUYAN_PAGE_SLEEP)

        if not items:
            return None
        self._cache_jiuyan_items(items)
        return items

    def _refresh_jiuyan_cache(self) -> None:
        live = self._fetch_jiuyan_live_data()
        if not live:
            return
        with self._lock:
            self._jiuyan_data = live
        self._save_jiuyan_data(live)

    def get_chain_detail(self, chain_id: str, source: str = "akshare") -> dict:
        """获取某个产业链的详细信息 (成分股等)."""
        if source == "akshare":
            return self._get_akshare_constituents(chain_id)
        elif source == "jiuyan":
            return self._get_jiuyan_detail(chain_id)
        return {"ok": False, "error": "invalid source"}

    def import_jiuyan_data(self, raw_json) -> bool:
        """导入韭研公社 API 返回的 JSON 数据，保存到磁盘."""
        os.makedirs(os.path.dirname(JIUXIAN_DATA_FILE), exist_ok=True)
        with open(JIUXIAN_DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(raw_json, f, ensure_ascii=False, indent=2)
        self._jiuyan_data = None  # 强制下次重新加载
        return True

    # ---- akshare board listing ----

    def _get_akshare_boards(self) -> list[dict]:
        """获取概念+行业板块列表；请求路径只读内存/磁盘缓存."""
        if self._akshare_boards:
            return self._akshare_boards

        cached = self._load_akshare_board_cache()
        if cached:
            return cached

        return []

    def _refresh_board_cache(self) -> None:
        """Background refresh for concept and industry boards."""
        try:
            boards = self._fetch_akshare_boards()
        except Exception:
            boards = []
        if not boards:
            boards = self._fetch_ths_boards()
        if not boards:
            return
        with self._lock:
            self._akshare_boards = boards
            self._akshare_boards_time = time.time()
        self._save_akshare_board_cache(boards)

    def _load_akshare_board_cache(self) -> Optional[list]:
        """Load cached board data without TTL checks."""
        if not os.path.exists(INDUSTRY_CACHE_FILE):
            return None
        try:
            mtime = os.path.getmtime(INDUSTRY_CACHE_FILE)
            with open(INDUSTRY_CACHE_FILE, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if not isinstance(cached, list) or not cached:
                return None
            self._akshare_boards = cached
            self._akshare_boards_time = mtime
            return cached
        except Exception:
            return None

    def _save_akshare_board_cache(self, boards: list[dict]) -> None:
        os.makedirs(os.path.dirname(INDUSTRY_CACHE_FILE), exist_ok=True)
        try:
            with open(INDUSTRY_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(boards, f, ensure_ascii=False)
        except Exception as e:
            logging.getLogger(__name__).warning("save board cache failed: %s", e)

    def _fetch_akshare_boards(self) -> list[dict]:
        """直接调东方财富 API 获取概念+行业板块并合并 (绕过 akshare 的 curl_cffi proxy 问题)."""
        boards: list[dict] = []
        EM_API = "https://push2.eastmoney.com/api/qt/clist/get"
        EM_HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://quote.eastmoney.com/",
        }
        REQ_PROXIES = {"http": None, "https": None}  # Bypass Windows system proxy
        COMMON_PARAMS = {
            "pn": "1", "pz": "5000", "po": "1", "np": "1",
            "ut": "bd1d9ddb04089700cf9c27f6f7426281",
            "fltt": "2", "invt": "2",
            "fields": "f2,f3,f4,f8,f12,f14,f15,f16,f17,f18,f20,f21,f24,f25,f22,f33,f11,f62,f128,f124,f107,f104,f105,f136",
        }
        session = _requests.Session()
        session.trust_env = False

        def _fetch(fs_filter, btype):
            page = 1
            total = None
            while page <= 50:
                params = {**COMMON_PARAMS, "fs": fs_filter, "fid": "f3", "pn": str(page), "pz": "100"}
                try:
                    resp = session.get(EM_API, params=params, headers=EM_HEADERS,
                                       proxies=REQ_PROXIES, timeout=30)
                    resp.raise_for_status()
                    data = resp.json()
                    payload = data.get("data", {}) or {}
                    items = payload.get("diff", [])
                    total = payload.get("total", total)
                    if not items:
                        break
                    for row in items:
                        up = int(row.get("f104", 0) or 0)
                        down = int(row.get("f105", 0) or 0)
                        try:
                            chg = float(row.get("f3", 0) or 0)
                        except (ValueError, TypeError):
                            chg = None
                        try:
                            vol_val = float(row.get("f8", 0) or 0)
                        except (ValueError, TypeError):
                            vol_val = 0
                        boards.append({
                            "id": str(row.get("f12", "")),
                            "name": str(row.get("f14", "")),
                            "source": "akshare",
                            "type": btype,
                            "stockCount": up + down,
                            "changePct": chg,
                            "hotStocks": str(row.get("f128", "") or ""),
                            "volume": vol_val,
                        })
                    if len(items) < 100 or (total and page * 100 >= int(total)):
                        break
                    page += 1
                    time.sleep(BOARD_PAGE_SLEEP)
                except Exception as e:
                    logging.getLogger(__name__).warning(
                        "East Money %s boards fetch failed: %s", btype, e)
                    break

        _fetch("m:90+t:3+f:!50", "concept")     # 概念板块
        _fetch("m:90+t:2+f:!50", "industry")    # 行业板块
        return boards

    def _fetch_ths_boards(self) -> list[dict]:
        """Fallback board list from Tonghuashun via AkShare."""
        try:
            import akshare as ak
        except ImportError:
            return []

        boards: list[dict] = []

        def _summary_map(fetcher, name_key):
            try:
                df = fetcher()
            except Exception:
                return {}
            mapping = {}
            for _, row in df.iterrows():
                name = str(row.get(name_key, "") or "")
                if not name:
                    continue
                mapping[name] = row.to_dict()
            return mapping

        concept_summary = _summary_map(ak.stock_board_concept_summary_ths, "概念名称")
        industry_summary = _summary_map(ak.stock_board_industry_summary_ths, "板块")

        try:
            df = ak.stock_board_concept_name_ths()
            for _, row in df.iterrows():
                name = str(row.get("name", "") or "")
                if not name:
                    continue
                summary = concept_summary.get(name, {})
                boards.append({
                    "id": str(row.get("code", "") or name),
                    "name": name,
                    "source": "ths",
                    "type": "concept",
                    "stockCount": int(summary.get("成分股数量", 0) or 0),
                    "changePct": None,
                    "hotStocks": str(summary.get("龙头股", "") or ""),
                    "volume": None,
                })
        except Exception as e:
            logging.getLogger(__name__).warning("THS concept boards fetch failed: %s", e)

        try:
            df = ak.stock_board_industry_name_ths()
            for _, row in df.iterrows():
                name = str(row.get("name", "") or "")
                if not name:
                    continue
                summary = industry_summary.get(name, {})
                up = int(summary.get("上涨家数", 0) or 0)
                down = int(summary.get("下跌家数", 0) or 0)
                boards.append({
                    "id": str(row.get("code", "") or name),
                    "name": name,
                    "source": "ths",
                    "type": "industry",
                    "stockCount": up + down,
                    "changePct": self._safe_float(summary.get("涨跌幅")),
                    "hotStocks": str(summary.get("领涨股", "") or ""),
                    "volume": self._safe_float(summary.get("总成交量")),
                })
        except Exception as e:
            logging.getLogger(__name__).warning("THS industry boards fetch failed: %s", e)

        return boards

    # ---- akshare constituent detail ----

    def _get_akshare_constituents(self, board_id: str) -> dict:
        """获取某个板块的成分股列表 (直接调东方财富 API)."""
        now = time.time()
        if board_id in self._constituent_cache:
            ts, data = self._constituent_cache[board_id]
            if now - ts < CONSTITUENT_CACHE_TTL:
                return data

        with self._lock:
            if board_id in self._constituent_cache:
                ts, data = self._constituent_cache[board_id]
                if time.time() - ts < CONSTITUENT_CACHE_TTL:
                    return data

            EM_API = "https://push2.eastmoney.com/api/qt/clist/get"
            EM_HEADERS = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Referer": "https://quote.eastmoney.com/",
            }
            params = {
                "pn": "1", "pz": "500", "po": "1", "np": "1",
                "ut": "bd1d9ddb04089700cf9c27f6f7426281",
                "fltt": "2", "invt": "2",
                "fs": f"b:{board_id}+f:!50",
                "fields": "f2,f3,f4,f8,f12,f14,f15,f16,f17,f18,f20,f21",
                "fid": "f3",
            }
            try:
                resp = _requests.get(EM_API, params=params, headers=EM_HEADERS,
                                     proxies={"http": None, "https": None}, timeout=30)
                data = resp.json()
                items = data.get("data", {}).get("diff", [])
                stocks = []
                for row in items:
                    stocks.append({
                        "code": str(row.get("f12", "")),
                        "name": str(row.get("f14", "")),
                        "price": self._safe_float(row.get("f2")),
                        "change": self._safe_float(row.get("f3")),
                        "volume": self._safe_float(row.get("f6")),
                        "turnover": self._safe_float(row.get("f8")),
                        "pe": self._safe_float(row.get("f9")),
                        "pb": self._safe_float(row.get("f23")),
                    })
                result = {"ok": True, "data": stocks, "total": len(stocks)}
            except Exception as e:
                result = {"ok": False, "error": f"获取成分股失败: {e}", "data": [], "total": 0}

            self._constituent_cache[board_id] = (time.time(), result)
            return result

    @staticmethod
    def _safe_float(val) -> Optional[float]:
        if val is None or val == "" or val == "nan":
            return None
        try:
            return round(float(val), 2)
        except (ValueError, TypeError):
            return None

    # ---- 韭研公社 methods ----

    def _get_jiuyan_data(self) -> Optional[list]:
        """从磁盘加载韭研公社 JSON."""
        if self._jiuyan_data is not None:
            return self._jiuyan_data
        if not os.path.exists(JIUXIAN_DATA_FILE):
            return None
        try:
            with open(JIUXIAN_DATA_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            # 兼容两种格式: 直接是数组 或 {data: {result: [...]}}
            if isinstance(raw, list):
                self._jiuyan_data = raw
            elif isinstance(raw, dict):
                result = raw.get("data", {}).get("result") or raw.get("result") or []
                self._jiuyan_data = result if isinstance(result, list) else []
            return self._jiuyan_data
        except Exception:
            return None

    def _save_jiuyan_data(self, data: list) -> None:
        """Persist the latest live Jiuyan list as the fallback data file."""
        os.makedirs(os.path.dirname(JIUXIAN_DATA_FILE), exist_ok=True)
        try:
            with open(JIUXIAN_DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logging.getLogger(__name__).warning("save jiuyan data failed: %s", e)

    def _parse_jiuyan_chains(self, data: list) -> list[dict]:
        """将韭研公社 JSON 转为统一产业链列表格式."""
        chains = []
        for item in data:
            if not isinstance(item, dict):
                continue
            images = self._extract_jiuyan_images(item)
            keyword = item.get("keyword", "")
            parsed = self._parse_keyword(keyword)
            stock_count = sum(
                len(stock) for cat in parsed
                for sub in cat.get("items", [])
                for stock in sub.get("stocks", [])
            )
            chains.append({
                "id": item.get("title", ""),
                "name": item.get("title", ""),
                "source": "jiuyan",
                "stockCount": stock_count or item.get("browsers_count", 0),
                "changePct": None,
                "volume": None,
                "hotStocks": "",
                "subcategories": [cat.get("category", "") for cat in parsed],
                "hasImage": bool(images),
                "hasContent": bool(item.get("content")),
                "browsersCount": item.get("browsers_count", 0),
                "_thumbUrl": images[0] if images else None,
                "_searchText": (item.get("keyword", "") + " " + item.get("content", "")).lower(),
            })
        return chains

    def _get_jiuyan_detail(self, chain_id: str) -> dict:
        """获取韭研公社某条产业链的详细信息."""
        item = self._jiuyan_remote_items.get(chain_id)
        data = self._get_jiuyan_data()

        if not item:
            for d in data or []:
                if isinstance(d, dict) and d.get("title") == chain_id:
                    item = d
                    break
        if not item:
            remote = self._search_jiuyan_api(chain_id)
            if remote:
                self._cache_jiuyan_items(remote)
                for d in remote:
                    if isinstance(d, dict) and d.get("title") == chain_id:
                        item = d
                        break
                if not item and len(remote) == 1 and isinstance(remote[0], dict):
                    item = remote[0]
        if not item:
            return {"ok": False, "error": f"未找到产业链: {chain_id}", "data": None}

        keyword = item.get("keyword", "")
        parsed = self._parse_keyword(keyword)
        images = self._extract_jiuyan_images(item)

        return {
            "ok": True,
            "data": {
                "subcategories": parsed,
                "content": item.get("content", ""),
                "images": images,
                "browsersCount": item.get("browsers_count", 0),
                "forwardCount": item.get("forward_count", 0),
                "createTime": item.get("create_time", ""),
                "updateTime": item.get("update_time", ""),
            },
        }

    def _cache_jiuyan_items(self, data: list) -> None:
        """Cache remote Jiuyan search results so detail lookup can render them."""
        for item in data:
            if not isinstance(item, dict):
                continue
            for key in (item.get("title"), item.get("industry_id")):
                if key:
                    self._jiuyan_remote_items[str(key)] = item

    @staticmethod
    def _extract_jiuyan_images(item: dict) -> list[str]:
        """Normalize Jiuyan image fields from list, JSON string, or URL string."""
        raw = item.get("imgs")
        if raw is None:
            raw = item.get("images") or item.get("image") or item.get("img")

        if not raw:
            return []

        if isinstance(raw, str):
            text = raw.strip()
            if not text:
                return []
            if text.startswith("["):
                try:
                    parsed = json.loads(text)
                except (TypeError, json.JSONDecodeError):
                    parsed = []
                raw = parsed
            elif text.startswith("http://") or text.startswith("https://"):
                raw = [text]
            else:
                raw = [part.strip() for part in text.split(",")]

        if not isinstance(raw, list):
            return []

        return [url.strip() for url in raw if isinstance(url, str) and url.strip()]

    @staticmethod
    def _parse_keyword(keyword: str) -> list[dict]:
        """
        解析韭研公社 keyword 字段.

        Tab 分隔，偶数位是分类标签，奇数位是子分类映射.
        子分类内用 ";" 分隔，用 "→" 或 "/" 分隔子分类名和股票列表.
        股票用 "," 或空格分隔.
        """
        if not keyword or not keyword.strip():
            return []

        parts = keyword.split("\t")
        result = []

        for i in range(0, len(parts) - 1, 2):
            category = parts[i].strip()
            items_text = parts[i + 1] if i + 1 < len(parts) else ""

            if not category or not items_text:
                continue

            items = []
            segments = re.split(r'[;；]', items_text)

            for segment in segments:
                segment = segment.strip()
                if not segment:
                    continue

                # 尝试 "→" 再 "/" 作为分隔符
                sep = "→" if "→" in segment else ("/" if "/" in segment else None)
                if sep is None:
                    # 可能是只有股票列表没有子分类名的情况
                    raw_stocks = re.split(r'[,，\s]+', segment)
                    stocks = [s.strip() for s in raw_stocks if s.strip() and len(s.strip()) >= 2]
                    if stocks:
                        items.append({"subcategory": category, "stocks": stocks})
                    continue

                subcat, _, stocks_str = segment.partition(sep)
                subcat = subcat.strip()
                if not subcat:
                    continue

                # 解析股票名: 逗号/中文逗号/空格分隔
                raw_stocks = re.split(r'[,，\s]+', stocks_str.strip())
                stocks = []
                for s in raw_stocks:
                    s = s.strip()
                    if not s or len(s) < 2:
                        continue
                    # 去掉括号中的代码: "北方稀土(600010)" → "北方稀土"
                    s = re.sub(r'\([^)]*\)', '', s).strip()
                    if s:
                        stocks.append(s)
                if stocks:
                    items.append({"subcategory": subcat, "stocks": stocks})

            if items:
                result.append({"category": category, "items": items})

        return result


industry_service = IndustryChainService()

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


# ---- Industry Chains ---------------------------------------------------------

@app.route("/api/industry-chains")
def api_industry_chains():
    """产业链列表. ?source=jiuyan & search=本地过滤 & keyword=远程搜索"""
    source = request.args.get("source", "jiuyan")
    search = request.args.get("search", None)
    keyword = request.args.get("keyword", None)
    try:
        data = industry_service.get_all_chains(source=source, search=search, keyword=keyword)
        return jsonify({"ok": True, "data": data, "total": len(data)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e), "data": [], "total": 0})


@app.route("/api/industry-chains/<path:chain_id>")
def api_chain_detail(chain_id):
    """产业链详情 (成分股). ?source=akshare|jiuyan"""
    source = request.args.get("source", "akshare")
    result = industry_service.get_chain_detail(chain_id, source=source)
    return jsonify(result)


@app.route("/api/industry-chains/import", methods=["POST"])
def api_import_jiuyan():
    """导入韭研公社产业链 JSON 数据."""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"ok": False, "error": "无效的 JSON 数据"}), 400
    try:
        industry_service.import_jiuyan_data(body)
        count = 0
        if isinstance(body, list):
            count = len(body)
        elif isinstance(body, dict):
            result_data = body.get("data", {}).get("result") or body.get("result") or []
            count = len(result_data) if isinstance(result_data, list) else 0
        return jsonify({"ok": True, "message": f"导入成功，共 {count} 条产业链数据"})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/industry-chains/jiuyan-status")
def api_jiuyan_status():
    """检查韭研公社数据是否已导入."""
    exists = os.path.exists(JIUXIAN_DATA_FILE)
    stats = {}
    if exists:
        stats["size"] = os.path.getsize(JIUXIAN_DATA_FILE)
        jiuyan_data = industry_service._get_jiuyan_data()
        stats["count"] = len(jiuyan_data) if jiuyan_data else 0
    return jsonify({"ok": True, "imported": exists, "stats": stats})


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
    print("pstocks — A-share multi-period screener", flush=True)
    print("   Data: iwencai.com AI stock screening", flush=True)
    print("   URL: http://localhost:5000", flush=True)
    print("pstocks server running at http://localhost:5000", flush=True)
    app.run(host="0.0.0.0", port=5000)
