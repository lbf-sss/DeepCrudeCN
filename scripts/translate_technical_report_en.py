from __future__ import annotations

import json
import re
from pathlib import Path

from deep_translator import GoogleTranslator
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from build_competition_report_docx import extract_blocks


ROOT = Path("/home/lbf/huaqi2/huaqi")
MD_PATH = ROOT / "docs" / "DeepCrudeCN_技术文档.md"
DOC_PATH = ROOT / "docs" / "DeepCrudeCN_比赛技术报告_排版增强版.docx"
OUT_PATH = ROOT / "docs" / "DeepCrudeCN_比赛技术报告_排版增强版_EN.docx"
CACHE_PATH = ROOT / "run_logs" / "tech_report_translation_cache_en.json"


OVERRIDES = {
    "原油智能决策平台比赛技术报告": "Competition Technical Report for the Crude Oil Intelligent Decision Platform",
    "摘  要": "Abstract",
    "关键词：原油智能决策；库存监控；价差套利；风险推演；舆情分析；FastAPI；数据可视化": "Keywords: crude oil intelligent decision-making; inventory monitoring; spread arbitrage; risk scenario analysis; sentiment analysis; FastAPI; data visualization",
    "1. 项目概述": "1. Project Overview",
    "2. 需求设计": "2. Requirements Design",
    "2.1 建设背景": "2.1 Background",
    "2.2 目标用户": "2.2 Target Users",
    "2.3 功能需求": "2.3 Functional Requirements",
    "2.4 非功能需求": "2.4 Non-functional Requirements",
    "3. 系统分析与总体设计": "3. System Analysis and Overall Design",
    "3.1 系统架构": "3.1 System Architecture",
    "3.2 模块映射": "3.2 Module Mapping",
    "3.3 数据流设计": "3.3 Data Flow Design",
    "3.3.1 库存模块": "3.3.1 Inventory Module",
    "3.3.2 价差模块": "3.3.2 Spread Module",
    "3.3.3 风险模块": "3.3.3 Risk Module",
    "3.3.4 舆情模块": "3.3.4 Sentiment Module",
    "3.4 关键接口清单": "3.4 Key API Endpoint List",
    "4. 核心模型与分析": "4. Core Models and Analysis",
    "4.1 库存监控逻辑": "4.1 Inventory Monitoring Logic",
    "4.2 价差套利逻辑": "4.2 Spread Arbitrage Logic",
    "4.3 风险推演逻辑": "4.3 Risk Scenario Logic",
    "4.4 舆情提取逻辑优化": "4.4 Sentiment Extraction Logic Optimization",
    "5. 界面设计与产品截图": "5. Interface Design and Product Screenshots",
    "5.1 前端界面设计说明": "5.1 Frontend Interface Design Notes",
    "5.2 页面截图": "5.2 Page Screenshots",
    "6. 模型可视化与结果图片": "6. Model Visualizations and Result Figures",
    "6.1 因果状态时间线": "6.1 Causal State Timeline",
    "6.2 因果图示例（Regime 0）": "6.2 Causal Graph Example (Regime 0)",
    "6.3 价格回测 Sharpe 可视化": "6.3 Price Backtest Sharpe Visualization",
    "6.4 PnL 曲线": "6.4 PnL Curve",
    "7. 源代码说明": "7. Source Code Description",
    "7.1 关键源代码文件": "7.1 Key Source Files",
    "7.2 目录结构摘要": "7.2 Directory Structure Summary",
    "7.3 公开仓库裁剪说明": "7.3 Public Repository Scope and Trimming Rules",
    "8. 可执行文件或演示说明": "8. Executable or Demo Instructions",
    "8.1 启动演示": "8.1 Start the Demo",
    "8.2 停止演示": "8.2 Stop the Demo",
    "9. 测试设计与测试结果": "9. Test Design and Results",
    "9.1 测试目标": "9.1 Test Objectives",
    "9.2 测试环境": "9.2 Test Environment",
    "9.3 烟雾测试命令": "9.3 Smoke Test Command",
    "9.4 实测结果": "9.4 Measured Results",
    "9.5 人工测试清单": "9.5 Manual Test Checklist",
    "9.6 已知问题与风险": "9.6 Known Issues and Risks",
    "10. 用户手册": "10. User Manual",
    "10.1 环境准备": "10.1 Environment Setup",
    "10.2 启动系统": "10.2 Start the System",
    "10.3 使用步骤": "10.3 Usage Steps",
    "10.3.1 全域库存看板": "10.3.1 Global Inventory Dashboard",
    "10.3.2 价差套利分析仪": "10.3.2 Spread Arbitrage Analyzer",
    "10.3.3 风险推演沙盘": "10.3.3 Risk Scenario Sandbox",
    "10.3.4 本土舆情雷达": "10.3.4 Local Sentiment Radar",
    "10.4 故障处理": "10.4 Troubleshooting",
    "11. 交付清单": "11. Delivery Checklist",
    "11.1 核心代码目录": "11.1 Core Code Directories",
    "11.2 运行与配置文件": "11.2 Runtime and Configuration Files",
    "11.3 说明文档": "11.3 Documentation",
    "11.4 演示与测试脚本": "11.4 Demo and Test Scripts",
    "12. 结论": "12. Conclusion",
    "项目名称": "Project Name",
    "DeepCrudeCN 原油智能决策平台": "DeepCrudeCN Crude Oil Intelligent Decision Platform",
    "小组成员": "Team Members",
    "刘博凡，张李静，孙宇亭，王雪茹，魏颖超，彭婉婷，": "Bofan Liu, Lijing Zhang, Yuting Sun, Xueru Wang, Yingchao Wei, Wanting Peng",
    "撰写日期": "Date",
    "指导老师": "Supervisor",
    "武汉理工大学 谢良教授": "Prof. Liang Xie, Wuhan University of Technology",
    "模块": "Module",
    "需求": "Requirement",
    "当前实现": "Current Implementation",
    "全域库存看板": "Global Inventory Dashboard",
    "价差套利分析仪": "Spread Arbitrage Analyzer",
    "风险推演沙盘": "Risk Scenario Sandbox",
    "本土舆情雷达": "Local Sentiment Radar",
    "演示能力": "Demo Capability",
    "页面模块": "Page Module",
    "后端接口": "Backend API",
    "核心服务/数据": "Core Service/Data",
    "方法": "Method",
    "接口": "Endpoint",
    "说明": "Description",
    "API 根探活": "API root health check",
    "库存总览": "Inventory overview",
    "单油库历史": "Single-tank history",
    "价差时序": "Spread time series",
    "信号与阈值结果": "Signal and threshold results",
    "聚合后的实时特征": "Aggregated real-time features",
    "风险推演": "Risk scenario calculation",
    "舆情总览接口": "Sentiment overview endpoint",
    "文件": "File",
    "作用": "Purpose",
    "脚本": "Script",
    "状态码": "Status Code",
    "实测耗时": "Measured Latency",
    "用例": "Test Case",
    "结果": "Result",
    "通过": "Pass",
    "问题": "Issue",
    "处理方式": "Handling Method",
    "图 1 全域库存看板": "Figure 1 Global Inventory Dashboard",
    "图 1  全域库存看板": "Figure 1 Global Inventory Dashboard",
    "图 2 价差套利分析仪": "Figure 2 Spread Arbitrage Analyzer",
    "图 2  价差套利分析仪": "Figure 2 Spread Arbitrage Analyzer",
    "图 3 风险推演沙盘": "Figure 3 Risk Scenario Sandbox",
    "图 3  风险推演沙盘": "Figure 3 Risk Scenario Sandbox",
    "图 4 本土舆情雷达": "Figure 4 Local Sentiment Radar",
    "图 4  本土舆情雷达": "Figure 4 Local Sentiment Radar",
    "图 5 后端 Swagger 接口文档": "Figure 5 Backend Swagger API Documentation",
    "图 5  后端 Swagger 接口文档": "Figure 5 Backend Swagger API Documentation",
    "图 6  因果状态时间线": "Figure 6 Causal State Timeline",
    "图 7  因果图示例": "Figure 7 Causal Graph Example",
    "图 8  价格回测 Sharpe": "Figure 8 Price Backtest Sharpe",
    "图 9  PnL 曲线": "Figure 9 PnL Curve",
}

