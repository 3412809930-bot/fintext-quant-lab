"""Prediction model tests (offline: use_live=False)."""
import numpy as np
import pandas as pd
from scipy.special import expit

from fintext_quant import prediction


def test_market_dataset_history_and_no_lookahead_columns():
    monthly, meta = prediction.build_market_dataset(use_live=False)
    assert len(monthly) > 220
    assert pd.Timestamp(monthly["date"].min()) <= pd.Timestamp("2007-01-31")
    feats = prediction.FEATURES
    labeled = monthly.dropna(subset=feats + ["y"])
    assert len(labeled) > 200
    # y is exactly the sign of next_ret.
    assert (labeled["y"] == (labeled["next_ret"] > 0).astype(float)).all()
    assert meta["latest_features"]["above200"] == meta["latest_features"]["above200"]  # not NaN


def test_model_outputs_calibration_and_coefficient_decomposition():
    mm = prediction.market_direction_model(use_live=False)
    assert mm["n_pred"] > 180
    assert 0.0 <= mm["accuracy"] <= 1.0
    assert 0.0 <= mm["auc"] <= 1.0
    assert np.isfinite(mm["brier"]) and np.isfinite(mm["brier_skill"])
    assert "majority_acc" in mm and "rule_acc" in mm
    # logit decomposition equals latest_logit, and sigmoid equals latest_prob
    coef = mm["coef_table"]
    assert abs(mm["intercept"] + coef["contribution"].sum() - mm["latest_logit"]) < 1e-9
    assert abs(float(expit(mm["latest_logit"])) - mm["latest_prob"]) < 1e-9
    cal = mm["calibration"]
    assert len(cal) > 0 and int(cal["months"].sum()) == mm["n_pred"]
    wb = mm["with_breadth"]
    assert wb["n_pred"] < mm["n_pred"]


def test_walk_forward_probabilities_in_range():
    mm = prediction.market_direction_model(use_live=False)
    wf = mm["walk_forward"]
    assert wf["prob"].between(0, 1).all()
    # The first warm-up months are not predicted.
    assert len(wf) == mm["n_pred"]
