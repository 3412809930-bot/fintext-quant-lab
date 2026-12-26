"""Honest market-direction experiment with longer history and transparent decisions.

Design choices
- Index: CSI 300 total-return index H00300 from RQAlpha (2005-01-04 -> 2026-11-30).
  The latest trading days can be appended from Tencent's public index kline so
  the "current state" is not stale; the extension is scaled to the TR index at
  the last common date and disclosed in ``source``.
- Primary features (6): 20D/60D return, 20D/60D vol, distance to 200D MA,
  drawdown from 252D high.  A 7-feature variant adds cross-sectional breadth
  (% of stocks above MA20), which is only available after the stock cache starts
  (2017+) and is biased toward current CSI 300 constituents.
- Target: next calendar month's CSI 300 return > 0.
- Walk-forward: expanding-window logistic regression, 24-month warm-up; only
  information available at t is used.  No hyper-parameter tuning.
- We report proper scoring rules (Brier, log loss), calibration, confidence
  intervals, majority-class and transparent rule baselines, plus coefficient
  and log-odds contributions for the latest observation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    brier_score_loss,
    log_loss,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler

from . import data_store, realtime

FEATURES = ["ret20", "ret60", "vol20", "vol60", "above200", "dd"]
FEATURES_WITH_BREADTH = FEATURES + ["breadth"]
FEATURE_LABELS = {
    "ret20": "20 日动量",
    "ret60": "60 日动量",
    "vol20": "20 日波动",
    "vol60": "60 日波动",
    "above200": "偏离 200 日均线",
    "dd": "距 252 日高点",
    "breadth": "市场宽度（>MA20 占比）",
}
WARMUP_MONTHS = 24
INDEX_SYMBOL_TENCENT = "sh000300"


def _extended_tr_series(use_live: bool = True) -> tuple[pd.Series, str, bool, pd.Timestamp]:
    """Return (TR close series, source label, extended flag, bundle_end_date)."""
    tr = data_store.load_index_tr().sort_values("date")
    tr_s = pd.Series(tr["close"].to_numpy(dtype=float), index=pd.to_datetime(tr["date"]))
    tr_s = tr_s[~tr_s.index.duplicated(keep="last")].sort_index()
    bundle_end = tr_s.index.max()
    if not use_live:
        return tr_s, f"RQAlpha {data_store.config.INDEX_TR_SYMBOL}，截至 {bundle_end.date()}", False, bundle_end
    try:
        live = realtime.fetch_index_kline(INDEX_SYMBOL_TENCENT, days=420)
        live_full = live.set_index("date")["close"].astype(float).sort_index()
        if live_full.index.max() <= bundle_end:
            return tr_s, f"RQAlpha {data_store.config.INDEX_TR_SYMBOL}，截至 {bundle_end.date()}", False, bundle_end
        # Use the price index at the bundle's last date as anchor to extend the TR level.
        if bundle_end not in live_full.index or live_full.loc[bundle_end] <= 0:
            return tr_s, f"RQAlpha {data_store.config.INDEX_TR_SYMBOL}，截至 {bundle_end.date()}", False, bundle_end
        base_px = float(live_full.loc[bundle_end])
        tr_at_end = float(tr_s.loc[bundle_end])
        ext = live_full[live_full.index > bundle_end] / base_px * tr_at_end
        combined = pd.concat([tr_s, ext])
        combined = combined[~combined.index.duplicated(keep="last")].sort_index()
        src = (
            f"RQAlpha {data_store.config.INDEX_TR_SYMBOL} 至 {bundle_end.date()}；"
            f"腾讯行情 sh000300 补至 {combined.index.max().date()}"
        )
        return combined, src, True, bundle_end
    except Exception:
        return tr_s, f"RQAlpha {data_store.config.INDEX_TR_SYMBOL}，截至 {bundle_end.date()}", False, bundle_end


def _features_from_close(close: pd.Series) -> pd.DataFrame:
    ret = close.pct_change()
    out = pd.DataFrame(index=close.index)
    out["ret20"] = close / close.shift(20) - 1.0
    out["ret60"] = close / close.shift(60) - 1.0
    out["vol20"] = ret.rolling(20, min_periods=15).std() * np.sqrt(252.0)
    out["vol60"] = ret.rolling(60, min_periods=40).std() * np.sqrt(252.0)
    out["above200"] = close / close.rolling(200, min_periods=150).mean() - 1.0
    out["dd"] = close / close.rolling(252, min_periods=100).max() - 1.0
    return out


def _breadth_series() -> pd.Series:
    from .price_panel import load_price_matrices

    pm = load_price_matrices()
    ma20 = pm.close.rolling(20).mean()
    valid = ma20.notna() & pm.close.notna()
    with np.errstate(all="ignore"):
        above = ((pm.close > ma20) & valid).sum(axis=1)
        denom = valid.sum(axis=1).replace(0, np.nan)
        b = above / denom
    return b.dropna()


def build_market_dataset(use_live: bool = True) -> tuple[pd.DataFrame, dict]:
    """Monthly dataset + latest (possibly intra-month) feature row.

    Returns (monthly_df, meta).  ``monthly_df`` has date, features, breadth,
    next_ret and y; the latest row is stored in ``meta['latest_features']``.
    """
    close, source, extended, bundle_end = _extended_tr_series(use_live=use_live)
    daily = _features_from_close(close)
    # Month-end rows (only completed months; the last partial month is used for "now").
    s = pd.Series(daily.index, index=daily.index)
    me = s.groupby(s.index.to_period("M")).max()
    me = pd.to_datetime(me)
    me = me[(me >= "2006-01-31") & (me <= bundle_end)]
    me = pd.DatetimeIndex(sorted(set(me)))
    monthly = daily.reindex(me).copy()
    close_m = close.reindex(me)
    monthly["next_ret"] = close_m.shift(-1) / close_m - 1.0
    monthly["y"] = np.where(monthly["next_ret"].notna(), (monthly["next_ret"] > 0).astype(float), np.nan)
    monthly["date"] = monthly.index
    # Breadth is only available from the cached stock universe (2017+).
    b = _breadth_series()
    monthly["breadth"] = b.reindex(me)
    monthly = monthly.reset_index(drop=True)
    monthly = monthly[["date"] + FEATURES + ["breadth", "next_ret", "y"]]

    latest_date = close.index.max()
    # Latest row: if the latest date is after the last completed month-end, use it as "now".
    latest_date_ts = pd.Timestamp(latest_date)
    last_me = me.max() if len(me) else pd.NaT
    if pd.notna(last_me) and latest_date_ts > pd.Timestamp(last_me):
        latest_row = daily.loc[[latest_date_ts]].iloc[0]
        latest_feature_date = latest_date_ts
        latest_breadth = float(b.iloc[-1]) if len(b) else np.nan
        latest_breadth_date = pd.Timestamp(b.index.max()) if len(b) else pd.NaT
    else:
        latest_feature_date = pd.Timestamp(last_me)
        latest_row = daily.loc[latest_feature_date]
        latest_breadth = float(b.loc[last_me]) if last_me in b.index else np.nan
        latest_breadth_date = last_me

    # Training labels exist only for complete month-ends whose next month exists.
    labeled_me = monthly.dropna(subset=["next_ret"])
    train_end = pd.Timestamp(labeled_me["date"].max()) if len(labeled_me) else pd.NaT
    latest_features = {k: float(latest_row[k]) for k in FEATURES}
    latest_features["breadth"] = latest_breadth
    meta = {
        "source": source, "extended": extended, "bundle_end": bundle_end,
        "latest_date": pd.Timestamp(latest_feature_date),
        "latest_breadth_date": latest_breadth_date,
        "train_end": train_end,
        "data_start": pd.Timestamp(monthly["date"].min()) if len(monthly) else pd.NaT,
        "latest_features": latest_features,
        "n_monthly_rows": int(len(monthly)),
    }
    return monthly, meta


def _bootstrap_metric_ci(y, p, metric_fn, block: int = 6, n_boot: int = 600, seed: int = 42):
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    n = len(y)
    if n < 10:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    b = int(max(1, min(block, n)))
    nb = int(np.ceil(n / b))
    vals = []
    for _ in range(n_boot):
        starts = rng.integers(0, n, size=nb)
        idx = (starts[:, None] + np.arange(b)[None, :]) % n
        row = idx.reshape(-1)[:n]
        if len(np.unique(y[row])) < 2:
            continue
        try:
            vals.append(metric_fn(y[row], p[row]))
        except Exception:
            continue
    if not vals:
        return np.nan, np.nan
    vals = np.asarray(vals, dtype=float)
    return float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))


def _fit_full_model(labeled: pd.DataFrame, features: list[str]):
    scaler = StandardScaler().fit(labeled[features])
    model = LogisticRegression(C=1.0, max_iter=1000).fit(
        scaler.transform(labeled[features]), labeled["y"].astype(int)
    )
    return scaler, model


def _evaluate_walk_forward(monthly: pd.DataFrame, features: list[str], meta: dict) -> dict:
    data = monthly.dropna(subset=features).reset_index(drop=True)
    labeled = data.dropna(subset=["y"]).reset_index(drop=True)
    rows = []
    # Below the warm-up there is no model; evaluate from warm-up onward.
    for i in range(WARMUP_MONTHS, len(labeled)):
        train = labeled.iloc[:i]
        if train["y"].nunique() < 2:
            continue
        scaler = StandardScaler().fit(train[features])
        model = LogisticRegression(C=1.0, max_iter=1000).fit(
            scaler.transform(train[features]), train["y"].astype(int)
        )
        row = labeled.iloc[[i]]
        prob = float(model.predict_proba(scaler.transform(row[features]))[0, 1])
        train_majority = int(train["y"].mean() >= 0.5)
        rows.append({
            "date": row["date"].iloc[0], "prob": prob, "actual": int(row["y"].iloc[0]),
            "above200": float(row["above200"].iloc[0]),
            "train_majority": train_majority,
            "train_base_rate": float(train["y"].mean()),
        })
    wf = pd.DataFrame(rows)
    if len(wf) == 0:
        nan = float("nan")
        return {
            "walk_forward": wf, "n_pred": 0, "accuracy": nan, "accuracy_ci_low": nan,
            "accuracy_ci_high": nan, "balanced_accuracy": nan, "auc": nan,
            "auc_ci_low": nan, "auc_ci_high": nan, "brier": nan, "brier_base": nan,
            "brier_skill": nan, "log_loss": nan, "base_rate": nan, "always_up": nan,
            "always_down": nan, "majority_acc": nan, "rule_acc": nan,
            "calibration": pd.DataFrame(columns=["bin", "months", "pred_mean", "actual_rate"]),
            "features": features, "n_labeled": int(len(labeled)), "n_train": int(len(labeled)),
            "data_start": pd.NaT, "data_end": pd.NaT,
        }
    y = wf["actual"].to_numpy(dtype=int)
    p = wf["prob"].to_numpy(dtype=float)
    pred = (p > 0.5).astype(int)
    acc = float(accuracy_score(y, pred))
    bal_acc = float(balanced_accuracy_score(y, pred))
    auc = float(roc_auc_score(y, p)) if len(np.unique(y)) == 2 else np.nan
    brier = float(brier_score_loss(y, p))
    base_p = wf["train_base_rate"].to_numpy(dtype=float)
    brier_base = float(np.mean((y - base_p) ** 2))
    ll = float(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6), labels=[0, 1]))
    acc_lo, acc_hi = _bootstrap_metric_ci(y, p, lambda yy, pp: accuracy_score(yy, (pp > 0.5).astype(int)))
    auc_lo, auc_hi = _bootstrap_metric_ci(y, p, lambda yy, pp: roc_auc_score(yy, pp))

    base_rate = float(y.mean())
    always_up = float((y == 1).mean())
    always_down = float((y == 0).mean())
    majority_pred = wf["train_majority"].to_numpy(dtype=int)
    majority_acc = float(accuracy_score(y, majority_pred))
    rule_pred = (wf["above200"].to_numpy(dtype=float) > 0).astype(int)
    rule_acc = float(accuracy_score(y, rule_pred))

    cal = wf.copy()
    cal["bin"] = pd.cut(cal["prob"], bins=[0.0, 0.35, 0.45, 0.55, 0.65, 1.0], include_lowest=True)
    calibration = cal.groupby("bin", observed=True).agg(
        months=("actual", "size"), pred_mean=("prob", "mean"), actual_rate=("actual", "mean")
    ).reset_index()

    return {
        "walk_forward": wf,
        "n_pred": int(len(wf)),
        "accuracy": acc,
        "accuracy_ci_low": acc_lo,
        "accuracy_ci_high": acc_hi,
        "balanced_accuracy": bal_acc,
        "auc": auc,
        "auc_ci_low": auc_lo,
        "auc_ci_high": auc_hi,
        "brier": brier,
        "brier_base": brier_base,
        "brier_skill": (1.0 - brier / brier_base) if brier_base > 0 else np.nan,
        "log_loss": ll,
        "base_rate": base_rate,
        "always_up": always_up,
        "always_down": always_down,
        "majority_acc": majority_acc,
        "rule_acc": rule_acc,
        "calibration": calibration,
        "features": features,
        "n_labeled": int(len(labeled)),
        "n_train": int(len(labeled)),
        "data_start": pd.Timestamp(labeled["date"].min()) if len(labeled) else pd.NaT,
        "data_end": pd.Timestamp(labeled["date"].max()) if len(labeled) else pd.NaT,
    }


def _coefficient_table(labeled: pd.DataFrame, features: list[str], latest_features: dict) -> tuple[pd.DataFrame, float, float]:
    scaler, model = _fit_full_model(labeled, features)
    coef = model.coef_[0]
    intercept = float(model.intercept_[0])
    x_raw = np.array([latest_features[f] for f in features], dtype=float)
    z = (x_raw - scaler.mean_) / scaler.scale_
    contrib = coef * z
    logit = float(intercept + contrib.sum())
    rows = []
    for j, f in enumerate(features):
        rows.append({
            "feature": f,
            "label": FEATURE_LABELS.get(f, f),
            "coef": float(coef[j]),
            "odds_ratio": float(np.exp(coef[j])),
            "scaler_mean": float(scaler.mean_[j]),
            "scaler_scale": float(scaler.scale_[j]),
            "latest_value": float(x_raw[j]),
            "latest_z": float(z[j]),
            "contribution": float(contrib[j]),
        })
    tbl = pd.DataFrame(rows)
    return tbl, intercept, logit


def market_direction_model(use_live: bool = True) -> dict:
    monthly, meta = build_market_dataset(use_live=use_live)
    primary = _evaluate_walk_forward(monthly, FEATURES, meta)
    breadth = _evaluate_walk_forward(monthly, FEATURES_WITH_BREADTH, meta)

    labeled = monthly.dropna(subset=FEATURES + ["y"]).reset_index(drop=True)
    coef_table, intercept, latest_logit = _coefficient_table(labeled, FEATURES, meta["latest_features"])
    latest_prob = float(expit(latest_logit))

    # Percentile of each latest feature within the labelled history.
    feat_rows = []
    for f in FEATURES:
        hist = labeled[f].dropna()
        val = meta["latest_features"][f]
        pct = float((hist <= val).mean()) if len(hist) else np.nan
        feat_rows.append({
            "feature": f, "label": FEATURE_LABELS[f], "latest_value": val,
            "hist_pct": pct, "history_mean": float(hist.mean()) if len(hist) else np.nan,
        })
    feat_table = pd.DataFrame(feat_rows)

    result = dict(primary)
    result.update({
        "latest_date": meta["latest_date"],
        "latest_prob": latest_prob,
        "latest_logit": latest_logit,
        "intercept": intercept,
        "latest_features": meta["latest_features"],
        "feature_table": feat_table,
        "coef_table": coef_table,
        "train_end": meta["train_end"],
        "bundle_end": meta["bundle_end"],
        "source": meta["source"],
        "extended": meta["extended"],
        "latest_breadth_date": meta["latest_breadth_date"],
        "with_breadth": breadth,
    })
    return result
