"""
CyberGuard - Baseline de detection d'intrusions (partie Meriem)

Entraine un RandomForest sur les Parquet produits par prepare_data.py (Aya),
evalue par classe (precision, recall, F1, macro-F1) et en binaire (normal / attaque),
puis ecrit :
  - outputs/predictions.csv  : record_id, true_label, predicted_label, score, attack_score
  - outputs/metrics.json     : toutes les metriques (pour Zineb -> MongoDB)
  - outputs/confusion_matrix.csv

Regles respectees (cf. passation Aya) :
  - pas de nouveau split : train/test = fichiers sources
  - label et is_attack ne sont jamais des variables d'entree
  - imputation ajustee sur le train uniquement (Pipeline sklearn)
  - record_id reutilise tel quel
  - classes rares (Infiltration, Heartbleed) : regroupees dans "Autres attaques" (par defaut)
    ou gardees et signalees comme non evaluables (--rare-strategy keep)

Usage (depuis la racine du depot) :
  python src\\detection\\train.py
  python src\\detection\\train.py --rare-strategy keep
  python src\\detection\\train.py --n-estimators 50 --max-train-rows 100000   (test rapide)
"""

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline

NON_FEATURES = {"record_id", "label", "is_attack"}
BENIGN = "BENIGN"
RARE_CLASSES = ["Infiltration", "Heartbleed"]
OTHER_LABEL = "Autres attaques"
MIN_SUPPORT = 20  # en dessous, une metrique par classe n'est pas fiable


def parse_args():
    p = argparse.ArgumentParser(description="Baseline RandomForest CyberGuard")
    p.add_argument("--train", default="data/processed_train.parquet")
    p.add_argument("--test", default="data/processed_test.parquet")
    p.add_argument("--output-dir", default="outputs")
    p.add_argument("--rare-strategy", choices=["group", "keep"], default="group",
                   help="group = regrouper les classes rares dans 'Autres attaques'; "
                        "keep = les garder et les signaler non evaluables")
    p.add_argument("--n-estimators", type=int, default=200)
    p.add_argument("--max-depth", type=int, default=None)
    p.add_argument("--max-train-rows", type=int, default=None,
                   help="sous-echantillonner le train (stratifie) pour un test rapide")
    p.add_argument("--n-jobs", type=int, default=-1)
    p.add_argument("--seed", type=int, default=42)
    return p.parse_args()


def load(path):
    df = pd.read_parquet(path)
    missing = NON_FEATURES - set(df.columns)
    if missing:
        raise SystemExit(f"Colonnes manquantes dans {path} : {missing}")
    return df


def map_rare(labels, strategy):
    if strategy == "group":
        return labels.where(~labels.isin(RARE_CLASSES), OTHER_LABEL)
    return labels


