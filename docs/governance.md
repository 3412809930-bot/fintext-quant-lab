# 治理与审计硬门禁（v0.4）

> 本文件说明 2027-01-01 按用户《量化系统开发规则》落地的代码/配置/测试证据。
> 角色定位：**Claude Code 是代码助手，不是策略决策者**；所有改动可审计、可复现、可回滚；
> 代码永不自行宣布策略可上线。历史 v0.3 数字保持原样并明确标注为 legacy（未重算）。

## 1. 规则 → 实现 → 证据

| 规则 / 硬门禁 | 实现 | 证据（代码/配置/测试） |
|---|---|---|
| 1 先读后写、证据分级、禁止伪造约束 | 本轮先读取源码/配置/测试/schema；交付物区分 `[已验证]`（文件:行号/命令输出）、`[推断]`、`[假设]`、`UNVERIFIED`；无模拟脚本替代真实约束 | 本文件 §7；交付回复的证据清单；`docs/governance_audit.md` |
| 2 回测强制报告字段 | `backtest.run_backtest` 每次生成 `audit`；`validate_audit_table` 缺字段/空字段/非有限核心数值直接抛 `AuditTableError` | `src/fintext_quant/audit.py::REQUIRED_AUDIT_PATHS`、`validate_audit_table`；`src/fintext_quant/backtest.py::_build_audit_table`；`tests/test_governance.py::test_backtest_audit_table_complete_and_required_fields_fail_closed` |
| 2 禁止只报最优 / 失败也要留档 | 每次回测（含失败、被 OOS/预算拦截）都追加 `results/trial_registry.jsonl`；月度实验日志仍保留所有预设 | `src/fintext_quant/registry.py::record_trial`；`backtest.py::run_backtest` 的 `try/except` 记录 `failed`/`blocked`；`tests/test_governance.py::test_success_and_failure_trials_are_logged` |
| 2 参数搜索次数 / 多重检验 | 审计表 `sample_design.n_trials_total`、`multiple_testing`（DSR）；因子层 BH-FDR + 增量 FM；策略层 DSR + PBO | `audit.py::_build_audit_table`；`validation.py::deflated_sharpe_ratio`、`probability_of_backtest_overfitting`；`scripts/governance_audit.py` |
| 3 先假设后实验、假设变更记录 | `config/hypotheses.json`（schema 校验、`change_log`）；`H-2027-01-OVERFIT` 在运行 `governance_audit.py` 前注册；非 `EXPLORATORY` 假设必须匹配预注册样本窗与预算 | `config/hypotheses.json`、`config/hypotheses.schema.json`、`rules.py::load_hypotheses`、`registry.py::check_hypothesis_window` |
| 3 搜索预算上限 | 预注册假设完成/失败试验计数达到 `max_trials` 后抛 `SearchBudgetExceeded`；搜索空间写入 policy；`EXPLORATORY` 不入证据 | `config/research_policy.json::search_budget`；`registry.py::check_search_budget`；`tests/test_governance.py::test_search_budget_and_hypothesis_window` |
| 3 样本外验证 / walk-forward / PBO / DSR | OOS 门禁（授权+日志）；滚动 12 月稳定性 + 前后半段；PBO（CSCV，S=8）；DSR（Bailey & López de Prado 2014） | `registry.py::resolve_sample_stage`；`audit.py::rolling_stability`；`validation.py`；`scripts/governance_audit.py`；`docs/governance_audit.md` |
| 4 影响面 / 模块边界 / 无隐式全局状态 | 新增 `rules.py → registry.py → audit.py → backtest.py` 单向依赖；配置由 schema 校验；详见 §5 影响面与回滚 | `src/fintext_quant/rules.py`、`registry.py`、`audit.py`；`pyproject.toml` |
| 4 配置必须有 schema、默认值、版本 | 3 个 JSON 配置各有 JSON Schema（Draft 2020-12）、默认值标注、`schema_version` + 各自版本号；加载器计算规范 `config_hash`（sha256）并写入审计/试验记录；缓存键含 mtime/size（文件改动自动重载）；加载失败 fail-closed | `config/market_rules.json`、`config/research_policy.json`、`config/hypotheses.json` 及对应 `.schema.json`；`rules.py::_config_hash`、`_load_cached` |
| 4 市场规则/交易惯例配置化、版本化 | 交易时段、T+1、涨跌停百分比/容差、最小变动价位（股票 0.01 元/ETF 0.001 元，`modeled=false`）、整手 100 股、费用/印花税、滑点口径、执行时点、统计默认值（含交易日数 252、HAC 滞后规则）均在 `market_rules.json`；未建模项 `modeled=false`；`review.status=PENDING_HUMAN_REVIEW` 记录人工复核未完成 | `config/market_rules.json`；`backtest.py` 读取 `trading_days_per_year`、`one_way_cost_bps`、`stamp_duty_bps_sell`、`allowed_top_n`、ADV 窗口、涨停容差、缺失策略；`validation.nw_lags` 为滞后规则实现（自动，60–100 个月≈3 期） |
| 4 每次改动补/跑测试、静态检查 | `pytest` 39 passed；`ruff check` 通过；AppTest 关键页 0 异常；`scripts/security_check.py` 通过 | 交付 §测试结果；`pyproject.toml [tool.ruff]`；`tests/` |
| 4 交付包含变更摘要/证据/风险/未验证/测试/回滚 | 本文件 + 交付回复按模板输出 | 本文件 §5–§9 |
| 5 禁止读取/提交密钥、账户、真实持仓 | `data/`、`results/`、`.env*`、`*.key` 等被 `.gitignore` 忽略；`scripts/security_check.py` 扫描 secret-like token、个人绝对路径、禁止路径；`.claude/settings.json` 对 `data/watchlist.json`、`data/raw/**`、`.env*` 等设置 Read deny | `.gitignore`；`scripts/security_check.py`；`.claude/settings.json`；`tests/test_governance.py::test_security_check_script_passes` |
| 5 禁止把策略源码/因子/信号发给外部服务 | 核心离线模块（backtest/factors/strategies/analysis/validation/audit/registry/rules/price_panel）禁止 import 网络库（AST 检查）；外部行情/搜索请求只发送证券代码到腾讯/东财公开接口，不发送策略/因子/信号 | `scripts/security_check.py::CORE_OFFLINE_MODULES`；`src/fintext_quant/search.py`、`realtime.py`（仅代码/名称查询） |
| 6 完成定义 DoD | 证据、假设、审计表、测试、风险/回滚、未验证项见 §7–§9 | 本文件；交付回复 |
| G1 审计表强制 | 见规则 2；缺任何 `REQUIRED_AUDIT_PATHS` 直接失败 | `audit.py` 测试 |
| G2 全部试验落库 | trial registry 字段：trial_id、时间、app/git/数据版本、rules/policy 版本与 config_hash、hypothesis_id、purpose、stage、params、result、status、failure_reason、oos_authorized、source；`hypothesis_id`/`status` 必须显式传入；DSR 试验池按配置键去重并排除当前配置重复项；每日 round 上限 60 | `registry.py::TRIAL_REQUIRED_FIELDS`、`record_trial`、`prior_trial_sharpes`、`check_search_budget`；`trial_registry.jsonl`（本地） |
| G3 OOS 隔离 | 见 §3；按**实现持有窗口**（首个 exec_date 至最后 next_exec_date）分类与拦截，而不只看请求的信号截止日 | `registry.py::resolve_sample_stage(realized_start, realized_end)`；`backtest.py` 在加载完整因子/行情前先用日期列与日历计算实现窗口并通过门禁；`tests/test_governance.py::test_oos_gate_blocks_unauthorized_and_logs_authorized` |
| G4 领域规则配置化 | 见规则 4；`market_rules.json` 含 `stamp_duty_schedule`（财政部/税务总局 2023 年第 39 号公告，2023-08-28 起减半）但 `stamp_duty_schedule_applied=false` | `config/market_rules.json::costs`；来源：https://www.gov.cn/zhengce/zhengceku/202308/content_6900443.htm |
| G5 安全隔离 | 见规则 5 | `.claude/settings.json`；`scripts/security_check.py` |
| G6 人工门禁 | 覆盖上线、风控参数、核心计算逻辑、配置变更（`required_scopes`）。`launch_status()` 默认 `RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`；要变成 approved 必须同时满足：① `results/human_approvals.jsonl` 有该策略 `decision="approved_live"` 的人工记录；② `market_rules.review.status == HUMAN_REVIEWED`；③ `research_policy.review.status == HUMAN_REVIEWED`。当前两个 review 均为 `PENDING_HUMAN_REVIEW`，因此即使有策略 approval 也不会通过全部门禁 | `registry.py::launch_status`、`record_human_approval`；`config/*.json::review`；`tests/test_governance.py::test_human_launch_gate_defaults_to_research_only` |

