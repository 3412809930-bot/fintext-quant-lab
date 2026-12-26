# S0 验证报告 — RQAlpha 环境与数据包

- 状态：**完成**（2026-12-15 开始，2026-12-23 完成核对）
- 目的：确认 RQAlpha 6.5.1 能安装、跑通示例策略；确认免费 bundle 的日期范围与字段。

## 1. 环境

| 项 | 结果 |
|---|---|
| Python | 3.11.5（venv：`.venv/`，已 gitignore） |
| RQAlpha | 6.5.1（源码构建 wheel 成功） |
| 关键依赖 | numpy 1.26.4（RQAlpha 要求 `<2.0`）、pandas 3.0.6、matplotlib 3.11.2、statsmodels 0.15.0、h5py 3.16.0 |
| pytest | 9.2.0；`tests/test_smoke.py` → 2 passed |
| bundle 路径 | `~/.rqalpha/bundle` |
| bundle 版本 | `rqbundle_202612.tar.bz2`（下载 1.07GB；解压后 3.4GB） |
| 下载源 | `http://bundle.assets.ricequant.com/bundles_v4/rqbundle_202612.tar.bz2` |
| 检查结果 | `python -m rqalpha check-bundle` → **Bundle日线数据良好** |

## 2. 示例策略运行（烟测）

命令：

```bash
.venv/Scripts/python.exe -m rqalpha run \
  -f <本地 RQAlpha 示例目录>/examples/buy_and_hold.py \
  -s 2024-01-02 -e 2024-03-29 \
  -a stock 100000 -bm 000300.XSHG \
  --report results/s0_buy_and_hold_report.json \
  --output-file results/s0_buy_and_hold_result.pkl
```

结果（`results/s0_buy_and_hold_report.json/`）：

- 策略：`buy_and_hold`，标的 000001.XSHE（平安银行），单笔 BUY 10,800 股 @ 9.21，佣金 79.57 元
- 总权益：114,068.43（初始 100,000）；收益率 14.07%；最大回撤 6.12%；基准（沪深300）同期 3.10%；超额 10.64%
- 报告文件：`summary.xlsx`、`portfolio.csv`、`positions_weight.csv`、`stock_account.csv`、`stock_positions.csv`、`trades.csv`

> 仅用于证明“环境 + 数据 + 引擎能跑通”，**不是策略研究结果**，不可写进报告或简历当作业绩。

## 3. Bundle 内容与字段（实测）

| 文件 | 内容 | 备注 |
|---|---|---|
| `trading_dates.npy` | 5,586 个交易日：2005-01-04 → 2027-12-31 | 含未来日历；不是数据截止日 |
| `stocks.h5` | 5,542 只股票，每只一个 dataset | 字段：`datetime, open, close, high, low, prev_close, limit_up, limit_down, volume, total_turnover` |
| `indexes.h5` | 7,219 个指数，含 `000300.XSHG` | 指数字段：OHLC、prev_close、volume、total_turnover |
| `dividends.h5` | 分红 | 可用于复权/分红处理 |
| `ex_cum_factor.h5` / `split_factor.h5` | 除权/拆分因子 | 复权相关 |
| `suspended_days.h5` | 停牌日 | 回测/过滤 |
| `st_stock_days.h5` | ST 日 | 回测/过滤 |
| `instruments.pk` | 28,447 个标的（含 5,584 个 CS） | CS 字段含 `industry_code`、`industry_name`、`sector_code_name`、`listed_date`、`board_type`、`province`、`round_lot` |

**实际数据截止日：2026-11-30**（000001.XSHE、600519.XSHG、000300.XSHG 最后一行均为 20261130）。

**Bundle 不包含**：PE/PB、ROE、营收/利润、换手率、总市值等基本面字段 → 由 baostock / akshare 补齐（见 `docs/data_dictionary.md`）。

## 4. 对计划的影响

1. 样本期从「2019–2026-12」修正为 **2019-01-01–2026-11-30**（bundle 202612）；若要更新到 2026-12，可下月更新 bundle 或用 baostock 补。
2. 涨跌停价、停牌、ST、分红、复权因子都在 bundle 中 → 支持 S3/S4 的偏差审计。
3. 行业分类可从 `instruments.pk` 取（`industry_code` / `industry_name` / `sector_code_name`），S2 再与 baostock 行业对齐。
4. CLI 提供 `--stock-t1 / --no-stock-t1`（默认开启），S3 写测试核验 T+1 行为。

## 5. 复现命令

```bash
# 1. 安装（已做过；重装用）
.venv/Scripts/python.exe -m pip install "rqalpha==6.5.1" -c .venv/constraints.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 2. 下载数据包（1.07GB → 解压 3.4GB）
.venv/Scripts/python.exe -m rqalpha download-bundle --confirm

# 3. 检查
.venv/Scripts/python.exe -m rqalpha check-bundle

# 4. 运行示例
.venv/Scripts/python.exe -m rqalpha run -f <本地 RQAlpha 示例目录>/examples/buy_and_hold.py -s 2024-01-02 -e 2024-03-29 -a stock 100000 -bm 000300.XSHG --report results/s0_buy_and_hold_report.json

# 5. 测试
.venv/Scripts/python.exe -m pytest
```

## 6. 待办（S1 前）

- [ ] 安装剩余依赖：`pyarrow`、`duckdb`、`baostock`、`akshare`、`pymupdf`、`jieba`、`streamlit`、`plotly`
- [ ] 生成 `requirements.lock.txt`
- [ ] 用户确认后可 commit / push 到 GitHub


> 注：上游 `rqalpha examples` 生成的示例文件不随本仓库分发（许可归属原因）；可用 `.venv/Scripts/python.exe -m rqalpha examples` 在本地重新生成（会包含依赖 talib 的示例，按需安装/忽略）。
