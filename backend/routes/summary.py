from flask import Blueprint, current_app, jsonify, request
from pymongo.errors import PyMongoError

from db import (
    active_import_filter,
    alerts_collection,
    get_active_prediction_import_id,
    metrics_collection,
    predictions_collection,
)

summary_bp = Blueprint("summary", __name__, url_prefix="/api")


@summary_bp.route("/summary", methods=["GET"])
def get_summary():
    if request.args:
        return jsonify({
            "status": "error",
            "message": "This endpoint does not accept query parameters",
        }), 400

    try:
        import_id = get_active_prediction_import_id()
        prediction_filter = active_import_filter(import_id)
        alert_filter = active_import_filter(import_id)
        metric_filter = active_import_filter(import_id)
        summary = {
            "predictions": predictions_collection.count_documents(prediction_filter),
            "alerts": alerts_collection.count_documents(alert_filter),
            "metrics": metrics_collection.count_documents(metric_filter),
            "normal_predictions": predictions_collection.count_documents({
                **prediction_filter,
                "predicted_label": "BENIGN",
            }),
            "attack_predictions": predictions_collection.count_documents({
                **prediction_filter,
                "predicted_label": {
                    "$exists": True,
                    "$nin": ["BENIGN", None, ""],
                },
            }),
        }
    except PyMongoError:
        current_app.logger.exception("Failed to retrieve dashboard summary")
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve dashboard summary",
        }), 500

    return jsonify({
        "status": "success",
        "data": summary,
    }), 200
