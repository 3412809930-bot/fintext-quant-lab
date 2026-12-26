# Skills / MCP / 工具接入说明（v0.3，2026-12-26）

> 目标：只把真正能提升量化平台质量与本项目产出效率的工具接进来；不为“用工具”而用工具。每个工具都要说明用途、边界与许可证。

## 已接入（v0.3 新增/更新以 ★ 标注）

| 工具 / Skill / MCP | 在系统中的实际用途 | 边界 / 口径 |
|---|---|---|
| **RQAlpha 6.5.1**（`rqbundle_202612`） | 日线/指数/涨跌停/停牌/全收益指数 H00300；`scripts/build_cache.py` 构建缓存 | 数据截至 2026-11-30；本平台回测仍为自研向量化引擎，未接 RQAlpha 撮合（已披露） |
| ★ **腾讯 smartbox** | 智能搜索：A股/基金/ETF/LOF/指数；名称、代码、拼音、常见错别字 | 免费公开；过滤港美股（按 2A 范围）；无 SLA；已实现前缀截断 + 本地兜底 |
| ★ **腾讯行情 `qt.gtimg.cn`** | 实时快照 300 只 + 个股/ETF/指数详情；场外基金净值（`jj` 前缀） | 可能延迟/限频；基金净值为最近公布值（T+1，QDII 更晚）；非交易时段为收盘 |
| ★ **东方财富基金净值历史** | 基金详情页历史净值走势（每页 20 条，分页） | 公开接口；仅个人学习研究，不批量转售 |
| ★ **pywebview 6.2.1** | 桌面窗口壳（Microsoft Edge WebView2）；`desktop.py` 启动本地 Streamlit 并显示独立窗口/图标 | Windows 11 自带 WebView2；1A 阶段；exe 打包后续用 PyInstaller |
| ★ **who-is-the-best-manager**（skill，本地） | 四位基金经理（郑希/张坤/武阳/金梓才）作为独立红队 + 裁判，审查组合与方法论；搜索页个股详情展示“四经理视角” | **PolyForm Noncommercial**；仅公开季报前十大（季度快照、非逐笔、非完整持仓）；语料没谈过的只用方法推演并声明；不复制语料到本仓库；不构成投资建议；商业化须移除/替换 |
| **cninfo MCP** | 巨潮资讯年报/公告接口；后续更新 2024–2025 年报文本 | v0.3 尚未重建 2024–2025 文本；当前仍用既有 2015–2023 面板 |
| **python-analysis MCP** | 统计检验交叉核对（描述、相关、回归等） | 仅核对；主计算在 Python 代码中，保证可复现 |
| **excel MCP** | 导出/读回核对数据表 | 辅助人工抽检 |
| **exa-research / WebSearch** | 文献、复试/课程信息公开检索 | 只读检索 |
| **Skills：quant-design / quant-data-prep / quant-exploration** | 研究设计、预注册、数据审计方法 | 问卷统计向，非因子库 |
| **Skills：nature-figure / dataviz / ui-ux-pro-max** | 图表与界面规范：暗色终端、有限颜色语义、KPI 层级、可读性 | 设计原则参考 |
| **Skills：anti-defensive-writing / academic-humanizer** | 后续研究报告/复试材料写作 | 只改表达，不改数字/结论/局限披露 |
| **Skills：planning-with-files / stagegate** | 阶段门禁与进度文件 | 项目管理 |
| **Skills：spss-analyst / spss-mcp-guard** | 备用交叉核对 | v0.3 未用于主链 |

## 评估后不接入

- **REA（逆向工程工具集）**：面向本地二进制/Web 包/协议的逆向分析；本平台是正向自研代码，没有逆向目标。硬接只增加复杂度，不提升预测/回测质量。未来若做竞品接口研究可独立练习，不进主链。
- **algo-trading / backtesting / market-data（通用模板）**：以美股/Alpha Vantage/Yahoo/Alpaca 为例，不直接执行 A 股、规则不本土化；用 RQAlpha 数据 + 自研 A 股规则引擎替代，仅当检查清单。
- **quant-*（正大杯）**：问卷统计（t 检验/ANOVA/信度），不是量化金融因子库；问卷类研究时再用。
- **KANO / IPA**：产品满意度模型，不是资产定价因子。IPA 的「重要性 × 表现」思路借来做因子评估矩阵（平均 IC × ICIR）；KANO 留作以后投资者需求调研，不硬塞进收益预测。
- **tally / spss / chrome-devtools**：tally 用于问卷（本版无）；spss 备用；chrome-devtools 用于 UI 截图检查，不参与运行时。

## 对抗审查工作流（如何生成报告）

1. `adversarial.build_evidence_markdown()` 自动计算组合指标（换手、持有期、集中度、行业 HHI、业绩）；
2. 四位经理各自读取 `references/managers/{经理}/method.md` 及必要时的 `consult.py`/`sector_lens.py`/`search_corpus.py`，以本人方法独立提出质疑/证据；
3. 中性裁判汇总：致命问题 / 可修复 / 可接受局限 / 改进实验清单；
4. 报告保存为 `docs/adversarial_review.md`；页面「对抗审查」显示报告 + 实时证据包；搜索页个股详情按需调用 `consult.py`。
5. 引用规则：仅引用原文一致的原话并自然交代来源；区分“本人原话 / 方法推演 / 需核实”；持仓必须带季度与“前十大”口径；不得编造。

## 面试时怎么说（30 秒版）

> 我用 RQAlpha 数据包与全收益基准 H00300 搭本地量化终端：31 因子做了 Newey-West、BH-FDR、Fama-MacBeth 增量与聚类，结果原来看似显著的非流动性因子在控制风格后不显著，核心候选归零；预测模型扩到 2005–2026，样本外 AUC 0.52、Brier Skill 为负，我把它如实呈现为“没有稳定方向优势”。另外做了智能搜索（A股+基金）、四位基金经理红队审查和本地桌面窗口。核心不是“AI 预测股票”，而是把数据、统计口径、局限和对抗检验讲清楚。
