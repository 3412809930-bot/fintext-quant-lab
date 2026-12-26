# AGENTS.md — FinText Quant Lab

## 每次会话读取顺序

1. `../../PLAN.md`（总计划）
2. `../../LEARNING-ROADMAP.md`（学习路线）
3. `task_plan.md` → `progress.md` → `findings.md`

## 项目硬约束

- **目标**：人大苏州智慧治理学院 025100 金融（金融科技与智慧治理）复试作品；平台为主、报告为验证层。
- **时间**：约 8h/周，16 周计划（2026-12-15 起，遇期末/春节顺延）。
- **回测内核**：RQAlpha 二次开发；不自研撮合引擎；保留 LICENSE 与 README 归属声明。
- **数据**：只使用公开披露数据（巨潮年报、baostock、akshare 新浪接口）；不转售原始 PDF/行情。
- **溯源**：任何数字/结论必须能追到代码、数据文件或来源；未验证的标 `[待核实]`，不得编造。
- **合规**：不荐股、不做投顾、不代客理财、不承诺收益、不接实盘；页面/报告写“仅供学习研究，不构成投资建议”。
- **代码要求**：每段代码必须能被负责人解释；测试（pytest）通过后才算完成。
- **git**：未经用户明确要求，不 commit / push。

## 常用工具

- `cninfo` MCP（年报）、`python-analysis` MCP、`excel` MCP
- `planning-with-files`（task_plan / findings / progress）
- `quant-design`、`quant-data-prep`、`quant-exploration`、`nature-figure`、`dataviz`
- `anti-defensive-writing`、`academic-humanizer`、`docx` / `pdf` / `pptx`
- `tally` MCP（需求验证，可选）

## 目录约定

- `src/fintext_quant/`：可导入代码；`scripts/`：一次性脚本；`tests/`：pytest。
- `data/raw/`、`data/interim/`、`data/processed/`：本地数据，不进 git（见 `.gitignore`）。
- `docs/`：架构、预注册、数据字典；图表登记表 `docs/REGISTRY.md`（S3 起）。