## 2. 配置与版本

| 文件 | 版本 | 作用 |
|---|---|---|
| `config/market_rules.json` | `rules_version=cn-a-share-research-1.0.1`, `schema_version=1.0.0` | 市场规则/交易假设/成本/统计默认值 |
| `config/research_policy.json` | `policy_version=research-policy-1.0.1`, `schema_version=1.0.0` | 样本窗口、OOS 门禁、搜索预算、多重检验、上线门禁 |
| `config/hypotheses.json` | `version=hypotheses-1.0.0`, `schema_version=1.0.0` | 预注册假设与变更日志 |

- 每个配置均有同名 `.schema.json`，`rules.py` 在每次加载时用 `jsonschema.Draft202012Validator` 校验；缺文件/字段/类型错误抛 `ConfigValidationError`，不会静默回退到硬编码值。
- 新增配置均带 schema、默认值（schema 的 `default` 与 JSON 实际值）、版本号。
- 默认值：单边成本 10bp（佣金+滑点合并假设）、卖出印花税 5bp（平铺）、TopN=30（允许 10/20/30/50）、缺失因子 `zero`、ADV 窗口 20 日（min_periods 10）、涨停容差 0.005、rf=1.5%、trading_days_per_year=252、bootstrap block=6/1500 次/seed=42；默认回测信号窗 2019-01-31..2023-12-31（实现持有至 2024-02-01）。
- **HAC 滞后口径**：`validation.nw_lags(n)=floor(4*(n/100)^(2/9))`，n=60/72/76 时有效滞后为 3 期；旧文档/界面写“滞后 4 期”是错误，v0.4 在 `market_rules.json::statistics.newey_west_lag_rule` 中如实记录，未改变统计结果。
- **配置哈希**：`rules.py` 对每个配置计算 `sha256` 规范 JSON 哈希（`config_hash`），写入审计表 `identity.rules_config_hash/policy_config_hash` 与 trial registry；修改任一配置值须同时 bump 版本。
- **印花税口径的诚实披露**：`stamp_duty_schedule` 记录 2023-08-28 前 10bp、之后 5bp（来源见上）；但 v0.3 所有回测数字使用平铺 5bp，直接切换会改变历史结果，因此本版默认 `stamp_duty_schedule_applied=false` 并在每份审计表中列为局限/未验证项。启用需：修成本引擎 → 升版本 → 重算全部报告数字 → 人工确认。
- 涨跌停：引擎直接使用 RQAlpha bundle 提供的 `limit_up/limit_down` 字段，不自行按板块/ST 推断（避免硬编码猜测）；配置中的百分比仅作参考记录。

