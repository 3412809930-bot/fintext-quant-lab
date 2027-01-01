# 架构 — FinText Quant Lab

> 状态：v0.4 治理层见文末（v0.3 架构在 §v0.3）；下文为 S0/S1 的原始设计蓝图（保留作对照，其中 OOS 2024–2026、RQAlpha 回测内核、configs/strategy_*.yaml 均已被 v0.3/v0.4 实际实现取代）。

## 总体数据流

```
                ┌──────────────────────────────────────────────────────┐
                │  数据层 Data                                         │
                │  cninfo 年报 PDF ──PyMuPDF──▶ 文本 ──词典词频──▶ 文本指数 │
                │  baostock 行情/估值/财务/行业 ──▶ 财务面板（pubDate 对齐） │
                │  akshare 新浪：指数 / 交易日历 / CSI300 成分            │
                │  RQAlpha bundle：日线 / 交易日 / 复权 / 停牌            │
                └───────────────────────┬──────────────────────────────┘
                                        ▼
                ┌──────────────────────────────────────────────────────┐
                │  因子层 Factors (pandas / numpy)                      │
                │  5 传统因子 + AI/DT 文本因子 → 中性化 → IC / 分组        │
                └───────────────────────┬──────────────────────────────┘
                                        ▼
                ┌──────────────────────────────────────────────────────┐
                │  回测层 Backtest (RQAlpha 6.x)                        │
                │  策略读取因子分数 → 调仓；T+1 / 涨跌停 / 停牌 / 成本      │
                │  样本内 2019–2023；样本外 2024–2026                     │
                └───────────────────────┬──────────────────────────────┘
                                        ▼
                ┌──────────────────────────────────────────────────────┐
                │  策略 / 模拟盘 Strategy & Paper                        │
                │  传统多因子 / 多因子 + 文本因子；每日盘后信号；SQLite 账本 │
                └───────────────────────┬──────────────────────────────┘
                                        ▼
                ┌──────────────────────────────────────────────────────┐
                │  展示层 Streamlit + Plotly；报告与复试材料（Markdown/DOCX/PDF）│
                └──────────────────────────────────────────────────────┘
```

## 模块边界

| 模块 | 自己写 / 复用 | 说明 |
|---|---|---|
| 数据接入 | 自己写（调用 cninfo/baostock/akshare） | 本地 parquet/DuckDB；数据卡与哈希 |
| 文本指数 | 自己写 | 73/76 词去 19 交集；ln(1+词频)；长度控制；披露日对齐 |
| 因子评价 | 自己写（pandas/numpy） | IC / RankIC / IR、五分组、换手、回撤、Calmar |
| 回测引擎 | **复用 RQAlpha** | A 股交易规则、账户、费用；版本锁定；README 署名 |
| 策略 | 自己写（RQAlpha 策略 API） | 读因子分数 CSV → `order_target_percent` |
| 模拟盘 | 自己写 | 每日信号 + SQLite 虚拟组合账本；不接实盘 |
| 前端 | 复用 Streamlit + Plotly | 5–6 页；页面元素可解释 |
| 报告 | 自己写 | 8–15 页；图表登记表 REGISTRY |

## 关键接口

- `data/processed/text_index_panel.parquet`：公司-年-文本指数（含披露日、行业、市值、控制变量）
- `data/processed/factor_scores.parquet`：日期-股票-因子分数
- `configs/strategy_*.yaml`：策略参数（调仓频率、选股数、因子权重、成本）
- `results/`：回测输出、绩效表、图表（部分进 git）
- `data/paper_trading.sqlite`：模拟盘账本

## 非目标

- 不接券商实盘，不做分钟级高频；不做全市场 3 万份年报；不做 LLM 全量打分（仅附录稳健性）。

## S0 已确认 / S1 待定

- [x] RQAlpha bundle：rqbundle_202612；数据截止 **2026-11-30**；含涨跌停价、停牌、ST、分红、复权、指数 000300.XSHG（详见 `docs/s0_verification.md`）。
- [ ] 财务数据采用 baostock 与 RQAlpha bundle 的对齐方式。
- [ ] 调仓频率：月频（默认）还是年频（文本因子更新频率）。

---

## v0.3 实际架构（2026-12-26 已实现）