OVERRIDES.update(
    {
        "原油智能决策平台比赛技术报告": "Competition Technical Report for the DeepCrudeCN Crude Oil Intelligent Decision Platform",
        "本文围绕 DeepCrudeCN 原油智能决策平台的需求背景、系统设计、核心模型、前后端实现、测试验证与用户使用流程进行说明。平台面向原油研究与辅助决策场景，集成库存监控、价差套利、风险推演和本土舆情雷达四类功能。系统以 FastAPI 后端与单页前端为基础，通过缓存、回退与统一接口设计，兼顾演示稳定性、扩展性与可维护性。": "This report presents the demand background, system design, core models, frontend and backend implementation, testing and validation results, and user workflow of the DeepCrudeCN crude oil intelligent decision platform. The platform is designed for crude oil research and decision support scenarios and integrates four functional modules: inventory monitoring, spread arbitrage, risk scenario analysis, and a local sentiment radar. Built on a FastAPI backend and a single-page frontend, the system uses caching, fallback strategies, and unified interfaces to balance demo stability, extensibility, and maintainability.",
        "DeepCrudeCN 是一个面向原油市场研究与辅助决策的单页式数据平台，聚合了库存监控、跨市场价差套利、风险情景推演和本土舆情雷达四类能力。系统采用“静态前端 + FastAPI 后端 + 多模型/多数据源服务”的方式实现，能够在实时数据可用时优先使用在线数据，在外部数据异常或不可达时使用缓存、本地快照或静态兜底保证演示连续性。": "DeepCrudeCN is a single-page data platform built for crude oil market research and decision support. It brings together four capabilities: inventory monitoring, cross-market spread arbitrage, risk scenario analysis, and a local sentiment radar. The system follows a 'static frontend + FastAPI backend + multi-model / multi-source services' architecture. When live data is available, the platform prioritizes online sources; when external sources fail or become unreachable, it falls back to cache, local snapshots, or static backup data to ensure demo continuity.",
        "当前产品目标不是直接替代交易系统，而是为研究员、策略开发人员和项目答辩场景提供一个“可解释、可演示、可联调”的原油智能分析工作台。": "At its current stage, the product is not intended to replace a trading system directly. Instead, it serves as an interpretable, demonstrable, and integration-friendly crude oil analytics workbench for researchers, strategy developers, and competition presentation scenarios.",
        "价格预测/：价格预测与回测结果": "价格预测/: price forecasting and backtest results",
        "因果图构建/：因果结构学习与状态分 regime 分析": "因果图构建/: causal structure learning and regime-state analysis",
        "油罐，金融数据/：库存、金融数据融合": "油罐，金融数据/: inventory and financial data fusion",
        "舆情，政策数据/：新闻与舆情采集分析": "舆情，政策数据/: news and sentiment collection and analysis",
        "展示层：frontend/index.html": "Presentation layer: frontend/index.html",
        "服务层：backend/app.py + backend/services/*.py": "Service layer: backend/app.py + backend/services/*.py",
        "模型与数据层：价格预测/、因果图构建/、油罐，金融数据/、舆情，政策数据/": "Model and data layer: 价格预测/, 因果图构建/, 油罐，金融数据/, 舆情，政策数据/",
        "服务端采用“新鲜缓存 -> 旧缓存秒开并后台刷新 -> 本地回退”的策略": "The backend follows a 'fresh cache -> instant display from stale cache with background refresh -> local fallback' strategy.",
        "词云提取逻辑已优化为“方向短语 + 情绪词 + 少量风险标签兜底”": "The word-cloud extraction logic has been optimized to use 'directional phrases + sentiment words + a small number of backup risk tags'.",
        "第一层：尝试使用因果图输出进行 what-if 推演": "Layer 1: use causal-graph outputs for what-if scenario analysis whenever available",
        "第二层：若因果模块不可直接调用，则使用库存、情绪、政策冲击、价差偏离构造启发式风险函数": "Layer 2: if the causal module cannot be called directly, construct a heuristic risk function using inventory, sentiment, policy shocks, and spread deviation",
        "舆情服务位于 backend/services/sentiment_service.py。当前版本相较基础关键词计数，新增了如下提取策略：": "The sentiment service is implemented in backend/services/sentiment_service.py. Compared with basic keyword counting, the current version introduces the following extraction strategies:",
        "多头方向短语：如“减产预期”“库存去化”“需求回暖”“油价反弹”": "Bullish directional phrases, such as 'production-cut expectations', 'inventory drawdown', 'demand recovery', and 'oil price rebound'",
        "空头方向短语：如“增产压力”“库存累库”“需求疲软”“油价承压”": "Bearish directional phrases, such as 'pressure from production increases', 'inventory accumulation', 'weak demand', and 'oil prices under pressure'",
        "风险事件短语：如“地缘冲突”“炼厂袭击”“制裁升级”“红海扰动”": "Risk-event phrases, such as 'geopolitical conflict', 'refinery attack', 'sanctions escalation', and 'Red Sea disruption'",
        "情绪提示词：如“利好”“提振”“担忧”“紧张”“承压”": "Sentiment cue words, such as 'bullish', 'supportive', 'concern', 'tightness', and 'under pressure'",
        "这使得热词云更像“市场情绪与方向信号摘要”，而不是普通主题标签堆叠。": "As a result, the hot-word cloud behaves more like a concise summary of market sentiment and directional signals rather than a generic stack of topic tags.",
        "前端位于 frontend/index.html，采用单文件页面实现，特点如下：": "The frontend is implemented in frontend/index.html as a single-file web page, with the following characteristics:",
        "深色科技感视觉风格": "A dark, technology-oriented visual style",
        "顶部品牌区 + 四模块切换导航": "A top brand area with four-module navigation",
        "保留稳定 DOM id 与既有接口契约": "Stable DOM IDs and backward-compatible interface contracts",
        "对图表、地图、信号卡和词云统一做了视觉升级": "Consistent visual upgrades across charts, maps, signal cards, and word clouds",
        "当前项目以脚本演示为主，不提供单独打包的桌面安装程序。为满足“可执行文件或演示”要求，已补充以下演示脚本：": "The current project is delivered primarily through script-based demos and does not provide a separately packaged desktop installer. To satisfy the 'executable or demo' requirement, the following scripts are included:",
        "启动后可访问：": "After startup, the following addresses are available:",
        "前端：http://127.0.0.1:8080": "Frontend: http://127.0.0.1:8080",
        "后端：http://127.0.0.1:8000": "Backend: http://127.0.0.1:8000",
        "Swagger 文档：http://127.0.0.1:8000/docs": "Swagger docs: http://127.0.0.1:8000/docs",
        "Windows 环境下的启动与联调补充说明": "Supplementary startup and integration notes for Windows environments",
        "研究模块目录、运行入口与数据说明": "Overview of research modules, execution entry points, and data notes",
        "为保证技术文档与当前 GitHub 交付形态一致，公开版本按照“可运行、可审阅、可复现”的原则，仅保留四类核心内容：主体代码目录（`backend/`、`frontend/`、`research/`）、运行与测试脚本（`scripts/start_demo.sh`、`scripts/stop_demo.sh`、`scripts/smoke_test.sh`）、说明文件（`README.md`、`README_WINDOWS.md`、`research/README.md`、`.env.example`）以及最终技术报告（中英文版 `.docx` 与源 markdown）。": "To keep this technical documentation aligned with the current GitHub delivery package, the public repository is limited to four categories of essential content: core code directories (`backend/`, `frontend/`, and `research/`), run and test scripts (`scripts/start_demo.sh`, `scripts/stop_demo.sh`, and `scripts/smoke_test.sh`), explanatory files (`README.md`, `README_WINDOWS.md`, `research/README.md`, and `.env.example`), and the final technical reports (Chinese and English `.docx` files plus the source markdown).",
        "为保证技术文档与当前 GitHub 交付形态一致，公开版本按照“可运行、可审阅、可复现”的原则，仅保留四类核心内容：主体代码目录（backend/、frontend/、research/）、运行与测试脚本（scripts/start_demo.sh、scripts/stop_demo.sh、scripts/smoke_test.sh）、说明文件（README.md、README_WINDOWS.md、research/README.md、.env.example）以及最终技术报告（中英文版 .docx 与源 markdown）。": "To keep this technical documentation aligned with the current GitHub delivery package, the public repository is limited to four categories of essential content: core code directories (backend/, frontend/, and research/), run and test scripts (scripts/start_demo.sh, scripts/stop_demo.sh, and scripts/smoke_test.sh), explanatory files (README.md, README_WINDOWS.md, research/README.md, and .env.example), and the final technical reports (Chinese and English .docx files plus the source markdown).",
        "因此，本技术文档中的目录结构和交付清单不再展开 `docs/` 下的排版中间件、制图素材和历史归档，只保留与代码审阅和项目复现直接相关的必要文档。以下内容不纳入公开代码树主清单：": "Accordingly, the directory structure and delivery checklist in this technical document no longer enumerate layout intermediates, figure assets, or archived materials under `docs/`; only the documents required for code review and project reproduction are retained. The following items are excluded from the main public repository listing:",
        "因此，本技术文档中的目录结构和交付清单不再展开 docs/ 下的排版中间件、制图素材和历史归档，只保留与代码审阅和项目复现直接相关的必要文档。以下内容不纳入公开代码树主清单：": "Accordingly, the directory structure and delivery checklist in this technical document no longer enumerate layout intermediates, figure assets, or archived materials under docs/; only the documents required for code review and project reproduction are retained. The following items are excluded from the main public repository listing:",
        "`.venv/`、`run_logs/`、`test-results/`": "`.venv/`, `run_logs/`, and `test-results/`",
        ".venv/、run_logs/、test-results/": ".venv/, run_logs/, and test-results/",
        "`backend/cache/` 下的实时缓存文件": "Runtime cache files under `backend/cache/`",
        "backend/cache/ 下的实时缓存文件": "Runtime cache files under backend/cache/",
        "`*:Zone.Identifier*` 等 Windows 残留元数据": "Windows metadata remnants such as `*:Zone.Identifier*`",
        "*:Zone.Identifier* 等 Windows 残留元数据": "Windows metadata remnants such as *:Zone.Identifier*",
        "本地模型权重、临时截图、调试导出文件": "Local model weights, temporary screenshots, and debug export files",
        "`docs/tech_doc_assets/`、`docs/archive/` 等排版素材和历史归档": "`docs/tech_doc_assets/`, `docs/archive/`, and similar layout assets or historical archives",
        "docs/tech_doc_assets/、docs/archive/ 等排版素材和历史归档": "docs/tech_doc_assets/, docs/archive/, and similar layout assets or historical archives",
        "因果推演部分目前仍以内置公式为主，因果模型在线推演链路未完全打通": "The causal scenario module still relies mainly on built-in formulas, and the end-to-end online causal inference workflow has not yet been fully connected.",
        "舆情来源在无外部数据时主要依赖本地回退样本，实时性受限": "When external data is unavailable, the sentiment module mainly relies on local fallback samples, which limits real-time performance.",
        "前端为单文件页面，后续若继续扩展功能，建议拆分为组件化工程": "The frontend is currently implemented as a single-file page. If the product continues to expand, it is recommended to refactor it into a component-based project.",
        "打开首页默认进入库存看板": "When the homepage is opened, the system enters the inventory dashboard by default.",
        "观察总库存/总容量、利用率与地图点位": "Review total inventory, total capacity, utilization, and map locations.",
        "在下拉框选择油库，点击“查看历史”查看时序曲线": "Select an oil depot from the drop-down list and click 'View History' to inspect the time-series chart.",
        "切换到“价差套利分析仪”": "Switch to the 'Spread Arbitrage Analyzer'.",
        "查看当前 Z-Score、偏离度与交易信号": "Review the current Z-score, spread deviation, and trading signal.",
        "结合趋势图判断是否接近阈值区域": "Use the trend chart to judge whether the spread is approaching a threshold region.",
        "切换到“风险推演沙盘”": "Switch to the 'Risk Scenario Sandbox'.",
        "可保留“使用实时特征流”，也可关闭后手动拖动滑块": "You may keep 'Use Real-Time Feature Stream' enabled, or disable it and adjust the sliders manually.",
        "点击“计算风险”查看暴跌概率、预期跌幅和建议": "Click 'Calculate Risk' to view crash probability, expected downside, and recommended actions.",
        "切换到“本土舆情雷达”": "Switch to the 'Local Sentiment Radar'.",
        "查看热词云中的方向词、风险词和情绪词": "Review directional, risk, and sentiment words in the hot-word cloud.",
        "结合重要新闻判断近期市场情绪驱动因素": "Use major news items to interpret the recent drivers of market sentiment.",
        "当前 DeepCrudeCN 已形成一个完整的“可展示、可联调、可扩展”的原油智能决策平台雏形。其价值不在于单一模型精度，而在于将库存、价差、风险、舆情四条分析链路整合为统一工作台，并通过缓存与回退机制保证演示稳定性。对于课程设计、比赛答辩、技术汇报和后续产品化迭代，这一版本已经具备较好的技术文档基础和演示可用性。": "DeepCrudeCN has already evolved into a complete prototype of a crude oil intelligent decision platform that is demonstrable, integration-ready, and extensible. Its value does not lie in the accuracy of any single model alone, but in the way it unifies four analytical workflows—inventory, spreads, risk, and sentiment—within one workspace while preserving demo stability through caching and fallback mechanisms. For coursework, competition presentations, technical reporting, and subsequent productization, this version already provides a solid foundation in both technical documentation and demo usability.",
    }
)


