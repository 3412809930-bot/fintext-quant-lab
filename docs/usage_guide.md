# 使用教程（FinText Quant Lab v0.4）

> 适用：Windows 11（桌面窗口）或任意 Python 3.11 环境（浏览器模式）。仅用于学习、教学与研究，**不构成投资建议，不荐股，不接实盘**。

## 1. 它是什么（先看这段，避免误期待）

一个本地运行的 **A 股量化研究与模拟交易终端**：

- **数据**：RQAlpha 日线/指数/涨跌停/停牌/复权（截至 2026-11-30）+ 2015–2023 年报文本与基本面研究面板 + 腾讯实时行情/搜索/指数补足 + 东方财富基金净值历史。
- **研究**：31 因子；RankIC、Newey-West HAC t、BH-FDR、Fama-MacBeth 增量回归、相关聚类、block bootstrap、因子审计。
- **回测**：月频 TopN 等权、次日收盘成交、沪深300**全收益**基准 H00300、成本/流动性/缺失因子三口径、成本敏感性与 bootstrap 置信区间。
- **预测**：2005–2026 长历史 6 因子滚动样本外 Logistic；公开系数/赔率比/log-odds 贡献、校准与基准；**如实显示没有稳定方向优势**。
- **搜索**：全 A 股 + 公募基金/ETF/LOF/指数；名称/代码/拼音与常见错别字容错；实时价/净值、基金历史净值图、自选；个股“四经理视角”。
- **对抗审查**：四位基金经理（郑希/张坤/武阳/金梓才）方法视角独立红队 + 中性裁判 + 自动证据包 + 归因/消融/安慰剂审计。
- **状态**：市场 as-of 状态、系统数据状态、模拟组合状态、实验日志（月度快照）、治理门禁与试验登记（v0.4）。
- **治理（v0.4）**：强制审计表、trial registry（含失败试验）、OOS 门禁（按实现持有窗口，2025+ 需授权+日志）、版本化市场规则/研究政策/预注册假设、DSR/PBO、安全静态检查、人工上线门禁（默认仅研究）。详见 `docs/governance.md`。

**必须记住的结论**：因子审计后核心候选 0；风格回归 α 不显著、风格匹配随机安慰剂不优于同风格随机——回测年化/超额只能叫**样本内上限估计**，不是可复制 alpha。详见 `docs/statistical_audit.md`、`docs/attribution_audit.md`、`docs/adversarial_review.md`。

---

## 2. 安装（从 GitHub 克隆）

### 2.1 环境要求

- Windows 11（桌面窗口依赖系统自带的 Microsoft Edge WebView2）或 macOS/Linux（可用浏览器模式）
- Python **3.11**（RQAlpha 6.5.1 要求 `numpy<2.0`）
- Git

```bash
git clone https://github.com/3412809930-bot/fintext-quant-lab.git
cd fintext-quant-lab

python -m venv .venv
# Windows PowerShell / cmd:
.venv\Scripts\python.exe -m pip install -r requirements.txt -c constraints.txt
# macOS/Linux:
# .venv/bin/python -m pip install -r requirements.txt -c constraints.txt
```

> 如果安装慢，可加国内镜像：`-i https://pypi.mirrors.ustc.edu.cn/simple`。遇到 `numpy<2.0` 解析失败，先确保 `constraints.txt` 里锁定了 `numpy==1.26.4` / `pyarrow==20.0.0`。

### 2.2 准备数据（仓库不附带大体量行情与研究面板）

1. **RQAlpha 数据包（必需）**
   - 按 RQAlpha 官方文档安装/下载 bundle，例如：
     ```bash
     .venv\Scripts\python.exe -m rqalpha download-bundle
     .venv\Scripts\python.exe -m rqalpha check-bundle
     ```
   - 如果下载源不可用，也可手动把 rqbundle 解压到 `C:/Users/<你>/.rqalpha/bundle`；确认 `stocks.h5`、`indexes.h5` 存在且数据日期覆盖研究区间（本项目验证版本：rqbundle_202612，截止 2026-11-30）。
   - **数据包不随仓库分发**，遵循 RQAlpha 官方条款。

2. **研究面板（AI/ESG/基本面，必需除非只做量价）**
   - 把 `analysis_panel_main9_verified_with_green_2015_2023.csv` 放到 `data/raw/`，或设置环境变量：
     ```powershell
     $env:FINTEXT_PANEL_SOURCE="D:/data/analysis_panel_main9_verified_with_green_2015_2023.csv"
     ```
   - 该数据不随仓库分发；没有它 `build_panel` 会明确报错并提示路径。只用纯量价功能时，仍需要先生成面板缓存（可先用空白结构或自备数据）。

