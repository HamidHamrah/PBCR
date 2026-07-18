import argparse
import logging
from db_connection import get_database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def delete_matching_collections(substring: str):
    """
    Deletes MongoDB collections whose names contain the given substring.
    Uses the shared MongoDB connection from db_connection.py
    """
    db = get_database()
    collections = db.list_collection_names()

    logger.info(f"🔍 Searching for collections containing: '{substring}'")

    matched = [name for name in collections if substring in name]

    if not matched:
        logger.info("❌ No matching collections found.")
        return

    for name in matched:
        logger.info(f"🗑️ Deleting collection: {name}")
        db.drop_collection(name)

    logger.info("✅ Done.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Delete MongoDB collections containing a substring.")
    parser.add_argument("--substring", help="Substring to match in collection names (case-sensitive)")

    args = parser.parse_args()

    delete_matching_collections(args.substring)