# 治理审计包（v0.4）：多重检验 / 过拟合审计（预注册）

> 本文件由 `scripts/governance_audit.py` 自动生成；每次预设回测均已写入本地 `results/trial_registry.jsonl`。
> **不是上线批准**：默认状态 `RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`；所有数字仍受幸存者偏差与未建模交易约束影响。

## 1. 预注册与口径

- 假设 ID：`H-2027-01-OVERFIT`（`既有 7 预设的多重检验/过拟合审计`）
- 假设：在 2019-01-31..2023-12-31 区间、规则默认成本（单边 10bp + 卖出印花税 5bp）与流动性下限 0 下，对 7 个既有策略预设运行月频回测：不存在任一预设同时满足 Deflated Sharpe 后验概率 DSR >= 0.95 且组合对称交叉验证 PBO < 0.50。
- 决策规则：若任一预设 DSR >= 0.95 且 PBO < 0.50，则拒绝 H0'（标记为需挑战者复核，不得上线）；否则维持 research_only_not_approved。无论结果如何，全部 7 个预设均写入 trial registry。
- 样本窗口（预注册信号窗）：2019-01-31 → 2023-12-31；实现持有窗口 2019-02-01 → 2024-02-01（末段持有落在 2024 legacy 已观察区，未越过 locked_after 2024-12-31）；Top N = 30 等权；月频调仓
- 规则版本：`cn-a-share-research-1.0.1`；政策版本：`research-policy-1.0.1`；应用版本：v0.4.0
- 数据版本：`sha256:291ca5356d6b8ec4`；代码：`5bc146d`（dirty=True）
- 成本与执行：单边成本 10.0bp（佣金+滑点合并假设）+ 卖出印花税 5.0bp；次日收盘成交；剔除停牌/涨停买入；未建模跌停/停牌卖不出、冲击成本、容量、整手、T+1 卖出约束
- 股票池：沪深300 current constituents (n=300)，快照 2026-12-24；**未处理幸存者偏差**
- 样本阶段：`legacy_observed_2024_contaminated`（信号窗 2019–2023，但实现持有至 2024-02-01 → 按实现持有窗口落入 2024 legacy 已观察区；未越过 locked_after 2024-12-31；v0.3 亦已看过 2019–2024，无干净历史 holdout）
- 试验记录：本次 7 个预设全部完成并入库；registry 累计 total=14，by_status={'completed': 14}；预算上限 20

## 2. 预注册结论（多重检验）

- **假设判定：`REJECTED_NULL_FLAGGED_FOR_CHALLENGER_REVIEW`**（触发预设：illiquidity）
- PBO（CSCV，S=8，组合数 70，策略数 7，月份 60）：**0.314**（状态：computed）
- DSR 口径：月收益、N=7 个预设、跨预设月 Sharpe 方差 0.00460；`sr0` = 零假设下期望最大 Sharpe（Bailey & López de Prado 2014）。
- 仍须注意：DSR/PBO 只校正“本次 7 个预设”的搜索；历史轮次中未入库的临时尝试无法计入，因此结果仍偏乐观；registry 自本次起完整记录。每行审计表的 `n_trials_total` 来自 trial registry 去重配置池（不含旧月度日志，避免重复计数），会随运行顺序增长；预注册 DSR 固定 N=7 见上表。

## 3. 策略汇总表（2019-01-31 → 2023-12-31，成本后）

| 预设 | 年化 | 年化超额 | 夏普 | 最大回撤 | 月换手 | 成本拖累 | 月VaR95 | 月CVaR95 | 偏度 | 超额峰度 | DSR(N=7) | DSR状态 | 月数 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `multifactor` 多因子增强 | 16.79% | 14.70% | 0.75 | -30.18% | 22.5% | 3.2% | -9.07% | -10.40% | 0.09 | 0.27 | 0.8741 | computed | 60 |
| `text_alpha` 文本增强 | 15.21% | 13.12% | 0.49 | -38.85% | 16.5% | 2.3% | -12.20% | -13.66% | 0.03 | -0.44 | 0.7452 | computed | 60 |
| `quality_value` 价值质量 | 11.12% | 9.03% | 0.58 | -21.05% | 16.6% | 2.3% | -5.55% | -8.87% | -0.02 | 0.18 | 0.7789 | computed | 60 |
| `illiquidity` 非流动性溢价 | 34.78% | 32.70% | 1.50 | -30.32% | 24.3% | 3.4% | -11.55% | -13.79% | -0.23 | 0.63 | 0.9727 | computed | 60 |
| `price_trend` 量价多因子 | 19.23% | 17.14% | 1.06 | -20.96% | 27.6% | 3.9% | -7.81% | -9.98% | 0.04 | 0.47 | 0.9364 | computed | 60 |
| `price_trend_dedup` 量价多因子（去重） | 18.99% | 16.90% | 1.08 | -16.98% | 28.1% | 4.0% | -7.06% | -9.41% | 0.18 | 1.11 | 0.9499 | computed | 60 |
| `all_factors` 全因子等权 | 11.15% | 9.06% | 0.64 | -16.59% | 34.6% | 4.9% | -5.90% | -8.75% | -0.20 | 1.44 | 0.8316 | computed | 60 |