3. **构建缓存**（约 5–15 秒；首次需要网络获取沪深300成分快照）：
   ```bash
   .venv/Scripts/python.exe scripts/build_cache.py
   .venv/Scripts/python.exe -c "import sys; sys.path.insert(0,'src'); from fintext_quant.factors import build_factor_panel; build_factor_panel()"
   ```
   生成 `data/cache/{prices_csi300,index_000300,index_000300_full,index_000300_tr,panel_csi300,factor_monthly}.parquet`。

4. **测试（可选但推荐）**
   ```bash
   .venv/Scripts/python.exe -m pytest -q
   ```
   预期 23 个测试全部通过（离线可跑；不依赖网络）。

### 2.3 启动

**桌面窗口（推荐，Windows）**

```bash
.venv\Scripts\python.exe desktop.py
```

或双击项目外层的 `打开量化桌面版.bat`（与 `fintext-quant-lab` 同级的 `金融` 文件夹中）。启动器会在空闲端口启动本地服务并在独立窗口（Edge WebView2）中打开；关闭窗口即停止本地服务。日志：`data/logs/desktop.log`、`data/logs/streamlit.log`。

**浏览器模式（跨平台）**

```bash
.venv/Scripts/python.exe -m streamlit run app.py --server.port 8501
```
打开 `http://localhost:8501`。

> 首次进入「因子实验室」「预测信号」「对抗审查」需要计算 5–10 秒，之后由 Streamlit 缓存；更换缓存或修改代码后请重启终端。

---

## 3. 使用教程（按页面）

### 3.1 总览（研究驾驶舱）
- 看沪深300指数、31 因子 IC 排行、默认多因子策略净值 vs 沪深300全收益、期末组合行业分布。
- KPI 旁标注「样本内上限（审计核心0）」——**不要只看年化**；先看风险与审计结论。

### 3.2 智能搜索（本次新增）
- 顶部/侧边栏搜索框输入：名称、6 位代码、拼音首字母，均支持常见错别字。
- 示例：
  - `长飞光纤` / `601869` / `cfgx`
  - `南方纳斯达克100` → `016452`（南方纳斯达克100指数(QDII)A）
  - `华泰博瑞中证红利地波动etf连接A`（错别字测试）→ 自动纠正到 `007466`（华泰柏瑞中证红利低波动ETF联接A）
  - `沪深300` → 指数 + 相关 ETF/LOF
- 结果详情：
  - **A 股**：实时价/涨跌/成交额/PE/市值 + 近 250 日线 + **四经理视角**（who-is-the-best-manager：季度前十大持仓 + 方法定位；非逐笔、非完整持仓、非投资建议）+ 加入自选。
  - **场外基金**：单位/累计净值、日涨跌、净值日期、近 180 个净值日走势（东方财富）；提示 T+1（QDII 更晚）。
  - **ETF/LOF/指数**：实时快照（指数历史请看总览或 RQAlpha 数据）。
- **我的自选**：保存在本地 `data/watchlist.json`（git 忽略）；示例：`016452`、`007466`（可在详情页添加/移除）。

### 3.3 行情中心 / 实时行情
- 行情中心：沪深300 成分股日线、K 线、MA20/60、成交量、20 日涨跌榜；个股 LIVE 条 5 秒刷新。
- 实时行情：300 只成分股快照、涨跌分布、涨停/跌停统计；腾讯公开接口，可能延迟/限频。

### 3.4 因子实验室
- 选择因子与区间（全样本 2019–2024（含已观察 2024）/ 样本内草案 2019–2023 / 2024（已观察污染，非干净 OOS））。
- 看平均 RankIC、NW t、FDR q、多空、五分组、相关性热力图、IPA 因子矩阵。
- **因子噪声审计**：2019–2024 下核心候选 **0**、观察 **7**、噪声/弱 **24**；有效独立因子约 13（名义 31）。
  - 非流动性两代理相关 0.876，只算一票；控制风格后增量 FM t 仅 1.02/0.40。
  - 小市值 FM t 4.66、价值 FM t 2.74，但原始 IC 的 FDR q 不显著；可能是样本内风格 + 幸存者偏差，不是稳定 alpha。
- 读法：`q_bh` 越小越值得关注，但必须结合增量 FM t、同号年份、经济逻辑；0 核心说明“31 个因子”是研究库，不是 31 个有效 alpha。