## 3. OOS 隔离与样本窗口（诚实修订）

`docs/preregistration.md`（DRAFT）原写「样本内 2019–2023；样本外 2024–2026」。但 v0.3 的报告、归因审计、截图已经看过 2019–2024（量价到 2026-09），因此：

| 区间 | v0.4 命名 | 规则 |
|---|---|---|
| 实现持有窗 ≤ 2023-12-31（如信号至 2023-10-31） | `in_sample_preregistered_draft` | 可在预注册假设下限内运行调参/审计 |
| 实现持有窗 ends 2024-01-01..2024-12-31（如信号 2019–2023 → 持有至 2024-02-01；或信号 2024-01..2024-10） | `legacy_observed_2024_contaminated` | 已观察；允许运行但**不是干净 OOS**，审计表明确标注污染 |
| 实现持有窗 ends 2025-01-01..2026-11-30（或混合） | `quasi_oos_observed_2025_2026` / `mixed_legacy_plus_quasi_oos` | **默认锁定**：请求截止日或实现持有截止日 > 2024-12-31 必须 `authorize_oos=True` 或 `FINTEXT_OOS_UNLOCK=1`；每次授权访问写入 `results/oos_access_log.jsonl` |
| ≥ 2026-12-01 | `clean_holdout_or_beyond` | 唯一干净未来 holdout（当前无数据） |

- **信号窗 vs 实现持有窗**：审计表同时记录 `requested_start/end` 与 `realized_start/end`；门禁在加载完整因子/价格表之前，先用因子面板日期列+交易日历计算实现窗口再判定，防止“信号 2024-12-31 → 持有到 2025-02”绕过锁定。因此 2019–2024 信号窗（持有至 2025-02-05）现在必须授权，界面默认窗口改为 2019–2023 信号窗（持有至 2024-02-01，无需授权）。H-2027-01 的信号窗是 2019–2023，但实现持有到 2024-02-01，按实现窗口诚实标为 `legacy_observed_2024_contaminated`（未越过 locked_after）。

