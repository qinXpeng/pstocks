/**
 * pstocks — A股智能选股 · Frontend Logic
 * 数据源: 同花顺问财 (www.iwencai.com) AI 选股
 */

// ================================================================
// Categories & Periods
// ================================================================
const CATEGORIES = [
    { id: 'surge',    icon: '📈', label: '阶段涨幅', active: true },
    { id: 'industry', icon: '🔗', label: '产业库',   active: false },
    { id: 'sector',   icon: '📊', label: '板块分析', active: false, placeholder: true },
    { id: 'dividend', icon: '💰', label: '高股息',   active: false, placeholder: true },
    { id: 'value',    icon: '💎', label: '高价值',   active: false, placeholder: true },
];

const PERIODS = [
    { period: 3,  label: '3日',  threshold: 18 },
    { period: 5,  label: '5日',  threshold: 33 },
    { period: 10, label: '10日', threshold: 50 },
    { period: 30, label: '30日', threshold: 50 },
    { period: 60, label: '60日', threshold: 80 },
];

// ================================================================
// State
// ================================================================
let activeCategory = 'surge';
let currentPeriod = PERIODS[0];
let currentData = [];
let allData = {};
let isLoading = false;

// Industry chain state
let industryChains = [];
let industryDetailCache = {};
let industrySearchTerm = '';
let industrySelectedId = null;
let industryLoading = false;

// ================================================================
// DOM refs
// ================================================================
const $ = (sel) => document.querySelector(sel);

const $sidebar = $("#sidebar");
const $subTabBar = $("#sub-tab-bar");
const $filterLabel = $("#filter-label");
const $thresholdInput = $("#threshold-input");
const $btnQuery = $("#btn-query");
const $queryStatus = $("#query-status");
const $resultCount = $("#result-count");
const $tableBody = $("#table-body");
const $footerStatus = $("#footer-status");
const $footerTime = $("#footer-time");
const $toast = $("#toast");
const $contentArea = $("#content-area");

const $industryPanel = $("#industry-panel");
const $industrySidebar = $("#industry-sidebar");
const $industryDetail = $("#industry-detail");
const $industrySearch = $("#industry-search");
const $tableContainer = $(".table-container");

// ================================================================
// Utilities
// ================================================================

function fmtPct(val) {
    if (val === null || val === undefined || isNaN(val)) return "--";
    const n = parseFloat(val);
    return (n >= 0 ? "+" : "") + n.toFixed(2) + "%";
}

function fmtPrice(val) {
    if (val === null || val === undefined || val === "") return "--";
    const n = parseFloat(val);
    if (isNaN(n)) return "--";
    if (n >= 1000) return n.toFixed(2);
    if (n >= 10) return n.toFixed(3);
    return n.toFixed(4);
}

function changeClass(val) {
    const n = parseFloat(val);
    if (isNaN(n)) return "";
    if (n > 0) return "up";
    if (n < 0) return "down";
    return "";
}

function timeNow() {
    return new Date().toLocaleTimeString("zh-CN", { hour12: false });
}

function stockUrl(code, name) {
    const query = encodeURIComponent(name || code);
    return `https://www.iwencai.com/screener/result?w=${query}&querytype=stock&sign=${Date.now()}`;
}

function showToast(msg, duration = 2000) {
    $toast.textContent = msg;
    $toast.classList.add("show");
    setTimeout(() => $toast.classList.remove("show"), duration);
}

// ================================================================
// Sidebar rendering
// ================================================================

function renderSidebar() {
    let html = "";
    CATEGORIES.forEach((cat, idx) => {
        if (idx > 0 && cat.id === 'industry') {
            html += '<div class="sidebar-divider"></div>';
        }
        const activeCls = cat.id === activeCategory ? " active" : "";
        html += `<button class="sidebar-category${activeCls}" data-cat="${cat.id}">
            <span class="cat-icon">${cat.icon}</span>${cat.label}
        </button>`;
        if (cat.id === 'industry') {
            html += '<div class="sidebar-divider"></div>';
        }
    });
    $sidebar.innerHTML = html;
}

