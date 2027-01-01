# Progress Log

## Session: 2026-12-15 → 2026-12-23

### S0: 环境验证与脚手架
- **Status:** complete
- **Started:** 2026-12-15
- **Completed:** 2026-12-23
- Actions taken:
  - 写总计划 `Desktop/金融/PLAN.md` 与 `LEARNING-ROADMAP.md`
  - 建目录 `fintext-quant-lab/` 并 `git init`
  - 写 README.md、AGENTS.md、task_plan.md、findings.md、progress.md
  - 写 docs/architecture.md、preregistration.md、data_dictionary.md、s0_verification.md
  - 写 requirements.txt、pyproject.toml、.gitignore、src/fintext_quant/__init__.py、tests/test_smoke.py
  - 建 `.venv`（Python 3.11.5）；装 numpy 1.26.4（RQAlpha 要求 <2.0）
  - 从清华镜像装 RQAlpha 6.5.1、pytest 9.2.0（官方 PyPI 约 100KB/s，切镜像后正常）
  - 下载 BUNDLE rqbundle_202612（1.07GB → 解压 3.4GB）到 `~/.rqalpha/bundle`
  - 跑通 buy_and_hold 示例（2024-01-02 → 2024-03-29）：总权益 114,068.43；收益率 14.07%；最大回撤 6.12%
  - 实测 bundle：5,542 只股票；数据截止 2026-11-30；含涨跌停价/停牌/ST/分红/复权；无基本面数据
  - 生成第一周练习数据 `data/sample/600519_daily_2024.csv`（242 行）
- Files created/modified:
  - 见上；`docs/s0_verification.md` 为 S0 结果汇总
- Next:
  - [ ] 安装剩余依赖：pyarrow、duckdb、baostock、akshare、pymupdf、jieba、streamlit、plotly
  - [ ] 生成 requirements.lock.txt
  - [ ] 用户确认后 commit / push
  - [ ] L0 W1：Python 起步（见 ../../LEARNING-ROADMAP.md）

## Test Results

| Test | Expected | Actual |
|------|----------|--------|
| `.venv/Scripts/python.exe -m pytest` | 2 passed | 2 passed |
| `.venv/Scripts/python.exe -m rqalpha check-bundle` | 数据完整 | Bundle日线数据良好 |
| `rqalpha run buy_and_hold 2024-01-02~2024-03-29` | 正常结束 + 生成报告 | 总权益 114,068.43；收益率 14.07%；最大回撤 6.12%；基准 3.10% |

## Session: 2026-12-24

### L0 W1：图形练习窗口
- 新增 `learning/week01/week01_gui.py`（Tkinter 窗口：左侧教程、右侧编辑器、运行并检查、参考答案）
- 新增 `learning/week01/check_answers.py`（3 个任务的自动检查器，输出 JSON 供 GUI 解析）
- 新增 `learning/week01/practice_template.py`、`Desktop/金融/打开第一周练习.bat`
- GUI 线程安全修复：worker 只写 queue，主线程 `after` 轮询更新界面
- 测试：solution 3/3 通过；template 0/3 未通过；界面截图核对正常
- 用户完成 W1 练习；修复 `practice.py` 的两处小问题（中文冒号、`return` 缩进）并补完 `is_prime`；`check_answers` 3/3 通过
- 依赖安装完成：pyarrow 20.0.0（因 numpy<2 选择降级版）、duckdb 2.0.1、baostock 0.9.4、akshare 1.20.94、pymupdf 2.3、jieba 0.42.1、streamlit 1.69.0、plotly 7.2.0；生成 `requirements.lock.txt` 与 `constraints.txt`
- GitHub 私有仓库已创建：https://github.com/3412809930-bot/fintext-quant-lab
- 下一步：L0 W2（dict / 文件 / pandas 入门）+ S1 立项

## Session: 2026-12-24（下午/晚间）— v0.2 本地量化终端