- **不是操作系统级隔离**：本地文件对同一用户始终可读；门禁是程序化 + 日志 + 界面人工确认框，足以防止误用与事后无法追溯，但不能防止有意绕过。已作为 UNVERIFIED/局限写入。
- 界面：策略回测页默认只列安全窗口（信号 2019–2023 持有至 2024-02；或信号 2024-01..2024-10 持有至 2024-12）；只有勾选「启用 2025–2026 准样本外区间」才出现 2019–2024 全样本授权项与量价准样本外选项，并传 `authorize_oos=True`。预测、模拟盘、对抗审查、总览等展示已发布历史结果时显式传 `authorize_oos=True`（同样记日志）。
- 脚本：`scripts/monthly_review.py --authorize-oos`、`scripts/attribution_audit.py --authorize-oos`、`scripts/adversarial_evidence.py --authorize-oos` 为人类显式授权开关；不带开关时不会读取准样本外（或在启动时拒绝）。

## 4. 试验登记、预算与多重检验

- `results/trial_registry.jsonl`（本地、git 忽略）每条记录至少包含：`trial_id`, `timestamp`, `app_version`, `git_commit`, `git_dirty`, `data_version`（factor_panel/prices/index_tr/universe/panel 的 SHA-256 组合 + 分文件哈希）, `rules_version`, `policy_version`, `hypothesis_id`, `purpose`, `stage`, `params`, `result`, `status`（completed/failed/blocked）, `failure_reason`, `oos_authorized`, `source`。
- `validate_trial_record` 对缺失/空字段、完成试验空结果、失败试验缺失败原因抛 `TrialRecordError`；`load_trials` 对损坏行抛 `GovernanceError`（不静默跳过）。
- `run_backtest` 的异常路径同样写一条 `failed`/`blocked` 记录（例如未知预设、OOS 未授权、预算超限）。
- 预算：`config/research_policy.json::search_budget` 给出搜索空间与上限；`check_search_budget` 对非 `EXPLORATORY` 假设计数并拦截；所有试验按本地日历日计 `max_total_trials_per_round=60` 的 round 上限（`EXPLORATORY` 也计入 round 上限，但不入证据、不受 per-hypothesis 上限）。
- **DSR（Deflated Sharpe Ratio）**：`validation.deflated_sharpe_ratio` 实现 Bailey & López de Prado (2014) 公式，使用月收益的偏度/峰度、观测数 T、试验数 N、跨试验 Sharpe 方差；返回 `dsr_prob`、`sr0`、状态。每份回测审计表的 `sample_design.multiple_testing` 记录基于 **trial registry 已完成且按配置键去重** 的 N、方差与 DSR；排除与当前配置相同的重复运行；**不混入旧月度实验日志**（避免重复计数），旧日志的 7 个预设近似估计仅作为单独报告（`legacy_trial_estimates`）。历史未入库的临时尝试无法补全，因此 DSR 仍偏乐观（已注明）。
- **PBO（CSCV）**：`validation.probability_of_backtest_overfitting` 把对齐后的 N 个策略月收益矩阵按 S=8 个连续子区间切分，遍历 C(8,4)=70 个 IS/OOS 组合，统计 IS 最优策略在 OOS 排名低于中位的比例。
- **walk-forward**：现有预设为固定权重、无样本内参数拟合循环，因此审计表 `walk_forward.performed=false` 并写明原因；以滚动 12 个月稳定性、前后半段表现、PBO/DSR 作为替代。这是“是否 walk-forward”的如实报告，不冒充已做。
- 预注册审计结果见 `docs/governance_audit.md`（2019-01-31..2023-12-31 信号窗，实现持有 2019-02-01..2024-02-01，7 预设，60 个月）：
  - PBO = **0.314**（70 个组合，7 策略，60 个月）
  - DSR(N=7)：illiquidity **0.9727**、price_trend_dedup 0.9499、price_trend 0.9364、multifactor 0.8741、all_factors 0.8316、quality_value 0.7789、text_alpha 0.7452
  - 判定：`H-2027-01-OVERFIT` 被拒绝（存在 illiquidity 同时满足 DSR≥0.95 且 PBO<0.50）→ **标记为“需挑战者复核”**；`price_trend_dedup` 以 0.9499 未达 0.95。**被标记不是上线批准**：仍需 P0 历史成分/退市收益、P1 年报/披露日、P2 冲击成本与人工复核。
  - 审计表内每行 `n_trials_total` 现为按配置键去重、排除当前重复配置后的 N（本次为 7），与预注册 N=7 一致；`multiple_testing.deflated_sharpe_prob` 与预注册 DSR 一致（如 multifactor 0.8741）。