function renderSubTabs() {
    let html = "";
    PERIODS.forEach(p => {
        const activeCls = p.period === currentPeriod.period ? " active" : "";
        html += `<button class="sub-tab${activeCls}" data-period="${p.period}">${p.label}</button>`;
    });
    $subTabBar.innerHTML = html;
}

// ================================================================
// Category & period switching
// ================================================================

$sidebar.addEventListener("click", (e) => {
    const btn = e.target.closest(".sidebar-category");
    if (!btn) return;
    const catId = btn.dataset.cat;
    const cat = CATEGORIES.find(c => c.id === catId);
    if (!cat) return;
    if (cat.placeholder) {
        showToast(`「${cat.label}」功能即将上线`);
        return;
    }
    switchCategory(catId);
});

function switchCategory(catId) {
    activeCategory = catId;
    renderSidebar();

    // Hide all panels first
    $subTabBar.style.display = 'none';
    $industryPanel.style.display = 'none';
    if ($tableContainer) $tableContainer.style.display = 'none';
    $(".filter-bar").style.display = 'none';

    if (catId === 'surge') {
        $subTabBar.style.display = 'flex';
        $(".filter-bar").style.display = 'flex';
        if ($tableContainer) $tableContainer.style.display = 'block';
        $filterLabel.textContent = `${currentPeriod.label}累计涨幅 ≥`;
        $thresholdInput.value = currentPeriod.threshold;
        const key = String(currentPeriod.period);
        currentData = allData[key] || [];
        if (currentData.length) renderTable(); else renderEmpty();
        updateResultCount();
    } else if (catId === 'industry') {
        $industryPanel.style.display = 'flex';
        if (industryChains.length === 0) {
            loadIndustryChains();
        } else {
            renderIndustrySidebar();
            if (industrySelectedId) renderIndustryDetail(industrySelectedId + '|jiuyan');
        }
    } else {
        // Future categories — placeholder
        if ($tableContainer) $tableContainer.style.display = 'block';
        currentData = [];
        renderPlaceholder(catId);
    }
}

$subTabBar.addEventListener("click", (e) => {
    const btn = e.target.closest(".sub-tab");
    if (!btn || isLoading) return;
    const period = parseInt(btn.dataset.period);
    const p = PERIODS.find(x => x.period === period);
    if (!p) return;
    switchPeriod(p);
});

function switchPeriod(p) {
    currentPeriod = p;
    $thresholdInput.value = p.threshold;
    $filterLabel.textContent = `${p.label}累计涨幅 ≥`;
    renderSubTabs();

    const key = String(p.period);
    if (allData[key]) {
        currentData = allData[key];
        renderTable();
    } else {
        currentData = [];
        renderEmpty();
    }
    updateResultCount();
    $queryStatus.textContent = "";
}

// ================================================================
// Data fetching
// ================================================================

async function fetchCurrentQuery() {
    if (isLoading) return;

    const min = parseFloat($thresholdInput.value);
    if (isNaN(min) || min < 0) {
        $queryStatus.textContent = "⚠️ 请输入有效的涨幅阈值";
        return;
    }

    currentPeriod.threshold = min;
    await doFetch(currentPeriod.period, min);
}

async function doFetch(period, min) {
    isLoading = true;
    $btnQuery.disabled = true;
    $queryStatus.innerHTML = '<span class="loading-spinner"></span> 查询中...';
    $btnQuery.textContent = "⏳ 加载中";

    try {
        const resp = await fetch(`/api/screener?period=${period}&min=${min}&count=100`);
        const data = await resp.json();

        if (data.ok) {
            currentData = data.data || [];
            allData[String(period)] = currentData;
            renderTable();
            $queryStatus.textContent = `✅ ${timeNow()} · 共 ${data.total || currentData.length} 只`;
            $footerStatus.textContent = `已更新 · ${period}日累计≥${min}%`;
        } else {
            currentData = [];
            renderError(data.error || "请求失败");
            $queryStatus.textContent = `❌ ${data.error || "请求失败"}`;
            $footerStatus.textContent = "查询失败";
        }
        $footerTime.textContent = timeNow();
        updateResultCount();
    } catch (e) {
        currentData = [];
        renderError(e.message);
        $queryStatus.textContent = `❌ ${e.message}`;
    } finally {
        isLoading = false;
        $btnQuery.disabled = false;
        $btnQuery.textContent = "🔍 查询";
    }
}

