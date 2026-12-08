
from pymongo import MongoClient
from config import Config

# Création du client MongoDB
client = MongoClient(
    Config.MONGO_URI,
    serverSelectionTimeoutMS=2000,
    connectTimeoutMS=2000,
    socketTimeoutMS=2000,
)

# Sélection de la base de données
db = client[Config.MONGO_DB_NAME]

# Accès aux collections
alerts_collection = db["alerts"]
metrics_collection = db["metrics"]
predictions_collection = db["predictions"]

PREDICTION_SOURCE = "data/ml_results/predictions.csv"


def get_active_prediction_import_id():
    active_metrics = metrics_collection.find_one(
        {"document_type": "model_metrics"},
        {"prediction_import_id": 1},
    )
    return active_metrics.get("prediction_import_id") if active_metrics else None


def active_import_filter(import_id):
    if import_id:
        return {"prediction_import_id": import_id}
    return {"prediction_import_id": "__no_active_prediction_import__"}