## 4. Out-of-time 稳定性（前半段 vs 后半段）

| 预设 | 前半段区间 | 前半段年化 | 前半段夏普 | 前半段最大回撤 | 后半段区间 | 后半段年化 | 后半段夏普 | 后半段最大回撤 |
|---|---|---|---|---|---|---|---|---|
| `multifactor` | 2019-02-01 → 2021-07-01 | 39.77% | 1.52 | -10.49% | 2021-08-02 → 2024-01-02 | -3.51% | -0.26 | -20.79% |
| `text_alpha` | 2019-02-01 → 2021-07-01 | 47.33% | 1.44 | -15.09% | 2021-08-02 → 2024-01-02 | -10.84% | -0.38 | -30.90% |
| `quality_value` | 2019-02-01 → 2021-07-01 | 16.42% | 0.82 | -13.50% | 2021-08-02 → 2024-01-02 | 5.24% | 0.31 | -18.70% |
| `illiquidity` | 2019-02-01 → 2021-07-01 | 54.50% | 1.70 | -13.53% | 2021-08-02 → 2024-01-02 | 15.05% | 0.66 | -22.34% |
| `price_trend` | 2019-02-01 → 2021-07-01 | 21.77% | 0.97 | -10.39% | 2021-08-02 → 2024-01-02 | 15.25% | 0.92 | -15.99% |
| `price_trend_dedup` | 2019-02-01 → 2021-07-01 | 21.57% | 0.99 | -11.35% | 2021-08-02 → 2024-01-02 | 14.99% | 1.01 | -12.25% |
| `all_factors` | 2019-02-01 → 2021-07-01 | 14.42% | 0.78 | -12.86% | 2021-08-02 → 2024-01-02 | 7.15% | 0.55 | -10.97% |

> Walk-forward：预设权重固定、无样本内参数拟合循环，故未做参数再拟合式 walk-forward；以滚动 12 个月稳定性 + 前后半段 + PBO/DSR 代替，并在每份审计表中显式标注 `walk_forward.performed=false` 及原因。

## 5. 强制审计表（代表性：`multifactor`，完整字段）

