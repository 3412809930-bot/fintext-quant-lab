# FinText Quant Lab v0.3.0 — honest quant research terminal

> 本地 A 股量化研究与模拟交易终端（学习/教学/复试作品）。**不构成投资建议，不荐股，不接实盘。**

## 亮点

- **统计整改**：因子前瞻收益与回测成交日对齐；Newey-West HAC、BH-FDR、Fama-MacBeth 增量检验、因子聚类/有效独立因子；沪深300全收益基准 H00300；1.5% 假设无风险利率；block bootstrap 置信区间；成本/流动性压力测试。
- **诚实结论**：2019–2024 因子审计核心候选 0、观察 7、噪声/弱 24；2005–2026 市场方向模型样本外 225 个月准确率 54.2% vs 多数类 55.6%，AUC 0.515（95%CI 0.44–0.59），Brier Skill −0.011。
- **红队 P0 修补**：策略预设更名「量价多因子」并新增去重版；缺失因子默认中性 0（严格完整/旧重归一可选）；基本面画像按字段披露覆盖率/缺失行业/年报年份；风格回归 α 不显著（+2.5%, t=0.87），匹配随机 30 只安慰剂 P=0.68；明确回测只是样本内上限估计。
- **交互功能**：12 页 Streamlit 终端；智能搜索（A股/公募基金/ETF/指数；名称/代码/拼音/错别字容错，实时价/净值/历史净值/自选）；四经理对抗审查与个股四经理视角（需可选安装 `who-is-the-best-manager`，非商用）；pywebview Windows 桌面窗口；系统状态 4D 与实验日志。
- **测试**：pytest 23 项；Streamlit AppTest 12 页无异常；`desktop.py --smoke` 通过。

## 已知局限

- 当前沪深300成分幸存者偏差；无历史时点成分/退市收益（P0 下一轮）。
- 文本/基本面截至 2023 年报；无真实披露日（P1 next round，cninfo）。
- 自研向量化月频引擎尚未接 RQAlpha 撮合；未建模跌停/停牌卖不出、冲击成本、容量（P0/P2 next round，见 `docs/rqalpha_decision.md`）。
- 免费数据源无 SLA；经理持仓仅季度前十大、非逐笔；`who-is-the-best-manager` 为非商用许可。

## 安装提醒

仓库**不附带** RQAlpha 数据包、研究面板 CSV 与行情缓存；请按 `README.md` / `docs/usage_guide.md` 自备。`data/`、`results/`、`.venv/`、`.env` 已被 git 忽略；生产/商业使用前请阅读 `NOTICE.md`。