## 5. 变更摘要、影响面与回滚

### 变更摘要
- 新增配置与 schema：`config/market_rules*.json`、`research_policy*.json`、`hypotheses*.json`。
- 新增模块：`rules.py`（配置加载/校验）、`registry.py`（版本/试验库/OOS 门禁/上线门禁）、`audit.py`（强制审计表/尾部风险/滚动稳定性）。
- 改造：`backtest.py`（配置默认值、审计表、trial 记录、OOS 门禁、DSR、容量/尾部/滚动稳定性）；`validation.py`（DSR、PBO）；`adversarial.py`（透传 OOS 授权与来源）；`status.py` 未改（实验日志保留）。
- 新增脚本：`scripts/governance_audit.py`（预注册审计包）、`scripts/security_check.py`（安全静态门禁）；更新：`scripts/monthly_review.py`、`attribution_audit.py`、`adversarial_evidence.py`（OOS 授权与试验来源/版本记录）。
- UI：`app.py`（回测页强制审计表、OOS 勾选门禁、规则驱动参数、DSR/试验池提示；系统状态页新增 ⑤ 治理门禁/试验登记；方法页新增 v0.4 治理硬门禁与诚实局限；版本 0.4.0）。
- 依赖：`requirements.txt` 增加 `jsonschema`、`ruff`；`pyproject.toml` 版本 0.4.0 + ruff 配置。
- 测试：新增 `tests/conftest.py`（隔离治理日志到 tmp）、`tests/test_governance.py`（14 项），`tests/test_validation.py` 增 DSR/PBO 2 项；原 23 项保留并适配；合计 **39 passed**。
- 文档：新增本文件、`docs/governance_audit.md`；更新 `docs/preregistration.md`、`docs/continuous_learning.md`、`docs/architecture.md`、`README.md`、`docs/usage_guide.md`、`task_plan.md`、`progress.md`、`findings.md` 等（见对应文件）。
- 未 commit / 未 push（用户本轮未要求提交）；工作区处于 `5bc146d` 之上未提交修改，便于审阅与回滚。

### 影响面
- 模块/依赖方向：`config`（路径/版本）← `rules`（配置）← `registry`（版本/门禁/试验库）← `audit`（校验/统计辅助）← `backtest`（调用）← `scripts`/`app`。`validation` 仅依赖 numpy/pandas/scipy；`audit` 不反向依赖 backtest。
- 接口变化（向后兼容）：`run_backtest` 参数默认值改为 `None` 并从配置解析（行为默认值不变：`2019-01-31..2024-12-31`、Top30、10bp+5bp、rf 1.5%、missing zero）；新增 keyword-only 参数 `authorize_oos/hypothesis_id/purpose/source`；返回 `BacktestResult` 新增 `audit` 字段。`cost_sensitivity` 新增透传参数。`adversarial.review_metrics/build_evidence_markdown` 新增 `authorize_oos`。
- 数据流：`factor_panel` + `prices/index_tr/universe` → data_version 哈希 → audit/registry；`results/trial_registry.jsonl`、`results/oos_access_log.jsonl`、`results/human_approvals.jsonl` 为本地运行产物（git 忽略）。
- 未改动数据缓存、因子定义、策略权重、回测算法数学（旧口径默认结果已复算一致：multifactor 2019–2024 年化 19.4552%、夏普 0.8822、最大回撤 -30.1818% 与 v0.3 完全一致）。
- 兼容性：`scripts/attribution_audit.py` / `adversarial_evidence.py` 现在需要 `--authorize-oos` 才可复现已发布的 2025–2026 准样本外部分（其 2019–2024 窗口持有至 2025-02，同样需要授权）；`monthly_review.py` 默认所有预设信号截止 2023-12-31（持有至 2024-02，无需授权），需 `--authorize-oos` 才跑 2019–2024 全样本与 price_trend 到 2026-09-30。这是有意的行为变化（安全降级）。