async function fetchAllPeriods() {
    $footerStatus.textContent = "正在拉取全部周期...";

    try {
        const resp = await fetch("/api/fetch-all");
        const data = await resp.json();

        if (data.data) {
            for (const [period, result] of Object.entries(data.data)) {
                if (result.ok) {
                    allData[period] = result.data || [];
                }
            }
        }

        const key = String(currentPeriod.period);
        if (allData[key]) {
            currentData = allData[key];
            renderTable();
        }

        const totalStocks = Object.values(allData).reduce((sum, arr) => sum + arr.length, 0);
        $footerStatus.textContent = `已加载 ${Object.keys(allData).length}/5 周期 · ${totalStocks} 只股票`;
        $footerTime.textContent = timeNow();
        updateResultCount();

        if (data.errors && data.errors.length > 0) {
            $queryStatus.textContent = `⚠️ ${data.errors.length} 个周期加载失败`;
        }
    } catch (e) {
        $footerStatus.textContent = "加载失败: " + e.message;
    }
}

// ================================================================
// Table rendering & sorting
// ================================================================

let sortKey = null;   // current sort column key, null = unsorted
let sortDir = 1;      // 1 = asc, -1 = desc

// Parsers: extract numeric value from raw data for sorting
const SORT_PARSERS = {
    price:           s => parseFloat(s.price) || 0,
    changeRatio:     s => parseFloat(s.changeRatio) || 0,
    cumulativeChange:s => parseFloat(s.cumulativeChange) || 0,
    turnover:        s => parseFloat(String(s.turnover).replace('%','')) || 0,
    markcap:         s => parseBigNum(s.markcap),
    volume:          s => parseBigNum(s.volume),
    heat:            s => parseBigNum(s.heat),
    stockCode:       s => String(s.stockCode || ''),
    name:            s => String(s.name || ''),
    concepts:        s => String(s.concepts || ''),
};

function parseBigNum(val) {
    if (!val) return 0;
    const s = String(val);
    if (s.includes('万亿')) return parseFloat(s) * 1e12;
    if (s.includes('亿'))   return parseFloat(s) * 1e8;
    if (s.includes('万'))   return parseFloat(s) * 1e4;
    return parseFloat(s) || 0;
}

// Column key → th class mapping
const SORT_COL_MAP = {
    price:            'th-price',
    changeRatio:      'th-change',
    cumulativeChange: 'th-cum',
    turnover:         'th-turnover',
    markcap:          'th-cap',
    volume:           'th-vol',
    heat:             'th-heat',
    stockCode:        'th-code',
    name:             'th-name',
    concepts:         'th-concepts',
};

function getSortedData() {
    if (!sortKey || !SORT_PARSERS[sortKey]) return currentData;
    const parser = SORT_PARSERS[sortKey];
    const sorted = [...currentData].sort((a, b) => {
        const va = parser(a), vb = parser(b);
        if (va < vb) return -1 * sortDir;
        if (va > vb) return 1 * sortDir;
        return 0;
    });
    return sorted;
}

// Click handler on thead — attached after DOM ready
function setupSortHandler() {
    const thead = document.querySelector("#stock-table thead");
    if (!thead) return;
    thead.addEventListener("click", (e) => {
        const th = e.target.closest("th");
        if (!th || th.classList.contains("th-rank")) return;

        let newKey = null;
        for (const [key, cls] of Object.entries(SORT_COL_MAP)) {
            if (th.classList.contains(cls)) { newKey = key; break; }
        }
        if (!newKey) return;

        if (sortKey === newKey) {
            sortDir = sortDir === 1 ? -1 : 1;
        } else {
            sortKey = newKey;
            sortDir = -1;
        }
        renderTable();
    });
}

