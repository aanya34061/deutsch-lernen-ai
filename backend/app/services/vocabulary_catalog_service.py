"""Shared CEFR vocabulary catalog and account-owned review progress."""

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from bson import ObjectId

from app.database import get_db
from app.security import current_user_id

LEVELS = ("A1", "A2", "B1")


def _serialize(
    doc: dict[str, Any], progress: Optional[dict[str, Any]] = None,
    level: Optional[str] = None,
) -> dict[str, Any]:
    result = {key: value for key, value in doc.items() if key != "_id"}
    result["id"] = str(doc.get("_id", doc.get("id", "")))
    if level:
        contexts = [context for context in doc.get("level_contexts", []) if context.get("level") == level]
        contextual_topics = sorted({context["topic"] for context in contexts if context.get("topic")})
        result["selected_level"] = level
        result["selected_topics"] = contextual_topics or doc.get("topics", [])
    state = progress or {}
    result["progress"] = {
        "status": state.get("status", "new"),
        "favorite": bool(state.get("favorite", False)),
        "last_studied_at": state.get("last_studied_at"),
        "next_review_at": state.get("next_review_at"),
        "correct_count": int(state.get("correct_count", 0)),
        "incorrect_count": int(state.get("incorrect_count", 0)),
        "review_count": int(state.get("review_count", 0)),
    }
    return result


