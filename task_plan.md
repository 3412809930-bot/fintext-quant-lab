# Task Plan: FinText Quant Lab

## Goal

用 16 周做出「年报文本因子 + 多因子 + RQAlpha 回测 + 模拟盘 + Streamlit 看板」的 A 股量化研究平台 v1，并配套 8–15 页研究报告与复试材料。

## v0.2 加速交付（2026-12-24，completed）

- [x] 本地 Streamlit 量化终端 9 页（总览 / 行情中心 / 实时行情 / 因子实验室 / 策略回测 / 预测信号 / 文本因子 / 模拟交易 / 方法与数据）
- [x] 31 因子库（量价 12 · 基本面 9 · 治理 2 · ESG 4 · 文本 4）+ 横截面 rank 标准化 + 「全因子等权」预设
- [x] 因子噪声审计（核心 2 / 观察 1 / 噪声/弱 28）+ IPA 因子评估矩阵
- [x] 数据缓存：CSI300 300 只，行情 2017–2026-11-30（644,402 行），因子面板 28,500 行
- [x] 回测引擎 + 6 策略预设 + 模拟交易页（量价趋势）
- [x] 实时行情（腾讯 qt.gtimg.cn，5 秒刷新）+ 预测信号页（滚动样本外 Logistic 准确率 48.6%）
- [x] 文档：README / skills_integration / factor_audit / 打开量化平台.bat
- [ ] 研究报告（8–15 页）
- [ ] cninfo 更新 2024–2025 年报文本
- [ ] 历史成分股（消除幸存者偏差）

## v0.3 优化（2026-12-24 确认：1A / 2A / 3A / 4D）

- [x] **统计与伪相关整改**：BH-FDR、Newey-West t、block bootstrap、因子聚类/有效因子数、增量回归；IC 与成交日对齐；基准改沪深300全收益（H00300）；加 rf；成本/容量/流动性压力测试；更新噪声审计（核心 0 / 观察 7 / 噪声 24）
- [x] **数据与 as-of 状态**：指数历史 2005–2026；市场状态（as-of/新鲜度/特征）、系统状态（数据截止/版本/更新时间）、模拟组合状态（4D）+ 实验日志；数据够用性对照表 `docs/data_sufficiency.md`
- [x] **预测模型透明化**：长历史 2005–2026 + 7 特征版本对照；Brier/log-loss/校准；多数类/规则基准；Logistic 系数、赔率比、本次 log-odds 贡献
- [x] **对抗性检测评价师**：`who-is-the-best-manager` 四位经理（郑希/张坤/武阳/金梓才）独立红队 + 裁判；审查最新组合与方法论；网页「对抗审查」+ 报告；搜索页「四经理视角」— 模块/页面/证据包/搜索页四经理视角 + 红队报告（60/100）+ 系统回应均已完成
- [x] **智能搜索**：全 A 股 + 公募基金/ETF/指数；名称/代码/拼音；实时价/净值 + 走势；默认自选 016452、007466；侧边栏搜索入口
- [x] **桌面应用（1A）**：pywebview 独立窗口、双击启动、无浏览器地址栏；exe 打包后续做
- [x] **持续学习闭环**：月度更新 & 挑战者评估脚本、实验登记（数据截止/版本/指标/是否采纳）；不自动调参
- [x] **全面验收**：独立审查（统计/代码/界面/数据泄漏）+ pytest + AppTest 全页面 + 关键数字复算 + 截图；验收后 commit / push
- [ ] **教学**：下一轮开始 L0 W2 + 系统代码逐页讲解

## v0.4 治理硬门禁（2027-01-01，completed；未 commit）

用户提供《量化系统开发规则》+ 配套硬门禁，要求按 1–7 流程优化：

- [x] 版本化配置 + JSON Schema：`config/market_rules.json`（cn-a-share-research-1.0.0）、`research_policy.json`（research-policy-1.0.0）、`hypotheses.json`（hypotheses-1.0.0）
- [x] 强制审计表（G1）：`audit.py` 43+ 必填路径，缺字段/空值/非有限数值直接 `AuditTableError`；尾部风险、滚动稳定性
- [x] 全部试验落库（G2）：`registry.py` trial registry（参数/数据版本哈希/git commit/结果/失败原因/来源），失败与 blocked 也记录；搜索预算
- [x] OOS 隔离（G3）：2024 标记 legacy 污染；2025+ 准样本外默认锁定；授权（显式参数或环境变量）+ 访问日志；脚本/界面人工授权开关
- [x] 多重检验：DSR（Bailey & López de Prado 2014）+ PBO（CSCV，S=8）；预注册假设 `H-2027-01-OVERFIT` 审计 → `docs/governance_audit.md`（PBO=0.314；illiquidity DSR=0.9727 触发挑战者复核；不宣布上线）
- [x] 安全隔离（G5）：`scripts/security_check.py` + `.claude/settings.json` Read deny（watchlist/raw/.env 等）+ 核心模块 AST 无网络 import 检查
- [x] 人工上线门禁（G6）：`launch_status()` 默认 `RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`；人工 approval 文件 schema
- [x] UI 集成：回测页强制审计表 + OOS 勾选框 + 规则驱动参数/DSR/试验池；系统状态 ⑤ 治理门禁/试验登记；方法页 v0.4 章节；版本 0.4.0
- [x] 测试：pytest 39 passed；ruff check 通过；security_check 通过；AppTest 策略回测/系统状态/方法与数据 0 异常
- [x] 文档：`docs/governance.md`、`docs/governance_audit.md`；更新 README / usage_guide / preregistration §10 / continuous_learning / statistical_audit / architecture / progress / findings
- [ ] 人工决策待办：印花税历史分段是否启用（需重算基线）；S1 预注册人工冻结；上线/风控/核心逻辑人工复核
- [ ] 原 v0.4 计划（RQAlpha 适配器交叉校验、P0 历史时点成分+退市收益、P1 cninfo 2024–2025 年报、P2 冲击成本/容量、研究报告、L0 W2/W3）仍待下一轮

