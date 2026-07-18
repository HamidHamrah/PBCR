# db_connection.py
import os
from pymongo import MongoClient
from dotenv import load_dotenv
import logging

logger = logging.getLogger(__name__)

# Load environment variables once
load_dotenv()

# -------------------------------------------------------------------
# MongoDB Configuration
# -------------------------------------------------------------------
MONGO_USER = os.getenv("MONGO_INITDB_ROOT_USERNAME")
MONGO_PASS = os.getenv("MONGO_INITDB_ROOT_PASSWORD")
MONGO_PORT = os.getenv("MONGO_DB_PORT", "27017")
MONGO_HOST = os.getenv("MONGO_HOST", "localhost")
MONGO_DB_NAME = "BGP_DATA"

# -------------------------------------------------------------------
# Singleton MongoClient (shared across modules)
# -------------------------------------------------------------------
_client = None


def get_mongo_client() -> MongoClient:
    """
    Return a singleton MongoClient instance.
    Ensures connection pooling and reuse across router/routepolicy modules.
    """
    global _client
    if _client is None:
        mongo_uri = (
            f"mongodb://{MONGO_USER}:{MONGO_PASS}@{MONGO_HOST}:{MONGO_PORT}/"
            f"{MONGO_DB_NAME}?authSource=admin"
        )
        _client = MongoClient(mongo_uri)
        logger.info("✅ Connected to MongoDB at %s:%s", MONGO_HOST, MONGO_PORT)
    return _client


def get_database():
    """Shortcut to return the BGP_DATA database."""
    return get_mongo_client()[MONGO_DB_NAME]


def get_collection(collection_name: str):
    """Return a collection handle from the default database."""
    db = get_database()
    return db[collection_name]

def get_bgptable_collection(suffix="bgp_route_table"):
    db = get_database()
    collections = [c for c in db.list_collection_names() if c.endswith(suffix)]
    if not collections:
        raise ValueError(f"No collections found ending with '{suffix}'.")
    collections.sort()
    return collections[-1]