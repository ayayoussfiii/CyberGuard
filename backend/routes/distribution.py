from flask import Blueprint, current_app, jsonify, request
from pymongo.errors import PyMongoError

from db import active_import_filter, get_active_prediction_import_id, predictions_collection

distribution_bp = Blueprint("distribution", __name__, url_prefix="/api")


def _count_by(field, scope, attacks_only=False):
    pipeline = [{"$match": scope}]
    if attacks_only:
        pipeline.append({"$match": {"predicted_label": {"$nin": ["BENIGN", "NORMAL"]}}})
    pipeline.extend([
        {"$group": {"_id": f"${field}", "count": {"$sum": 1}}},
        {"$sort": {"count": -1, "_id": 1}},
    ])
    return [
        {"value": item["_id"], "count": item["count"]}
        for item in predictions_collection.aggregate(pipeline)
    ]


@distribution_bp.route("/distribution", methods=["GET"])
def get_distribution():
    if request.args:
        return jsonify({
            "status": "error",
            "message": "This endpoint does not accept query parameters",
        }), 400

    try:
        scope = active_import_filter(get_active_prediction_import_id())
        distribution = {
            "by_predicted_label": _count_by("predicted_label", scope),
            "by_attack_type": _count_by("predicted_label", scope, attacks_only=True),
        }
    except PyMongoError:
        current_app.logger.exception("Failed to retrieve prediction distribution")
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve prediction distribution",
        }), 500

    return jsonify({
        "status": "success",
        "data": distribution,
    }), 200