class VocabularyCatalogService:
    @staticmethod
    async def summary() -> dict[str, Any]:
        db = get_db()
        user_id = current_user_id()
        catalog = db.vocabulary_catalog
        progress_collection = db.vocabulary_progress
        levels = {}
        topic_counts: dict[str, dict[str, int]] = {level: {} for level in LEVELS}
        for level in LEVELS:
            # Draft source headwords remain visible to learners with an explicit
            # review badge; publication is not used as a visibility gate.
            query = {"levels": level, "exclude_from_learning": {"$ne": True}}
            total = await catalog.count_documents(query)
            learned_ids = await catalog.distinct("_id", query)
            learned = await progress_collection.count_documents({
                "user_id": user_id,
                "vocabulary_id": {"$in": learned_ids},
                "status": "learned",
            }) if learned_ids else 0
            levels[level] = {
                "total": total,
                "learned": learned,
                "remaining": max(0, total - learned),
                "progress_percent": round(learned * 100 / total) if total else 0,
            }
            async for row in catalog.find(query, {"topics": 1, "level_contexts": 1}):
                contexts = [context for context in row.get("level_contexts", []) if context.get("level") == level]
                selected_topics = {context["topic"] for context in contexts if context.get("topic")}
                if not selected_topics:
                    selected_topics = set(row.get("topics", []))
                for selected_topic in selected_topics:
                    topic_counts[level][selected_topic] = topic_counts[level].get(selected_topic, 0) + 1
        return {"levels": levels, "topics": topic_counts}

    @staticmethod
    async def list_entries(
        *, level: Optional[str] = None, topic: Optional[str] = None,
        word_type: Optional[str] = None, status: Optional[str] = None,
        favorite: Optional[bool] = None, search: Optional[str] = None,
        sort: str = "alphabetical", offset: int = 0, limit: int = 40,
        due_only: bool = False,
    ) -> dict[str, Any]:
        db = get_db()
        user_id = current_user_id()
        query: dict[str, Any] = {"exclude_from_learning": {"$ne": True}}
        clauses = []
        if level:
            level = level.upper()
            query["levels"] = level
        if topic:
            if level:
                clauses.append({"$or": [
                    {"level_contexts": {"$elemMatch": {"level": level, "topic": topic}}},
                    {"level_contexts": {"$exists": False}, "topics": topic},
                ]})
            else:
                query["topics"] = topic
        if word_type:
            query["word_type"] = word_type
        if search:
            safe_search = re.escape(search.strip())[:80]
            search_fields = [
                {"word": {"$regex": safe_search, "$options": "i"}},
                {"base_word": {"$regex": safe_search, "$options": "i"}},
                {"meaning_en": {"$regex": safe_search, "$options": "i"}},
            ]
            if level:
                search_fields.extend([
                    {"level_contexts": {"$elemMatch": {"level": level, "topic": {"$regex": safe_search, "$options": "i"}}}},
                    {"level_contexts": {"$exists": False}, "topics": {"$regex": safe_search, "$options": "i"}},
                ])
            else:
                search_fields.append({"topics": {"$regex": safe_search, "$options": "i"}})
            clauses.append({"$or": search_fields})
        if clauses:
            query["$and"] = clauses
        user_progress = db.vocabulary_progress
        included_ids = None
        excluded_ids = []
        if status:
            ids = await user_progress.distinct("vocabulary_id", {"user_id": user_id, "status": status})
            included_ids = set(ids)
        if favorite is not None:
            ids = await user_progress.distinct("vocabulary_id", {"user_id": user_id, "favorite": True})
            if favorite:
                included_ids = set(ids) if included_ids is None else included_ids.intersection(ids)
            else:
                excluded_ids = ids
        if due_only:
            now = datetime.now(timezone.utc)
            ids = await user_progress.distinct("vocabulary_id", {"user_id": user_id, "$or": [
                {"status": "needs_revision"},
                {"next_review_at": {"$lte": now}},
            ]})
            included_ids = set(ids) if included_ids is None else included_ids.intersection(ids)
        if included_ids is not None:
            query["_id"] = {"$in": list(included_ids)}
        if excluded_ids:
            if "_id" in query:
                query["_id"]["$nin"] = excluded_ids
            else:
                query["_id"] = {"$nin": excluded_ids}
        total = await db.vocabulary_catalog.count_documents(query)
        ordering = [("word", 1), ("_id", 1)] if sort == "alphabetical" else [("updated_at", -1), ("word", 1), ("_id", 1)]
        cursor = db.vocabulary_catalog.find(query).sort(ordering).skip(offset).limit(limit)
        docs = await cursor.to_list(length=limit)
        ids = [doc["_id"] for doc in docs]
        states = {}
        async for state in user_progress.find({"user_id": user_id, "vocabulary_id": {"$in": ids}}):
            states[state["vocabulary_id"]] = state
        return {"items": [_serialize(doc, states.get(doc["_id"]), level=level) for doc in docs], "total": total, "offset": offset, "limit": limit}

    @staticmethod
    async def get_entry(entry_id: str) -> Optional[dict[str, Any]]:
        db = get_db()
        query = {"_id": ObjectId(entry_id)} if ObjectId.is_valid(entry_id) else {"canonical_word": entry_id}
        doc = await db.vocabulary_catalog.find_one({**query, "exclude_from_learning": {"$ne": True}})
        if not doc:
            return None
        state = await db.vocabulary_progress.find_one({"user_id": current_user_id(), "vocabulary_id": doc["_id"]})
        return _serialize(doc, state)

    @staticmethod
    async def update_progress(entry_id: str, *, status: Optional[str] = None, favorite: Optional[bool] = None) -> Optional[dict[str, Any]]:
        db = get_db()
        query = {"_id": ObjectId(entry_id)} if ObjectId.is_valid(entry_id) else {"canonical_word": entry_id}
        entry = await db.vocabulary_catalog.find_one({**query, "exclude_from_learning": {"$ne": True}})
        if not entry:
            return None
        user_id = current_user_id()
        now = datetime.now(timezone.utc)
        values: dict[str, Any] = {"updated_at": now}
        if favorite is not None:
            values["favorite"] = favorite
        if status is not None:
            values["status"] = status
            # A status control is a learner's review queue choice, not evidence of mastery.
            if status == "learned":
                return None
        initial = {"user_id": user_id, "vocabulary_id": entry["_id"], "created_at": now}
        if status is None:
            initial["status"] = "new"
        await db.vocabulary_progress.update_one(
            {"user_id": user_id, "vocabulary_id": entry["_id"]},
            {"$set": values, "$setOnInsert": initial},
            upsert=True,
        )
        return await VocabularyCatalogService.get_entry(str(entry["_id"]))

    @staticmethod
    async def submit_review(entry_id: str, correct: bool) -> Optional[dict[str, Any]]:
        db = get_db()
        query = {"_id": ObjectId(entry_id)} if ObjectId.is_valid(entry_id) else {"canonical_word": entry_id}
        entry = await db.vocabulary_catalog.find_one({**query, "exclude_from_learning": {"$ne": True}})
        if not entry:
            return None
        user_id = current_user_id()
        now = datetime.now(timezone.utc)
        existing = await db.vocabulary_progress.find_one({"user_id": user_id, "vocabulary_id": entry["_id"]}) or {}
        correct_count = int(existing.get("correct_count", 0)) + int(correct)
        incorrect_count = int(existing.get("incorrect_count", 0)) + int(not correct)
        streak = int(existing.get("correct_streak", 0)) + 1 if correct else 0
        interval_days = (1, 3, 7, 14, 30)[min(streak - 1, 4)] if correct else 1
        status = "learned" if correct and streak >= 5 else ("learning" if correct else "needs_revision")
        history = list(existing.get("review_history", []))[-19:]
        history.append({"reviewed_at": now, "correct": correct})
        await db.vocabulary_progress.update_one(
            {"user_id": user_id, "vocabulary_id": entry["_id"]},
            {"$set": {
                "user_id": user_id, "vocabulary_id": entry["_id"], "status": status,
                "correct_count": correct_count, "incorrect_count": incorrect_count,
                "review_count": int(existing.get("review_count", 0)) + 1, "correct_streak": streak,
                "last_studied_at": now, "next_review_at": now + timedelta(days=interval_days),
                "review_history": history, "updated_at": now,
            }, "$setOnInsert": {"created_at": now, "favorite": False}}, upsert=True,
        )
        return await VocabularyCatalogService.get_entry(str(entry["_id"]))

    @staticmethod
    async def admin_list(*, level: Optional[str] = None, topic: Optional[str] = None, search: Optional[str] = None, offset: int = 0, limit: int = 50) -> dict[str, Any]:
        db = get_db()
        query: dict[str, Any] = {}
        if level: query["levels"] = level.upper()
        if topic: query["topics"] = topic
        if search:
            value = re.escape(search.strip())[:80]
            query["$or"] = [{"word": {"$regex": value, "$options": "i"}}, {"meaning_en": {"$regex": value, "$options": "i"}}]
        total = await db.vocabulary_catalog.count_documents(query)
        docs = await db.vocabulary_catalog.find(query).sort("word", 1).skip(offset).limit(limit).to_list(length=limit)
        return {"items": [_serialize(doc) for doc in docs], "total": total, "offset": offset, "limit": limit}

    @staticmethod
    async def upsert_catalog_entry(data: dict[str, Any]) -> dict[str, Any]:
        db = get_db()
        now = datetime.now(timezone.utc)
        word = data["word"].strip()
        canonical = data.get("canonical_word") or f"{(data.get('article') or '').casefold()}:{(data.get('base_word') or word).casefold()}"
        record = {**data, "word": word, "canonical_word": canonical, "base_word": data.get("base_word") or word,
                  "created_at": data.get("created_at", now), "updated_at": now}
        await db.vocabulary_catalog.update_one({"canonical_word": canonical}, {"$set": record}, upsert=True)
        saved = await db.vocabulary_catalog.find_one({"canonical_word": canonical})
        return _serialize(saved)