PROTECTED_EXACT = {
    "DeepCrudeCN",
    "Technical Report",
    "date",
    "inventory_raw",
    "inventory_index",
    "inventory_smooth",
    "GET",
    "POST",
    "200",
    "0.056s",
    "0.048s",
    "0.049s",
    "0.039s",
    "0.054s",
    "scripts/start_demo.sh",
    "scripts/stop_demo.sh",
    "scripts/smoke_test.sh",
    "docs/DeepCrudeCN_技术文档.md",
    "docs/DeepCrudeCN_比赛技术报告_排版增强版.docx",
    "docs/DeepCrudeCN_比赛技术报告_排版增强版_EN.docx",
    "docs/tech_doc_assets/frontend_inventory.png",
    "docs/tech_doc_assets/frontend_arbitrage.png",
    "docs/tech_doc_assets/frontend_risk.png",
    "docs/tech_doc_assets/frontend_sentiment.png",
    "docs/tech_doc_assets/backend_swagger.png",
    "docs/tech_doc_assets/causal_graph_regime_0.png",
    "docs/tech_doc_assets/regime_timeline.png",
    "docs/tech_doc_assets/price_backtest_sharpe.png",
    "docs/tech_doc_assets/price_pnl_curve.png",
    "frontend/index.html",
    "backend/app.py",
    "README.md",
    "README_WINDOWS.md",
    "research/README.md",
    "requirements.txt",
    ".env.example",
    "`frontend/index.html`",
    "`backend/app.py`",
}


