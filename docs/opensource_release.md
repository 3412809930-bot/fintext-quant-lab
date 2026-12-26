# 开源发布清单与发布说明（v0.3.0）

> 仓库：https://github.com/3412809930-bot/fintext-quant-lab （**已公开**，2026-12-26；Release v0.3.0）
> 发布定位：学习/教学/研究型量化终端（复试作品 / 作品集），**不是**实盘交易产品或投资建议服务。

## 1. 发布前检查清单

- [x] 仓库不含 `data/`、`results/`、`.venv/`、`.env`、密钥、原始行情/基金/研究面板数据（`.gitignore` 已覆盖）
- [x] 不含个人绝对路径（README / docs 已清理；`config.PANEL_SOURCE` 改为 `data/raw/` + `FINTEXT_PANEL_SOURCE` 环境变量）
- [x] 不随仓库分发 RQAlpha 数据包、AI/ESG 研究面板、`who-is-the-best-manager` skill
- [x] `LICENSE`（MIT）与 `NOTICE.md`（第三方组件/数据/技能许可与非商用限制）
- [x] `CONTRIBUTING.md`、`docs/usage_guide.md`、`docs/statistical_audit.md`、`docs/attribution_audit.md`、`docs/adversarial_review.md`
- [x] `requirements.txt` + `constraints.txt` + `requirements.lock.txt`（含 pywebview 6.2.1 等）
- [x] 测试：`pytest` 23 passed；Streamlit AppTest 12 页无异常；`desktop.py --smoke` 与桌面窗口启动通过
- [x] 关键数字与文档一致（回测默认缺失因子中性 0；31 因子审计核心 0；预测无稳定优势；归因/安慰剂）
- [x] git commit & push 到 `main`（干净 root commit `b48e359`；旧历史仅保留本地 `archive-private` 分支，不推送）
- [x] GitHub 仓库由 private 改为 public（2026-12-26）
- [x] 创建 GitHub Release `v0.3.0`：https://github.com/3412809930-bot/fintext-quant-lab/releases/tag/v0.3.0
- [x] 设置仓库 description / topics（8 个 topics；license 自动识别 MIT）

## 2. 仓库描述与 topics（建议）

- **Description（英文）**：`Local A-share quant research terminal: 31 factors, HAC/FDR/FM audit, total-return backtest, realtime quotes, stock/fund search, transparent prediction, four-manager adversarial review & desktop shell.`
- **Description（中文）**：`本地 A 股量化研究与模拟交易终端：31 因子统计审计、全收益回测、实时行情与股票/基金智能搜索、透明预测、四经理对抗审查、桌面窗口。仅供学习研究。`
- **Topics**：`quantitative-finance`, `a-share`, `factor-investing`, `backtesting`, `streamlit`, `python`, `fintech`, `nlp`, `esg`, `research-tool`, `education`, `rqalpha`

## 3. Release v0.3.0 说明（可直接贴 GitHub Release）

标题：**FinText Quant Lab v0.3.0 — honest quant research terminal**

正文：

- **统计整改**：因子前瞻收益与成交日对齐；Newey-West HAC、BH-FDR、Fama-MacBeth 增量检验、因子聚类/有效独立因子；全收益基准 H00300；1.5% 假设无风险利率；block bootstrap 置信区间；成本/流动性压力测试。
- **诚实结论**：2019–2024 因子审计核心候选 0、观察 7、噪声/弱 24；6 因子市场方向模型 2005–2026 样本外准确率 54.2% vs 多数类 55.6%，AUC 0.515（95%CI 0.44–0.59），Brier Skill −0.011。
- **红队 P0 修补**：策略预设改名为「量价多因子」并新增去重版；缺失因子默认中性 0（三口径可选）；基本面画像按字段披露覆盖率/缺失行业/年报年份；风格回归 α 不显著、匹配随机 30 只安慰剂 P=0.68；明确回测只是样本内上限估计。
- **交互功能**：12 页 Streamlit 终端；智能搜索（A股/公募基金/ETF/指数，名称/代码/拼音/错别字容错，实时价/净值/历史净值/自选）；四经理对抗审查与个股四经理视角（需可选安装 `who-is-the-best-manager`，非商用）；pywebview Windows 桌面窗口；系统状态 4D 与实验日志。
- **已知局限**：当前沪深300成分幸存者偏差、2023 年报文本/基本面截止、自研回测引擎未接 RQAlpha 撮合/未模拟跌停卖不出/冲击成本/容量、免费数据源无 SLA。
- **不构成投资建议**；详见 README、`docs/usage_guide.md`、`docs/statistical_audit.md`、`docs/adversarial_review.md`。

## 4. 发布后如何让别人跑起来

别人克隆后需要自备（仓库不附带）：
1. RQAlpha 6.5.1 数据包（bundle）；
2. 研究面板 CSV（或先只做量价 / 自行提供）；
3. 网络可访问腾讯/东财公开接口（仅实时/搜索功能需要）。

安装步骤见 `README.md` 与 `docs/usage_guide.md`；若缺少数据，`scripts/build_cache.py` / `build_panel` 会给出明确错误，不会伪造数据。

## 5. 发布命令（维护者参考）

```powershell
gh repo edit 3412809930-bot/fintext-quant-lab --visibility public --accept-visibility-change-consequences
gh repo edit 3412809930-bot/fintext-quant-lab --description "Local A-share quant research terminal: 31 factors, HAC/FDR/FM audit, total-return backtest, realtime quotes, stock/fund search, transparent prediction, four-manager adversarial review & desktop shell." --add-topic quantitative-finance --add-topic a-share --add-topic factor-investing --add-topic backtesting --add-topic streamlit --add-topic fintech --add-topic education
git tag v0.3.0
git push origin main --tags
gh release create v0.3.0 --title "FinText Quant Lab v0.3.0 — honest quant research terminal" --notes-file docs/release_notes_v0.3.0.md
```

> 注：`who-is-the-best-manager` 不在本仓库内；未安装时「对抗审查」页与搜索页四经理视角会自动降级为提示，不影响其他功能。若你要公开转载该 skill 的语料/数据，请先遵守其 PolyForm Noncommercial 条款。