```
数据层
  RQAlpha rqbundle_202612 ──▶ prices_csi300 / index_000300(_full/_tr H00300) / panel_csi300
  既有 AI/ESG 研究面板 ──▶ panel_csi300（289×2015–2023）
  腾讯智能搜索/实时行情/指数K线 ──▶ search.py / realtime.py
  东方财富公开基金净值 ──▶ search.fetch_fund_nav_history
        │
        ▼
研究层
  factors.py：31 因子月频面板；fwd_ret 与回测执行日对齐
  analysis.py + validation.py：RankIC、NW HAC t、BH-FDR、block bootstrap、FM 增量检验、聚类/有效因子数、噪声审计
  prediction.py：H00300 2005–2026 + 腾讯补足；6 因子滚动 Logistic；概率/校准/Brier/系数贡献
        │
        ▼
组合层
  backtest.py：月度 Top-N 等权；次日收盘成交；停牌/涨停买入过滤；流动性下限；
               成本 10bp+卖出印花5bp；全收益基准；bootstrap 置信区间；成本敏感性
  adversarial.py：量价多因子/多因子指标证据包；调用本地 who-is-the-best-manager（consult）做四经理视角
        │
        ▼
应用层
  app.py（Streamlit 12 页）＋ desktop.py（pywebview 原生窗口，1A）＋ assets/icon
  status.py：市场/系统/组合状态 + results/experiment_log.jsonl 实验日志
  scripts/monthly_review.py：月度快照与持续学习闭环
```

**与原始蓝图的已知偏差（如实记录）**

| 项目 | 原始计划 | 实际 v0.3 | 状态 |
|---|---|---|---|
| 回测内核 | RQAlpha 策略二次开发 | 自研向量化月频引擎（同用 RQAlpha 数据/规则口径） | 偏差已披露；未接 RQAlpha 撮合 |
| 因子库 | 5 传统 + 2 文本 | 31 因子（量价/基本面/治理/ESG/文本） | 超额完成；但 FDR/FM 后核心候选 0，需谨慎 |
| 文本面板 | cninfo 2100 份 2019–2025 | 既有面板 2015–2023，289 家 | 未完成（P0 待办） |
| 模拟盘 | SQLite 虚拟账本 + 每日信号 | 历史回测仿真（price_trend）+ 状态展示 | 账本/日更未完成 |
| 展示 | 5–6 页 Streamlit | 12 页 Streamlit + 桌面窗口 + 智能搜索 | 完成 |
| 报告 | 8–15 页 + 复试材料 | 文档体系（统计/数据/对抗/持续学习），正式报告待写 | 部分完成 |
| 基准 | 未指定 | 全收益 H00300 + 1.5% 假设 rf + bootstrap | 更严谨 |
| 股票池 | 当前 CSI300 | 当前 CSI300（2026-12 快照） | 幸存者偏差仍在 |


## v0.4 治理层（2027-01-01 加入）

```
config/market_rules.json + schema ─┐
config/research_policy.json + schema ─┼─▶ rules.py（加载 + JSON Schema 校验；fail-closed）
config/hypotheses.json + schema ───┘            │
                                                 ▼
                                  registry.py（代码/数据版本哈希、trial registry、OOS 门禁+访问日志、预算、人工上线门禁）
                                                 │
                    ┌────────────────────────────┴────────────────────────────┐
                    ▼                                                         ▼
   backtest.py：run_backtest 读取 rules 默认值                 audit.py：强制审计表校验 + 尾部风险 + 滚动稳定性
   - 返回前 build + validate audit（缺字段 → AuditTableError）
   - 每次调用（含失败/blocked）写 trial registry
   - 审计字段：identity/data/alignment/costs_execution/sample_design/performance/tail_risk/governance
   - DSR（validation.deflated_sharpe_ratio）+ 滚动稳定性；PBO 见 scripts/governance_audit.py
                    │
                    ▼
   scripts/governance_audit.py（预注册 H-2027-01-OVERFIT，7 预设 → docs/governance_audit.md）
   scripts/security_check.py（静态安全门禁：隐私/密钥/个人路径/核心模块无网络 import/.gitignore）
   app.py：策略回测页展示强制审计表 + OOS 勾选授权；系统状态页 ⑤ 治理门禁；方法页 v0.4 章节
   .claude/settings.json：对 data/watchlist.json、data/raw/**、.env 等设置 Read deny
```

依赖方向：`config → rules → registry → audit → backtest → scripts/app`；`validation` 独立（numpy/pandas/scipy）。本地运行产物（git 忽略）：`results/trial_registry.jsonl`、`results/oos_access_log.jsonl`、`results/human_approvals.jsonl`、`results/governance_audit.json`。详见 `docs/governance.md`。