| 类别 | 字段 | 值 |
|---|---|---|
| schema_version |  | 1.0.0 |
| identity | trial_id | f7d467c0f72f4189 |
| identity | preset | multifactor |
| identity | preset_label | 多因子增强 |
| identity | params | {"preset": "multifactor", "top_n": 30, "start": "2019-01-31", "end": "2023-12-31", "cost_bps": 10.0, "stamp_bps": 5.0, "capital": 1000000.0, "min_amount": 0.0, "risk_free_rate": 0.015, "missing": "zero"} |
| identity | app_version | 0.4.0 |
| identity | rules_version | cn-a-share-research-1.0.1 |
| identity | policy_version | research-policy-1.0.1 |
| identity | rules_config_hash | sha256:f33b0957173e6d67 |
| identity | policy_config_hash | sha256:6ae9159fa2845da9 |
| identity | git_commit | 5bc146d |
| identity | git_dirty | True |
| identity | data_version | sha256:291ca5356d6b8ec4 |
| identity | data_version_files | {"factor_panel": "1cbdda871dc4d491", "prices": "6dcd82febcdf1f26", "index_tr": "e78c834b659fc5fb", "universe": "0b2333d4c7a4bd83", "panel": "4cebd6a0ddb1a1a6"} |
| data | start | 2019-02-01 |
| data | end | 2024-02-01 |
| data | frequency | monthly rebalance; daily equity valuation |
| data | universe | 沪深300 current constituents (n=300) |
| data | universe_snapshot_date | 2026-12-24 |
| data | survivorship_handling | NOT handled: current CSI 300 constituents applied to the full history; survivorship bias present. |
| data | data_cutoffs | {"requested_start": "2019-01-31", "requested_end": "2023-12-31", "realized_start": "2019-02-01", "realized_end": "2024-02-01", "factor_panel_last_date": "2026-11-30", "factors_valid_fwd_last_date": "2026-09-30", "prices_last_date": "2026-11-30", "index_tr_last_date": "2026-11-30"} |
| alignment | signal_rule | month-end close (last available trading day in the factor panel) |
| alignment | execution_rule | next trading day close |
| alignment | execution_price | close |
| alignment | lookahead_checks | {"signal_before_exec": true, "exec_before_next_exec": true, "signal_dates_in_panel": true, "exec_dates_in_calendar": true, "next_exec_dates_in_calendar": true, "signal_dates_strictly_increasing": true, "forward_return_col_not_in_weights": true, "score_rows_signal_date_only": true} |
| alignment | lookahead_checks_passed | True |
| costs_execution | one_way_cost_bps | 10 |
| costs_execution | stamp_duty_bps_sell | 5 |
| costs_execution | slippage | commission + slippage combined; not separated in the engine (10.0bp one-way; not separated) |
| costs_execution | execution_assumptions | month-end close (last available trading day in the factor panel) -> next trading day close; equal-weight top-N; exclude_suspended_buy=True, exclude_limit_up_buy=True, exclude_limit_down_sell=False, exclude_suspended_sell=False; lot_size_modeled=False, t_plus_one_sell_constraint_modeled=False |
| costs_execution | avg_turnover | 0.225 |
| costs_execution | turnover_sum | 13.5 |
| costs_execution | capacity_estimate | {"method": "indicative only: 10% of 20-day ADV of the least-liquid holding in the period, one-way, one-day; market impact not modeled", "lowest_holding_adv20_cny": 9240339.85, "median_period_holding_adv20_cny": 399615985.26937497, "indicative_one_day_capacity_10pct_adv_cny": 924033.985} |
| costs_execution | limit_down_or_suspension_sell_modeled | False |
| sample_design | sample_stage | legacy_observed_2024_contaminated |
| sample_design | in_sample_end_preregistered | 2023-12-31 |
| sample_design | legacy_research_end | 2024-12-31 |
| sample_design | oos_start | 2025-01-01 |
| sample_design | clean_holdout_start | 2026-12-01 |
| sample_design | requested_start | 2019-01-31 |
| sample_design | requested_end | 2023-12-31 |
| sample_design | realized_start | 2019-02-01 |
| sample_design | realized_end | 2024-02-01 |
| sample_design | gate_uses_realized_holding_window | True |
| sample_design | oos_authorized | False |
| sample_design | oos_requires_authorization | False |
| sample_design | contamination_warning | v0.3 research already viewed data through 2024-12-31 (and price_trend through 2026-09): no historical window is a pristine holdout; only data on/after 2026-12-01 is a clean future holdout. Gate/classification use realized holding dates when available. |
| sample_design | walk_forward | {"performed": false, "reason": "Preset weights are fixed (no in-sample parameter fitting loop); rolling out-of-time stability is reported instead. PBO across variants is reported in scripts/governance_audit.py."} |
| sample_design | out_of_time_stability | {"window_months": 12, "n_windows": 49, "ann_return_min": -0.1586219827533003, "ann_return_median": 0.12554014857442142, "ann_return_max": 0.7339910663612308, "sharpe_min": -0.9475201178080302, "sharpe_median": 0.9425778140558542, "sharpe_max": 2.55726048922215} |
| sample_design | n_trials_total | 7 |
| sample_design | n_trials_source | trial registry completed unique configurations (deduped by preset/top_n/window/cost/stamp/min_amount/missing/data version); pre-v0.4 legacy monthly log excluded from per-run DSR (see pre-registered N=7 audit in docs/governance_audit.md); earlier unlogged ad-hoc variants remain a lower-bound caveat |
| sample_design | search_budget_max_trials | 20 |
| sample_design | multiple_testing | {"method": "Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014) when >=2 trials are available; PBO via combinatorial symmetric cross-validation (CSCV) across variants", "factor_screen": "Benjamini-Hochberg FDR on Newey-West HAC p-values + incremental Fama-MacBeth regression", "n_trials_total": 7, "n_trials_source": "trial registry completed unique configurations (deduped by preset/top_n/window/cost/stamp/min_amount/missing/data version); pre-v0.4 legacy monthly log excluded from per-run DSR (see pre-registered N=7 audit in docs/governance_audit.md); earlier unlogged ad-hoc variants remain a lower-bound caveat", "deflated_sharpe_prob": 0.8740940294497468, "dsr_status": "computed", "dsr_sr_period": 0.24411496468298366, "dsr_sr0_expected_max": 0.09404347656745339, "dsr_sr_variance": 0.004598812264465622, "pbo_status": "computed across strategy variants in scripts/governance_audit.py (not per single run)"} |
| performance | total_return | 1.112 |
| performance | ann_return | 0.167883 |
| performance | ann_vol | 0.203365 |
| performance | sharpe | 0.751766 |
| performance | sharpe_rf0 | 0.825525 |
| performance | max_drawdown | -0.301818 |
| performance | calmar | 0.556238 |
| performance | benchmark_total_return | 0.104685 |
| performance | benchmark_ann_return | 0.0208816 |
| performance | benchmark_index | H00300.INDX (沪深300全收益) |
| performance | excess_ann | 0.147001 |
| performance | tracking_error | 0.102406 |
| performance | information_ratio | 1.33671 |
| performance | monthly_win_rate | 0.666667 |
| performance | monthly_beat_rate | 0.716667 |
| performance | avg_turnover | 0.225 |
| performance | total_cost_drag | 0.031745 |
| performance | n_periods | 60 |
| performance | ann_ci_low | 0.00855574 |
| performance | ann_ci_high | 0.342832 |
| performance | sharpe_ci_low | 0.0536316 |
| performance | sharpe_ci_high | 1.48369 |
| performance | p_sharpe_le_0 | 0.0173333 |
| tail_risk | monthly_skew | 0.0900004 |
| tail_risk | monthly_excess_kurtosis | 0.269154 |
| tail_risk | monthly_worst | -0.10501 |
| tail_risk | monthly_best | 0.156663 |
| tail_risk | monthly_var_95 | -0.090673 |
| tail_risk | monthly_cvar_95 | -0.104001 |
| tail_risk | downside_deviation_ann | 0.117579 |
| tail_risk | sortino | 1.31993 |
| tail_risk | monthly_sharpe_period | 0.222734 |
| governance | launch_status | RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE |
| governance | human_approval_required | True |
| governance | strategy_approval_found | False |
| governance | core_logic_review_status | market_rules=PENDING_HUMAN_REVIEW; research_policy=PENDING_HUMAN_REVIEW |
| governance | human_approval_note | Code never self-approves launch; live status requires a human approval record for the strategy and HUMAN_REVIEWED status on market rules and research policy. |
| governance | limitations[1] | Survivorship bias: current CSI 300 constituents (2026-12 snapshot) are used for the full history; delisting returns and point-in-time constituents are not included. |
| governance | limitations[2] | Sell-side constraints: limit-down and suspension sell orders are assumed executable at close; not modeled. |
| governance | limitations[3] | Market impact is not modeled; capacity_estimate is an indicative ADV proxy only (a liquidity floor can be applied). |
| governance | limitations[4] | Lot size (100 shares), T+1 sell constraint, ST filter and board/ST price-limit inference are not modeled; bundle limit_up/limit_down values are used directly. |
| governance | limitations[5] | Stamp duty is a flat 5.0bp sell-side assumption (model cost_v1_flat); the historical 10bp pre-2023-08-28 schedule is not applied by default. |
| governance | limitations[6] | Vectorised monthly engine; no order book, partial fills or RQAlpha matching engine. |
| governance | limitations[7] | Fundamental/text factors use an annual-report panel through 2023 annual reports without point-in-time disclosure dates. |
| governance | limitations[8] | No pristine holdout exists: v0.3 research already observed data through 2024-12-31 (price-trend through 2026-09). |
| governance | unverified_items[1] | One-way 10bp commission+slippage is an assumed combined cost, not observed execution data. |
| governance | unverified_items[2] | Risk-free rate 1.5% is an assumption used only for Sharpe/excess conventions. |
| governance | unverified_items[3] | Bundle limit_up/limit_down values are trusted as provided and were not re-verified against exchange notices in this run. |
| governance | unverified_items[4] | The 10% ADV capacity proxy is indicative only and has not been validated against real fills. |
| governance | unverified_items[5] | The OOS gate is procedural/logged on a local machine, not OS-level access control. |
| governance | unverified_items[6] | No human live-trading approval exists; launch status stays research-only by default. |