function renderTable() {
    if (!currentData.length) { renderEmpty(); return; }

    // Update sort indicators in thead
    document.querySelectorAll("#stock-table thead th").forEach(th => {
        th.classList.remove("sort-asc", "sort-desc");
    });
    if (sortKey && SORT_COL_MAP[sortKey]) {
        const th = document.querySelector(`#stock-table thead .${SORT_COL_MAP[sortKey]}`);
        if (th) th.classList.add(sortDir === 1 ? "sort-asc" : "sort-desc");
    }

    const data = getSortedData();
    let html = "";
    data.forEach((s, i) => {
        const rank = i + 1;
        const rankCls = rank <= 3 ? ` rank-${rank}` : "";
        const chgCls = changeClass(s.changeRatio);
        const cumCls = changeClass(s.cumulativeChange);

        html += `<tr class="${rankCls}">
            <td class="td-rank">${rank}</td>
            <td class="td-code">${s.stockCode || "--"}</td>
            <td class="td-name">
                <a href="${stockUrl(s.stockCode, s.name)}" target="_blank" rel="noopener"
                   title="在问财查看 ${s.name || s.stockCode}">${s.name || "--"}</a>
            </td>
            <td class="td-price">${fmtPrice(s.price)}</td>
            <td class="td-change ${chgCls}">${fmtPct(s.changeRatio)}</td>
            <td class="td-cum ${cumCls}">${fmtPct(s.cumulativeChange)}</td>
            <td class="td-turnover">${s.turnover || "--"}</td>
            <td class="td-cap">${s.markcap || "--"}</td>
            <td class="td-vol">${s.volume || "--"}</td>
            <td class="td-heat">${s.heat || "--"}</td>
            <td class="td-concepts" title="${s.concepts || ''}">${s.concepts || "--"}</td>
        </tr>`;
    });

    $tableBody.innerHTML = html;
    updateResultCount();
}

function renderEmpty() {
    $tableBody.innerHTML = `<tr><td colspan="11" class="empty-cell">
        <div class="empty-state">
            <span class="empty-icon">📊</span>
            <p>点击「🔍 查询」加载数据</p>
            <p class="empty-hint">数据来源：同花顺问财 AI 选股 · 左侧切换策略</p>
        </div>
    </td></tr>`;
    $resultCount.textContent = "";
}

function renderError(msg) {
    $tableBody.innerHTML = `<tr><td colspan="11" class="error-cell">❌ ${msg}</td></tr>`;
}

function renderPlaceholder(catId) {
    const cat = CATEGORIES.find(c => c.id === catId);
    $tableBody.innerHTML = `<tr><td colspan="11" class="empty-cell">
        <div class="empty-state">
            <span class="empty-icon">🚧</span>
            <p>「${cat ? cat.label : catId}」功能开发中</p>
            <p class="empty-hint">敬请期待</p>
        </div>
    </td></tr>`;
    $resultCount.textContent = "";
}

function updateResultCount() {
    $resultCount.textContent = currentData.length > 0 ? `共 ${currentData.length} 只股票` : "";
}

// ================================================================
// Industry Chain — 韭研公社产业链浏览器 (master-detail layout)
// ================================================================

async function loadIndustryChains(keyword) {
    industryLoading = true;
    renderIndustrySidebar();
    try {
        let url = '/api/industry-chains?source=jiuyan';
        if (keyword) url += '&keyword=' + encodeURIComponent(keyword);
        const resp = await fetch(url);
        const data = await resp.json();
        industryLoading = false;
        if (data.ok) {
            industryChains = data.data || [];
            renderIndustrySidebar();
            if (industryChains.length > 0 && !industrySelectedId) {
                selectChain(industryChains[0].id);
            }
        } else {
            $industrySidebar.innerHTML = `<div class="industry-detail-error">❌ ${data.error || '加载失败'}</div>`;
        }
    } catch (e) {
        industryLoading = false;
        $industrySidebar.innerHTML = `<div class="industry-detail-error">❌ ${e.message}</div>`;
    }
}