### 3.5 策略回测
- 选择策略预设（7 个，含「量价多因子（去重）」）、持仓数、区间、单边成本、20 日成交额下限、**缺失因子处理**（中性 0 默认 / 严格完整 / 旧权重重归一）。
- 指标：累计/年化、波动、夏普（rf=1.5%）、最大回撤、年化超额、IR、胜率、换手、成本敏感性、bootstrap 95%CI。
- 基准：沪深300**全收益** H00300（含分红），不是价格指数。
- 页面底部有归因/安慰剂提醒：量价多因子风格回归 α +2.5%（t=0.87）、匹配随机 30 只 P=0.68 → 不优于同风格随机。**只作为上限估计与研究演示**。
- **v0.4 治理**：
  - 每次回测自动生成**强制审计表**（展开「强制审计表」看身份/版本/数据/对齐/成本/样本/多重检验/尾部风险/治理），缺字段会在代码层直接 `AuditTableError`；
  - 每次回测（含失败/被拦截）写入本地 `results/trial_registry.jsonl`，页面显示试验 ID、试验池 n、DSR 与上线状态；
  - **OOS 按实现持有窗口判定**：门禁看首个 exec_date 至最后 next_exec_date，而非只看信号截止日。默认不勾选时只提供安全窗口（2019–2023 信号→持有至 2024-02；或 2024-01..2024-10 信号→持有至 2024-12）；2019–2024 全样本（持有至 2025-02）与 2025–2026 量价扩展都必须勾选「启用 2025–2026 准样本外区间」并记录 `results/oos_access_log.jsonl`；
  - 参数默认值来自 `config/market_rules.json`（成本/印花税/持仓数/流动性/缺失策略），版本显示在信息卡；
  - 上线状态固定为 `RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`（需要人工审批记录才可能改变）。
- 预注册多重检验结果（2019–2023，7 预设）：PBO=0.314；DSR(N=7) 非流动性 0.973 触发“挑战者复核”，量价去重 0.9499、量价 0.9364、多因子 0.8741 等（`docs/governance_audit.md`）。**被标记≠可上线**。
- 预设沿用 v0.2 的因子组合，尚未按 v0.3 审计重构；下一轮应先预注册再重构。

### 3.6 预测信号
- 长历史模型（2005–2026 指数全收益 + 腾讯行情补至最新交易日）给出上涨概率、当前特征和历史分位、训练标签截止日。
- 页面固定同屏展示：多数类基准、全猜涨/跌、规则基准、AUC 95%CI、Brier、Brier Skill、log loss、校准表；以及 6 因子主模型 vs 7 因子（加市场宽度，更差）对照。
- 「模型如何做决定」：标准化系数、赔率比、当前 z、对 log-odds 的贡献；截距 + Σ贡献 = logit → sigmoid = 概率。这是模型全部决策依据；不是因果模型。
- 最新 as-of 2026-12-25 概率 64.1% 只是统计外推；多数类 55.6%、AUC 0.515、Brier Skill -0.011。**不要单独引用 64.1%**。

### 3.7 对抗审查
- 红队评分 60/100（有条件通过）；显示四位经理的独立意见摘要 + 自动证据包（审查样本为回测末端 2026-09-30，不是实时持仓）。
- 完整报告：`docs/adversarial_review.md`（摘要 + 系统回应）、`docs/adversarial_review_full.md`（完整版）、`docs/adversarial_evidence.md`（自动证据）。
- 页面会随数据重算指标；可用 `scripts/adversarial_evidence.py --authorize-oos` 更新证据包（会读取并记录 2025–2026 准样本外访问；红队文字报告由多智能体重跑生成，不随页面自动更新）。
- 口径：经理持仓仅季度前十大、非逐笔；`who-is-the-best-manager` 为 PolyForm Noncommercial；不构成建议。

### 3.8 文本因子 / 模拟交易 / 系统状态 / 方法与数据
- **文本因子**：AI/数字化披露趋势、行业 Top、五分组、词表（面板截至 2023 年报；2024–2025 待 cninfo 更新）。线性 IC 弱，不代表无信息；尚未做事件研究。
- **模拟交易**：量价多因子历史仿真（2024-01-31→2026-09-30），不接券商、不产生真实委托。
- **系统状态**：4D“现在”——① 市场 as-of（2026-12-25 特征/概率）② 系统数据/版本/警告 ③ 模拟组合状态 ④ 实验日志；v0.4 新增 **⑤ 治理门禁 · 试验登记**（规则/政策版本、completed/failed/blocked 计数、最近 10 条试验、上线门禁）。重点看警告：幸存者偏差、2023 年报、日线缓存 2026-11-30、自研引擎等。
- **方法与数据**：完整口径、统计整改、**v0.4 治理硬门禁**、局限、为什么 AI 难预测股票、KANO/IPA、Skills/MCP、持续学习闭环。

