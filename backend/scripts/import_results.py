import csv
import hashlib
import io
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

from pymongo import MongoClient, UpdateOne

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
RESULTS_DIR = PROJECT_ROOT / "data" / "ml_results"
PREDICTION_SOURCE = "data/ml_results/predictions.csv"
METRICS_SOURCE = "data/ml_results/metrics.json"
MATRIX_SOURCE = "data/ml_results/confusion_matrix.csv"
PREDICTION_BATCH_SIZE = 1000
ALERT_BATCH_SIZE = 1000

sys.path.insert(0, str(BACKEND_DIR))

from config import Config


def _read_confusion_matrix(text):
    reader = csv.reader(io.StringIO(text, newline=""))
    headers = next(reader, None)
    if not headers or len(headers) < 2:
        raise ValueError("confusion_matrix.csv has no class headers")

    labels = [value.removeprefix("pred: ").strip() for value in headers[1:]]
    if any(not label for label in labels) or len(set(labels)) != len(labels):
        raise ValueError("confusion_matrix.csv has empty or duplicate predicted labels")

    rows = []
    for line_number, row in enumerate(reader, start=2):
        if len(row) != len(labels) + 1:
            raise ValueError(f"Invalid confusion matrix row at line {line_number}")
        true_label = row[0].removeprefix("vrai: ").strip()
        try:
            counts = [int(value) for value in row[1:]]
        except ValueError as error:
            raise ValueError(
                f"Non-integer confusion matrix count at line {line_number}"
            ) from error
        if any(value < 0 for value in counts):
            raise ValueError(f"Negative confusion matrix count at line {line_number}")
        rows.append({"true_label": true_label, "counts": counts})

    if [row["true_label"] for row in rows] != labels:
        raise ValueError("Confusion matrix row and column labels do not match")
    return {
        "predicted_labels": labels,
        "matrix": rows,
        "total": sum(sum(row["counts"]) for row in rows),
    }


def _validate_predictions(text, expected_rows, matrix):
    reader = csv.DictReader(io.StringIO(text, newline=""))
    required = {
        "record_id",
        "true_label",
        "predicted_label",
        "score",
        "attack_score",
    }
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        missing = sorted(required - set(reader.fieldnames or []))
        raise ValueError(f"predictions.csv is missing required columns: {missing}")

    rows = 0
    predicted_counts = Counter()
    true_counts = Counter()
    record_id_counts = Counter()
    predictions_by_record_id = defaultdict(set)
    exact_rows = Counter()

    for line_number, row in enumerate(reader, start=2):
        if None in row or any(row.get(field) in (None, "") for field in required):
            raise ValueError(f"Missing prediction value at CSV line {line_number}")
        try:
            score = float(row["score"])
            attack_score = float(row["attack_score"])
        except ValueError as error:
            raise ValueError(f"Invalid score at CSV line {line_number}") from error
        if (
            not math.isfinite(score)
            or not math.isfinite(attack_score)
            or not 0 <= score <= 1
            or not 0 <= attack_score <= 1
        ):
            raise ValueError(f"Score outside [0, 1] at CSV line {line_number}")

        rows += 1
        predicted_counts[row["predicted_label"]] += 1
        true_counts[row["true_label"]] += 1
        record_id_counts[row["record_id"]] += 1
        predictions_by_record_id[row["record_id"]].add((
            row["true_label"],
            row["predicted_label"],
            row["score"],
            row["attack_score"],
        ))
        exact_rows[tuple(row.get(field) for field in reader.fieldnames)] += 1

    if rows != expected_rows:
        raise ValueError(
            f"predictions.csv has {rows} rows; metrics.json declares {expected_rows}"
        )
    if matrix["total"] != rows:
        raise ValueError(
            f"Confusion matrix has {matrix['total']} samples; predictions.csv has {rows}"
        )

    row_totals = {
        row["true_label"]: sum(row["counts"])
        for row in matrix["matrix"]
    }
    column_totals = {
        label: sum(row["counts"][index] for row in matrix["matrix"])
        for index, label in enumerate(matrix["predicted_labels"])
    }
    if {
        label: true_counts.get(label, 0) for label in matrix["predicted_labels"]
    } != row_totals:
        raise ValueError("True-label totals disagree with confusion_matrix.csv")
    if {
        label: predicted_counts.get(label, 0) for label in matrix["predicted_labels"]
    } != column_totals:
        raise ValueError("Predicted-label totals disagree with confusion_matrix.csv")

    return {
        "rows": rows,
        "attack_rows": rows - predicted_counts.get("BENIGN", 0),
        "record_ids": len(record_id_counts),
        "repeated_record_ids": sum(count > 1 for count in record_id_counts.values()),
        "extra_rows_for_repeated_record_ids": rows - len(record_id_counts),
        "exact_duplicate_rows": rows - len(exact_rows),
        "record_ids_with_distinct_predictions": sum(
            len(values) > 1 for values in predictions_by_record_id.values()
        ),
    }


