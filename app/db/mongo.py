from __future__ import annotations

from pymongo import MongoClient
from pymongo.database import Database

from app.core.config import settings


def get_mongo_client() -> MongoClient:
    return MongoClient(
        settings.mongodb_uri,
        serverSelectionTimeoutMS=settings.mongodb_server_selection_timeout_ms,
    )


def get_database(client: MongoClient | None = None) -> Database:
    mongo_client = client if client is not None else get_mongo_client()
    return mongo_client[settings.mongodb_db_name]