- 加速交付：不等 Python 全部学完，先搭出可运行的本地 Streamlit 量化终端（9 个页面）。
- 新增 `src/fintext_quant/`：config、data_store、price_panel、factors、analysis、backtest、strategies、realtime、prediction。
- **因子库扩充**：31 个因子（量价 12 / 基本面 9 / 治理 2 / ESG 4 / 文本 4），横截面 rank 标准化；新增「全因子等权」策略预设。
- **因子噪声审计**：核心候选 2 个（20 日非流动性、Amihud 非流动性，t=2.52/2.59，二者相关 0.88）、观察 1 个（小市值）、噪声/弱 28 个；详见 `docs/factor_audit.md`。
- **IPA 因子矩阵**：以平均 IC × ICIR 构造（借 IPA「重要性 × 表现」思路）；KANO 不作为收益因子（见方法页）。
- **页面**：总览、行情中心、实时行情（腾讯 qt.gtimg.cn，每 5 秒刷新）、因子实验室、策略回测、预测信号、文本因子、模拟交易、方法与数据。
- **预测信号**：滚动样本外 Logistic 指数方向模型（70 个月，准确率 48.6%，AUC 0.51，基准 47.1%）；最新（2026-11-30）上涨概率 59.2%；个股信号用最新量价模型 Top 20 / 最低 10。
- **实时行情**：300 只成分股 4 批 ~1.7s；页面 5 秒自动刷新；Mark（行情中心个股页）有 LIVE 条。
- **依赖**：新增 scikit-learn 1.9.1；requirements.lock.txt 更新（93 行）。
- **文档**：README 重写、`docs/skills_integration.md`（Skills/MCP/REA/KANO 说明）、`docs/factor_audit.md`、`打开量化平台.bat`。
- 测试：`py_compile` 通过；Streamlit AppTest 9 页均无异常；已有 pytest 2 passed。

## Session: 2026-12-26 — v0.3 统计整改 + 智能搜索 + 对抗审查 + 桌面窗口 + 持续学习

用户确认方案：1A（先桌面窗口壳，后续 exe）、2A（全 A 股 + 公募基金/ETF/指数 + 自选）、3A（who-is-the-best-manager 四位经理红队 + 裁判，接入搜索页）、4D（市场/系统/组合三类状态 + 持续学习日志）。

### 统计与数据口径整改
- 新增 `src/fintext_quant/validation.py`：Newey-West HAC t、BH-FDR、circular block bootstrap、因子聚类、有效因子数、Fama-MacBeth 增量回归。
- 新增 `src/fintext_quant/analysis.py` 改动：`ic_summary` 加 NW t/p/bootstrap CI；`factor_audit` 采用 FDR + 增量 FM + 聚类；2019–2024 结果：核心 0、观察 7、噪声/弱 24（含高相关），有效独立因子 ~13.0（31 名义）。
- `factors.py`：`fwd_ret` 与回测执行日对齐（月末信号 → 下一交易日收盘买入 → 下一月末后首个交易日收盘卖出）；重建 factor_monthly.parquet（28,500 行，dates 2019-01-31→2026-11-30，有效 fwd 至 2026-09-30）。
- `data_store.py`/`config.py`：新增 2005–2026 全历史价格指数 `index_000300_full.parquet` 与全收益指数 H00300 `index_000300_tr.parquet`（5,320 行，2005-01-04→2026-11-30）；`RISK_FREE_RATE=1.5%` 假设；app version 0.3.0。
- `backtest.py`：基准改 H00300 全收益；夏普扣 rf（另存 rf0 对照）；新增流动性下限 `min_amount`、bootstrap 年化/夏普 CI 与 P(Sharpe≤0)、`cost_sensitivity`；页面加成本敏感性与统计显著性提醒。
- `prediction.py`：长历史 2005–2026 全收益指数 + 腾讯行情补至最新交易日（as-of 2026-12-25）；主模型 6 因子（不加宽度），24 个月预热，样本外 225 个月：准确率 54.2%（多数类 55.6%）、AUC 0.515（95%CI 0.44–0.59）、Brier Skill −0.011、log loss 0.719；7 因子（+宽度）94 个月 accuracy 46.8%、AUC 0.424、Brier Skill −0.115；公开系数/赔率比/本次 log-odds 贡献、校准表、基准表、最新概率（as-of 2026-12-25 ≈ 64.1%）。
- `realtime.py`：新增 `fetch_index_kline`（腾讯指数日线）。
- `status.py`：数据状态/新鲜度/警告 + 实验日志（JSONL）；`scripts/monthly_review.py` 一键快照。
- `docs/statistical_audit.md` / `docs/factor_audit.md` / `docs/data_sufficiency.md` / `docs/continuous_learning.md` / `docs/data_dictionary.md` / `docs/architecture.md` / `docs/skills_integration.md` / README 全部更新。

