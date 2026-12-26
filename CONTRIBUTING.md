# Contributing

Thanks for your interest! This is a personal learning / research project, but
issues and pull requests are welcome.

## Ground rules

1. **Honesty over hype**: do not add features that imply guaranteed returns,
   real trading or stock recommendations. Keep disclaimers and limitations.
2. **No data / secrets in commits**: `data/`, `results/`, `.venv/`, `.env`,
   broker keys and raw third-party data are git-ignored — keep them out.
3. **Point-in-time**: any new factor/data must use only information available
   at decision time; document publication/availability lag and sample coverage.
4. **Statistics**: report effect sizes, HAC/robust t-stats, FDR/multiple-testing
   awareness and cost/liquidity sensitivity; do not tune repeatedly on the same
   holdout.
5. **Commercial restrictions**: `who-is-the-best-manager` is PolyForm
   Noncommercial; third-party market data terms apply (see `NOTICE.md`).

## Development

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt -c constraints.txt
.venv/Scripts/python.exe -m pytest
.venv/Scripts/python.exe -m streamlit run app.py --server.port 8501
```

Useful checks before a PR:

```bash
.venv/Scripts/python.exe -m py_compile app.py src/fintext_quant/*.py scripts/*.py
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe scripts/attribution_audit.py   # if strategy/backtest changes
```

## Pull request checklist

- [ ] Tests added/updated (unit + Streamlit AppTest if UI changed)
- [ ] Docs updated (README / statistical_audit / data_sufficiency / attribution)
- [ ] No personal paths, API keys, or raw data files added
- [ ] Numbers in docs match freshly generated outputs
- [ ] If a new factor/model is proposed: economic rationale + point-in-time
      data + OOS/FDR/FM/cost evidence + adversarial review notes
