"""
MediNova Clinical AI — Master Batch Model Training Orchestrator
Executes training pipelines across all 9 production clinical diagnostic models.
"""

import sys
import subprocess
from pathlib import Path

TRAINING_DIR = Path(__file__).resolve().parent

MODELS_TO_TRAIN = [
    ("Cardiovascular Disease", "train_heart_disease.py"),
    ("Diabetes Mellitus", "train_diabetes.py"),
    ("Chronic Kidney Disease", "train_kidney.py"),
    ("Hepatic Disorders", "train_liver.py"),
    ("Breast Cancer FNA", "train_breast_cancer.py"),
    ("Thyroid Dysfunction", "train_thyroid.py"),
    ("ECG Arrhythmia", "train_ecg_arrhythmia.py"),
    ("Malaria Smear Microscopy", "train_malaria_fast.py"),
    ("Pneumonia CXR Radiography", "train_pneumonia.py"),
]

def main():
    print("=" * 70)
    print("MEDINOVA CLINICAL AI — MASTER BATCH MODEL TRAINING PIPELINE")
    print("=" * 70)
    
    results = {}
    for name, script in MODELS_TO_TRAIN:
        script_path = TRAINING_DIR / script
        if not script_path.exists():
            print(f"[SKIP] {name}: Script {script} not found in {TRAINING_DIR}")
            results[name] = "SKIPPED (File Missing)"
            continue
            
        print(f"\n--> Training Model: {name} ({script})...")
        try:
            res = subprocess.run([sys.executable, str(script_path)], cwd=str(TRAINING_DIR.parent), capture_output=True, text=True)
            if res.returncode == 0:
                print(f"[OK] {name} trained successfully.")
                results[name] = "SUCCESS"
            else:
                print(f"[FAIL] {name} exited with code {res.returncode}")
                print(res.stderr[:400])
                results[name] = f"FAILED ({res.returncode})"
        except Exception as e:
            print(f"[ERROR] {name}: {e}")
            results[name] = f"ERROR ({e})"
            
    print("\n" + "=" * 70)
    print("TRAINING BATCH EXECUTION SUMMARY")
    print("=" * 70)
    for name, status in results.items():
        print(f"  {name:30s}: {status}")

if __name__ == "__main__":
    main()
