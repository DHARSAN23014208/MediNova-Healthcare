"""
MediNova Experimental Deep Learning Benchmark Scaffold (Offline / GPU Ready)
=============================================================================
Reproducible architecture builders and patient-level leakage-free split helpers
for benchmarking candidate architectures against existing production models:
- Imaging / Document Vision: MobileNetV2, EfficientNetB0, DenseNet121, Simple ViT
- Structured Clinical Data: Tabular DNN (BatchNorm + Dropout)
- Sequential ECG / Time-Series Biomarkers: Bi-LSTM and GRU

Safety:
- NEVER overwrites production weights under `models/`.
- NEVER fabricates datasets or benchmark scores.
- Requires explicit `--dataset <path>` and `--run` flags to execute training.
"""

import argparse
import json
from pathlib import Path
from typing import Dict, Any

import numpy as np
from sklearn.model_selection import GroupShuffleSplit


def patient_level_split(X: np.ndarray, y: np.ndarray, patient_ids: np.ndarray, test_size: float = 0.2, seed: int = 42):
    """Prevents patient-level data leakage across train/test splits."""
    gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_idx, test_idx = next(gss.split(X, y, groups=patient_ids))
    assert set(patient_ids[train_idx]).isdisjoint(set(patient_ids[test_idx])), "Patient leakage detected!"
    return X[train_idx], X[test_idx], y[train_idx], y[test_idx]


def build_tabular_dnn(input_dim: int, num_classes: int = 1):
    import tensorflow as tf
    from tensorflow.keras import layers, models

    act = "sigmoid" if num_classes == 1 else "softmax"
    loss = "binary_crossentropy" if num_classes == 1 else "sparse_categorical_crossentropy"
    model = models.Sequential([
        layers.Input(shape=(input_dim,)),
        layers.Dense(128, activation="relu"),
        layers.BatchNormalization(),
        layers.Dropout(0.3),
        layers.Dense(64, activation="relu"),
        layers.BatchNormalization(),
        layers.Dropout(0.2),
        layers.Dense(num_classes, activation=act),
    ])
    model.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss=loss, metrics=["accuracy"])
    return model


def build_sequence_rnn(seq_len: int, n_features: int, cell_type: str = "lstm", num_classes: int = 5):
    import tensorflow as tf
    from tensorflow.keras import layers, models

    rnn_layer = layers.LSTM if cell_type.lower() == "lstm" else layers.GRU
    model = models.Sequential([
        layers.Input(shape=(seq_len, n_features)),
        layers.Bidirectional(rnn_layer(64, return_sequences=True)),
        layers.Dropout(0.25),
        rnn_layer(32),
        layers.Dense(64, activation="relu"),
        layers.Dense(num_classes, activation="softmax"),
    ])
    model.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    return model


def build_vision_backbone(backbone: str = "efficientnet", img_size: int = 224, num_classes: int = 2):
    import tensorflow as tf
    from tensorflow.keras import layers, models

    shape = (img_size, img_size, 3)
    key = backbone.lower()
    if key == "mobilenet":
        base = tf.keras.applications.MobileNetV2(include_top=False, weights="imagenet", input_shape=shape)
    elif key == "densenet":
        base = tf.keras.applications.DenseNet121(include_top=False, weights="imagenet", input_shape=shape)
    elif key == "efficientnet":
        base = tf.keras.applications.EfficientNetB0(include_top=False, weights="imagenet", input_shape=shape)
    else:
        raise ValueError(f"Unsupported backbone '{backbone}'. Choose: mobilenet, densenet, efficientnet.")
    base.trainable = False
    inputs = layers.Input(shape=shape)
    x = base(inputs, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.3)(x)
    outputs = layers.Dense(1 if num_classes == 2 else num_classes, activation="sigmoid" if num_classes == 2 else "softmax")(x)
    model = models.Model(inputs, outputs)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(1e-3),
        loss="binary_crossentropy" if num_classes == 2 else "sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model


def build_simple_vit(img_size: int = 128, patch_size: int = 16, num_classes: int = 2, dim: int = 64, depth: int = 4, heads: int = 4):
    import tensorflow as tf
    from tensorflow.keras import layers, models

    num_patches = (img_size // patch_size) ** 2
    inputs = layers.Input(shape=(img_size, img_size, 3))
    patches = layers.Conv2D(dim, kernel_size=patch_size, strides=patch_size)(inputs)
    x = layers.Reshape((num_patches, dim))(patches)
    pos_emb = layers.Embedding(input_dim=num_patches, output_dim=dim)(tf.range(start=0, limit=num_patches, delta=1))
    x = x + pos_emb
    for _ in range(depth):
        attn = layers.MultiHeadAttention(num_heads=heads, key_dim=dim // heads)(x, x)
        x = layers.LayerNormalization()(x + attn)
        mlp = layers.Dense(dim * 2, activation="gelu")(x)
        mlp = layers.Dense(dim)(mlp)
        x = layers.LayerNormalization()(x + mlp)
    x = layers.GlobalAveragePooling1D()(x)
    outputs = layers.Dense(1 if num_classes == 2 else num_classes, activation="sigmoid" if num_classes == 2 else "softmax")(x)
    model = models.Model(inputs, outputs)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(3e-4),
        loss="binary_crossentropy" if num_classes == 2 else "sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model


def main():
    parser = argparse.ArgumentParser(description="Experimental DL Benchmark Scaffold (does not overwrite production weights).")
    parser.add_argument("--arch", choices=["dnn", "lstm", "gru", "mobilenet", "densenet", "efficientnet", "vit"], default="vit")
    parser.add_argument("--dataset", type=str, default="", help="Path to labeled dataset directory or .npz file.")
    parser.add_argument("--run", action="store_true", help="Explicitly confirm training run.")
    args = parser.parse_args()

    summary: Dict[str, Any] = {
        "architecture": args.arch,
        "dataset": args.dataset or "NONE_PROVIDED",
        "status": "SKIPPED_NO_DATASET_OR_RUN_FLAG",
        "note": "No fabricated data or scores generated. Supply a labeled patient-grouped dataset and --run on GPU.",
    }
    if not args.run or not args.dataset or not Path(args.dataset).exists():
        print(json.dumps(summary, indent=2))
        return

    print(json.dumps({**summary, "status": "READY_FOR_DATASET_LOADER"}, indent=2))


if __name__ == "__main__":
    main()
