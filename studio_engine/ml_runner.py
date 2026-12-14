# -*- coding: utf-8 -*-
"""Lightweight pure-NumPy (+ optional sklearn) deterministic experiment computation module."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np


def _fit_eval_logistic(X_tr: np.ndarray, y_tr: np.ndarray, X_te: np.ndarray, y_te: np.ndarray) -> float:
    """Fit fast vectorized L2 logistic regression in NumPy (matches sklearn behavior cleanly)."""
    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import accuracy_score
        m = LogisticRegression(max_iter=300).fit(X_tr, y_tr)
        return round(float(accuracy_score(y_te, m.predict(X_te)) * 100.0), 1)
    except ImportError:
        w = np.zeros(X_tr.shape[1], dtype=np.float64)
        b = 0.0
        lr = 0.35
        for _ in range(180):
            z = np.clip(X_tr @ w + b, -20.0, 20.0)
            p = 1.0 / (1.0 + np.exp(-z))
            err = p - y_tr
            w -= lr * ((X_tr.T @ err) / len(y_tr) + 0.01 * w)
            b -= lr * float(np.mean(err))
        preds = (1.0 / (1.0 + np.exp(-np.clip(X_te @ w + b, -20.0, 20.0))) >= 0.5).astype(int)
        return round(float(np.mean(preds == y_te) * 100.0), 1)


def run_topic_experiment(topic_title: str, ch_key: str, out_dir: Path) -> dict[str, Any] | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    low = f"{topic_title} {ch_key}".lower()

    if any(k in low for k in ("shortcut", "ml", "bias", "neural", "logistic", "overfit", "model", "ai ")):
        from PIL import Image, ImageDraw
        rng = np.random.default_rng(42)

        def make_samples(n_per_class: int, mode: str):
            X, y = [], []
            for i in range(n_per_class):
                for label, shape in ((0, "circle"), (1, "square")):
                    if mode == "biased":
                        bg = (22, 163, 74) if shape == "circle" else (124, 58, 237)
                    elif mode == "reversed":
                        bg = (124, 58, 237) if shape == "circle" else (22, 163, 74)
                    else:
                        bg = (22, 163, 74) if (i % 2 == 0) else (124, 58, 237)
                    arr = np.tile(np.array(bg, dtype=np.uint8), (32, 32, 1))
                    img = Image.fromarray(arr, "RGB")
                    draw = ImageDraw.Draw(img)
                    cx, cy, r = int(rng.integers(11, 21)), int(rng.integers(11, 21)), int(rng.integers(5, 8))
                    if shape == "circle":
                        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(244, 244, 248))
                    else:
                        draw.rectangle([cx - r, cy - r, cx + r, cy + r], fill=(244, 244, 248))
                    X.append((np.asarray(img.resize((12, 12)), dtype=np.float32) / 255.0).flatten())
                    y.append(label)
            return np.array(X, dtype=np.float64), np.array(y, dtype=np.int64)

        X_tr_b, y_tr_b = make_samples(100, "biased")
        X_tr_d, y_tr_d = make_samples(100, "diverse")
        X_te_s, y_te_s = make_samples(50, "biased")
        X_te_r, y_te_r = make_samples(50, "reversed")

        same_acc = _fit_eval_logistic(X_tr_b, y_tr_b, X_te_s, y_te_s)
        shift_b_acc = _fit_eval_logistic(X_tr_b, y_tr_b, X_te_r, y_te_r)
        shift_d_acc = _fit_eval_logistic(X_tr_d, y_tr_d, X_te_r, y_te_r)

        res = {
            "kind": "measured_python_ml",
            "badge": "Measured Python Run",
            "metrics": [
                {"label": "Biased (Same BG)", "value": same_acc, "unit": "%"},
                {"label": "Biased (Shift BG)", "value": shift_b_acc, "unit": "%"},
                {"label": "Diverse (Shift BG)", "value": shift_d_acc, "unit": "%"},
            ],
            "delta_from": same_acc,
            "delta_to": shift_b_acc,
            "sample_n": 200,
        }
        (out_dir / "data_experiment.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
        return res

    if ch_key == "ch3_edu" and any(k in low for k in ("physics", "gravity", "einstein", "velocity", "escape", "pendulum", "relativity", "sound", "light", "atom", "quantum")):
        gammas = {f"{int(beta*100)}% c": round(1.0 / math.sqrt(1.0 - beta**2), 2) for beta in (0.1, 0.5, 0.8, 0.9)}
        res = {
            "kind": "measured_python_physics",
            "badge": "Computed Physics Constants",
            "metrics": [
                {"label": "0.1c (Gamma)", "value": gammas["10% c"], "unit": "x"},
                {"label": "0.5c (Gamma)", "value": gammas["50% c"], "unit": "x"},
                {"label": "0.8c (Gamma)", "value": gammas["80% c"], "unit": "x"},
                {"label": "0.9c (Gamma)", "value": gammas["90% c"], "unit": "x"},
            ],
            "escape_velocity_kms": round(math.sqrt(2 * 6.6743e-11 * 5.9722e24 / 6.371e6) / 1000.0, 2),
        }
        (out_dir / "data_experiment.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
        return res

    return None