translator = GoogleTranslator(source="zh-CN", target="en")


def set_run_font(run, font_name: str = "Times New Roman", size=None) -> None:
    run.font.name = font_name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), font_name)
    if size is not None:
        run.font.size = size


def contains_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def is_codeish(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if stripped in PROTECTED_EXACT:
        return True
    if stripped.startswith(("http://", "https://", "/", "./", "../", "source ", "cd ", "python ", "pip ", "uvicorn ", "Swagger ")):
        return True
    if stripped.startswith(("├", "│", "└", "backend/", "frontend/", "scripts/")):
        return True
    if re.fullmatch(r"[A-Za-z0-9_./`:+*(){}\\-\\s]+", stripped) and "/" in stripped:
        return True
    if " = " in stripped and not contains_cjk(stripped):
        return True
    return False


def load_cache() -> dict[str, str]:
    if CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    return {}


def save_cache(cache: dict[str, str]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def split_for_translation(text: str) -> list[str]:
    if len(text) < 3000:
        return [text]
    parts = re.split(r"(?<=[。！？；])", text)
    chunks: list[str] = []
    current = ""
    for part in parts:
        if len(current) + len(part) <= 2500:
            current += part
        else:
            if current:
                chunks.append(current)
            current = part
    if current:
        chunks.append(current)
    return chunks


def normalize_translation(text: str) -> str:
    text = text.replace("Front end", "Frontend")
    text = text.replace("back end", "backend")
    text = text.replace("front end", "frontend")
    text = text.replace("what if", "what-if")
    text = text.replace("Z-Score", "Z-score")
    text = text.replace("crud oil", "crude oil")
    return text


def translate_line(line: str, cache: dict[str, str]) -> str:
    if line in OVERRIDES:
        return OVERRIDES[line]
    if line in PROTECTED_EXACT or is_codeish(line) or not contains_cjk(line):
        return line
    if line in cache:
        return cache[line]
    translated_parts = [translator.translate(part) for part in split_for_translation(line)]
    result = normalize_translation("".join(translated_parts))
    cache[line] = result
    return result


def translate_text(text: str, cache: dict[str, str]) -> str:
    if text in OVERRIDES:
        return OVERRIDES[text]
    if text in PROTECTED_EXACT:
        return text
    if not contains_cjk(text):
        return text
    lines = text.split("\n")
    translated = [translate_line(line, cache) for line in lines]
    return "\n".join(translated)


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_text(cell, text: str, bold: bool = False, align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT, size_pt: float = 10.5):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    run = p.add_run(text)
    set_run_font(run, "Times New Roman", Pt(size_pt))
    run.bold = bold
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def style_table(table) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for idx, row in enumerate(table.rows):
        for cell in row.cells:
            if idx == 0:
                shade_cell(cell, "1F4E78")
                for p in cell.paragraphs:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for r in p.runs:
                        set_run_font(r, "Arial", Pt(10.5))
                        r.bold = True
                        r.font.color.rgb = RGBColor(255, 255, 255)
            else:
                shade_cell(cell, "FFFFFF")
                for p in cell.paragraphs:
                    for r in p.runs:
                        set_run_font(r, "Times New Roman", Pt(10.5))


def add_inline_runs(paragraph, text: str, size_pt: float = 11.5, bold: bool = False) -> None:
    parts = re.split(r"(`[^`]+`|\*\*.*?\*\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            set_run_font(run, "Consolas", Pt(size_pt - 0.5))
        elif part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2])
            set_run_font(run, "Arial", Pt(size_pt))
            run.bold = True
        else:
            run = paragraph.add_run(part)
            set_run_font(run, "Times New Roman", Pt(size_pt))
            run.bold = bold


def add_heading(doc: Document, text: str, level: int) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    if level == 1:
        p.style = doc.styles["Heading 1"]
        set_run_font(run, "Arial", Pt(16))
        run.bold = True
        run.font.color.rgb = RGBColor(15, 23, 42)
    elif level == 2:
        p.style = doc.styles["Heading 2"]
        set_run_font(run, "Arial", Pt(14))
        run.bold = True
        run.font.color.rgb = RGBColor(31, 78, 121)
    else:
        p.style = doc.styles["Heading 3"]
        set_run_font(run, "Arial", Pt(12.5))
        run.bold = True
        run.font.color.rgb = RGBColor(31, 78, 121)


def add_image(doc: Document, alt_text: str, path_str: str, fig_no: int) -> None:
    img_path = (MD_PATH.parent / path_str).resolve()
    if not img_path.exists():
        p = doc.add_paragraph(f"[Missing Image] {path_str}")
        for run in p.runs:
            set_run_font(run, "Times New Roman", Pt(11))
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(img_path), width=Cm(15.8))

    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(10)
    run = cap.add_run(f"Figure {fig_no}  {alt_text}")
    set_run_font(run, "Times New Roman", Pt(10.5))


