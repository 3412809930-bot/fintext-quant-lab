# Findings & Decisions

## Requirements

- 用户：四川大学金融学大二；考研目标 = 人大苏州 智慧治理学院 025100 金融（01 金融科技与智慧治理方向）
- 偏好：金融科技 / 量化平台为主线，论文/报告仅作验证层
- 约束：8h/周；零代码基础；有 GitHub；同意 16 周 + RQAlpha 二次开发
- 合规：不荐股 / 不投顾 / 不代客理财 / 不承诺收益 / 不接实盘；不转售数据

## Research Findings

- 2026 年人大苏州统考复试（第三方考情整理，官方以当年为准）：
  - 专业综合课 100 分 / 90 分钟 = 50 分金融学基础 + 50 分专业方向基础（金融风险管理 / 程序设计 二选一）
  - 外语笔试 50 分；面试 250 + 100
  - 2024/2025 统考无编程题；推免/夏令营为 C 语言 + 数据结构，机考支持 C/C++/Python（Python 仅基本库）
  - 2026 复试要求个人简历（一式 5 份、1 页 A4，据第三方整理）
- 初试科目（2026/2027 专业目录）：101 政治、204 英语二、396 经济类综合能力、431 金融学综合（不考数学三）
- 数据源实测（2026-12-15）：
  - cninfo MCP 可用；公告表格“时间”列显示异常，披露日从 adjUrl 路径解析
  - baostock 单股日线/财务/行业可用；全市场列表接口超时
  - akshare 新浪接口可用；东财股票接口 RemoteDisconnected；tushare 无 token
  - 既有资产：AI 词典 73 词、DT 词典 76 词、主面板 30,331 行 × 109 列（4,625 家，2015–2023，实测）
- 开源框架（2026-12 信息）：
  - RQAlpha 6.5.1（PyPI），A 股事件驱动回测；Apache-2.0（以仓库为准）；免费日线 bundle；2026 仍在更新
  - Qlib 0.9.7（微软，MIT）：AI 量化研究全流程；配置复杂、A 股数据需自备 → 第二阶段可选
  - Backtrader 维护停滞；backtesting.py AGPL-3.0；vectorbt 非 A 股原生
- S0 实测（2026-12-23）：
  - RQAlpha 6.5.1 可用；bundle 202612 解压 3.4GB（~/.rqalpha/bundle）
  - stocks.h5：5,542 只；字段 `datetime, open, close, high, low, prev_close, limit_up, limit_down, volume, total_turnover`
  - 数据截止 2026-11-30；trading_dates.npy 到 2027-12-31 仅是日历
  - 含 indexes（000300.XSHG）、dividends、ex_cum_factor、split_factor、suspended_days、st_stock_days
  - instruments.pk 含 `industry_code / industry_name / sector_code_name / listed_date / board_type / province`
  - Bundle 不含基本面（PE/PB/ROE/营收/利润/换手/市值）→ baostock 补
  - 示例 buy_and_hold 2024Q1 跑通：收益 14.07%，总权益 114,068.43（仅烟测）

## Technical Decisions

| Decision | Rationale |
|----------|-----------|
| 平台主线、报告为验证层 | 用户偏好金融科技；人大苏州方向为项目制、应用型 |
| 16 周而不是 12 周 | 零代码基础，前 3 周补 Python；避免烂尾 |
| RQAlpha 做回测内核，不自研撮合引擎 | 节省 3–4 周；A 股规则内置；零基础更现实 |
| 不自研全平台 / 不 fork 完整平台 | 依赖重、部署慢、代码不是自己的，复试难讲清 |
| 样本 CSI 300 × 2019–2025 年报 | 约 2,100 份，可控；明示幸存者偏差 |
| 行情样本期改为 2019-01-01–2026-11-30 | RQAlpha bundle 202612 实际数据截止 2026-11-30 |
| 报告与代码以“验证层”定位 | 防止被认为只有界面/玩具 |

## Issues Encountered

| Issue | Resolution |
|-------|------------|
| 官方复试方案网页抓取受限（JS/验证） | 采用多来源第三方考情交叉核对；标注以当年官方为准 |
| GitHub API 未认证限流 | 不影响本地开发；S0 只做本地 git init |
| `pip install rqalpha` 首次报 numpy<2.0 none | 先单独装 numpy==1.26.4，再用 constraints + 清华镜像安装成功 |

## v0.3 Findings（2026-12-26）