def main():
    args = parse_args()
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # 1. Chargement
    train = load(args.train)
    test = load(args.test)
    print(f"Train : {len(train):,} lignes | Test : {len(test):,} lignes")

    # Meme liste de variables dans le meme ordre (colonnes constantes deja retirees par Aya)
    features = [c for c in train.columns if c not in NON_FEATURES]
    absent = [c for c in features if c not in test.columns]
    if absent:
        raise SystemExit(f"Variables du train absentes du test : {absent}")
    print(f"{len(features)} variables d'entree")

    y_train = map_rare(train["label"].astype(str), args.rare_strategy)
    y_test = map_rare(test["label"].astype(str), args.rare_strategy)

    # Sous-echantillonnage stratifie optionnel (test rapide uniquement)
    train_subsampled = False
    if args.max_train_rows and len(train) > args.max_train_rows:
        frac = args.max_train_rows / len(train)
        idx = (train.groupby(y_train, group_keys=False)
                    .apply(lambda g: g.sample(max(1, int(round(len(g) * frac))),
                                              random_state=args.seed)).index)
        train, y_train = train.loc[idx], y_train.loc[idx]
        train_subsampled = True
        print(f"Train sous-echantillonne a {len(train):,} lignes")

    # Les valeurs infinies (debits) deviennent NaN, puis imputation par la mediane du TRAIN
    X_train = train[features].astype("float64").replace([np.inf, -np.inf], np.nan)
    X_test = test[features].astype("float64").replace([np.inf, -np.inf], np.nan)

    # 2. Modele : pas de normalisation (inutile pour une foret aleatoire)
    model = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("rf", RandomForestClassifier(
            n_estimators=args.n_estimators,
            max_depth=args.max_depth,
            class_weight="balanced_subsample",  # compense le desequilibre (BENIGN ~78 %)
            n_jobs=args.n_jobs,
            random_state=args.seed,
        )),
    ])
    print("Entrainement...")
    t_fit = time.time()
    model.fit(X_train, y_train)
    fit_seconds = time.time() - t_fit

    # 3. Predictions
    proba = model.predict_proba(X_test)
    classes = model.classes_
    pred = classes[proba.argmax(axis=1)]
    score = proba.max(axis=1)
    benign_idx = list(classes).index(BENIGN) if BENIGN in classes else None
    attack_score = 1 - proba[:, benign_idx] if benign_idx is not None else np.ones(len(pred))

    pd.DataFrame({
        "record_id": test["record_id"].values,
        "true_label": y_test.values,
        "predicted_label": pred,
        "score": np.round(score, 6),
        "attack_score": np.round(attack_score, 6),
    }).to_csv(out / "predictions.csv", index=False)

    # 4. Evaluation multi-classe
    labels = sorted(set(y_train) | set(y_test))
    p, r, f, s = precision_recall_fscore_support(y_test, pred, labels=labels, zero_division=0)
    train_counts = y_train.value_counts()
    per_class, not_evaluable = {}, []
    for lab, pi, ri, fi, si in zip(labels, p, r, f, s):
        evaluable = bool(si >= MIN_SUPPORT)
        if not evaluable:
            not_evaluable.append(lab)
        per_class[lab] = {
            "precision": round(float(pi), 4),
            "recall": round(float(ri), 4),
            "f1": round(float(fi), 4),
            "support_test": int(si),
            "support_train": int(train_counts.get(lab, 0)),
            "evaluable": evaluable,
        }

    # Macro-F1 sur toutes les classes presentes dans le test, et sur les classes evaluables seules
    present = [l for l in labels if per_class[l]["support_test"] > 0]
    evaluables = [l for l in labels if per_class[l]["evaluable"]]
    macro_f1 = f1_score(y_test, pred, labels=present, average="macro", zero_division=0)
    macro_f1_eval = f1_score(y_test, pred, labels=evaluables, average="macro", zero_division=0)

    # 5. Evaluation binaire (normal / attaque)
    y_bin = (y_test != BENIGN).astype(int).values
    p_bin = (pred != BENIGN).astype(int)
    bp, br, bf, _ = precision_recall_fscore_support(y_bin, p_bin, average="binary", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y_bin, p_bin, labels=[0, 1]).ravel()
    try:
        auc = float(roc_auc_score(y_bin, attack_score))
    except ValueError:
        auc = None

    cm = confusion_matrix(y_test, pred, labels=labels)
    pd.DataFrame(cm, index=[f"vrai: {l}" for l in labels],
                 columns=[f"pred: {l}" for l in labels]).to_csv(out / "confusion_matrix.csv")

    importances = model.named_steps["rf"].feature_importances_
    top = sorted(zip(features, importances), key=lambda x: -x[1])[:15]

    metrics = {
        "project": "CyberGuard",
        "author": "Meriem",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "name": "CIC-IDS2017",
            "fold": "fold_2",
            "train_file": args.train,
            "test_file": args.test,
            "train_rows": int(len(X_train)),
            "test_rows": int(len(X_test)),
            "n_features": len(features),
            "train_subsampled": train_subsampled,
            "note": (
                f"Train sous-echantillonne a {len(X_train)} lignes par --max-train-rows."
                if train_subsampled
                else "Entrainement complet; aucun sous-echantillonnage applique."
            ),
        },
        "model": {
            "type": "RandomForestClassifier",
            "n_estimators": args.n_estimators,
            "max_depth": args.max_depth,
            "class_weight": "balanced_subsample",
            "imputation": "mediane, ajustee sur le train",
            "scaling": "aucune (inutile pour une foret aleatoire)",
            "random_state": args.seed,
            "fit_seconds": round(fit_seconds, 1),
        },
        "rare_classes": {
            "strategy": args.rare_strategy,
            "classes": RARE_CLASSES,
            "grouped_as": OTHER_LABEL if args.rare_strategy == "group" else None,
            "min_support_for_evaluation": MIN_SUPPORT,
            "not_evaluable": not_evaluable,
        },
        "multiclass": {
            "accuracy": round(float(accuracy_score(y_test, pred)), 4),
            "macro_f1": round(float(macro_f1), 4),
            "macro_f1_evaluable_only": round(float(macro_f1_eval), 4),
            "weighted_f1": round(float(f1_score(y_test, pred, average="weighted", zero_division=0)), 4),
            "per_class": per_class,
        },
        "binary": {
            "positive_class": "attaque (is_attack = 1)",
            "precision": round(float(bp), 4),
            "recall": round(float(br), 4),
            "f1": round(float(bf), 4),
            "roc_auc": round(auc, 4) if auc is not None else None,
            "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
            "false_positive_rate": round(float(fp / (fp + tn)) if (fp + tn) else 0.0, 4),
        },
        "top_features": [{"feature": n, "importance": round(float(v), 4)} for n, v in top],
        "outputs": ["predictions.csv", "metrics.json", "confusion_matrix.csv"],
    }
    with open(out / "metrics.json", "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, indent=2, ensure_ascii=False)

    # 6. Resume console
    print("\n" + classification_report(y_test, pred, labels=present, zero_division=0, digits=4))
    print(f"Macro-F1 (toutes classes du test) : {macro_f1:.4f}")
    print(f"Macro-F1 (classes evaluables)     : {macro_f1_eval:.4f}")
    print(f"Binaire  P={bp:.4f} R={br:.4f} F1={bf:.4f} AUC={auc if auc is None else round(auc, 4)}")
    if not_evaluable:
        print(f"Non evaluables (< {MIN_SUPPORT} lignes en test) : {', '.join(not_evaluable)}")
    print(f"\nFichiers ecrits dans {out}/ en {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()