## 6. 其余预设审计表（摘录核心字段）

| 预设 | 试验ID | 数据版本 | 对齐检查 | 样本阶段 | n_trials_total | DSR(审计内) | 容量代理(10% ADV, 元) | 上市状态 |
|---|---|---|---|---|---|---|---|---|
| `multifactor` | f7d467c0f72f4189 | sha256:291ca5356d6b8ec4 | PASS | legacy_observed_2024_contaminated | 7 | 0.8740940294497468 | 924033.985 | RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE |
| `text_alpha` | b438bed8cdb9461f | sha256:291ca5356d6b8ec4 | PASS | legacy_observed_2024_contaminated | 7 | 0.7452345650537289 | 944354.29 | RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE |
| `quality_value` | dd5ecc5a0b6a4a36 | sha256:291ca5356d6b8ec4 | PASS | legacy_observed_2024_contaminated | 7 | 0.7789368922516464 | 944354.29 | RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE |
| `illiquidity` | a6524e94c48440dd | sha256:291ca5356d6b8ec4 | PASS | legacy_observed_2024_contaminated | 7 | 0.9727087195503504 | 688070.23 | RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE |
| `price_trend` | da70498f71e241f4 | sha256:291ca5356d6b8ec4 | PASS | legacy_observed_2024_contaminated | 7 | 0.9363693230225731 | 688826.2200000001 | RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE |
| `price_trend_dedup` | 986df14849f44c13 | sha256:291ca5356d6b8ec4 | PASS | legacy_observed_2024_contaminated | 7 | 0.949910712302304 | 688826.2200000001 | RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE |
| `all_factors` | 1e7b2a4149ef4c9c | sha256:291ca5356d6b8ec4 | PASS | legacy_observed_2024_contaminated | 7 | 0.8315913741688986 | 944354.29 | RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE |

## 7. 局限与未验证项

- **局限**：Survivorship bias: current CSI 300 constituents (2026-12 snapshot) are used for the full history; delisting returns and point-in-time constituents are not included.
- **局限**：Sell-side constraints: limit-down and suspension sell orders are assumed executable at close; not modeled.
- **局限**：Market impact is not modeled; capacity_estimate is an indicative ADV proxy only (a liquidity floor can be applied).
- **局限**：Lot size (100 shares), T+1 sell constraint, ST filter and board/ST price-limit inference are not modeled; bundle limit_up/limit_down values are used directly.
- **局限**：Stamp duty is a flat 5.0bp sell-side assumption (model cost_v1_flat); the historical 10bp pre-2023-08-28 schedule is not applied by default.
- **局限**：Vectorised monthly engine; no order book, partial fills or RQAlpha matching engine.
- **局限**：Fundamental/text factors use an annual-report panel through 2023 annual reports without point-in-time disclosure dates.
- **局限**：No pristine holdout exists: v0.3 research already observed data through 2024-12-31 (price-trend through 2026-09).

- **未验证**：One-way 10bp commission+slippage is an assumed combined cost, not observed execution data.
- **未验证**：Risk-free rate 1.5% is an assumption used only for Sharpe/excess conventions.
- **未验证**：Bundle limit_up/limit_down values are trusted as provided and were not re-verified against exchange notices in this run.
- **未验证**：The 10% ADV capacity proxy is indicative only and has not been validated against real fills.
- **未验证**：The OOS gate is procedural/logged on a local machine, not OS-level access control.
- **未验证**：No human live-trading approval exists; launch status stays research-only by default.

## 8. 复现

```bash
.venv/Scripts/python.exe scripts/governance_audit.py
```

> 生成时间（本机）：2027-01-01 20:31:52；registry：`results/trial_registry.jsonl`（本地、不进 git）；JSON：`results/governance_audit.json`。

---

> 生成后注：本文件由 2027-01-01 的运行自动生成（registry 当时累计 14 条：首次 7 条 + 审计修复后重跑 7 条）。随后 trial record 的 `params` 增加了 `weights` 字段并纳入去重键（旧 14 条无此字段）；数值、PBO、DSR 与结论不受影响。后续重新运行需受 `H-2027-01-OVERFIT` 的 20 次试验预算约束（已用 14 次），追加运行前需在 `config/hypotheses.json::change_log` 记录修订或登记新假设。