---

## 4. 日常维护（持续学习闭环）

```bash
# 测试 + 静态检查 + 安全门禁
.venv/Scripts/python.exe -m pytest
.venv/Scripts/python.exe -m ruff check src scripts tests app.py desktop.py
.venv/Scripts/python.exe scripts/security_check.py

# 预注册多重检验审计（2019–2023 样本内；写入 trial registry）
.venv/Scripts/python.exe scripts/governance_audit.py

# 月度/数据更新后记录一份实验快照（追加 results/experiment_log.jsonl）
# 默认不读 2025+ 准样本外；要跑 price_trend 到 2026-09 必须加 --authorize-oos（记日志）
.venv/Scripts/python.exe scripts/monthly_review.py
.venv/Scripts/python.exe scripts/monthly_review.py --authorize-oos

# 重新生成红队自动证据（不重写文字报告；含准样本外，需 --authorize-oos）
.venv/Scripts/python.exe scripts/adversarial_evidence.py --authorize-oos

# 策略/回测改动后重新跑归因、消融、安慰剂（含准样本外，需 --authorize-oos）
.venv/Scripts/python.exe scripts/attribution_audit.py --authorize-oos
```

- 晋升新因子/新模型前，先看 `docs/continuous_learning.md` 的六条门槛；不要把“回测变好”当唯一标准。
- 数据/缓存更新后重启 Streamlit（清 `st.cache_data`）。

## 5. 常见问题

| 问题 | 处理 |
|---|---|
| `找不到原始面板` | 把研究面板放到 `data/raw/`，或设置 `FINTEXT_PANEL_SOURCE` 环境变量；见 2.2 |
| `bundle` 缺失 / 指数为空 | 按 RQAlpha 文档下载 rqbundle 到 `~/.rqalpha/bundle`；`python -m rqalpha check-bundle` |
| 页面显示旧数据 | 重启桌面窗口/Streamlit；`st.cache_data` 会缓存 parquet 读取结果 |
| 桌面窗口打不开 | 看 `data/logs/desktop.log` / `streamlit.log`；Windows 11 确认 WebView2 可用；或改用浏览器模式 |
| 搜索很慢/无结果 | smartbox 长名称会多次前缀尝试；确保网络可访问 `smartbox.gtimg.cn`；也可直接输 6 位代码 |
| 基金净值日期滞后 | 场外基金净值 T+1（QDII 可能再延后）；页面显示最近公布值，不是实时成交价 |
| 预测 64.1% 能信吗？ | 不能单独用：模型样本外准确率 54.2%，低于多数类基准 55.6%；64.1% 只是 2026-12-25 这一期的上涨概率外推，AUC 95%CI 含 0.5、Brier Skill 为负，不能当准确率引用 |
| 回测能用于实盘吗？ | 不能。幸存者偏差、自研引擎未模拟跌停卖不出/冲击成本/容量/整手/T+1/ST退市；只用于教学研究；上线状态默认 `RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`，需人工审批记录 |
| 为什么 2025–2026 回测被锁？ | v0.3 已看过 2019–2024（量价到 2026-09），2024 已污染；2025-01 起为准样本外，默认锁定。门禁按实现持有窗口判定（2019–2024 信号持有至 2025-02，也需授权）。界面在策略回测页勾选授权；脚本加 `--authorize-oos` 或设 `FINTEXT_OOS_UNLOCK=1`；访问写入 `results/oos_access_log.jsonl` |
| 审计表/试验记录在哪？ | 审计表：回测页展开「强制审计表」或 `docs/governance_audit.md`；试验：本地 `results/trial_registry.jsonl`（git 忽略）＋系统状态页 ⑤；规则：`docs/governance.md` |
| 为什么没有历史印花税分段？ | `config/market_rules.json` 已记录 2023-08-28 前 10bp/之后 5bp（财政部 2023 年第 39 号公告），但 v0.3 全部数字用平铺 5bp；为保持历史可比默认未切换，待人工决定并重算基线 |

## 6. 许可与数据合规

- 代码：MIT（`LICENSE`）；第三方数据/技能限制见 `NOTICE.md`。
- **不随仓库分发** RQAlpha 数据包、研究面板、原始行情/基金数据；`data/` 与 `results/` 被 git 忽略。
- `who-is-the-best-manager` 为 PolyForm Noncommercial 1.0.0，仅个人学习研究；商业化须移除/替换。
- 本项目不荐股、不做投顾、不承诺收益、不接实盘；所有页面与报告均不构成投资建议。
