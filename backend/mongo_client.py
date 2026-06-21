import os
from pymongo import MongoClient

MONGO_URI = os.getenv("mongo_connection_string", "")
MONGO_DB = os.getenv("mongo_database", "")
MONGO_COLLECTION = os.getenv("mongo_collection", "")

_client: MongoClient | None = None


def _get_collection():
    global _client
    if _client is None:
        _client = MongoClient(MONGO_URI)
    return _client[MONGO_DB][MONGO_COLLECTION]


def get_document_ids(session_ids: list[str]) -> dict[str, str]:
    """
    Batch lookup: returns {session_id: document_id} for all found sessions.
    """
    if not session_ids:
        return {}
    docs = _get_collection().find(
        {"session_id": {"$in": session_ids}},
        {"_id": 1, "session_id": 1},
    )
    return {doc["session_id"]: str(doc["_id"]) for doc in docs}