def add_code_block(doc: Document, lang: str, code: str) -> None:
    if lang:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(f"Code Listing ({lang})")
        set_run_font(r, "Arial", Pt(10.5))
        r.bold = True

    for line in code.splitlines() or [""]:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.right_indent = Cm(0.8)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        r = p.add_run(line)
        set_run_font(r, "Consolas", Pt(9.5))


def collect_toc_items(blocks: list[tuple]) -> list[tuple[int, str]]:
    toc: list[tuple[int, str]] = []
    for block in blocks:
        kind = block[0]
        if kind == "h2":
            toc.append((1, block[1]))
        elif kind == "h3":
            toc.append((2, block[1]))
        elif kind == "h4":
            toc.append((3, block[1]))
    return toc


def translate_markdown(cache: dict[str, str]) -> str:
    heading_re = re.compile(r"^(#{1,6})\s+(.*)$")
    bullet_re = re.compile(r"^(-\s+)(.*)$")
    number_re = re.compile(r"^(\d+\.\s+)(.*)$")
    image_re = re.compile(r"^!\[(.*?)\]\((.*?)\)$")
    sep_re = re.compile(r"^\|?(\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?$")

    def translate_table_row(line: str) -> str:
        stripped = line.strip()
        if sep_re.fullmatch(stripped):
            return line
        leading_pipe = line.startswith("|")
        trailing_pipe = line.endswith("|")
        cells = line.strip("|").split("|")
        translated = [translate_text(cell.strip(), cache) if cell.strip() else "" for cell in cells]
        row = "|".join(f" {cell} " if cell else " " for cell in translated)
        if leading_pipe:
            row = "|" + row
        if trailing_pipe:
            row += "|"
        return row

    lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    start_idx = 0
    for idx, line in enumerate(lines):
        if line.startswith("## 1. 项目概述"):
            start_idx = idx
            break

    translated_lines: list[str] = []
    in_code = False
    for line in lines[start_idx:]:
        stripped = line.strip()
        if stripped.startswith("```"):
            translated_lines.append(line)
            in_code = not in_code
            continue
        if in_code or not stripped:
            translated_lines.append(line)
            continue

        image_match = image_re.match(stripped)
        if image_match:
            alt, path = image_match.groups()
            translated_lines.append(f"![{translate_text(alt, cache)}]({path})")
            continue

        heading_match = heading_re.match(line)
        if heading_match:
            hashes, text = heading_match.groups()
            translated_lines.append(f"{hashes} {translate_text(text, cache)}")
            continue

        bullet_match = bullet_re.match(line)
        if bullet_match:
            prefix, text = bullet_match.groups()
            translated_lines.append(f"{prefix}{translate_text(text, cache)}")
            continue

        number_match = number_re.match(line)
        if number_match:
            prefix, text = number_match.groups()
            translated_lines.append(f"{prefix}{translate_text(text, cache)}")
            continue

        if stripped.startswith("|"):
            translated_lines.append(translate_table_row(line))
            continue

        translated_lines.append(translate_text(line, cache))

    return "\n".join(translated_lines)