### 智能搜索
- 新增 `src/fintext_quant/search.py`：腾讯 smartbox 搜索（名称/代码/拼音；过滤港美股；长名称前缀截断；错别字归一 + 本地 A 股/自选兜底）；腾讯股票/ETF/指数/基金行情解析；东方财富基金净值历史分页；任意 A 股本地日线（RQAlpha）；自选 JSON（默认 016452、007466）。
- 实测：`长飞光纤`→sh601869；`cfgx`→长飞光纤；`南方纳斯达克100`→016452；`华泰博瑞中证红利地波动etf连接A`→007466（纠错）。基金净值 016452 2.1470（2026-12-23），007466 1.6840（2026-12-24，2026-12-25 也有 1.6840）。
- 新页面「智能搜索」：结果表 + 选中详情（实时 KPI / 基金净值历史图 / 个股日线 + 本地数据说明 + 四经理视角 + 自选添加/移除）；侧边栏快速搜索表单可直接跳转。

### 对抗审查
- 新增 `src/fintext_quant/adversarial.py`：调用本地 `who-is-the-best-manager` skill（consult/sector_lens），组合自动证据包（换手/持有期/集中度/行业 HHI/业绩/最新持仓），四经理角色定义，四经理视角在搜索页按需展示。
- 新页面「对抗审查」：四经理卡片 + 自动证据包 + 红队报告（由 Workflow：四位经理独立审查 + 中性裁判生成）。
- 口径：PolyForm Noncommercial；季度前十大、非逐笔；推演 vs 原话分清；非投资建议。

### 桌面应用（1A）
- 安装 pywebview 6.2.1 + pythonnet 3.2.1（USTC 镜像；清华镜像 403）；生成 `assets/icon.ico|png`；新增 `desktop.py`（空闲端口启动 Streamlit → 健康检查 → pywebview EdgeChromium 窗口 → 退出清理）+ `打开量化桌面版.bat`。
- 测试：`desktop.py --smoke` 成功；实际窗口启动进程主窗口标题 `FinText Quant Lab`（PID 117496，端口 62415）。

### 验证与测试
- `pytest`：20 passed（新增 validation/search/prediction/backtest 测试）。
- AppTest：12 页先前通过（对抗审查 conditional 语法问题已修，重建后复测通过；最终全量复测待做）。
- 四经理 red-team Workflow 完成：评分 **60/100（有条件通过）**；报告见 `docs/adversarial_review.md`（摘要+系统回应）、`docs/adversarial_review_full.md`（完整）与 `docs/adversarial_evidence.md`。
- 红队 P0 修补：量价趋势→量价多因子+去重预设；缺失因子默认中性 0（三口径）；画像按字段覆盖率披露（ROA 30/30 均值 3.53%、四字段 22/30）；`scripts/attribution_audit.py` + `docs/attribution_audit.md`（风格 α +2.5%/t=0.87，匹配随机 P=0.68）；证据包/文档/页面同屏披露。
- 独立发布验收：3 审计员 + gate 初始 FAIL（1 blocker RQAlpha 示例许可 + 5 must_fix）；全部修复：删除 `scripts/rqalpha_examples/`；修 ROA 旧值、64.1% FAQ、博瑞搜索别名、三处缓存、发布材料；另修 limit_up==0、宽度 NaN、920 代码、desktop 异常处理、中性自选、.gitignore secrets。验收报告 `docs/release_audit_v0.3.md`。
- 最终自测：pytest **23 passed**；AppTest 12 页 0 异常；搜索回归（601869/688166/600880/007466/016452/000300）；desktop --smoke OK；attribution_evidence/monthly_review 重生成一致。
- 开源发布：clean root commit `b48e359`（旧历史保留本地 `archive-private` 分支）、tag `v0.3.0`；GitHub 仓库已 PUBLIC，description/topics 已设，Release v0.3.0 已创建：https://github.com/3412809930-bot/fintext-quant-lab/releases/tag/v0.3.0 ；使用教程/开源清单/抖音选题已写。
- 下一轮：RQAlpha 适配器交叉校验、P0 历史时点成分+退市收益、P1 cninfo 2024–2025 年报/真实披露日/ROE/FCF/文本事件、P2 冲击成本/容量、L0 W2/W3 教学。


