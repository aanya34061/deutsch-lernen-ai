"""Operator-only, after checking age, identity and guardianship outside this application.
Run from backend with python -m scripts.verify_guardian ACCOUNT_ID OPAQUE_REVIEW_ID.
Never pass document numbers, names, date of birth or identity files.
"""
import argparse
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from pymongo import MongoClient

from app.config import settings


def main():
    if not settings.FAMILY_REGISTRATION_ENABLED:
        raise SystemExit("New family registrations are closed.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("account_id", type=ObjectId)
    parser.add_argument("review_id", type=ObjectId)
    args = parser.parse_args()
    with MongoClient(settings.MONGODB_URI) as client:
        db = client[settings.MONGODB_DB_NAME]
        if not db.accounts.find_one({"_id": args.account_id, "age_band": "adult", "disabled": False}):
            raise SystemExit("No eligible adult account.")
        if input(f"{db.name}: verified reliable adult identity, account control and parental authority? Type VERIFIED: ") != "VERIFIED":
            raise SystemExit("Review cancelled.")
        now = datetime.now(timezone.utc)
        db.guardian_reviews.create_index("expires", expireAfterSeconds=0)
        db.guardian_reviews.insert_one({"_id": str(args.account_id), "review": str(args.review_id),
                                        "verified": now, "expires": now + timedelta(hours=24)})


if __name__ == "__main__":
    main()