- RQAlpha bundle 的 `indexes.h5` 中 `H00300.INDX` 为沪深300全收益指数（2005-01-04→2026-11-30，5,320 行），与 `000300.XSHG` 同起点 982.79，长期年化约 9.1% vs 价格指数 7.0%；已用作回测基准与市场模型输入。
- 腾讯 smartbox 搜索覆盖 A 股/基金/ETF/LOF/指数/港美股；长基金全名会返回空（需前缀截断）；响应里的中文是 `\uXXXX` 转义，用 `json.loads` 解码；腾讯基金行情用 `jj` 前缀（`qt.gtimg.cn/q=jj016452`）；东财基金历史净值每页最多 20 条需分页。
- 搜索实测：长飞光纤 `sh601869`、南方纳斯达克100指数(QDII)A `jj016452`、华泰柏瑞中证红利低波动ETF联接A `jj007466`；用户常见错别字“华泰博瑞/地波动/连接”经归一+兜底可命中 007466。
- 2019–2024 因子审计（NW HAC + BH-FDR + FM 增量）：核心候选 0；观察 7（非流动性对高相关、5/20 日反转、小市值、年轻企业、估值）；噪声/弱 24；有效独立因子 ≈13.0；小市值 FM t=4.66、value FM t=2.74、非流动性 FM t 1.03/0.40。
- 预测模型长历史 2005–2026：6 因子样本外 225 月，准确率 54.2%（多数类 55.6%）、AUC 0.515（CI 0.44–0.59）、Brier Skill −0.011；7 因子（+广度）94 月，准确率 46.8%、AUC 0.424、Brier Skill −0.115；无稳定方向优势。
- 桌面壳：Tsinghua 镜像对 pywebview 6.2.1 返回 403，USTC 镜像安装成功（pywebview 6.2.1 + pythonnet 3.2.1）；`desktop.py` 健康检查 + EdgeChromium 窗口启动成功。
- 合规：who-is-the-best-manager 为 PolyForm Noncommercial，仅研究学习；季度前十大非逐笔。


## v0.4 Findings（2027-01-01，治理硬门禁）

- 规则→实现映射与回滚见 `docs/governance.md`；强制审计表 + trial registry + OOS 门禁 + 规则版本化使每次回测可追溯到数据 SHA-256、git commit、规则/政策版本与失败原因。
- v0.3 已实际查看 2019–2024（量价到 2026-09）：原草案“2024 样本外”已被污染；诚实修订为 2024=legacy、2025–2026=准样本外（锁定+授权日志）、2026-12-01+ 才是干净未来 holdout（`docs/preregistration.md §10`）。
- 预注册审计（2019–2023，7 预设，成本 10bp+5bp）：PBO=0.314；DSR(N=7) illiquidity=0.9727（≥0.95）、price_trend_dedup=0.9499、price_trend=0.9364、multifactor=0.8741、all_factors=0.8316、quality_value=0.7789、text_alpha=0.7452 → H-2027-01-OVERFIT 被拒绝，illiquidity 标“挑战者复核”，不宣布上线。前后半段分化明显（illiquidity 54.5%→15.1%；multifactor 39.8%→-3.5%）。
- 印花税历史：2023-08-28 起由 0.1% 减半为 0.05%（财政部/税务总局公告 2023 年第 39 号，gov.cn）；配置记录分段但默认仍平铺 5bp（v0.3 可比），是已知局限，启用需重算基线。
- 旧口径默认回测结果与 v0.3 完全一致（multifactor 2019–2024 年化 19.4552%、夏普 0.8822、最大回撤 -30.1818%），证明治理层未改变原算法。
- 既有 pyflakes 16 项已清理；ruff 配置为 E4/E7/E9/F；pytest 39 passed；security_check 通过。

## v0.4 二次审计修复（2027-01-01）

- OOS 门禁必须看实现持有窗口：2019–2024 信号持有至 2025-02-05；2019–2023 信号持有至 2024-02-01（仍在 2024 legacy 区）；要完全落在 2023 年内，信号需截至 2023-10-31。默认回测终值改为 2023-12-31，策略页默认安全窗。
- 配置内容哈希（sha256 规范 JSON）+ mtime/size 缓存：审计与 trial 均可追溯到确切的 rules/policy 内容；版本号 rules 1.0.1 / policy 1.0.1。
- DSR 去重池（含 weights 签名）在重跑后每行 n_trials_total=7，与预注册 N=7 一致；旧日志不再混入；每日 round 上限 60 生效。
- 去除选择阶段未来价格引用与 benchmark bfill 后，旧口径数字逐项一致（无隐性数值变化）。
- 仍未解决：印花税分段未启用、分析/预测阈值未全配置化、因子/预测面板读取未统一走 OOS 数据访问层、approval 函数无法在本地禁止代码调用——均写入 docs/governance.md §11。
