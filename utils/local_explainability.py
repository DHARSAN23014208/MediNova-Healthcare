"""
MediNova Per-Patient Local Feature Attribution Engine
=====================================================
Computes genuine, model-faithful counterfactual local attributions for all
tabular diagnostic models (RandomForestClassifier, CalibratedClassifierCV,
XGBoost, LightGBM) using a single batched predict_proba() call.

For each biomarker with a defined healthy clinical interval, it measures the
exact shift in THIS patient's predicted positive-class probability when that
single feature is replaced with the midpoint of its healthy reference range:

    delta_i = P(y=1 | x) - P(y=1 | x_{-i}, x_i = healthy_midpoint_i)

Positive delta_i (+pp) means the observed value pushed risk UP for this patient.
Negative delta_i (-pp) means the observed value was PROTECTIVE (lowered risk).

Zero extra dependencies (NumPy + pandas only); never modifies model weights,
preprocessing, or clinical decision thresholds.
"""

import logging
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger("medinova.local_explain")


def compute_local_attributions(
    model: Any,
    feature_names: List[str],
    patient_vector: List[float],
    clinical_benchmarks: Dict[str, Dict[str, Any]],
) -> Optional[Dict[str, Dict[str, Any]]]:
    """
    Returns a mapping {feature_name: {local_delta_pp, direction, baseline_prob_pct, perturbed_prob_pct, reference_baseline}}
    or None if the model does not expose predict_proba().
    """
    if not hasattr(model, "predict_proba"):
        return None
    if not feature_names or len(feature_names) != len(patient_vector):
        return None

    try:
        cols = list(getattr(model, "feature_names_in_", feature_names))
        if len(cols) != len(feature_names):
            cols = list(feature_names)

        # Build perturbed batch: row 0 = actual patient, rows 1..k = single-feature healthy baseline
        rows: List[List[float]] = [list(patient_vector)]
        perturbed_meta: List[tuple] = []

        for idx, fname in enumerate(feature_names):
            spec = clinical_benchmarks.get(fname)
            if not spec or "optimal" not in spec:
                continue
            opt_min, opt_max = spec["optimal"]
            try:
                baseline_val = float(opt_min + opt_max) / 2.0
                obs_val = float(patient_vector[idx])
            except (TypeError, ValueError):
                continue
            if abs(obs_val - baseline_val) < 1e-6:
                perturbed_meta.append((fname, None, baseline_val))
                continue
            row_copy = list(patient_vector)
            row_copy[idx] = baseline_val
            rows.append(row_copy)
            perturbed_meta.append((fname, len(rows) - 1, baseline_val))

        X_batch = pd.DataFrame(rows, columns=cols)
        probs = model.predict_proba(X_batch)
        if probs is None or probs.ndim != 2 or probs.shape[1] < 2:
            return None

        patient_pos_prob = float(probs[0, 1])
        results: Dict[str, Dict[str, Any]] = {}

        for fname, row_idx, baseline_val in perturbed_meta:
            if row_idx is None:
                delta_pp = 0.0
                pert_prob = patient_pos_prob
            else:
                pert_prob = float(probs[row_idx, 1])
                delta_pp = round((patient_pos_prob - pert_prob) * 100.0, 1)

            if delta_pp >= 0.5:
                direction = "increases_risk"
            elif delta_pp <= -0.5:
                direction = "protective"
            else:
                direction = "neutral"

            results[fname] = {
                "local_delta_pp": delta_pp,
                "local_direction": direction,
                "baseline_prob_pct": round(patient_pos_prob * 100.0, 1),
                "perturbed_prob_pct": round(pert_prob * 100.0, 1),
                "reference_baseline": round(baseline_val, 2),
                "attribution_method": "Counterfactual Reference Delta",
            }

        return results

    except Exception as exc:
        logger.debug(f"[LOCAL EXPLAIN] Skipping counterfactual attribution: {exc}")
        return None
