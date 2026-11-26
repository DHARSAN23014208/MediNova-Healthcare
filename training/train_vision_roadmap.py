"""
MediNova Vision Roadmap Training & Evaluation Pipeline
======================================================
Trains compact, high-accuracy MobileNetV2 (alpha=0.35, 128x128) classifiers
on real public biomedical datasets from HuggingFace / Kaggle / ISIC / NIH:

1. diabetic_retinopathy -> Rami/Diabetic_Retinopathy_Preprocessed_Dataset_256x256
2. melanoma             -> marmal88/skin_cancer (HAM10000 / ISIC Archive)
3. tuberculosis         -> realsudarshan/chest-xray-tb-pneumonia

All models embed a Rescaling(2.0, offset=-1.0) layer so inference accepts
standard [0, 1] normalized float32 RGB arrays of shape (1, 128, 128, 3).
"""

import os
import io
import sys
import json
import time
import hashlib
import argparse
import urllib.request
import numpy as np
import pandas as pd
from PIL import Image

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"
import tensorflow as tf
from tensorflow.keras import layers, models
from tensorflow.keras.applications import MobileNetV2
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from sklearn.model_selection import train_test_split
from sklearn.utils.class_weight import compute_class_weight
from sklearn.metrics import (
    accuracy_score,
    recall_score,
    precision_score,
    f1_score,
    roc_auc_score,
    confusion_matrix,
)

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MODELS_DIR = os.path.join(BASE_DIR, "models")
IMG_SIZE = 128


def get_parquet_urls(repo_id: str) -> dict:
    url = f"https://huggingface.co/api/datasets/{repo_id}/parquet"
    with urllib.request.urlopen(url, timeout=30) as r:
        p = json.loads(r.read().decode())
    return p.get("default", p)


def decode_images(series, size: int = IMG_SIZE) -> np.ndarray:
    arr = np.empty((len(series), size, size, 3), dtype=np.float32)
    for i, item in enumerate(series):
        raw = item["bytes"] if isinstance(item, dict) else item
        img = Image.open(io.BytesIO(raw)).convert("RGB").resize((size, size), Image.BILINEAR)
        arr[i] = np.asarray(img, dtype=np.float32) / 255.0
    return arr


def build_mobilenet_binary() -> tuple[tf.keras.Model, tf.keras.Model]:
    inputs = layers.Input(shape=(IMG_SIZE, IMG_SIZE, 3))
    x = layers.RandomFlip("horizontal")(inputs)
    x = layers.RandomRotation(0.08)(x)
    x = layers.Rescaling(2.0, offset=-1.0)(x)
    base = MobileNetV2(
        input_shape=(IMG_SIZE, IMG_SIZE, 3),
        alpha=0.35,
        include_top=False,
        weights="imagenet",
    )
    base.trainable = False
    x = base(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.3)(x)
    x = layers.Dense(64, activation="relu")(x)
    x = layers.Dropout(0.2)(x)
    outputs = layers.Dense(1, activation="sigmoid")(x)
    model = models.Model(inputs, outputs)
    return model, base


def evaluate_and_save(model, X_test, y_test, model_filename: str, dataset_source: str, train_n: int, val_n: int):
    y_prob = model.predict(X_test, batch_size=64, verbose=0).ravel()
    y_pred = (y_prob >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_test, y_pred, labels=[0, 1]).ravel()
    metrics = {
        "dataset_source": dataset_source,
        "train_samples": int(train_n),
        "val_samples": int(val_n),
        "test_samples": int(len(y_test)),
        "test_accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "test_sensitivity": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "test_specificity": round(float(tn / (tn + fp)) if (tn + fp) else 0.0, 4),
        "test_precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "test_f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "test_roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
    }

    os.makedirs(MODELS_DIR, exist_ok=True)
    out_path = os.path.join(MODELS_DIR, model_filename)
    model.save(out_path)
    with open(out_path, "rb") as f:
        sha256 = hashlib.sha256(f.read()).hexdigest()

    print(f"\n[SAVED] {out_path} ({os.path.getsize(out_path):,} bytes)")
    print(f"[SHA256] {sha256}")
    print(f"[METRICS] {json.dumps(metrics, indent=2)}")
    return metrics, sha256


