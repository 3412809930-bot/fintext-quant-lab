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