function renderIndustrySidebar() {
    if (industryLoading) {
        $industrySidebar.innerHTML = '<div class="industry-detail-loading"><span class="loading-spinner"></span></div>';
        return;
    }

    if (!industryChains.length) {
        $industrySidebar.innerHTML = `<div style="padding:20px;color:var(--text-muted);text-align:center;font-size:13px">
            ${industrySearchTerm ? '未搜索到相关产业链' : '暂无数据'}</div>`;
        return;
    }

    let html = '';
    industryChains.forEach(chain => {
        const active = chain.id === industrySelectedId ? ' active' : '';
        const count = chain.stockCount ? ` (${chain.stockCount})` : '';
        html += `<button class="chain-list-item${active}" data-id="${escAttr(chain.id)}">
            <span class="chain-dot">●</span>${escHtml(chain.name)}<span style="color:var(--text-muted);font-size:11px">${count}</span>
        </button>`;
    });
    $industrySidebar.innerHTML = html;

    $industrySidebar.querySelectorAll('.chain-list-item').forEach(btn => {
        btn.addEventListener('click', () => selectChain(btn.dataset.id));
    });
}

async function selectChain(chainId) {
    industrySelectedId = chainId;
    renderIndustrySidebar(); // update active state

    // Show detail for this chain
    const cacheKey = chainId + '|jiuyan';

    if (!industryDetailCache[cacheKey]) {
        $industryDetail.innerHTML = '<div class="industry-detail-loading"><span class="loading-spinner"></span> 加载中...</div>';
        try {
            const resp = await fetch(`/api/industry-chains/${encodeURIComponent(chainId)}?source=jiuyan`);
            const data = await resp.json();
            if (data.ok) {
                industryDetailCache[cacheKey] = data.data || {};
            } else {
                industryDetailCache[cacheKey] = { _error: data.error || '加载失败' };
            }
        } catch (e) {
            industryDetailCache[cacheKey] = { _error: e.message };
        }
    }

    renderIndustryDetail(cacheKey);
}

function renderIndustryDetail(cacheKey) {
    const detail = industryDetailCache[cacheKey];
    if (!detail) return;
    if (detail._error) {
        $industryDetail.innerHTML = `<div class="industry-detail-error">❌ ${detail._error}</div>`;
        return;
    }

    let html = '';

    // Images — full width, no constraints
    if (detail.images && detail.images.length) {
        html += '<div class="chain-detail-images">';
        detail.images.forEach((url, idx) => {
            const filename = url.split('/').pop() || `chain-${idx}.png`;
            html += `<div class="chain-img-wrap">
                <img src="${escAttr(url)}" alt="产业链图" loading="lazy"
                     onclick="window.open('${escAttr(url)}','_blank')"
                     onerror="this.parentElement.style.display='none'" title="点击查看大图">
                <div class="chain-img-actions">
                    <button class="btn btn-sm" onclick="downloadImage('${escAttr(url)}','${escAttr(filename)}')">💾 下载</button>
                    <button class="btn btn-sm" onclick="window.open('${escAttr(url)}','_blank')">🔍 大图</button>
                </div>
            </div>`;
        });
        html += '</div>';
    }

    // Content body — subcategories + analysis
    html += '<div class="chain-detail-body">';
    if (detail.subcategories && detail.subcategories.length) {
        html += '<div class="chain-detail-sections">';
        detail.subcategories.forEach(sec => {
            html += `<div class="chain-detail-section">
                <h4>${escHtml(sec.category)}</h4>
                <div class="chain-detail-items">`;
            (sec.items || []).forEach(item => {
                html += `<div class="chain-detail-item">
                    <span class="chain-detail-subcat">${escHtml(item.subcategory)}</span>
                    <span class="chain-detail-stocks">`;
                (item.stocks || []).forEach((stock, idx) => {
                    html += `<a href="${stockUrl('', stock)}" target="_blank" rel="noopener">${escHtml(stock)}</a>`;
                    if (idx < item.stocks.length - 1) html += ' · ';
                });
                html += '</span></div>';
            });
            html += '</div></div>';
        });
        html += '</div>';
    }
    if (detail.content) {
        html += `<div class="chain-detail-analysis"><h4>📝 行业分析</h4><p>${escHtml(detail.content)}</p></div>`;
    }
    if (detail.browsersCount) {
        html += `<div class="chain-detail-meta">
            <span>👁 ${detail.browsersCount} 浏览</span>
            <span>🔄 ${detail.forwardCount || 0} 转发</span>
        </div>`;
    }
    html += '</div>';

    $industryDetail.innerHTML = html;
}