## Session: 2027-01-01 — v0.4 治理硬门禁（按用户《量化系统开发规则》优化）

- 先读后写：读取 `backtest.py`/`validation.py`/`config.py`/`status.py`/`monthly_review.py`/`attribution_audit.py`/`app.py`/`tests`/`config/`/`docs` 后给出影响面；未修改数据缓存/因子定义/策略权重/回测数学。旧口径复算一致：multifactor 2019–2024 年化 19.4552%、夏普 0.8822、最大回撤 -30.1818%。
- 新增配置（schema + 默认值 + 版本）：`config/market_rules.json`（`cn-a-share-research-1.0.0`：交易时段/T+1/涨跌停容差 0.005/整手 100 股/费用 10bp+5bp/执行时点/统计默认值；含印花税 2023-08-28 前 10bp 后 5bp 的 schedule 来源 gov.cn，但 `stamp_duty_schedule_applied=false` 保历史可比）、`config/research_policy.json`（`research-policy-1.0.0`：样本窗口/OOS 锁定 2024-12-31/搜索预算/多重检验/上线门禁）、`config/hypotheses.json`（EXPLORATORY + H-2027-01-OVERFIT，含 change_log）；三个 `.schema.json` + `rules.py` 校验（失败 fail-closed）。
- 新增模块：`audit.py`（审计表必填路径/校验/尾部风险/滚动 12 月稳定性/audit_to_frame）、`registry.py`（git+数据 SHA-256 版本、trial registry 追加、OOS 门禁+访问日志、搜索预算、hypothesis 窗口、人工上线门禁/approval）；`validation.py` 增 `deflated_sharpe_ratio`、`probability_of_backtest_overfitting`（CSCV）。
- `backtest.py`：默认值全部读 rules；强制 build+validate 审计表；每次调用（含失败/blocked）写 trial registry；新增 `authorize_oos/hypothesis_id/purpose/source` keyword-only 参数与 `BacktestResult.audit`；容量代理（最低持仓 20 日 ADV 的 10%）、尾部风险（偏度/峰度/VaR95/CVaR95/Sortino/monthly_sr）、DSR、滚动稳定性、lookahead 检查；`cost_sensitivity` 透传并逐成本档入库。接口向后兼容，默认数值不变。
- OOS 口径诚实修订：v0.3 已看 2019–2024（量价至 2026-09）→ 2024 改标 `legacy_observed_2024_contaminated`；2025-01-01 起准样本外，`end > 2024-12-31` 需 `authorize_oos=True` 或 `FINTEXT_OOS_UNLOCK=1`，授权访问写 `results/oos_access_log.jsonl`；脚本 `monthly_review/attribution_audit/adversarial_evidence` 加 `--authorize-oos` 人类开关（默认不读/启动拒绝）；界面回测页默认只给 legacy 区间，勾选授权框才显示准样本外选项；展示页对已发布量价 2026 结果显式传 `authorize_oos=True`（记日志）。`docs/preregistration.md` 追加 §10 修订记录（保留原文）。
- 预注册审计 `scripts/governance_audit.py` 运行（H-2027-01-OVERFIT，2019-01-31..2023-12-31，7 预设，60 个月）：全部 7 条 completed 写入 `results/trial_registry.jsonl`。**PBO=0.314**（CSCV S=8，70 组合）；DSR(N=7)：illiquidity **0.9727**（≥0.95）、price_trend_dedup 0.9499、price_trend 0.9364、multifactor 0.8741、all_factors 0.8316、quality_value 0.7789、text_alpha 0.7452 → 假设被拒绝，`illiquidity` 标“挑战者复核”（非上线）；前后半段：illiquidity 年化 54.5%→15.1%、夏普 1.70→0.66；multifactor 39.8%→-3.5%；产物 `docs/governance_audit.md`、`results/governance_audit.json`（本地）。
- 安全：`scripts/security_check.py` 通过（85 项目文件/81 文本文件；无 secret-like、无个人绝对路径、核心模块无网络 import、.gitignore 覆盖 data/results/.env）；`.claude/settings.json` 设置 Read deny（data/watchlist.json、data/raw/**、.env* 等）。
- 测试：pytest **39 passed**（新增 governance 14 + DSR/PBO 2；conftest 把治理日志隔离到 tmp）；`ruff check` 全部通过（修 16 个既有 pyflakes 问题 + 新增配置）；AppTest：策略回测/系统状态/方法与数据 0 异常；旧口径指标逐项一致。
- 文档：`docs/governance.md`（规则映射/配置/门禁/假设/回滚/DoD）、`docs/governance_audit.md`（自动生成）；更新 README、usage_guide、continuous_learning、statistical_audit（v0.4 附注）、architecture、preregistration §10、task_plan、findings、progress。
- 未 commit / 未 push（用户未要求）。下一轮：原计划 RQAlpha 适配器、P0 历史时点成分+退市收益、P1 cninfo 2024–2025 年报、P2 冲击成本/容量、研究报告与 L0 W2/W3 教学。

### 二次修复（2027-01-01，独立审计后）
- OOS 门禁改为按实现持有窗口（首个 exec_date→最后 next_exec_date）拦截；2019–2024 信号窗因持有至 2025-02-05 现需授权；默认安全窗改为信号 2019–2023（持有至 2024-02-01）；H-2027-01 诚实标 `legacy_observed_2024_contaminated` 并在 hypotheses change_log 记录。
- 侧栏新增人工「授权查看准样本外展示」；总览/预测/模拟盘/对抗审查/系统状态未授权时自动使用安全窗（AppTest 12 页 0 异常、默认 0 条 OOS 日志）；回测页授权勾选路径 0 异常。
- 配置升级：rules_version `cn-a-share-research-1.0.1`（新增 tick_size_rules、HAC 滞后规则字段、review 元数据）、policy_version `research-policy-1.0.1`（默认回测终点 2023-12-31、required_scopes、review）；`rules.py` 计算 `config_hash` 并按 mtime/size 缓存；审计/trial 写入 config_hash；`trading_days_per_year`/`limit_up_tolerance_abs` 接入引擎/界面。
- DSR 试验池只取 registry 已完成且按配置键（含权重签名）去重、排除当前重复配置；旧月度日志不再混入；每日 round 上限 60 已实现。`record_trial` 要求显式 hypothesis_id/status 并强制覆写运行时版本字段。
- `launch_status` 需同时满足策略 approval + 覆盖全部 required_scopes 的 approval + rules/policy review=HUMAN_REVIEWED；当前均 PENDING。
- 子进程环境清理 `sanitized_skill_env`（去除 API token 等）；`.claude/settings.json` 增 `Read(./results/**)`；Streamlit 绑定 127.0.0.1。
- 移除选择阶段的 `price_n.notna()` 与 benchmark `bfill()`；新增 `n_priced`；旧口径指标与 v0.3 完全一致（multifactor 2019–2024 年化 19.4552%、夏普 0.8822、回撤 -30.1818%）。
- 文档更正 HAC 滞后口径（自动规则 60–100 月≈3 期）；红队历史文档加 v0.3 快照横幅；治理文档新增 §11 审计修复与未解决项。
- 复测：pytest **39 passed**；ruff 通过；security_check 通过；AppTest 12 页 0 异常；governance_audit 重跑（registry total=14，PBO=0.314，illiquidity DSR=0.9727，仍为挑战者复核、不宣布上线）。
- 用户要求：完成后 commit 并推送到 GitHub。
