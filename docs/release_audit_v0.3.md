# 发布前全面验收报告（v0.3.0，2026-12-26）

> 验收方式：**独立审计工作流**——3 位独立审计员（数字复核 / 代码正确性与前视偏差 / 功能·UI·文档·开源合规）+ 1 位中性发布门禁（Release Gate）；另加开发者自测（pytest、Streamlit AppTest、真实搜索、`desktop.py --smoke`）。审计员只读、独立跑代码与复算。

## 1. 独立门禁初始结论与处置

初始门禁结论：**FAIL（只差一轮集中小修；核心功能与架构未失败）**
- 唯一硬阻断（blocker）：`scripts/rqalpha_examples/` 18 个 RQAlpha/RiceQuant 上游示例文件被 git 跟踪且多数缺许可头 → **已删除该目录**；并在公开前用干净的 orphan/root 提交重建公开历史（旧历史保留本地分支 `archive-private`，不推送），避免旧提交里仍含上游示例。
- 5 项 must_fix 全部处理：
  1. **对外数字自洽**：ROA/画像旧值（29/30、21/30、3.55%、4.49%）→ 统一为 2026-09-30 审查样本实测 **ROA 30/30、均值 3.53%、中位 2.90%；四字段齐全 22/30、子集 ROA 4.42%**；文档、方法页、证据包、脚本注释一致。
  2. **64.1% 表述错误**：FAQ 改为“样本外准确率 54.2% 低于多数类 55.6%；64.1% 只是 as-of 2026-12-25 的上涨概率外推”。
  3. **搜索别名回归**：删除过宽别名「博瑞→柏瑞」，仅保留「华泰博瑞→华泰柏瑞」等；实测 `博瑞医药→688166`、`博瑞传播→600880`、错别字基金查询→`007466`。
  4. **缓存缺陷**：移除 `_extended_tr_series` 的永久 lru_cache（交由 app 层 600s TTL 刷新）；smartbox 改为 TTL 缓存且**不缓存失败/空结果**；基金历史移除无 TTL 缓存；新增失败不缓存回归测试。
  5. **发布材料/「已开源」声明**：补齐 `LICENSE`、`NOTICE.md`、`CONTRIBUTING.md`、`docs/usage_guide.md`、`docs/opensource_release.md`、`docs/douyin_content_plan.md`、`docs/release_notes_v0.3.0.md` 与本报告；完成 git 提交/推送、仓库公开、tag 与 Release（见 `docs/opensource_release.md`）。

## 2. 三位独立审计员的关键核验

### 2.1 数字复核审计（独立复算）
- `pytest`：23 项全部通过（审计时 21 项；修复后新增 2 项回归测试）。
- 因子审计 2019-01-31..2024-12-31：核心 0、观察 7、噪声/弱 24；有效独立因子 13.0005、相关簇 25；与 README / statistical_audit / factor_audit / adversarial_evidence 一致。
- 默认中性 0 下 7 预设指标全部复算一致：price_trend 23.26%/1.315/-20.96%/17.73%；price_trend_dedup 19.94%/1.166/-16.98%/14.40%；multifactor 19.46%/0.882/-30.18%/14.16%；text_alpha 22.95%/0.732/-38.85%/17.66%；quality_value 12.78%/0.672/-21.05%/7.49%；illiquidity 40.96%/1.691/-30.32%/35.66%；all_factors 13.80%/0.791/-16.59%/8.51%。
- 归因/消融/安慰剂：price_trend α 年化 +2.45%（t=0.865，p=0.387，R²=0.884）；dedup +4.78%（t=1.699）；multifactor +3.47%（t=1.095）；安慰剂实际 23.25% vs 随机中位 24.10%，分位 31.8%，P=0.682；缺失影响 157/2790 与 308/2160 全部一致。
- 预测：离线 225 月、准确率 54.22%、多数类 55.56%、AUC 0.5154（95%CI 0.44–0.59）、Brier Skill −0.0106；实时 as-of 2026-12-25、P(上涨)=64.1% 与文档一致。宽度对照修复后为 93 月、准确率 52.7%、AUC 0.441、Brier Skill −0.107（多数类 54.8%）。
- 审计发现的问题（ROA 旧值、1.03/0.72 舍入、001280 日期限定、区间口径）均已修复/注明。