function downloadImage(url, filename) {
    fetch(url)
        .then(r => r.blob())
        .then(blob => {
            const a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = filename;
            a.click();
            URL.revokeObjectURL(a.href);
            showToast('✅ 已下载');
        })
        .catch(() => {
            window.open(url, '_blank');
            showToast('⚠️ 已在新标签打开');
        });
}

function setupIndustrySearch() {
    if (!$industrySearch) return;
    $industrySearch.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') {
            const kw = this.value.trim();
            industrySearchTerm = kw;
            industrySelectedId = null;
            industryDetailCache = {};
            $industryDetail.innerHTML = `<div class="industry-detail-empty">
                <span class="empty-icon">🔗</span><p>选择左侧产业链查看详情</p></div>`;
            loadIndustryChains(kw || null);
        }
    });
}

// HTML escape helpers
function escHtml(str) {
    if (!str) return '';
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function escAttr(str) {
    if (!str) return '';
    return String(str).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

// ================================================================
// Export current tab data
// ================================================================

const $exportModal = $("#export-modal");
const $exportText = $("#export-text");
const $exportModalTitle = $("#export-modal-title");
let exportTextContent = "";

function exportCurrentTab() {
    if (!currentData.length) {
        showToast("⚠️ 当前无数据可导出");
        return;
    }

    exportTextContent = buildExportText();
    $exportText.textContent = exportTextContent;
    $exportModalTitle.textContent = `📋 ${currentPeriod.label}累计涨幅 ≥ ${currentPeriod.threshold}% · ${currentData.length}只`;
    $exportModal.style.display = "flex";
}

function closeExportModal() {
    $exportModal.style.display = "none";
}

function copyExportText() {
    const copied = copyToClipboard(exportTextContent);
    if (copied) showToast("✅ 已复制到剪贴板");
}

function downloadExportText() {
    const blob = new Blob([exportTextContent], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const now = new Date().toISOString().slice(0, 10);
    a.href = url;
    a.download = `pstocks-${currentPeriod.label}-${now}.txt`;
    a.click();
    URL.revokeObjectURL(url);
}

function buildExportText() {
    const lines = [];
    const now = new Date().toLocaleString("zh-CN");

    lines.push(`# pstocks · ${currentPeriod.label}累计涨幅 ≥ ${currentPeriod.threshold}%`);
    lines.push(`# 数据来源: 同花顺问财 · 导出时间: ${now}`);
    lines.push(`# 共 ${currentData.length} 只股票`);
    lines.push("");
    lines.push("| # | 代码 | 名称 | 现价 | 当日涨幅 | 累计涨幅 | 换手率 | 市值 | 成交额 | 热度 | 所属概念 |");
    lines.push("|---|------|------|------|----------|----------|--------|------|--------|------|----------|");

    currentData.forEach((s, i) => {
        const row = [
            i + 1,
            s.stockCode || "--",
            s.name || "--",
            fmtPrice(s.price),
            fmtPct(s.changeRatio),
            fmtPct(s.cumulativeChange),
            s.turnover || "--",
            s.markcap || "--",
            s.volume || "--",
            s.heat || "--",
            (s.concepts || "--").replace(/\|/g, "，"),
        ];
        lines.push("| " + row.join(" | ") + " |");
    });

    lines.push("");
    lines.push("---");
    lines.push(`*pstocks · ${now}*`);

    return lines.join("\n");
}

// Close export modal on overlay click or Escape
$exportModal.addEventListener("click", (e) => {
    if (e.target === $exportModal) closeExportModal();
});
document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $exportModal.style.display === "flex") closeExportModal();
});