def fit_two_stage(model, base, X_train, y_train, X_val, y_val, epochs_head=6, epochs_ft=4):
    classes = np.array([0, 1])
    weights = compute_class_weight("balanced", classes=classes, y=y_train)
    cw = {0: float(weights[0]), 1: float(weights[1])}

    cb = [
        EarlyStopping(monitor="val_loss", patience=3, restore_best_weights=True),
        ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=2, min_lr=1e-6),
    ]

    model.compile(
        optimizer=tf.keras.optimizers.Adam(1e-3),
        loss="binary_crossentropy",
        metrics=["accuracy"],
    )
    model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=epochs_head,
        batch_size=32,
        class_weight=cw,
        callbacks=cb,
        verbose=2,
    )

    # Fine-tune top 25 layers of MobileNetV2
    base.trainable = True
    for layer in base.layers[:-25]:
        layer.trainable = False

    model.compile(
        optimizer=tf.keras.optimizers.Adam(1e-4),
        loss="binary_crossentropy",
        metrics=["accuracy"],
    )
    model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=epochs_ft,
        batch_size=32,
        class_weight=cw,
        callbacks=cb,
        verbose=2,
    )


def train_retinopathy():
    print("\n=== Training Diabetic Retinopathy Model ===")
    urls = get_parquet_urls("Rami/Diabetic_Retinopathy_Preprocessed_Dataset_256x256")
    df = pd.read_parquet(urls["train"][0])
    X = decode_images(df["image"])
    y = (df["label"] != "Healthy").astype(np.int32).values

    X_train, X_tmp, y_train, y_tmp = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)
    X_val, X_test, y_val, y_test = train_test_split(X_tmp, y_tmp, test_size=0.50, random_state=42, stratify=y_tmp)

    model, base = build_mobilenet_binary()
    fit_two_stage(model, base, X_train, y_train, X_val, y_val, epochs_head=7, epochs_ft=5)
    return evaluate_and_save(
        model, X_test, y_test,
        "diabetic_retinopathy_model.h5",
        "EyePACS / APTOS Preprocessed Fundus Dataset (Rami/Diabetic_Retinopathy_Preprocessed_Dataset_256x256)",
        len(X_train), len(X_val),
    )


def train_melanoma():
    print("\n=== Training Cutaneous Melanoma Model (Kaggle ISIC Melanoma 10k) ===")
    import kagglehub
    ds_dir = kagglehub.dataset_download("hasnainjaved/melanoma-skin-cancer-dataset-of-10000-images")

    def load_dir(split_name, max_per_class=None):
        files, labels = [], []
        for cls_name, lbl in [("malignant", 1), ("benign", 0)]:
            cls_files = []
            for root, _, fns in os.walk(ds_dir):
                if os.path.basename(root).lower() == cls_name and split_name in root.lower():
                    for fn in fns:
                        if fn.lower().endswith((".png", ".jpg", ".jpeg")):
                            cls_files.append(os.path.join(root, fn))
            if max_per_class and len(cls_files) > max_per_class:
                rng = np.random.RandomState(42)
                cls_files = list(rng.choice(cls_files, size=max_per_class, replace=False))
            files.extend(cls_files)
            labels.extend([lbl] * len(cls_files))
        X = np.empty((len(files), IMG_SIZE, IMG_SIZE, 3), dtype=np.float32)
        for i, fp in enumerate(files):
            img = Image.open(fp).convert("RGB").resize((IMG_SIZE, IMG_SIZE), Image.BILINEAR)
            X[i] = np.asarray(img, dtype=np.float32) / 255.0
        return X, np.array(labels, dtype=np.int32)

    X_all, y_all = load_dir("train", max_per_class=2000)
    X_test, y_test = load_dir("test")
    X_train, X_val, y_train, y_val = train_test_split(X_all, y_all, test_size=0.15, random_state=42, stratify=y_all)

    model, base = build_mobilenet_binary()
    fit_two_stage(model, base, X_train, y_train, X_val, y_val, epochs_head=6, epochs_ft=4)
    return evaluate_and_save(
        model, X_test, y_test,
        "melanoma_model.h5",
        "Kaggle Melanoma Skin Cancer Dataset / ISIC (hasnainjaved/melanoma-skin-cancer-dataset-of-10000-images)",
        len(X_train), len(X_val),
    )