def add_cover(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Cm(2.8)
    section.bottom_margin = Cm(2.6)
    section.left_margin = Cm(2.8)
    section.right_margin = Cm(2.4)

    for _ in range(6):
        doc.add_paragraph("")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("DeepCrudeCN")
    set_run_font(r, "Arial", Pt(28))
    r.bold = True
    r.font.color.rgb = RGBColor(31, 78, 121)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Competition Technical Report for the Crude Oil Intelligent Decision Platform")
    set_run_font(r, "Arial", Pt(18))
    r.bold = True

    doc.add_paragraph("")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Technical Report")
    set_run_font(r, "Arial", Pt(14))

    for _ in range(8):
        doc.add_paragraph("")

    table = doc.add_table(rows=4, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    labels = ["Project", "Document Type", "Version", "Project Path"]
    values = [
        "DeepCrudeCN Crude Oil Intelligent Decision Platform",
        "Competition Technical Report",
        "v1.0",
        str(ROOT),
    ]
    for i in range(4):
        set_cell_text(table.cell(i, 0), labels[i], bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, size_pt=11)
        set_cell_text(table.cell(i, 1), values[i], align=WD_ALIGN_PARAGRAPH.LEFT, size_pt=11)
        shade_cell(table.cell(i, 0), "DCE6F1")
    style_table(table)
    doc.add_page_break()


def main() -> None:
    cache = load_cache()
    translated_md = translate_markdown(cache)
    save_cache(cache)
    blocks = extract_blocks(translated_md.splitlines())

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.font.size = Pt(11.5)

    add_cover(doc)

    add_heading(doc, "Abstract", 1)
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.4
    add_inline_runs(
        p,
        "This report describes the demand background, system architecture, core algorithms, frontend and backend implementation, testing and validation process, and user workflow of the DeepCrudeCN crude oil intelligent decision platform. The platform is designed for crude oil research and decision-support scenarios and integrates inventory monitoring, spread arbitrage, risk scenario analysis, and a local sentiment radar into a unified interface.",
        size_pt=11.5,
    )

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    r = p.add_run("Keywords: ")
    set_run_font(r, "Arial", Pt(11.5))
    r.bold = True
    add_inline_runs(
        p,
        "crude oil intelligent decision-making; inventory monitoring; spread arbitrage; risk scenario analysis; sentiment analysis; FastAPI; data visualization",
        size_pt=11.5,
    )

    figure_no = 1
    table_no = 1
    current_heading = ""
    last_plain_text = ""
    for block in blocks:
        kind = block[0]
        if kind == "h2":
            current_heading = block[1]
            add_heading(doc, block[1], 1)
            last_plain_text = block[1]
        elif kind == "h3":
            current_heading = block[1]
            add_heading(doc, block[1], 2)
            last_plain_text = block[1]
        elif kind == "h4":
            current_heading = block[1]
            add_heading(doc, block[1], 3)
            last_plain_text = block[1]
        elif kind == "paragraph":
            p = doc.add_paragraph()
            p.paragraph_format.line_spacing = 1.4
            add_inline_runs(p, block[1], size_pt=11.5)
            last_plain_text = block[1]
        elif kind == "bullet_list":
            for item in block[1]:
                p = doc.add_paragraph(style="List Bullet")
                p.paragraph_format.line_spacing = 1.3
                add_inline_runs(p, item, size_pt=11.2)
            last_plain_text = ""
        elif kind == "number_list":
            for item in block[1]:
                p = doc.add_paragraph(style="List Number")
                p.paragraph_format.line_spacing = 1.3
                add_inline_runs(p, item, size_pt=11.2)
            last_plain_text = ""
        elif kind == "code":
            add_code_block(doc, block[1], block[2])
            last_plain_text = ""
        elif kind == "table":
            caption_source = current_heading
            if last_plain_text and len(last_plain_text) <= 42 and not last_plain_text.startswith("Figure"):
                caption_source = last_plain_text
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = cap.add_run(f"Table {table_no}  {caption_source}")
            set_run_font(run, "Times New Roman", Pt(10.5))

            rows = block[1]
            if rows:
                table = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows))
                for i, row in enumerate(rows):
                    for j, val in enumerate(row):
                        set_cell_text(
                            table.cell(i, j),
                            val,
                            bold=(i == 0),
                            align=WD_ALIGN_PARAGRAPH.CENTER if i == 0 else WD_ALIGN_PARAGRAPH.LEFT,
                        )
                style_table(table)
            table_no += 1
            last_plain_text = ""
        elif kind == "image":
            add_image(doc, block[1], block[2], figure_no)
            figure_no += 1
            last_plain_text = ""

    doc.save(OUT_PATH)
    print(OUT_PATH)


if __name__ == "__main__":
    main()