def _ensure_partial_unique_string_index(collection, field):
    required_partial_filter = {field: {"$type": "string"}}
    for name, index in collection.index_information().items():
        key = index.get("key", [])
        if not any(index_field == field for index_field, _ in key):
            continue
        if index.get("unique"):
            if key == [(field, 1)] and index.get("partialFilterExpression") == required_partial_filter:
                return
            raise RuntimeError(
                f"Unique index {name!r} on {field!r} is incompatible with legacy "
                "documents. No index or document was removed; back up the database "
                "and resolve this index explicitly before importing."
            )

    collection.create_index(
        [(field, 1)],
        name=f"{field}_string_unique",
        unique=True,
        partialFilterExpression=required_partial_filter,
    )


def _reject_unique_record_id_index(collection):
    for name, index in collection.index_information().items():
        if index.get("unique") and any(
            field == "record_id" for field, _ in index.get("key", [])
        ):
            raise RuntimeError(
                f"Unique index {name!r} includes record_id, but source record_id "
                "values repeat. It was not dropped; back up the database and "
                "resolve the index explicitly before importing."
            )


def import_predictions(db, csv_text, import_id, expected_rows):
    collection = db["predictions"]
    _reject_unique_record_id_index(collection)
    _ensure_partial_unique_string_index(collection, "prediction_id")

    reader = csv.DictReader(io.StringIO(csv_text, newline=""))
    operations = []
    processed = 0
    attack_count = 0

    for line_number, row in enumerate(reader):
        prediction_id = f"prediction_{line_number:09d}"
        predicted_label = row["predicted_label"]
        is_attack = predicted_label != "BENIGN"
        document = {
            "prediction_id": prediction_id,
            "prediction_import_id": import_id,
            "source_artifact": PREDICTION_SOURCE,
            "record_id": row["record_id"],
            "true_label": row["true_label"],
            "predicted_label": predicted_label,
            "attack_type": predicted_label if is_attack else None,
            "score": float(row["score"]),
            "attack_score": float(row["attack_score"]),
            "is_attack": is_attack,
        }
        operations.append(UpdateOne(
            {"$and": [
                {"prediction_id": prediction_id},
                {"prediction_id": {"$type": "string"}},
            ]},
            {"$set": document},
            upsert=True,
        ))

        if is_attack:
            attack_count += 1
        processed += 1
        if len(operations) >= PREDICTION_BATCH_SIZE:
            collection.bulk_write(operations, ordered=False)
            operations.clear()
            print(f"Predictions importées : {processed:,}/{expected_rows:,}", flush=True)

    if operations:
        collection.bulk_write(operations, ordered=False)
    if processed != expected_rows:
        raise RuntimeError(
            f"Imported {processed} predictions; expected {expected_rows}"
        )
    print(f"Predictions importées : {processed:,}/{expected_rows:,}", flush=True)
    return processed, attack_count


def import_alerts(db, import_id, expected_alerts):
    predictions = db["predictions"]
    alerts = db["alerts"]
    _ensure_partial_unique_string_index(alerts, "alert_id")

    operations = []
    processed = 0
    cursor = predictions.find(
        {
            "prediction_import_id": import_id,
            "predicted_label": {"$ne": "BENIGN"},
        },
        {
            "_id": 0,
            "prediction_id": 1,
            "prediction_import_id": 1,
            "record_id": 1,
            "true_label": 1,
            "predicted_label": 1,
            "attack_type": 1,
            "score": 1,
            "attack_score": 1,
            "is_attack": 1,
        },
    ).batch_size(ALERT_BATCH_SIZE)

    for prediction in cursor:
        alert_id = f"alert_{prediction['prediction_id']}"
        document = {
            "alert_id": alert_id,
            "prediction_id": prediction["prediction_id"],
            "prediction_import_id": import_id,
            "source_artifact": PREDICTION_SOURCE,
            "record_id": prediction["record_id"],
            "true_label": prediction["true_label"],
            "predicted_label": prediction["predicted_label"],
            "attack_type": prediction["attack_type"],
            "score": prediction["score"],
            "attack_score": prediction["attack_score"],
            "is_attack": prediction["is_attack"],
        }
        operations.append(UpdateOne(
            {"$and": [
                {"alert_id": alert_id},
                {"alert_id": {"$type": "string"}},
            ]},
            {"$set": document},
            upsert=True,
        ))
        processed += 1
        if len(operations) >= ALERT_BATCH_SIZE:
            alerts.bulk_write(operations, ordered=False)
            operations.clear()
            print(f"Alertes générées : {processed:,}/{expected_alerts:,}", flush=True)

    if operations:
        alerts.bulk_write(operations, ordered=False)
    if processed != expected_alerts:
        raise RuntimeError(
            f"Generated {processed} alerts; expected {expected_alerts}"
        )
    print(f"Alertes générées : {processed:,}/{expected_alerts:,}", flush=True)