### 回滚方案
1. 未提交阶段（当前）：`git diff` / `git status` 审阅；`git checkout -- <file>` 恢复已改文件；删除新增未跟踪文件（`src/fintext_quant/{rules,registry,audit}.py`、`config/*` 新文件、`scripts/{governance_audit,security_check}.py`、`tests/test_governance.py`、`tests/conftest.py`、`.claude/settings.json`、`docs/governance*.md`）。
2. 如已提交：`git revert <commit>`（无历史改写）；或 `git checkout <上一提交> -- <路径>`。
3. 本地运行数据：`results/trial_registry.jsonl`、`results/oos_access_log.jsonl`、`results/human_approvals.jsonl`、`results/governance_audit.json` 可删除（均为本地生成，不影响数据缓存）；不删除 `data/`（用户数据）。
4. 界面回退：`config.APP_VERSION`/`__version__` 回到 0.3.0 仅影响显示；不需要回滚数据。
5. 回滚后验证：`pytest` 原 23 项 + `ruff check`；`scripts/security_check.py`。

## 6. 使用方式

```bash
# 预注册多重检验审计（2019–2023 样本内；会写入 trial registry；预算 20）
.venv/Scripts/python.exe scripts/governance_audit.py

# 月度快照（默认不读 2025+；如需 price_trend 到 2026-09 必须显式授权并记日志）
.venv/Scripts/python.exe scripts/monthly_review.py
.venv/Scripts/python.exe scripts/monthly_review.py --authorize-oos

# 归因/证据包（含 2025–2026 准样本外，需显式授权）
.venv/Scripts/python.exe scripts/attribution_audit.py --authorize-oos
.venv/Scripts/python.exe scripts/adversarial_evidence.py --authorize-oos

# 安全静态门禁 / 测试 / 静态检查
.venv/Scripts/python.exe scripts/security_check.py
.venv/Scripts/python.exe -m pytest
.venv/Scripts/python.exe -m ruff check src scripts tests app.py desktop.py
```

- 界面：策略回测页展开「强制审计表」可看 `audit_to_frame` 全表；系统状态页 ⑤ 看规则/政策版本、试验登记计数与最近 10 条、上线门禁。
- 人工审批（只有人能做）：向 `results/human_approvals.jsonl` 追加 JSON，至少含 `reviewer, reviewed_at, scope, decision, evidence_refs, notes`；`decision="approved_live"` 才可能被 `launch_status()` 识别。

## 7. 假设与未验证项（显式）

- **假设**：单边成本 10bp 为佣金+滑点合并假设（未拆分）；rf=1.5% 仅用于夏普；印花税平铺 5bp（历史 10bp 未默认启用）；容量用「最不流动持仓 20 日 ADV 的 10% × 1 日」作指示性代理。
- **假设/限制**：OOS 门禁是本地程序化+日志门禁，不是 OS 级权限隔离；`.claude/settings.json` 的 Read deny 只在 Claude Code 会话中生效，不阻止其他本地程序读取 `data/watchlist.json`。
- **未验证（UNVERIFIED）**：bundle `limit_up/limit_down` 字段与交易所公告逐条核对；10% ADV 容量代理与真实成交；2025–2026 是否仍有未记录的历史试验；PBO 只覆盖本次 7 个预设、非全部历史尝试；基本面/文本面板无真实披露日（PIT）；幸存者偏差未消除（P0）。
- **已知未覆盖的隔离缺口**：因子实验室/文本因子/预测等分析接口直接读取完整因子面板做 IC/分组/模型，不受回测 OOS 门禁约束（它们属研究展示，不应作为调参依据）；若要全面隔离需在数据访问层做按权限裁剪（下一轮）。
- **未启用的版本化规则**：印花税历史分段 `schedule_applied=false`；整手 100 股、T+1 卖出约束、ST 过滤、涨跌停板块推断、tick size 仅配置/披露为 `modeled=false`；交易时段仅描述性（日线引擎）。
- **未解决（非本轮范围）**：RQAlpha 撮合交叉校验、P0 历史时点成分/退市收益、P1 cninfo 2024–2025 年报 + 真实披露日、P2 缓冲带/再平衡频率/平方根冲击成本容量曲线、正式研究报告与 L0 W2/W3 教学。

## 8. 参考

- Bailey, D. H., & López de Prado, M. (2014). The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting, and Non-Normality. *Journal of Portfolio Management*, 40(5), 94–107.
- Bailey, D. H., Borwein, J., López de Prado, M., & Zhu, Q. J. (2015). The Probability of Backtest Overfitting. *Journal of Computational Finance*（CSCV 方法）.
- 财政部 税务总局公告 2023 年第 39 号《关于减半征收证券交易印花税的公告》（2023-08-28 起减半）：https://www.gov.cn/zhengce/zhengceku/202308/content_6900443.htm
- 项目内部：`docs/preregistration.md`、`docs/statistical_audit.md`、`docs/continuous_learning.md`、`docs/governance_audit.md`。

