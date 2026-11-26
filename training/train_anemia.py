"""
MediNova Hematologic Anemia Training & Evaluation Pipeline
==========================================================
Trains a calibrated Random Forest + StandardScaler pipeline on the Kaggle
Complete Blood Count (CBC) Anemia Dataset (1,421 patient records).

Features (5 CBC Clinical Parameters):
1. Gender (0 = Male, 1 = Female)
2. Hemoglobin (g/dL)
3. MCH (Mean Corpuscular Hemoglobin, pg)
4. MCHC (Mean Corpuscular Hemoglobin Concentration, g/dL)
5. MCV (Mean Corpuscular Volume, fL)

Target:
0 = Non-Anemic (Normal Hematologic Profile)
1 = Anemic (Hemoglobin / Red Cell Deficiency Detected)
"""

import os
import json
import hashlib
import shutil
import joblib
import kagglehub
import numpy as np
import pandas as pd

from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import (
    accuracy_score,
    recall_score,
    precision_score,
    f1_score,
    roc_auc_score,
    brier_score_loss,
    confusion_matrix,
)

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(BASE_DIR, "datasets", "anemia")
MODELS_DIR = os.path.join(BASE_DIR, "models")
CSV_PATH = os.path.join(DATA_DIR, "anemia.csv")
MODEL_PATH = os.path.join(MODELS_DIR, "anemia_model.pkl")

FEATURES = ["Gender", "Hemoglobin", "MCH", "MCHC", "MCV"]
TARGET = "Result"


def ensure_dataset():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(CSV_PATH):
        src_dir = kagglehub.dataset_download("biswaranjanrao/anemia-dataset")
        src_csv = os.path.join(src_dir, "anemia.csv")
        shutil.copy2(src_csv, CSV_PATH)
    return pd.read_csv(CSV_PATH)


def train():
    df = ensure_dataset().dropna(subset=FEATURES + [TARGET]).copy()
    X = df[FEATURES].astype(float)
    y = df[TARGET].astype(int)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    base_pipe = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", RandomForestClassifier(
            n_estimators=200,
            max_depth=10,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=42,
        )),
    ])
    model = CalibratedClassifierCV(base_pipe, method="sigmoid", cv=5)
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)[:, 1]

    cv_acc = cross_val_score(base_pipe, X_train, y_train, cv=StratifiedKFold(5, shuffle=True, random_state=42), scoring="accuracy")
    tn, fp, fn, tp = confusion_matrix(y_test, y_pred).ravel()
    metrics = {
        "dataset_source": "Kaggle Anemia CBC Dataset (biswaranjanrao/anemia-dataset)",
        "total_samples": int(len(df)),
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "cv_accuracy_mean": round(float(cv_acc.mean()), 4),
        "test_accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "test_sensitivity": round(float(recall_score(y_test, y_pred)), 4),
        "test_specificity": round(float(tn / (tn + fp)), 4),
        "test_precision": round(float(precision_score(y_test, y_pred)), 4),
        "test_f1_score": round(float(f1_score(y_test, y_pred)), 4),
        "test_roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
        "brier_score": round(float(brier_score_loss(y_test, y_prob)), 4),
    }

    os.makedirs(MODELS_DIR, exist_ok=True)
    joblib.dump(model, MODEL_PATH)

    with open(MODEL_PATH, "rb") as f:
        sha256 = hashlib.sha256(f.read()).hexdigest()

    print("Anemia Model Saved:", MODEL_PATH)
    print("SHA256:", sha256)
    print("Metrics:", json.dumps(metrics, indent=2))
    return metrics, sha256


if __name__ == "__main__":
    train()