// ================================================================
// AI Analysis — modal with prompt + jump buttons
// ================================================================

const $aiModal = $("#ai-modal");
const $aiPromptText = $("#ai-prompt-text");
let aiPromptText = "";

async function doAIAnalysis() {
    // Ensure we have data
    const hasData = Object.values(allData).some(arr => arr.length > 0);
    if (!hasData) {
        $queryStatus.textContent = "⏳ 正在拉取数据...";
        await fetchAllPeriods();
        $queryStatus.textContent = "";
    }

    aiPromptText = buildAIPrompt();
    $aiPromptText.textContent = aiPromptText;
    $aiModal.style.display = "flex";
}

function closeAIModal() {
    $aiModal.style.display = "none";
}

function copyAIPrompt() {
    const copied = copyToClipboard(aiPromptText);
    if (copied) showToast("✅ 已复制到剪贴板");
}

function downloadAIPrompt() {
    const blob = new Blob([aiPromptText], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const now = new Date().toISOString().slice(0, 10);
    a.href = url;
    a.download = `pstocks-ai-prompt-${now}.md`;
    a.click();
    URL.revokeObjectURL(url);
}

function toggleAIDropdown(e) {
    e.stopPropagation();
    const dd = document.getElementById("ai-jump-dropdown");
    dd.classList.toggle("open");
}

// Close dropdown when clicking outside
document.addEventListener("click", (e) => {
    const dd = document.getElementById("ai-jump-dropdown");
    if (dd && !dd.contains(e.target)) dd.classList.remove("open");
});

function jumpToDeepSeek() {
    document.getElementById("ai-jump-dropdown").classList.remove("open");
    copyToClipboard(aiPromptText);
    showToast("✅ Prompt 已复制 · 即将跳转 DeepSeek", 2500);
    setTimeout(() => {
        window.open("https://chat.deepseek.com/", "_blank", "noopener");
    }, 600);
}

function jumpToDoubao() {
    document.getElementById("ai-jump-dropdown").classList.remove("open");
    // Build a concise wencai query from the data
    const codes = [];
    for (const p of PERIODS) {
        const stocks = allData[String(p.period)] || [];
        for (const s of stocks) {
            if (!codes.includes(s.stockCode)) codes.push(s.stockCode);
        }
    }

    const url = `https://www.doubao.com/chat/`;
    window.open(url, "_blank", "noopener");
}

function copyToClipboard(text) {
    try {
        navigator.clipboard.writeText(text);
        return true;
    } catch (e) {
        const ta = document.createElement("textarea");
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
        return true;
    }
}

// Close modal on overlay click or Escape
$aiModal.addEventListener("click", (e) => {
    if (e.target === $aiModal) closeAIModal();
});
document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $aiModal.style.display === "flex") closeAIModal();
});

