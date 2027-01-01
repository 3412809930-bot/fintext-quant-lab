# FinText Quant Lab

> A 股量化研究与模拟交易终端 · 31 因子 × 统计审计 × 全收益回测 × 实时/智能搜索 × 预测透明化 × 四经理对抗审查 × 桌面窗口

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B.svg)](https://streamlit.io/)

**状态**：v0.4.0（2027-01-01）· 本地桌面应用（pywebview 窗口壳，复用 Streamlit 12 页终端）· 开源（MIT；第三方数据/技能见 [NOTICE.md](NOTICE.md)）· v0.4 新增治理/审计硬门禁（强制审计表、trial registry、OOS 门禁、DSR/PBO、安全静态检查、人工上线门禁）

> **性质**：学习/教学/研究型量化终端（考研复试作品 + 作品集），**不是实盘交易系统，不构成投资建议，不荐股，不承诺收益**。审计后核心候选因子 0 个；风格回归 α 不显著；回测年化/超额仅为**样本内上限估计**。v0.4 预注册多重检验（2019–2023 样本内 7 预设）：PBO=0.314；仅非流动性预设 DSR=0.973 触发“挑战者复核”标记（**不代表可上线**）；上线状态保持 `RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`。

![FinText Quant Lab 总览](docs/screenshots/01_overview.jpeg)

## 一句话

把数据、因子、回测、实时行情、智能搜索、预测、对抗审查放进一个**诚实、可解释、可复现**的本地量化研究终端：**数据 → 因子 → 审计 → 回测 → 预测 → 组合 → 对抗审查 → 状态/实验日志 → 报告 / 复试**。

## 目标与定位

- 考研复试作品：中国人民大学苏州校区 · 智慧治理学院 · 025100 金融（01 金融科技与智慧治理方向）
- 求职：量化研究 / 金融科技 / 数据分析实习
- 平台为主（60%），研究报告为“验证层”（25%），复试材料与输出（15%）
- 主线不是“宣称能预测/能赚钱”，而是**诚实、可解释、可复现的量化研究流程**：因子审计（HAC/FDR/FM）、全收益基准与成本/流动性压力测试、透明预测、风格归因与安慰剂、四位基金经理红队审查
- 年报文本因子（姚加权 2024 AI 73 词 / 吴非 2021 数字化转型 76 词）作为研究模块保留：线性 IC 弱、止于 2023 年报，需真实披露日事件研究后再评估，不当作“已证实的差异化 alpha”

## 本地终端功能（v0.3 · 12 页）

| 页面 | 内容 |
|---|---|
| 总览 | 指数、因子 IC 排行、默认多因子策略净值、最新组合、行业分布 |
| **智能搜索** | 全 A 股 / 公募基金 / ETF / LOF / 指数；名称、代码、拼音、常见错别字；实时价/净值、基金历史净值图、自选（本地 data/watchlist.json；示例 016452、007466）、个股“四经理视角” |
| 行情中心 | 沪深300 个股日线、K 线 + MA20/MA60 + 成交量、20 日涨跌榜；LIVE 实时行情条 |
| 实时行情 | 300 只成分股实时快照 · 每 5 秒刷新 · 腾讯公开行情 · 涨跌分布 |
| **因子实验室** | 31 因子（量价 12 / 基本面 9 / 治理 2 / ESG 4 / 文本 4）；IC、五分组、相关性、IPA 矩阵；**NW t + BH-FDR + 增量 FM + 聚类/有效因子数 + 因子噪声审计** |
| 策略回测 | 7 个预设（含**量价多因子（去重）**、全因子等权）；**全收益基准 H00300**；含成本；净值/回撤/热力图/分年度；**成本敏感性、流动性下限、bootstrap 置信区间、缺失因子三口径（默认中性 0）**；v0.4 **强制审计表**（缺字段直接失败）+ 试验登记 + DSR + OOS 勾选授权（2025+ 默认锁定） |
| **预测信号** | 2005–2026 长历史 6 因子 Logistic 滚动样本外；概率/校准/Brier/对数损失/多数类与规则基准；系数/赔率比/本次 log-odds 贡献；7 因子（宽度）对照；量价排序 Top20/最低 10 |
| **对抗审查** | 郑希/张坤/武阳/金梓才四位经理独立红队 + 裁判；自动证据包（换手/持有期/集中度/行业 HHI/业绩）；最新组合与方法论审查报告 |
| 文本因子 | AI / 数字化披露趋势、行业 Top、Top15 公司、五分组表现、词表 |
| 模拟交易 | 量价多因子策略模拟盘：净值、回撤、持仓、行业分布、最近调仓（历史仿真，非实盘） |
| **系统状态** | 4D“现在的状况”：① 市场 as-of 状态（最新交易日/特征/概率）② 系统数据/版本状态与警告 ③ 模拟组合状态 ④ 实验日志；v0.4 新增 ⑤ 治理门禁/试验登记（规则版本、registry 计数、最近试验、上线状态） |
| 方法与数据 | 数据来源、as-of 口径、统计整改、回测假设、局限、为什么 AI 难预测股票、KANO/IPA、Skills/MCP |

## 安装（从 GitHub 克隆）

> 完整步骤与常见问题见 [docs/usage_guide.md](docs/usage_guide.md)。仓库**不附带** RQAlpha 数据包、研究面板与行情缓存（见 [NOTICE.md](NOTICE.md)）。

```bash
git clone https://github.com/3412809930-bot/fintext-quant-lab.git
cd fintext-quant-lab
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt -c constraints.txt

# 1) 准备 RQAlpha bundle（示例；按官方文档下载并 check-bundle）
.venv/Scripts/python.exe -m rqalpha download-bundle
.venv/Scripts/python.exe -m rqalpha check-bundle

# 2) 准备研究面板（不随仓库分发）
#    放到 data/raw/analysis_panel_main9_verified_with_green_2015_2023.csv
#    或设置环境变量 FINTEXT_PANEL_SOURCE 指向你的 CSV

# 3) 建缓存 + 因子面板
.venv/Scripts/python.exe scripts/build_cache.py
.venv/Scripts/python.exe -c "import sys; sys.path.insert(0,'src'); from fintext_quant.factors import build_factor_panel; build_factor_panel()"
```

> 没有研究面板时，纯量价模块仍依赖面板缓存结构；可按 `docs/usage_guide.md` 自备数据或先只读代码/文档。缺少数据会明确报错，不会伪造。

## 快速开始

### 桌面应用（推荐，1A 桌面窗口）

双击项目外的 `打开量化桌面版.bat`（或直接运行 `.venv/Scripts/python.exe desktop.py`）。
启动器在本机空闲端口启动 Streamlit，等服务健康后在 pywebview 原生窗口（Edge WebView2）中打开；关闭窗口即停止本地服务。依赖 Windows 11 自带 WebView2；日志在 `data/logs/`。

### 浏览器模式 / 开发

```bash
cd fintext-quant-lab

# 1) 启动本地终端
.venv/Scripts/python.exe -m streamlit run app.py --server.port 8501

# 2) 测试（39 项，离线可跑）与静态检查
.venv/Scripts/python.exe -m pytest
.venv/Scripts/python.exe -m ruff check src scripts tests app.py desktop.py
.venv/Scripts/python.exe scripts/security_check.py

# 3) 预注册多重检验审计（2019–2023 样本内；写入 trial registry）
.venv/Scripts/python.exe scripts/governance_audit.py

# 4) 月度实验快照（默认不读 2025+；准样本外需显式 --authorize-oos 并记日志）
.venv/Scripts/python.exe scripts/monthly_review.py
.venv/Scripts/python.exe scripts/monthly_review.py --authorize-oos

# 5) 归因 / 消融 / 安慰剂审计与红队证据包（含 2025–2026 准样本外，需显式授权）
.venv/Scripts/python.exe scripts/attribution_audit.py --authorize-oos
.venv/Scripts/python.exe scripts/adversarial_evidence.py --authorize-oos
```

> 首次进入因子实验室/预测信号需计算（约 5–10 秒），之后由 Streamlit 缓存。
> 如果更换了数据缓存或修改了代码，重启终端（或桌面窗口）即可清除旧缓存。
> 旧的浏览器启动脚本 `打开量化平台.bat` 仍可用。

## 核心代码

```
app.py                       本地 Streamlit 终端（12 个页面）
desktop.py                   pywebview 桌面窗口壳（启动本地服务 + 退出清理）
assets/icon.ico|png          桌面/页面图标
src/fintext_quant/
├── data_store.py            CSI300 股票池 + RQAlpha 日线 + 全收益指数缓存 + 文本面板
├── price_panel.py           日线价格矩阵、含分红总收益指数
├── factors.py               31 因子库 + 月度因子面板（fwd_ret 与成交日对齐）
├── validation.py            Newey-West、BH-FDR、block bootstrap、因子聚类、Fama-MacBeth、DSR、PBO(CSCV)
├── analysis.py              IC / 五分组 / 相关性 / 噪声审计 / 有效因子数
├── rules.py                 治理配置加载 + JSON Schema 校验（market_rules/research_policy/hypotheses）
├── registry.py              代码/数据版本哈希、trial registry、OOS 门禁+访问日志、搜索预算、人工上线门禁
├── audit.py                 强制审计表校验、尾部风险与滚动稳定性、audit_to_frame
├── backtest.py              月度调仓回测（全收益基准、成本、流动性下限、缺失因子三口径、bootstrap CI、强制审计、DSR、trial 记录）
├── strategies.py            策略预设（含量价多因子去重版）
├── realtime.py              腾讯实时行情 / 指数 K 线补足
├── search.py                智能搜索（股票/基金/ETF/指数）、基金净值、自选
├── prediction.py            长历史市场方向模型 + 透明系数/校准/基准
├── adversarial.py           四经理红队证据包 + 搜索页四经理视角（调用本地 skill）
└── status.py                数据状态/新鲜度 + 实验日志
config/
├── universe_csi300.csv      沪深300 当前成分（快照 2026-12-24）
├── market_rules.json(+schema)      v1.0.0 市场规则/成本/执行/统计默认值
├── research_policy.json(+schema)   v1.0.0 样本窗口/OOS 门禁/搜索预算/多重检验/上线门禁
├── hypotheses.json(+schema)        预注册假设与 change_log
└── dictionaries/            AI / DT 词典与出处
scripts/build_cache.py       重建数据缓存
scripts/monthly_review.py    月度审查快照（追加 results/experiment_log.jsonl）
scripts/attribution_audit.py 风格归因 / 消融 / 匹配随机安慰剂 / 缺失因子敏感性
scripts/adversarial_evidence.py  重新生成红队自动证据包（需 --authorize-oos）
scripts/governance_audit.py  预注册多重检验审计包（DSR/PBO/前后半段 → docs/governance_audit.md）
scripts/security_check.py    安全/合规静态门禁（密钥/个人路径/核心模块网络 import/.gitignore）
tests/                       pytest：validation/search/prediction/backtest/governance/smoke（39 项）
docs/                        usage_guide / statistical_audit / attribution_audit / factor_audit /
                             data_sufficiency / continuous_learning / adversarial_review(_full) /
                             skills_integration / data_dictionary / architecture / opensource_release /
                             douyin_content_plan / rqalpha_decision / release_audit_v0.3 /
                             governance / governance_audit
learning/week01/             第 1 周 Python 练习 GUI + 自动检查器
```

## 数据与合规

- **行情/指数**：RQAlpha `rqbundle_202612`（数据截至 2026-11-30；5,542 只股票；沪深300 当前成分 300 只）；全收益基准 `H00300.INDX`。
- **实时行情**：腾讯公开接口 `qt.gtimg.cn`（5 秒轮询；可能延迟/限频）；智能搜索腾讯 `smartbox.gtimg.cn`；指数最新日线腾讯 `web.ifzq.gtimg.cn`；基金历史净值东方财富 `api.fund.eastmoney.com`。
- **文本/基本面**：既有 AI/ESG 研究面板（2015–2023 年报，289 家沪深300 公司）；2024–2025 年报待 cninfo 重建。
- **对抗审查**：`who-is-the-best-manager`（PolyForm Noncommercial）仅做研究学习辅助；季度前十大快照、非完整持仓、非逐笔；不构成投资建议；商业化须替换。
- 仅供学习研究，不构成投资建议；不荐股、不承诺收益、不接实盘。

## 关键局限（请务必阅读）

1. **幸存者偏差**：股票池为 2026-12 沪深300 当前成分，回溯 2019–2024 会系统性高估收益；所有年化/超额只能当**样本内上限估计**。
2. **因子审计结论降级**：按 NW t + BH-FDR + 增量 FM 后，**核心候选 0 个、观察 7 个、噪声/弱 24 个**；v0.2 的“核心候选 2 个（非流动性）”在控制规模/价值/动量/低波后不再成立。有效独立因子数 ≈ 13（名义 31 个）。
3. **回测收益≠选股 alpha（红队 P0 修补）**：`scripts/attribution_audit.py` 显示，量价多因子对 MKT+SMB+HML+MOM+LOWVOL+ILLIQ 的风格回归年化 α 仅 +2.5%（t=0.87，R²=0.88）；风格匹配随机 30 只的毛年化中位 24.1%，实际 23.2%（实际分位 31.8%，P=0.68）——**不优于同风格随机选股**。回测的超额主要是市场/小盘/低波/非流动性风格 + 当前成分偏差 + 样本内选择。
4. **预测没有稳定优势**：2005–2026 长历史 6 因子滚动样本外准确率 54.2% vs 多数类 55.6%；AUC 0.515（95%CI 0.44–0.59）；Brier Skill −0.01；7 因子（加宽度）更差（准确率 52.7%、AUC 0.44、Brier Skill −0.11）。最近 as-of 2026-12-25 的上涨概率 64.1% 只是统计外推，不是确定预测。
5. **数据边界**：文本/基本面截至 2023 年报，因子面板最后有效基本面截面 2025-04-30；之后仅量价因子；实际披露日未接入；**金融股缺 small_size 等字段**——量价多因子最新组合（中性 0）ROA 可得 30/30（均值 3.53%、中位 2.90%），四字段齐全 22/30（该子集 ROA 4.42% 不代表全组合）；按字段披露覆盖率与缺失行业。
6. **缺失因子与回测规则**：旧版“缺失因子跳过并再归一化”会把缺动量的新上市股票偏向剩余因子（001280 曾进前 10，157/2790 持仓月受影响）；v0.3 默认改为**中性 0**，并保留严格完整/旧口径对照；回测仍为自研月频引擎（未接 RQAlpha 撮合），未模拟跌停/停牌卖不出、冲击成本、容量、融券。下一轮已计划补 RQAlpha 适配器做交叉校验，见 [docs/rqalpha_decision.md](docs/rqalpha_decision.md)。
7. **免费数据源**：腾讯/东方财富接口可能延迟、限频或变更；基金净值为最近公布值（T+1，QDII 更晚）；who-is-the-best-manager 为非商用许可，仅用于研究学习。
8. **红队审查 60/100**：四位基金经理红队认为这是“统计诚实度较高、但风格暴露与叙事未闭环”的教学/研究终端；详细证据、评分与改进实验见 [docs/adversarial_review.md](docs/adversarial_review.md)。
9. **治理与样本外污染（v0.4）**：v0.3 已观察 2019–2024（量价到 2026-09），原预注册草案的“2024 样本外”已被污染；v0.4 将 2024 标为 legacy，2025–2026 为准样本外（默认锁定，需授权+日志），唯一干净 holdout 是 2026-12-01 之后。OOS 门禁按**实现持有窗口**（首个 exec_date 至最后 next_exec_date）判定：2019–2024 信号窗持有至 2025-02，因此也需授权；界面默认安全窗口为 2019–2023（持有至 2024-02）。印花税默认平铺 5bp（2023-08 前实际 10bp）未切换；整手/T+1 卖出/ST/tick size/冲击成本/容量未建模；OOS 门禁是本地程序化+日志门禁，不是 OS 级权限隔离；无人工上线批准（规则/政策 review 均为 PENDING_HUMAN_REVIEW）。详见 [docs/governance.md](docs/governance.md)。

## 文档索引

- [docs/statistical_audit.md](docs/statistical_audit.md) — 统计口径整改与剩余问题
- [docs/attribution_audit.md](docs/attribution_audit.md) — 风格归因、消融、匹配随机安慰剂、缺失因子政策与最新截面预览
- [docs/factor_audit.md](docs/factor_audit.md) — 因子噪声审计（2019–2024 新结果）
- [docs/data_sufficiency.md](docs/data_sufficiency.md) — 数据够用性审计 + “现在的状况”定义
- [docs/continuous_learning.md](docs/continuous_learning.md) — 持续学习闭环与挑战者晋升门槛
- [docs/skills_integration.md](docs/skills_integration.md) — Skills/MCP/REA/KANO/四经理定位
- [docs/adversarial_review.md](docs/adversarial_review.md) — 四经理红队审查摘要与系统回应（完整版 [adversarial_review_full.md](docs/adversarial_review_full.md)）
- [docs/adversarial_evidence.md](docs/adversarial_evidence.md) — 自动证据包
- [docs/release_audit_v0.3.md](docs/release_audit_v0.3.md) — 发布前全面验收报告
- [docs/governance.md](docs/governance.md) — v0.4 治理与审计硬门禁：规则映射、配置版本、审计表/试验库/OOS/DSR/PBO/安全/上线门禁、假设与回滚
- [docs/governance_audit.md](docs/governance_audit.md) — 预注册过拟合审计包（7 预设、PBO、DSR、前后半段、完整审计表）
- [docs/usage_guide.md](docs/usage_guide.md) — 使用教程（桌面版/浏览器/智能搜索/红队/数据更新）
- [docs/opensource_release.md](docs/opensource_release.md) — 开源发布清单与合规说明
- [docs/douyin_content_plan.md](docs/douyin_content_plan.md) — 抖音内容选题与脚本提纲
- [docs/rqalpha_decision.md](docs/rqalpha_decision.md) — RQAlpha 撮合现状、偏离原因与下一轮计划
- [docs/data_dictionary.md](docs/data_dictionary.md) — 字段与口径
- [docs/architecture.md](docs/architecture.md) — 架构
- [docs/preregistration.md](docs/preregistration.md) — 预注册（S1）