## 下一轮（v0.5 候选，用户已确认 RQAlpha）

- [ ] **RQAlpha 撮合/交叉验证**：新增 RQAlpha 月频 TopN 策略适配器（读取同一份因子信号/预设），与自研向量化引擎区间/费用/持仓/回撤对比；差异归因写入 `docs/rqalpha_crosscheck.md`；保留自研引擎做归因/敏感性。详见 `docs/rqalpha_decision.md`
- [ ] **P0 历史时点沪深300成分 + 退市收益**（消除幸存者偏差；红队评审首要项）
- [ ] **P1 cninfo 2024–2025 年报 + 真实披露日**；ROE 趋势/FCF/估值重构/文本事件研究
- [ ] **P2 缓冲带 / 再平衡频率 / 平方根冲击成本与容量曲线**
- [ ] 研究报告 8–15 页 + 复试材料 + L0 W2/W3 教学

## Current Phase

v0.4 治理硬门禁已完成（2027-01-01，未 commit）；下一轮 RQAlpha 交叉校验/P0 数据/L0 W2 教学。

## Constraints

- 8h/周，零代码基础，16 周（W1–3 Python 起步）
- 回测内核 = RQAlpha 二次开发（不自研撮合引擎）
- 工具/技能：cninfo MCP、python-analysis MCP、excel MCP、planning-with-files、stagegate、quant-*、nature-figure、dataviz、anti-defensive-writing、academic-humanizer、docx/pdf/pptx、tally MCP
- 不荐股、不承诺收益、不接实盘；数据不转售
- 未经用户要求不 commit / push

## Phases（原 16 周计划，v0.3 后部分被加速交付替代）

### S0：环境验证与脚手架
- [x] 写 PLAN.md / LEARNING-ROADMAP.md
- [x] 建仓库目录与 git init
- [x] 写 README / AGENTS / docs 骨架 / task_plan / findings / progress
- [x] 建 venv、安装 RQAlpha 6.5.1（numpy 1.26.4）
- [x] 跑通 RQAlpha 自带示例策略（buy_and_hold 2024Q1；总权益 114,068.43）
- [x] 确认免费 bundle 的数据区间与字段（截止 2026-11-30；无基本面）
- **Status:** complete

### L0：Python 起步（W1–3）
- [x] W1 环境 + 基础语法 + Git（2026-12-24 完成；GUI 3/3 通过）
- [ ] W2 dict/文件/pandas 入门
- [ ] W3 pandas 进阶 + 读懂 RQAlpha 示例
- **Status:** in_progress

### S1：立项与验证（W3–4）
- [ ] PRD、架构图、数据字典 v0
- [ ] preregistration.md 冻结
- [ ] 股票池 / 样本期 / 成本参数定稿；G1
- **Status:** pending

### S2：数据 + 文本指数（W5–7）
- [ ] cninfo 年报约 2,100 份；PyMuPDF 抽取；质量报告
- [ ] 73/76 词典去 19 交集词；ai_text / dt_text
- [ ] baostock 行情/财务（pubDate）；数据缓存；100 份人工抽检；G2
- **Status:** pending

### S3：因子 + RQAlpha 回测（W8–10）
- [ ] 5 传统因子 + 2 文本因子；IC / 五分组
- [ ] RQAlpha 策略接入；样本内/外；backtest_audit；pytest；G3
- **Status:** pending

### S4：策略 + 模拟盘（W11–12）
- [ ] 两条策略；每日信号；SQLite 虚拟组合；净值对比；G4
- **Status:** pending

### S5：平台 + 报告 + 复试材料（W13–15）
- [ ] Streamlit 看板；GitHub v1.0；8–15 页报告；复试材料；G5
- **Status:** pending

### S6：复盘 + 可选验证（W16）
- [ ] 复盘；可选 Tally 问卷 / 发帖；下一步计划
- **Status:** pending

## Errors & Blockers

| Date | Issue | Status |
|------|-------|--------|
|      |       |        |