## 9. DoD 自检

- [x] 已验证事实有证据（本文件 §1；交付回复证据清单含 文件:行号/命令输出）
- [x] 假设已显式列出（§7）
- [x] 回测审计表完整（`governance_audit.py` 强制校验；§4 结果与 `docs/governance_audit.md`）
- [x] 测试/静态检查通过（pytest 39；ruff；AppTest 12 页 0 异常；security_check）
- [x] 风险与回滚方案已给出（§5、§7）
- [x] 未验证项已标注（§7）
- [x] 未自行宣布策略可上线（`launch_status=RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`；§4）
- [x] 未只报告最优变体（7 个预设全部报告；PBO/DSR/前后半段/全部试验入库）


## 10. 规则 / 政策版本变更与重算流程（人工门禁）

1. **提出变更**：在 issue/笔记/`progress.md` 写明变更理由、影响字段、是否涉及成本/涨跌停/风控/核心计算逻辑。
2. **改配置**：修改 `config/market_rules.json` 或 `research_policy.json` 的值，同时 **bump `rules_version`/`policy_version` 与 `effective_from`**；保留旧版本内容（git 历史或 `config/history/<version>.json`）。schema 变更需同步 `.schema.json`。
3. **人工复核**：涉及成本/涨跌停/风控/核心计算逻辑/配置变更时，把 `review.status` 改为 `HUMAN_REVIEWED` 并填写 `reviewed_by/reviewed_at`（人来做；Claude Code 不自行批准），在 `results/human_approvals.jsonl` 追加对应 scope 的 approval 记录。
4. **重算与标记**：重跑 `scripts/governance_audit.py`（新假设/新预算需先在 `hypotheses.json` 登记并写 `change_log`）；所有新输出带新 `rules_version`/`policy_version`/`config_hash`；历史文档不回改，只加“历史快照/旧规则版本”标注。
5. **对比与回滚**：对比新旧审计表与 DSR/PBO；若需回滚，恢复旧配置 JSON 与版本号（git revert），旧 registry 记录保留，新增一条说明。禁止静默改值不升版本。


## 11. 独立审计后的二次修复（2027-01-01）

工作流先做了 5 个只读审计员 + 1 个综合（对基线 HEAD 5bc146d 与实现中快照），随后按发现逐项修复并复测：

