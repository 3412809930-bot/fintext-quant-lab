# 数据字典 — FinText Quant Lab

> 状态：v0.3（2026-12-26）：补充实际缓存、字段口径与新增数据源；S2 年报重建（2024–2025）仍待做。

## 1. 既有资产（只读引用）

路径：`data/raw/`（可用环境变量 `FINTEXT_PANEL_SOURCE` 指向自己的研究面板；该数据不随仓库分发）

| 文件 | 内容 | 规模（实测） | 用途 |
|---|---|---|---|
| `ai-dict-yao-2024-73.json` | 姚加权（2024）AI 词典 73 词 | JSON 数组 | 文本因子 |
| `dt-dict-wufei-2021-76.json` | 吴非（2021）数字化转型词典 76 词 | JSON 数组（五维度） | 文本因子 |
| `analysis_panel_main9_verified_with_green_2015_2023.csv` | 2015–2023 主面板（ln_ai / ln_dt / ESG / 财务控制 / 绿色专利） | 30,331 行 × 109 列，4,625 家 | 扩展面板回归 / 对照 |
| `analysis_panel_filled_verified_2015_2023.csv` | 填补后全量面板 | 34,151 行 × 82 列，5,213 家 × 9 年 | 样本口径对照 |
| `firm_year_financials_2015_2023.csv` | 公司-年度财务面板 | 44,150 行 × 12 列，5,254 家 | 财务因子底表 |

## 2. 待建数据（S2）

### 2.1 `text_index_panel.parquet`（计划）

| 字段 | 说明 | 来源 |
|---|---|---|
| `stkcd` | 6 位股票代码 | CSI 300 成分 |
| `year` | 年报年度 | cninfo |
| `disclosure_date` | 实际披露日（从 adjUrl 路径解析） | cninfo |
| `ai_count` / `dt_count` | AI / DT 词频（去交集后） | 年报文本 + 词典 |
| `ai_text` / `dt_text` | `ln(1+count)` | 计算 |
| `word_total` | 年报总词数 | 年报文本 |
| `ai_intensity` | 长度控制后的披露强度 | 计算 |
| `industry` | 行业（证监会门类/大类） | baostock |
| `mktcap` | 总市值（close × outstanding_share） | baostock / akshare |
| `ret_1m` … `ret_12m` | 披露后收益 | baostock / RQAlpha |
| `size` `lev` `roa` `growth` `tobinq` | 控制变量（按 pubDate 对齐） | baostock / 既有面板 |

### 2.2 其他缓存（计划）

- `prices_daily.parquet`：日线 OHLCV、turn、pctChg、peTTM、pbMRQ（baostock / akshare 新浪）
- `fundamentals.parquet`：ROE、毛利率、净利率、营收/净利增速、资产负债率（含 pubDate）
- `index_members.parquet`：CSI 300 成分（当前快照；明示幸存者偏差）
- `trade_calendar.parquet`：交易日历（akshare 新浪）
- RQAlpha bundle：`~/.rqalpha/bundle/`（rqbundle_202612；S0 已验证）

### 2.3 RQAlpha bundle（S0 实测，2026-12-23）

- 数据截止：**2026-11-30**；`trading_dates.npy` 到 2027-12-31 仅日历。
- `stocks.h5`：5,542 只；字段 `datetime, open, close, high, low, prev_close, limit_up, limit_down, volume, total_turnover`。
- `indexes.h5`：7,219 个，含 `000300.XSHG`（沪深300）。
- `dividends.h5` / `ex_cum_factor.h5` / `split_factor.h5`：分红与复权。
- `suspended_days.h5` / `st_stock_days.h5`：停牌日 / ST 日。
- `instruments.pk`：28,447 个标的；CS 字段含 `industry_code`、`industry_name`、`sector_code_name`、`listed_date`、`board_type`、`province`、`round_lot`。
- **不含**：PE/PB、ROE、营收/利润、换手率、总市值等基本面字段 → 由 baostock / akshare 补。

## 3. 数据来源与合规

| 来源 | 用途 | 条款提醒 |
|---|---|---|
| 巨潮资讯（cninfo MCP） | 年报 PDF / 公告 | 公开披露；不转售原 PDF |
| baostock | 行情、估值、财务、行业 | 学术/研究使用 |
| akshare（新浪接口） | 指数、交易日历、成分 | akshare 文档写明不可商用 |
| RQAlpha bundle | 回测日线 / 交易规则 | 以 RQAlpha 官方说明为准 |

## 4. 数据质量检查清单（S2 必做）

- [ ] 年报份数 / 下载成功 / 抽取成功 / 扫描件比例 / 失败清单
- [ ] 披露日解析（adjUrl 路径）抽检 20 份
- [ ] 词频抽检 100 份人工核对
- [ ] 财务 pubDate 对齐检查（无前视）
- [ ] 缺失率、异常值、winsorize 前后对比
- [ ] 与既有面板的 ln_ai / ln_dt 相关性对照