### 2.2 代码正确性 / 前视偏差 / 安全审计
已修复的重要/次要项：
- 搜索别名误伤（见 must_fix 3）。
- `_extended_tr_series` 的 as-of 冻结、smartbox 失败永久缓存、基金历史无 TTL（见 must_fix 4）。
- `limit_up==0` 被当涨停 → 改为 `lim.gt(0) & ...`。
- `_breadth_series` 把未上市 NaN 计入分母 → 改为仅在有效样本上计算；更新披露与对照结果。
- 北交所 920 代码被 '9' 前缀截胡 → 920/4/8 优先映射 BJSE，并补单测。
- 预测/状态页缺 H00300 或样本不足时 fallback 键完整 + 页面 try/except 降级；`desktop.py` 启动异常已写日志并返回非零。
- 默认自选不再写死个人持仓：公开源码 `DEFAULT_WATCHLIST=[]`；本地 `data/watchlist.json`（git 忽略）保留示例 016452/007466；界面改为中性“本地自选”。
- `.gitignore` 新增 `.streamlit/secrets.toml`、`*.pem`、`*.p12`、`*.token`。
- 因子 `fwd_ret` 注释改为“仅时间窗对齐；未剔除入场不可交易（约 1.62%）”，并在审计文档披露。
仍保留（已文档化、非阻断）：
- 回测 `end` 语义为信号日（收益延至下一执行日约 +1 月）；已在 statistical_audit 注明，PERIODS 标签下一轮改为按收益月划分。
- 交易约束近似：未建模跌停/停牌卖不出、冲击成本/容量；换手近似；PIT 成分与退市收益缺失（P0/P2 下一轮）。
- 宽度仅 2017+ 可得、受当前成分影响。

### 2.3 功能 / UI / 文档 / 开源合规审计
- AppTest 12 页全部 0 异常；真实搜索 4 条（长飞光纤/错别字基金/016452/沪深300）全部命中且无异常；示例按钮、侧边栏搜索回归通过。
- `desktop.py --smoke` 2s 健康启动并清理，无残留进程；桌面窗口启动测试通过（Win32 窗口标题 `FinText Quant Lab`）。
- 修复：README 全部相对链接有效（含本报告与 release notes）；`usage_guide` 64.1% 表述；RQAlpha 示例许可阻断已删除；抖音脚本去掉写死价格/净值、加上“样本内回测/幸存者偏差/不构成投资建议”同屏字幕要求；个人路径/称谓清理。
- 许可：MIT（`LICENSE`）；`NOTICE.md` 列明不随仓库分发的数据、非商用 skill、第三方接口与词典；不包含 secrets/个人数据。

## 3. 开发者最终自测（2026-12-26）

| 检查 | 结果 |
|---|---|
| `python -m py_compile`（app + src + scripts + desktop） | 通过 |
| `pytest -q` | **23 passed** |
| Streamlit AppTest 12 页 | **12/12 OK，0 exception** |
| 搜索回归 | 长飞光纤→601869；博瑞医药→688166；博瑞传播→600880；华泰博瑞…→007466；016452；沪深300→000300 |
| `desktop.py --smoke` | server healthy → clean exit |
| 归因审计重跑 | α +2.5%/t=0.87/R²=0.88；安慰剂 P=0.68；与文档一致 |
| 证据包/实验日志重生成 | 一致（默认中性 0；ROA 30/30、四字段 22/30） |

## 4. 发布结论

- **原始门禁**：FAIL（1 blocker + 5 must_fix）。
- **修复后**：blocker 与 must_fix 均完成；关键 nit 已处理；剩余均为已披露的已知局限（P0 PIT、P1 cninfo、RQAlpha 下一轮、P2 成本模型）。**结论：满足“学习/教学/研究型开源发布 + 复试作品演示”标准**；不满足任何“实盘/可复制 alpha”宣称标准——README、方法页、红队报告均已明确不这样宣称。
- 发布状态（2026-12-26）：仓库已公开（PUBLIC），clean root commit `b48e359`，tag `v0.3.0`，Release 已创建：https://github.com/3412809930-bot/fintext-quant-lab/releases/tag/v0.3.0 。
- 复验命令：`.venv/Scripts/python.exe -m pytest -q`；`.venv/Scripts/python.exe scripts/attribution_audit.py`；`.venv/Scripts/python.exe desktop.py --smoke`；`AppTest` 全页面（见 `tests/` 与 `docs/attribution_audit.md`）。
