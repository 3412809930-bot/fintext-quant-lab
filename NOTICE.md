# NOTICE — Third-party components, data and scope

This repository is released under the **MIT License** (see `LICENSE`) for the
original code, docs and assets written for FinText Quant Lab. The MIT license
does **not** override third-party licenses, data terms, or the non-commercial
restrictions of the optional `who-is-the-best-manager` skill.

## Not bundled / not redistributed

| Item | Why not bundled | Terms / how to obtain |
|---|---|---|
| RQAlpha `rqbundle_202612` (~3.4GB data bundle) | Large; distributed separately by RiceQuant/RQAlpha | Install `rqalpha==6.5.1`, download the bundle per RQAlpha docs; RQAlpha is Apache-2.0 (check upstream). |
| Research panel (`analysis_panel_main9_verified_with_green_2015_2023.csv`, 2015–2023 AI/ESG/fundamentals) | Derived from licensed/public sources; not ours to redistribute | Put your own copy at `data/raw/` or set `FINTEXT_PANEL_SOURCE`; build with `scripts/build_cache.py`. |
| Any market data caches (`data/cache/*.parquet`) | Generated locally from the above sources; `data/` is git-ignored | Rebuild locally; do not resell raw data. |
| `who-is-the-best-manager` skill | Installed separately at `~/.claude/skills/`; **PolyForm Noncommercial 1.0.0** | Optional runtime dependency for the "对抗审查" page and four-manager view. If absent, those parts degrade gracefully. **Do not use it commercially; replace with your own research for commercial use.** |
| Tencent / Eastmoney public endpoints | Queried at runtime only (quotes, search, fund NAV history); no stored bulk data in repo | Public web endpoints, no SLA; for personal study/research only; may change/limit; do not redistribute raw responses or use for commercial redistribution. |
| akshare / CSI index constituent snapshot | Used to build `config/universe_csi300.csv` (300 current CSI 300 names/codes) | akshare documentation states non-commercial; verify terms before commercial use. |
| AI 73-word dictionary (姚加权等 2024) / DT 76-word dictionary (吴非等 2021) | Small word lists with source notes in `config/dictionaries/` for research reproducibility | Cite the original papers; check original terms before redistribution. |

## Scope and compliance

- For **learning, teaching and research** only. **Not investment advice**, no
  stock recommendations, no guaranteed returns, no real trading / broker
  integration.
- Backtests use current CSI 300 constituents and a vectorised monthly engine:
  **survivorship bias**, no limit-down/suspension sell modelling, no market
  impact/capacity model. All performance numbers are **in-sample upper-bound
  estimates**, not replicable alpha. See `docs/statistical_audit.md` and
  `docs/attribution_audit.md`.
- Fund/stock prices, NAVs, search suggestions come from third-party public
  endpoints and can be delayed, rate-limited or changed without notice.
- Do not commit `.env`, API keys, broker credentials or private data.

If you fork this project for commercial use: replace the non-commercial
`who-is-the-best-manager` dependency, replace/obtain licensed market data,
remove third-party endpoint scraping if not permitted, and keep the disclaimers
and limitations honest.