## 5. v0.3 实际缓存与字段（2026-12-26）

### 5.1 文件

| 路径 | 内容 | 规模 / 截止 |
|---|---|---|
| `data/cache/prices_csi300.parquet` | 300 只当前沪深300成分日线（open/high/low/close/prev_close/limit_up/limit_down/volume/amount） | 644,402 行；2017-01-03 → 2026-11-30 |
| `data/cache/index_000300.parquet` | 沪深300价格指数（2017 起，供价格矩阵日历/总览） | 2017-01-03 → 2026-11-30 |
| `data/cache/index_000300_full.parquet` | 沪深300价格指数全历史 | 5,320 行；2005-01-04 → 2026-11-30 |
| `data/cache/index_000300_tr.parquet` | **沪深300全收益指数 H00300**（基准 & 预测） | 5,320 行；2005-01-04 → 2026-11-30 |
| `data/cache/panel_csi300.parquet` | 既有 AI/ESG/财务面板（沪深300 子集） | 2,193 行 × 24 列；289 家 × 2015–2023 |
| `data/cache/factor_monthly.parquet` | 月度因子面板 + `fwd_ret` | 28,500 行 × 36 列；95 个月；有效 `fwd_ret` 至 2026-09-30 |
| `data/watchlist.json` | 自选（运行时，默认 016452/007466） | 本地，非 git |
| `results/experiment_log.jsonl` | 每月审查快照 | 本地，非 git |

### 5.2 关键字段口径

- `factor_monthly.fwd_ret`：对信号日 `t`（月末交易日），令 `e` = 严格晚于 `t` 的首个交易日收盘（买入），`nxt` = 下一月末交易日，`e_next` = 严格晚于 `nxt` 的首个交易日收盘（卖出），`fwd_ret = TR[e_next]/TR[e] - 1`。与 `backtest.run_backtest` 的成交日完全对齐。
- `factor_monthly.text_ai_yoy` / `text_dt_yoy`：`ln_ai[t] - ln_ai[t-1]`，按 code 分组差分。
- 基本面/文本因子滞后：月份 `m` 的年份为 `y`，若 `m >= 5` 使用 `y-1` 年报；否则使用 `y-2` 年报（保守近似，未使用真实披露日）。
- `backtest.metrics.sharpe`：`(ann_return - risk_free_rate) / ann_vol`；`risk_free_rate = config.RISK_FREE_RATE = 1.5%`（假设值）；`sharpe_rf0` 为未扣 rf 对照。
- `backtest.metrics.benchmark_index`：`H00300.INDX (沪深300全收益)`；基准与策略同为含分红总收益。
- `backtest` 月度换手：`1 - overlap/base`，`base=max(prev_n, n_hold)`；首期只计单边成本。

### 5.3 新增外部数据源（按需/实时）

| 来源 | 接口 | 字段 | 用途 | 风险 |
|---|---|---|---|---|
| 腾讯 smartbox | `smartbox.gtimg.cn/s3/?v=2&q=...&t=all` | market/code/name/pinyin/category | 股票/基金/ETF/指数搜索 | 免费公开、无 SLA、需要前缀截断/纠错 |
| 腾讯行情 | `qt.gtimg.cn/q=...` | 股票：price/pct/open/high/low/volume/amount/turnover/pe/limit_up/limit_down/market_cap；基金：unit_nav/accum_nav/pct/date | 实时快照 + 基金净值 | 可能延迟/限频；基金净值 T+1（QDII 更晚） |
| 腾讯 K 线 | `web.ifzq.gtimg.cn/appstock/app/fqkline/get` | date/open/close/high/low/volume | 指数最新行情补足 as-of 状态 | 与 RQAlpha 存在日期/口径少量差异；按锚点换算并披露 |
| 东方财富基金净值 | `api.fund.eastmoney.com/f10/lsjz` | FSRQ/DWJZ/LJJZ/JZZZL | 基金历史净值图 | 每页 20 条需分页；公开接口，仅个人研究 |
| who-is-the-best-manager | 本地 skill 脚本 | 季度前十大持仓、方法、语料 | 对抗审查 / 四经理视角 | 非商用许可；季度快照、非完整持仓、非逐笔 |

### 5.4 仍需补充（S2 未完成项）

- `text_index_panel.parquet` 及其 `disclosure_date`、`word_total`、`ai_intensity`、`mktcap`；
- `index_members` 历史成分 + 退市收益；
- `fundamentals.parquet`（含 pubDate）替代当前年度面板的滞后近似；
- 行业 point-in-time 分类。
