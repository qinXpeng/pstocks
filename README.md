# 📈 pstocks — A股智能选股

基于 [同花顺问财](https://www.iwencai.com) AI 选股引擎的 A 股多周期涨幅筛选器。支持 5 个时间维度（3/5/10/30/60 日）的累计涨幅查询，自动生成 AI 分析 Prompt，一键跳转 DeepSeek / 豆包进行深度分析。

## 功能

- **多周期涨幅筛选** — 5 个周期 Tab，阈值可调，实时查询问财数据
- **丰富数据展示** — 股票代码、现价、当日涨幅、累计涨幅、换手率、市值、成交额、热度、所属概念
- **表头排序** — 点击任意列头切换升序/降序
- **AI 分析 Prompt** — 自动生成包含跨周期共振分析、热点板块归因、TOP 股票深挖的结构化 Prompt
- **一键跳转** — 复制 Prompt 后直接跳转 DeepSeek / 豆包
- **数据导出** — 单周期表格导出为 Markdown
- **暗黑模式** — 支持亮/暗主题切换

## 快速开始

### 环境要求

- Python 3.10+
- Node.js（pywencai 依赖 hexin-v 做请求签名）

### 安装

```bash
git clone https://github.com/qinXpeng/pstocks.git
cd pstocks
pip install -r requirements.txt
```

### 运行

```bash
# 开发模式（debug reload，端口 5000）
python app.py

# 生产模式
gunicorn --bind 0.0.0.0:5000 --workers 2 --timeout 90 app:app
```

访问 http://localhost:5000

### Docker 部署

```bash
bash deploy.sh
# 等价于: docker compose build && docker compose up -d
```

## 技术栈

| 层 | 技术 |
|---|------|
| 后端 | Flask + pywencai + gunicorn |
| 前端 | 原生 HTML/CSS/JS（无框架/无打包） |
| 数据源 | 同花顺问财 (iwencai.com) |
| 部署 | Docker + docker-compose |

## 项目结构

```
app.py               # Flask 服务：WencaiService、缓存、REST API
docker-compose.yml   # Docker Compose 配置
Dockerfile           # python:3.11-slim + Node.js 22
deploy.sh            # 一键部署脚本
requirements.txt     # Python 依赖
static/
  index.html         # SPA 页面
  app.js             # 前端逻辑（分类、周期、表格、排序、AI/导出弹窗）
  style.css          # 样式（含暗黑主题）
```

## API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/screener?period=N&min=M` | 单周期查询 |
| GET | `/api/fetch-all?min_3=M&min_5=M...` | 5 周期并发查询 |
| POST | `/api/export` | 生成 Markdown 报告 + AI Prompt |

所有响应带 `Cache-Control: no-cache`（开发便利，可移除）。

## 默认阈值

| 周期 | 默认阈值 |
|------|----------|
| 3 日 | 18% |
| 5 日 | 33% |
| 10 日 | 50% |
| 30 日 | 50% |
| 60 日 | 80% |

## 免责声明

本工具仅用于数据查询和辅助分析，不构成任何投资建议。股市有风险，投资需谨慎。