| 审计发现 | 处理 | 证据/测试 |
|---|---|---|
| OOS 门禁只看请求的信号截止日；2019–2024 持有到 2025-02 绕过锁定 | 改为按**实现持有窗口**（首个 exec_date 至最后 next_exec_date）分类与拦截；在加载完整因子/价格前用日期列+日历先判定；审计表新增 requested/realized 与 `gate_uses_realized_holding_window` | `registry.py::resolve_sample_stage`；`backtest.py`；`tests/test_governance.py` 3 个 OOS/边界测试 |
| 页面自动授权/自动读取准样本外（overview/prediction/paper/adversarial/status） | 总览改安全窗 2019–2023（不读 2025+）；侧栏新增人工勾选「授权查看准样本外展示（记日志）」；回测页勾选框独立；未授权时展示页自动退到安全窗并明示 | `app.py` `oos_display_authorized`；AppTest 12 页 0 异常且默认 0 条 OOS 访问日志；勾选路径 0 异常 |
| 2019–2024 信号窗不再允许默认运行；默认窗口/界面选项需调整 | `research_policy.default_backtest_end=2023-12-31`；策略回测页默认安全选项（2019–2023 信号→2024-02 持有 / 2024-01..2024-10）；2019–2024 全样本仅在授权勾选后出现 | `config/research_policy.json`；`app.py`；`tests/test_governance.py::test_backtest_2019_2024_is_blocked_because_holding_crosses_lock` |
| HAC 滞后配置 4 与实现 3 冲突 | 配置改为 `newey_west_lag_rule=floor(4*(n/100)^(2/9))` + override + 说明；界面/文档/历史红队报告加更正说明 | `config/market_rules.json::statistics`；`app.py`；`docs/statistical_audit.md`；`docs/factor_audit.md` |
| G4 缺 tick size、部分规则未生效 | 配置新增 `tick_size_rules`（modeled=false）；`trading_days_per_year` 接入回测年化/波动/IR；`limit_up_tolerance_abs` 接入回测与总览涨跌停统计；默认值/版本写入 schema | `config/market_rules.json`；`backtest.py`；`app.py::LIMIT_UP_TOL`；schema 测试 |
| 配置无内容哈希、缓存按路径、effective date 未记录 | 加载器计算 `config_hash`（sha256 规范 JSON）并写入审计 identity 与 trial registry；缓存键 `(path, mtime_ns, size)`；`review` 元数据记录人工复核状态 | `rules.py`；`identity.rules_config_hash/policy_config_hash`；`tests/test_governance.py::test_config_hash_changes_when_file_changes` |
| DSR 试验池混入旧日志/重复计数、随运行顺序膨胀 | per-run DSR 只用 trial registry 已完成**去重配置**池，排除当前配置的重复项；旧月度日志仅单独报告不入池；预注册 DSR 固定 N=7 仍为头条；新增每日 round 上限 60 | `registry.py::prior_trial_sharpes`、`check_search_budget`；`tests/test_governance.py::test_daily_round_budget_caps_exploratory_runs` |
| 人类门禁只管 launch；required_scopes 未执行；审批可由任意代码写 | `launch_status` 现在要求：策略 `approved_live` 记录 + 覆盖全部 `required_scopes` 的人工记录 + market_rules 与 research_policy 均 `HUMAN_REVIEWED`；当前全为 PENDING，故仍 research-only；文档声明本地无法阻止代码调用 `record_human_approval`（程序性约束） | `registry.py::launch_status`；`config/*.json::review`；测试覆盖缺 scopes 与补齐后通过 |
| 子进程继承 ANTHROPIC_AUTH_TOKEN 等环境变量给第三方 skill | 新增 `sanitized_skill_env`：移除敏感前缀/含 TOKEN/KEY/SECRET/AUTH 等的环境变量后再启动 skill 子进程 | `adversarial.py::sanitized_skill_env`；`tests/test_governance.py::test_skill_subprocess_env_strips_credentials` |
| 选择时用 `price_n.notna()` 含未来价格；benchmark `bfill()` 前视；lookahead 检查是常量 | 选择只用执行日信息，退出价缺失则报错并记录 `n_priced`；benchmark 去掉 bfill 并在缺失时失败；`score_rows_signal_date_only` 从数据计算；旧口径指标逐项不变 | `backtest.py`；复算 multifactor 2019–2024 年化 19.4552%/夏普 0.8822/回撤 -30.1818% 与 v0.3 一致 |
| trial params 缺策略权重；运行时版本字段可被调用方覆盖 | `params_resolved.weights` 入库并进入去重键；`record_trial` 在合并后强制覆写 app/git/data/rules/policy/config_hash 字段 | `backtest.py`；`registry.py::trial_config_key`、`record_trial` |
| 项目 Read deny 未覆盖 results/；Streamlit 未显式绑定本地地址 | `.claude/settings.json` 增加 `Read(./results/**)`；`.streamlit/config.toml` 增加 `address="127.0.0.1"` | `.claude/settings.json`；`.streamlit/config.toml` |

### 仍未解决的审计项（如实列出，不冒充完成）

- **印花税历史分段未启用**（`stamp_duty_schedule_applied=false`）：需人工决定是否切到 cost engine v2 并重算全部基线；见 §2。
- **OOS 全链路隔离不完整**：回测门禁按实现持有窗口阻断；但因子实验室/文本因子/预测模型直接读取完整面板（研究展示），未走统一数据访问层；本地同一用户始终可读文件（程序性+日志门禁，非 OS 级）。
- **人工审批可调用性**：`record_human_approval` 是普通函数，无法在本地 Python 层禁止代码调用；当前靠流程/审计日志与 review 状态；真正的 OS/多人权限需在部署层解决。
- **分析/预测阈值仍硬编码**：因子审计阈值（FDR 0.10/IC 0.02 等）、bootstrap 次数在 analysis/prediction 内部；未全部迁移到版本化配置。
- **策略预设权重仍在 `strategies.py`**（未独立 schema 版本化）；已把运行时的 weights 写入 trial params 与去重键，但策略库本身的版本化留给下一轮。
- **预测模型特征选择（6 vs 7）在同一历史上比较**；其“OOS”准确率诚实但特征集选择非严格样本外（v0.3 已披露）。
- **个人示例基金代码**（016452/007466）作为智能搜索示例出现在文档/测试/界面占位符（用户此前明确要求并同意开源发布）；不包含账户、持仓数量或交易记录。如需彻底移除需改测试 fixture 与全部教程示例。
- **历史 v0.3 文档/数字**保持原样并标注 legacy；未重算，避免“事后改数”。