function buildAIPrompt() {
    const periodNames = { "3": "3日", "5": "5日", "10": "10日", "30": "30日", "60": "60日" };
    const now = new Date().toLocaleString("zh-CN");

    let lines = [];
    lines.push("请从以下角度对这批A股数据进行深度分析：");
    lines.push("");
    lines.push("1. **热点板块/概念归因**：这些涨幅领先的股票主要集中在哪些行业或概念板块？");
    lines.push("2. **市场趋势判断**：从多周期数据看（3日→60日），当前市场整体趋势如何？");
    lines.push("3. **共振股票重点分析**：短周期共振（3/5/10日同时出现）和中长期共振（10/30/60日）的股票上涨驱动因素");
    lines.push("4. **TOP股票深挖**：涨幅最突出的5-10只，分析上涨原因（政策/业绩/行业景气度/资金面/事件催化）");
    lines.push("5. **共性与规律**：市值区间、板块分布、换手率特征等");
    lines.push("6. **风险提示**：高位回调、板块轮动、政策变化、解禁压力等");
    lines.push("");
    lines.push("---");
    lines.push("");

    // Cross-period resonance
    const stockInfo = {};
    for (const p of PERIODS) {
        const key = String(p.period);
        const stocks = allData[key] || [];
        for (const s of stocks) {
            const code = s.stockCode || "";
            if (!code) continue;
            if (!stockInfo[code]) stockInfo[code] = { name: s.name, periods: new Set() };
            stockInfo[code].periods.add(key);
        }
    }
    const shortKeys = new Set(["3", "5", "10"]);
    const midKeys = new Set(["10", "30", "60"]);
    const multiShort = [];
    const multiMid = [];
    for (const [code, info] of Object.entries(stockInfo)) {
        const so = [...info.periods].filter(k => shortKeys.has(k));
        if (so.length >= 2) multiShort.push({ code, name: info.name, periods: so.sort() });
        const mo = [...info.periods].filter(k => midKeys.has(k));
        if (mo.length >= 2) multiMid.push({ code, name: info.name, periods: mo.sort() });
    }
    multiShort.sort((a, b) => b.periods.length - a.periods.length);
    multiMid.sort((a, b) => b.periods.length - a.periods.length);

    if (multiShort.length) {
        lines.push("## 🔥 短周期共振股票（≥2个周期同时出现）");
        multiShort.forEach((s, i) => {
            lines.push(`${i + 1}. ${s.code} ${s.name} — ${s.periods.map(p => p + '日').join('、')}`);
        });
        lines.push("");
    }
    if (multiMid.length) {
        lines.push("## 📈 中长期趋势共振");
        multiMid.forEach((s, i) => {
            lines.push(`${i + 1}. ${s.code} ${s.name} — ${s.periods.map(p => p + '日').join('、')}`);
        });
        lines.push("");
    }

    // Period data summary
    for (const p of PERIODS) {
        const key = String(p.period);
        const stocks = allData[key] || [];
        const threshold = p.threshold || 0;
        lines.push(`## ${periodNames[key]}累计涨幅 >= ${threshold}%（${stocks.length}只）`);
        if (stocks.length) {
            stocks.slice(0, 20).forEach((s, i) => {
                lines.push(`${i + 1}. ${s.stockCode} ${s.name} 现价${s.price} 当日${fmtPct(s.changeRatio)} 累计${fmtPct(s.cumulativeChange)} 换手${s.turnover || '-'} 市值${s.markcap || '-'} ${s.concepts ? '概念:' + s.concepts : ''}`);
            });
            if (stocks.length > 20) lines.push(`...（共${stocks.length}只，仅列出前20）`);
        }
        lines.push("");
    }

    lines.push("---");
    lines.push(`*数据来源: 同花顺问财 · 生成时间: ${now}*`);

    return lines.join("\n");
}

// ================================================================
// Threshold input - Enter to query
// ================================================================

$thresholdInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") fetchCurrentQuery();
});

// ================================================================
// Theme toggle
// ================================================================

const THEME_KEY = "pstocks-theme";

function getSavedTheme() {
    try { return localStorage.getItem(THEME_KEY); } catch (e) { return null; }
}

function applyTheme(theme) {
    const $btn = $("#btn-theme");
    if (theme === "dark") {
        document.documentElement.setAttribute("data-theme", "dark");
        if ($btn) $btn.textContent = "☀️";
    } else {
        document.documentElement.removeAttribute("data-theme");
        if ($btn) $btn.textContent = "🌙";
    }
}

function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme");
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    try { localStorage.setItem(THEME_KEY, next); } catch (e) {}
}

// ================================================================
// Init
// ================================================================

async function init() {
    const savedTheme = getSavedTheme();
    if (savedTheme === "dark") applyTheme("dark");

    renderSidebar();
    renderSubTabs();
    setupSortHandler();
    setupIndustrySearch();
    $thresholdInput.value = currentPeriod.threshold;
    $filterLabel.textContent = `${currentPeriod.label}累计涨幅 ≥`;
    $footerTime.textContent = timeNow();
    $footerStatus.textContent = "自动拉取全部周期...";
    await fetchAllPeriods();
    $footerTime.textContent = timeNow();
}

document.addEventListener("DOMContentLoaded", init);