def import_metrics(db, metrics, confusion_matrix, import_id):
    db["metrics"].replace_one(
        {"document_type": "model_metrics"},
        {
            **metrics,
            "document_type": "model_metrics",
            "prediction_import_id": import_id,
            "source_artifact": METRICS_SOURCE,
        },
        upsert=True,
    )
    db["metrics"].replace_one(
        {"document_type": "confusion_matrix"},
        {
            "document_type": "confusion_matrix",
            "prediction_import_id": import_id,
            "source_artifact": MATRIX_SOURCE,
            "predicted_labels": confusion_matrix["predicted_labels"],
            "matrix": confusion_matrix["matrix"],
        },
        upsert=True,
    )


def load_and_validate_artifacts():
    predictions_path = RESULTS_DIR / "predictions.csv"
    metrics_path = RESULTS_DIR / "metrics.json"
    matrix_path = RESULTS_DIR / "confusion_matrix.csv"

    predictions_bytes = predictions_path.read_bytes()
    predictions_text = predictions_bytes.decode("utf-8-sig")
    import_id = hashlib.sha256(predictions_bytes).hexdigest()

    metrics = json.loads(metrics_path.read_text(encoding="utf-8-sig"))
    if not isinstance(metrics, dict) or not isinstance(metrics.get("dataset"), dict):
        raise ValueError("metrics.json is missing the dataset section")
    expected_rows = metrics["dataset"].get("test_rows")
    if not isinstance(expected_rows, int) or expected_rows < 0:
        raise ValueError("metrics.json has an invalid dataset.test_rows value")

    confusion_matrix = _read_confusion_matrix(
        matrix_path.read_text(encoding="utf-8-sig")
    )
    stats = _validate_predictions(predictions_text, expected_rows, confusion_matrix)
    return predictions_text, metrics, confusion_matrix, import_id, stats


def main():
    predictions_text, metrics, confusion_matrix, import_id, stats = (
        load_and_validate_artifacts()
    )
    print(
        f"Artefacts validés : {stats['rows']:,} lignes; "
        f"import_id={import_id[:12]}…"
    )
    print(
        "Diagnostic record_id : "
        f"{stats['record_ids']:,} valeurs distinctes, "
        f"{stats['repeated_record_ids']:,} répétées, "
        f"{stats['extra_rows_for_repeated_record_ids']:,} lignes au-delà "
        "de la première occurrence; "
        f"{stats['exact_duplicate_rows']:,} lignes exactement identiques; "
        f"{stats['record_ids_with_distinct_predictions']:,} record_id associés "
        "à plusieurs tuples de prédiction."
    )

    client = MongoClient(
        Config.MONGO_URI,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=10000,
        socketTimeoutMS=120000,
    )
    try:
        client.admin.command("ping")
        print(
            f"Connexion MongoDB réussie : base {Config.MONGO_DB_NAME!r}; "
            "collections predictions, metrics, alerts."
        )
        db = client[Config.MONGO_DB_NAME]

        imported_predictions, expected_alerts = import_predictions(
            db, predictions_text, import_id, stats["rows"]
        )
        import_alerts(db, import_id, expected_alerts)
        import_metrics(db, metrics, confusion_matrix, import_id)

        prediction_count = db["predictions"].count_documents({
            "prediction_import_id": import_id,
        })
        alert_count = db["alerts"].count_documents({
            "prediction_import_id": import_id,
        })
        metric_count = db["metrics"].count_documents({
            "prediction_import_id": import_id,
        })
        if prediction_count != imported_predictions:
            raise RuntimeError(
                f"MongoDB stores {prediction_count} active predictions; "
                f"expected {imported_predictions}"
            )
        if alert_count != expected_alerts:
            raise RuntimeError(
                f"MongoDB stores {alert_count} active alerts; "
                f"expected {expected_alerts}"
            )
        if metric_count != 2:
            raise RuntimeError(
                f"MongoDB stores {metric_count} active metric documents; expected 2"
            )

        print(
            "Vérification MongoDB réussie : "
            f"predictions={prediction_count:,}, metrics={metric_count}, "
            f"alerts={alert_count:,} pour cet import."
        )
        for name in ("predictions", "metrics", "alerts"):
            collection = db[name]
            active_count = collection.count_documents({
                "prediction_import_id": import_id,
            })
            total_count = collection.count_documents({})
            print(
                f"Collection {name}: {total_count:,} documents au total "
                f"({active_count:,} pour l'import actif)."
            )
    finally:
        client.close()


if __name__ == "__main__":
    main()