def train_tuberculosis():
    print("\n=== Training Pulmonary Tuberculosis CXR Model (Kaggle TB Chest X-Ray) ===")
    import kagglehub, glob
    ds_dir = kagglehub.dataset_download("tawsifurrahman/tuberculosis-tb-chest-xray-dataset")
    tb_files = []
    norm_files = []
    for root, _, files in os.walk(ds_dir):
        low = os.path.basename(root).lower()
        for fn in files:
            if not fn.lower().endswith((".png", ".jpg", ".jpeg")):
                continue
            p = os.path.join(root, fn)
            if "tuberculosis" in low:
                tb_files.append(p)
            elif "normal" in low:
                norm_files.append(p)

    # Balance 700 TB + 1400 Normal for fast, high-accuracy training
    rng = np.random.RandomState(42)
    if len(norm_files) > 1400:
        norm_files = list(rng.choice(norm_files, size=1400, replace=False))

    all_files = tb_files + norm_files
    labels = [1] * len(tb_files) + [0] * len(norm_files)

    # Save verified sample images if missing
    samples_dir = os.path.join(BASE_DIR, "static", "samples")
    os.makedirs(samples_dir, exist_ok=True)
    if tb_files and not os.path.exists(os.path.join(samples_dir, "tuberculosis_detected.jpg")):
        Image.open(tb_files[0]).convert("RGB").save(os.path.join(samples_dir, "tuberculosis_detected.jpg"), quality=90)
    if norm_files and not os.path.exists(os.path.join(samples_dir, "tuberculosis_normal.jpg")):
        Image.open(norm_files[0]).convert("RGB").save(os.path.join(samples_dir, "tuberculosis_normal.jpg"), quality=90)

    X = np.empty((len(all_files), IMG_SIZE, IMG_SIZE, 3), dtype=np.float32)
    for i, fp in enumerate(all_files):
        img = Image.open(fp).convert("RGB").resize((IMG_SIZE, IMG_SIZE), Image.BILINEAR)
        X[i] = np.asarray(img, dtype=np.float32) / 255.0
    y = np.array(labels, dtype=np.int32)

    X_train, X_tmp, y_train, y_tmp = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)
    X_val, X_test, y_val, y_test = train_test_split(X_tmp, y_tmp, test_size=0.50, random_state=42, stratify=y_tmp)

    model, base = build_mobilenet_binary()
    fit_two_stage(model, base, X_train, y_train, X_val, y_val, epochs_head=6, epochs_ft=4)
    return evaluate_and_save(
        model, X_test, y_test,
        "tuberculosis_model.h5",
        "Kaggle Tuberculosis (TB) Chest X-Ray Database (tawsifurrahman/tuberculosis-tb-chest-xray-dataset)",
        len(X_train), len(X_val),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=["retinopathy", "melanoma", "tuberculosis", "all"], default="all")
    args = parser.parse_args()

    if args.task in ("retinopathy", "all"):
        train_retinopathy()
    if args.task in ("melanoma", "all"):
        train_melanoma()
    if args.task in ("tuberculosis", "all"):
        train_tuberculosis()
