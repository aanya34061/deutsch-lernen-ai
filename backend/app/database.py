import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import UpdateOne
from pymongo.errors import OperationFailure, PyMongoError, ServerSelectionTimeoutError
from app.config import settings

logger = logging.getLogger("german_app.database")


@dataclass(frozen=True)
class IndexDefinition:
    identifier: str
    collection: str
    keys: Any
    options: dict[str, Any] = field(default_factory=dict)


# Keep these definitions centralized so startup, readiness, and tests agree on
# which indexes are required. Repeating create_index with the same keys/options
# is idempotent in MongoDB: existing compatible indexes are retained.
REQUIRED_INDEXES = (
    IndexDefinition("accounts.username_unique", "accounts", "username", {"unique": True}),
    IndexDefinition(
        "accounts.google_sub_unique",
        "accounts",
        "google_sub",
        {"unique": True, "partialFilterExpression": {"google_sub": {"$type": "string"}}},
    ),
    IndexDefinition(
        "accounts.email_unique",
        "accounts",
        "email",
        {"unique": True, "partialFilterExpression": {"email": {"$type": "string"}}},
    ),
    IndexDefinition("sessions.token_hash_unique", "sessions", "token_hash", {"unique": True}),
    IndexDefinition("sessions.expires_at_ttl", "sessions", "expires_at", {"expireAfterSeconds": 0}),
    IndexDefinition("oauth_states.state_hash_unique", "oauth_states", "state_hash", {"unique": True}),
    IndexDefinition("oauth_states.expires_at_ttl", "oauth_states", "expires_at", {"expireAfterSeconds": 0}),
    IndexDefinition("request_limits.expires_at_ttl", "request_limits", "expires_at", {"expireAfterSeconds": 0}),
    IndexDefinition("subscriptions.user_id_created_at", "subscriptions", [("user_id", 1), ("created_at", -1)]),
    IndexDefinition("subscription_access.expires_at", "subscription_access", "expires_at"),
    IndexDefinition("price_quotes.expires_at_ttl", "price_quotes", "expires_at", {"expireAfterSeconds": 0}),
    IndexDefinition("price_quotes.user_id_created_at", "price_quotes", [("user_id", 1), ("created_at", -1)]),
    IndexDefinition("payments.provider_order_unique", "payments", [("provider", 1), ("provider_order_id", 1)], {"unique": True, "partialFilterExpression": {"provider_order_id": {"$type": "string"}}}),
    IndexDefinition("payments.provider_payment_unique", "payments", [("provider", 1), ("provider_payment_id", 1)], {"unique": True, "partialFilterExpression": {"provider_payment_id": {"$type": "string"}}}),
    IndexDefinition("payments.provider_user_quote_unique", "payments", [("provider", 1), ("user_id", 1), ("quote_id", 1)], {"unique": True, "partialFilterExpression": {"quote_id": {"$type": "string"}}}),
    IndexDefinition("payments.user_id_created_at", "payments", [("user_id", 1), ("created_at", -1)]),
    IndexDefinition("webhook_events.provider_event_unique", "webhook_events", [("provider", 1), ("event_id", 1)], {"unique": True}),
    IndexDefinition("webhook_events.processing_status_received_at", "webhook_events", [("processing_status", 1), ("received_at", -1)]),
    IndexDefinition("provider_refunds.provider_payment_unique", "provider_refunds", [("provider", 1), ("provider_payment_id", 1)], {"unique": True}),
    IndexDefinition("subscription_audit.user_id_created_at", "subscription_audit", [("user_id", 1), ("created_at", -1)]),
    IndexDefinition("users.username_unique", "users", "username", {"unique": True}),
    IndexDefinition("materials.cefr_level_topic", "materials", [("cefr_level", 1), ("topic", 1)]),
    IndexDefinition("materials.status", "materials", "status"),
    IndexDefinition("materials.user_id_created_at", "materials", [("user_id", 1), ("created_at", -1)]),
    IndexDefinition("materials.user_id_upload_hash", "materials", [("user_id", 1), ("upload_hash", 1)]),
    IndexDefinition("study_notes.user_material_current", "study_notes", [("user_id", 1), ("material_id", 1), ("is_current", 1)]),
    IndexDefinition("study_notes.material_content_hash", "study_notes", [("material_id", 1), ("content_hash", 1)]),
    IndexDefinition("exercises.material_content_hash", "exercises", [("material_id", 1), ("content_hash", 1)]),
    IndexDefinition("knowledge_chunks.material_id", "knowledge_chunks", "material_id"),
    IndexDefinition("knowledge_chunks.cefr_level_topic", "knowledge_chunks", [("cefr_level", 1), ("topic", 1)]),
    IndexDefinition("lessons.cefr_level_order", "lessons", [("cefr_level", 1), ("order", 1)]),
    IndexDefinition("curriculum_modules.module_id_unique", "curriculum_modules", "module_id", {"unique": True}),
    IndexDefinition("curriculum_modules.level_status_order", "curriculum_modules", [("level", 1), ("publication_status", 1), ("order", 1)]),
    IndexDefinition("curriculum_topics.topic_id_unique", "curriculum_topics", "topic_id", {"unique": True}),
    IndexDefinition("curriculum_topics.module_status_order", "curriculum_topics", [("module_id", 1), ("publication_status", 1), ("order", 1)]),
    IndexDefinition("curriculum_lessons.lesson_id_unique", "curriculum_lessons", "lesson_id", {"unique": True}),
    IndexDefinition("curriculum_lessons.cefr_level_order", "curriculum_lessons", [("cefr_level", 1), ("order", 1)]),
    IndexDefinition("exercises.lesson_id_skill", "exercises", [("lesson_id", 1), ("skill", 1)]),
    IndexDefinition("exercise_attempts.user_id_timestamp", "exercise_attempts", [("user_id", 1), ("timestamp", -1)]),
    IndexDefinition("vocabulary.user_id_word_unique", "vocabulary", [("user_id", 1), ("word", 1)], {"unique": True}),
    IndexDefinition("vocabulary.next_review", "vocabulary", "next_review"),
    IndexDefinition("vocabulary_catalog.canonical_word_unique", "vocabulary_catalog", "canonical_word", {"unique": True}),
    IndexDefinition("vocabulary_catalog.level_status", "vocabulary_catalog", [("levels", 1), ("status", 1)]),
    IndexDefinition("vocabulary_catalog.level_alphabetical", "vocabulary_catalog", [("levels", 1), ("word", 1), ("_id", 1)]),
    IndexDefinition("vocabulary_catalog.topics", "vocabulary_catalog", "topics"),
    IndexDefinition("vocabulary_catalog.word_type", "vocabulary_catalog", "word_type"),
    IndexDefinition("vocabulary_catalog.search_word", "vocabulary_catalog", [("word", 1), ("base_word", 1)]),
    IndexDefinition("vocabulary_progress.user_entry_unique", "vocabulary_progress", [("user_id", 1), ("vocabulary_id", 1)], {"unique": True}),
    IndexDefinition("vocabulary_progress.user_due_at", "vocabulary_progress", [("user_id", 1), ("next_review_at", 1)]),
    IndexDefinition("vocabulary_progress.user_status", "vocabulary_progress", [("user_id", 1), ("status", 1)]),
    IndexDefinition("conversations.user_id_timestamp", "conversations", [("user_id", 1), ("timestamp", -1)]),
    IndexDefinition("practice_reading.cefr_level_topic", "practice_reading", [("cefr_level", 1), ("topic", 1)]),
    IndexDefinition("practice_listening.cefr_level_topic", "practice_listening", [("cefr_level", 1), ("topic", 1)]),
    IndexDefinition("listening_resource_completions.user_resource_unique", "listening_resource_completions", [("user_id", 1), ("resource_id", 1)], {"unique": True}),
    IndexDefinition("practice_writing_prompts.cefr_level_topic", "practice_writing_prompts", [("cefr_level", 1), ("topic", 1)]),
    IndexDefinition("writing_drafts.prompt_id_user_id", "writing_drafts", [("prompt_id", 1), ("user_id", 1)]),
    IndexDefinition("writing_submissions.user_id_timestamp", "writing_submissions", [("user_id", 1), ("timestamp", -1)]),
    IndexDefinition("speaking_sessions.user_id_updated_at", "speaking_sessions", [("user_id", 1), ("updated_at", -1)]),
    IndexDefinition("goethe_mock_tests.test_id_unique", "goethe_mock_tests", "test_id", {"unique": True}),
    IndexDefinition("goethe_mock_tests.level_number_unique", "goethe_mock_tests", [ ("level", 1), ("test_number", 1) ], {"unique": True}),
    IndexDefinition("goethe_mock_tests.status_level_number", "goethe_mock_tests", [("status", 1), ("level", 1), ("test_number", 1)]),
    IndexDefinition("goethe_mock_attempts.user_level_status", "goethe_mock_attempts", [("user_id", 1), ("level", 1), ("status", 1)]),
    IndexDefinition("goethe_mock_attempts.one_in_progress_per_level", "goethe_mock_attempts", [("user_id", 1), ("level", 1)], {"unique": True, "partialFilterExpression": {"status": "in_progress"}}),
    IndexDefinition("goethe_mock_attempts.user_submitted_at", "goethe_mock_attempts", [("user_id", 1), ("submitted_at", -1)]),
    IndexDefinition("goethe_mock_attempts.test_submitted_at", "goethe_mock_attempts", [("mock_test_id", 1), ("submitted_at", -1)]),
)


def _new_index_status(status: str = "not_initialized") -> dict[str, Any]:
    return {
        "status": status,
        "required": len(REQUIRED_INDEXES),
        "initialized": 0,
        "failed": 0,
        "failures": [],
    }


class Database:
    client: Optional[AsyncIOMotorClient] = None
    db: Optional[AsyncIOMotorDatabase] = None
    index_initialization: dict[str, Any] = _new_index_status()
    connection_diagnostic: dict[str, Any] = {"stage": "not_started", "category": "not_checked"}

db_instance = Database()


def is_vercel_runtime() -> bool:
    """Return whether this process is running inside a Vercel Function."""
    return os.environ.get("VERCEL", "").lower() in {"1", "true"}


def _safe_connection_diagnostic(exc: Exception, stage: str) -> dict[str, Any]:
    """Classify MongoDB failures without retaining or logging URI-bearing messages."""
    diagnostic: dict[str, Any] = {
        "stage": stage,
        "exception": type(exc).__name__,
        "category": "connection_error",
    }
    code = getattr(exc, "code", None)
    code_name = getattr(exc, "code_name", None)
    if isinstance(code, int):
        diagnostic["code"] = code
    if isinstance(code_name, str) and code_name.replace("_", "").isalnum():
        diagnostic["code_name"] = code_name

    # PyMongo's exception text can contain cluster addresses. Inspect it only in
    # memory and publish a fixed category, never the raw message or host names.
    signals = [str(exc)]
    errors = getattr(exc, "errors", None)
    if isinstance(errors, dict):
        signals.extend(str(error) for error in errors.values())
    message = " ".join(signals).lower()
    if isinstance(exc, OperationFailure) or code in {18, 8000}:
        diagnostic["category"] = "authentication_or_atlas_policy_rejected"
    elif isinstance(exc, ServerSelectionTimeoutError):
        if any(marker in message for marker in ("querysrv", "dns", "name resolution", "getaddrinfo", "srv lookup")):
            diagnostic["category"] = "dns_resolution_failed"
        elif any(marker in message for marker in ("ssl", "tls", "certificate", "handshake")):
            diagnostic["category"] = "tls_handshake_failed"
        elif any(marker in message for marker in ("timed out", "timeout", "network is unreachable", "no route to host", "connection refused")):
            diagnostic["category"] = "network_timeout_or_atlas_ip_access_list"
        else:
            diagnostic["category"] = "server_selection_timeout"
    elif isinstance(exc, PyMongoError):
        diagnostic["category"] = "mongodb_driver_error"
    return diagnostic

async def connect_to_mongo():
    startup_started = time.perf_counter()
    logger.info("Connecting to MongoDB...")
    stage = "client_initialization"
    client: Optional[AsyncIOMotorClient] = None

    # Reuse the module-level client in warm serverless workers. A ping checks
    # that a cached pool is still usable before we rely on it for this lifespan.
    if db_instance.client is not None and db_instance.db is not None:
        try:
            stage = "cached_client_ping"
            await db_instance.client.admin.command("ping")
            db_instance.connection_diagnostic = {"stage": "ready", "category": "none"}
            if db_instance.index_initialization.get("status") != "initialized":
                await init_db_indexes()
            logger.info("Reusing cached MongoDB connection pool.")
            logger.info("MongoDB warm startup complete (duration_ms=%d).", int((time.perf_counter() - startup_started) * 1000))
            return
        except Exception as exc:
            db_instance.connection_diagnostic = _safe_connection_diagnostic(exc, stage)
            logger.warning(
                "Cached MongoDB connection is unavailable (stage=%s category=%s).",
                stage,
                db_instance.connection_diagnostic["category"],
            )
            try:
                db_instance.client.close()
            except Exception:
                pass
            db_instance.client = None
            db_instance.db = None

    try:
        client = AsyncIOMotorClient(
            settings.MONGODB_URI,
            # BSON datetimes represent UTC. Keep decoded values timezone-aware so
            # subscription/session code can safely compare them with UTC now().
            tz_aware=True,
            serverSelectionTimeoutMS=3000,
            connectTimeoutMS=2500,
            maxPoolSize=10,
            minPoolSize=0,
            maxIdleTimeMS=60000,
        )
        # Verify connection
        stage = "authentication_and_ping"
        await client.admin.command('ping')
        logger.info("MongoDB authenticated (duration_ms=%d).", int((time.perf_counter() - startup_started) * 1000))
        stage = "database_selection"
        db_instance.client = client
        db_instance.db = client[settings.MONGODB_DB_NAME]
        db_instance.connection_diagnostic = {"stage": "ready", "category": "none"}
        logger.info(f"Successfully connected to MongoDB database: {settings.MONGODB_DB_NAME}")
        stage = "index_initialization"
        await init_db_indexes()
        logger.info("MongoDB indexes ready (duration_ms=%d).", int((time.perf_counter() - startup_started) * 1000))
        if is_vercel_runtime():
            # Vercel may reuse a Python worker across requests. Runtime startup must
            # not run deployment-time content migrations/seeds on every invocation.
            logger.info("Skipping deployment data initialization in Vercel request runtime.")
        else:
            stage = "startup_data_initialization"
            await hide_legacy_demo_records()
            await mark_interrupted_material_processing()
            await seed_initial_data_if_empty()
            await seed_practice_data_if_empty()
            await seed_goethe_mock_tests()
        logger.info("MongoDB startup complete (duration_ms=%d).", int((time.perf_counter() - startup_started) * 1000))
    except Exception as e:
        diagnostic = _safe_connection_diagnostic(e, stage)
        db_instance.connection_diagnostic = diagnostic
        db_instance.client = None
        db_instance.db = None
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
        logger.error(
            "MongoDB startup failed (stage=%s exception=%s code=%s code_name=%s category=%s).",
            diagnostic["stage"],
            diagnostic["exception"],
            diagnostic.get("code"),
            diagnostic.get("code_name"),
            diagnostic["category"],
        )
        if settings.APP_ENV.lower() == "production":
            raise RuntimeError("Production MongoDB connection failed; verify MONGODB_URI and network access.") from e

async def close_mongo_connection():
    # Keep the Motor pool alive between warm serverless invocations. Vercel
    # retires the worker/process itself; closing it at each ASGI lifespan end
    # forces every request to reconnect and reinitialize indexes.
    if is_vercel_runtime():
        logger.info("Keeping MongoDB pool open for Vercel worker reuse.")
        return
    if db_instance.client is not None:
        logger.info("Closing MongoDB connection...")
        db_instance.client.close()
        db_instance.client = None
        db_instance.db = None
        db_instance.connection_diagnostic = {"stage": "closed", "category": "not_connected"}
        logger.info("MongoDB connection closed.")

def get_db() -> AsyncIOMotorDatabase:
    if db_instance.db is None:
        raise RuntimeError("Database connection not initialized")
    return db_instance.db

def get_collection(collection_name: str):
    return get_db()[collection_name]

async def check_db_health() -> dict:
    index_status = {
        **db_instance.index_initialization,
        "failures": [dict(failure) for failure in db_instance.index_initialization["failures"]],
    }
    if db_instance.client is None:
        diagnostic = dict(db_instance.connection_diagnostic)
        return {
            "status": "disconnected",
            "error": "MongoDB connection is not initialized",
            "diagnostic": diagnostic,
            "indexes": index_status,
        }
    try:
        await db_instance.client.admin.command('ping')
        return {"status": "connected", "database": settings.MONGODB_DB_NAME, "indexes": index_status}
    except Exception as e:
        diagnostic = _safe_connection_diagnostic(e, "health_ping")
        db_instance.connection_diagnostic = diagnostic
        logger.warning(
            "MongoDB health check failed (exception=%s category=%s).",
            diagnostic["exception"], diagnostic["category"],
        )
        return {
            "status": "error",
            "error": "MongoDB health check failed",
            "diagnostic": diagnostic,
            "indexes": index_status,
        }

async def init_db_indexes():
    """Attempt every required index and retain sanitized initialization status."""
    db_instance.index_initialization = _new_index_status("initializing")
    try:
        db = get_db()
    except Exception as exc:
        failure = {"index": "database", "exception": type(exc).__name__}
        db_instance.index_initialization = {
            **_new_index_status("failed"),
            "failed": 1,
            "failures": [failure],
        }
        logger.error(
            "MongoDB index initialization failed (index=%s exception_class=%s)",
            failure["index"], failure["exception"],
        )
        return dict(db_instance.index_initialization)

    failures = []
    collection_locks = {
        name: asyncio.Lock() for name in {index.collection for index in REQUIRED_INDEXES}
    }
    concurrency_limit = asyncio.Semaphore(10)

    async def create_required_index(index: IndexDefinition) -> Optional[dict[str, str]]:
        # Keep index builds for each collection ordered while allowing separate
        # collections to initialize concurrently within the Mongo client pool.
        async with concurrency_limit:
            async with collection_locks[index.collection]:
                try:
                    await db[index.collection].create_index(index.keys, **index.options)
                    return None
                except Exception as exc:
                    failure = {"index": index.identifier, "exception": type(exc).__name__}
                    logger.error(
                        "MongoDB index initialization failed (index=%s exception_class=%s)",
                        index.identifier, type(exc).__name__,
                    )
                    return failure

    results = await asyncio.gather(*(create_required_index(index) for index in REQUIRED_INDEXES))
    failures.extend(failure for failure in results if failure is not None)
    initialized = len(REQUIRED_INDEXES) - len(failures)

    status = "failed" if failures else "initialized"
    db_instance.index_initialization = {
        "status": status,
        "required": len(REQUIRED_INDEXES),
        "initialized": initialized,
        "failed": len(failures),
        "failures": failures,
    }
    if failures:
        logger.error(
            "MongoDB index initialization incomplete (initialized=%d required=%d failed=%d)",
            initialized, len(REQUIRED_INDEXES), len(failures),
        )
    else:
        logger.info("MongoDB index initialization complete (initialized=%d required=%d)", initialized, len(REQUIRED_INDEXES))
    return dict(db_instance.index_initialization)

async def hide_legacy_demo_records():
    """Label known legacy records and assign unowned records to this single-user app owner."""
    try:
        db = get_db()
        # Preserve pre-auth single-learner uploads and attach legacy ownership.
        # Never classify or delete a material based on its title.
        await db.materials.update_many(
            {"user_id": {"$exists": False}, "is_seeded": {"$ne": True}},
            {"$set": {"user_id": "default"}},
        )
        # Earlier speaking sessions recorded a fixed score and fixed duration instead
        # of an evaluated result. Keep those records in MongoDB, but exclude them from
        # real learner metrics.
        await db.exercise_attempts.update_many(
            {"skill": "speaking", "exercise_id": {"$regex": "^spk_"}, "score": 90, "time_spent_seconds": 30},
            {"$set": {"is_seeded": True}},
        )
        legacy_user = await db.users.find_one({"username": "learner", "streak_days": 4})
        if legacy_user:
            legacy_user_id = str(legacy_user["_id"])
            await db.users.update_one({"_id": legacy_user["_id"]}, {"$set": {"is_seeded": True}})
            await db.progress.update_many({"user_id": legacy_user_id}, {"$set": {"is_seeded": True}})
            await db.vocabulary.update_many(
                {"user_id": legacy_user_id, "word": {"$in": ["der Apfel", "das Buch", "die Zeitung", "sprechen", "der Bahnhof"]}},
                {"$set": {"is_seeded": True}},
            )
    except Exception as e:
        logger.warning("Could not label legacy demo records (%s).", type(e).__name__)

async def mark_interrupted_material_processing():
    """Make interrupted background jobs visibly retryable after an app restart."""
    try:
        await get_db().materials.update_many(
            {"user_id": {"$exists": True}, "is_seeded": {"$ne": True}, "processing_status": {"$in": ["extracting", "indexing", "analyzing", "generating_notes", "generating_questions"]}},
            {"$set": {
                "processing_status": "failed",
                "processing_error": "Processing was interrupted by an application restart. Retry to continue.",
            }},
        )
    except Exception as e:
        logger.warning("Could not recover interrupted material processing (%s).", type(e).__name__)

async def seed_initial_data_if_empty():
    """Idempotently import authored curriculum without touching learner progress."""
    try:
        from app.data.curriculum_manifest import get_curriculum_manifest
        db = get_db()
        manifest = get_curriculum_manifest()
        for collection_name, key, records in (
            ("curriculum_modules", "module_id", manifest["modules"]),
            ("curriculum_topics", "topic_id", manifest["topics"]),
            ("curriculum_lessons", "lesson_id", manifest["lessons"]),
        ):
            collection = db[collection_name]
            active_ids = [record[key] for record in records]
            existing_records = await collection.find(
                {key: {"$in": active_ids}},
                {"_id": 0, key: 1, "is_manually_edited": 1},
            ).to_list(length=None)
            existing_by_id = {record[key]: record for record in existing_records}
            updates = []
            for record in records:
                current = existing_by_id.get(record[key])
                if current and current.get("is_manually_edited"):
                    # Keep edited curriculum bodies and metadata intact.
                    continue
                if current:
                    # The filter also protects an edit made after the prefetch.
                    updates.append(UpdateOne(
                        {key: record[key], "is_manually_edited": {"$ne": True}},
                        {"$set": record},
                    ))
                else:
                    # Set-on-insert makes concurrent cold starts idempotent.
                    updates.append(UpdateOne(
                        {key: record[key]}, {"$setOnInsert": record}, upsert=True,
                    ))
            if updates:
                await collection.bulk_write(updates, ordered=False)
        # Keep old authored records out of the active catalog when a curriculum
        # revision moves or retires a topic. Archive them instead of deleting
        # them so any historical progress references remain intact.
        for collection_name, key, records in (
            ("curriculum_modules", "module_id", manifest["modules"]),
            ("curriculum_topics", "topic_id", manifest["topics"]),
            ("curriculum_lessons", "lesson_id", manifest["lessons"]),
        ):
            active_ids = [record[key] for record in records]
            await db[collection_name].update_many(
                {
                    "content_source": "manifest",
                    "is_manually_edited": {"$ne": True},
                    key: {"$nin": active_ids},
                },
                {"$set": {"publication_status": "archived"}},
            )
        logger.info(
            "Curriculum imported: %s modules, %s topics, %s lessons.",
            len(manifest["modules"]), len(manifest["topics"]), len(manifest["lessons"]),
        )
    except Exception as e:
        logger.error("Could not seed authored curriculum (%s).", type(e).__name__)

async def seed_practice_data_if_empty():
    """Seeds starter reading, listening, writing, and speaking exercises if empty."""
    try:
        db = get_db()
        from app.data.practice_reading_data import STARTING_READING_EXERCISES
        from app.data.practice_listening_data import STARTING_LISTENING_EXERCISES
        from app.data.practice_writing_data import STARTING_WRITING_PROMPTS
        from app.data.practice_speaking_data import STARTING_SPEAKING_SCENARIOS

        # Keep starter reading content current for existing databases while preserving
        # any records explicitly marked as user-created.
        reading_ids = [exercise["id"] for exercise in STARTING_READING_EXERCISES]
        existing_reading = await db.practice_reading.find(
            {"id": {"$in": reading_ids}}, {"_id": 1, "id": 1, "is_seeded": 1},
        ).to_list(length=None)
        existing_reading_by_id = {exercise["id"]: exercise for exercise in existing_reading}
        reading_updates = []
        for exercise in STARTING_READING_EXERCISES:
            existing = existing_reading_by_id.get(exercise["id"])
            if existing and existing.get("is_seeded") is False:
                continue
            if existing:
                reading_updates.append(UpdateOne(
                    {"_id": existing["_id"], "is_seeded": {"$ne": False}},
                    {"$set": exercise},
                ))
            else:
                reading_updates.append(UpdateOne(
                    {"id": exercise["id"]}, {"$setOnInsert": exercise}, upsert=True,
                ))
        if reading_updates:
            await db.practice_reading.bulk_write(reading_updates, ordered=False)
        reading_seeded_count = len(reading_updates)
        if reading_seeded_count:
            logger.info(f"Seeded or refreshed {reading_seeded_count} reading practice exercises.")

        if await db.practice_listening.count_documents({}) == 0:
            await db.practice_listening.insert_many([{**item, "is_seeded": True} for item in STARTING_LISTENING_EXERCISES])
            logger.info(f"Seeded {len(STARTING_LISTENING_EXERCISES)} listening practice exercises.")
        else:
            await db.practice_listening.update_many(
                {"id": {"$in": [item["id"] for item in STARTING_LISTENING_EXERCISES]}, "is_seeded": {"$exists": False}},
                {"$set": {"is_seeded": True}},
            )

        if await db.practice_writing_prompts.count_documents({}) == 0:
            await db.practice_writing_prompts.insert_many([{**item, "is_seeded": True} for item in STARTING_WRITING_PROMPTS])
            logger.info(f"Seeded {len(STARTING_WRITING_PROMPTS)} writing practice prompts.")
        else:
            await db.practice_writing_prompts.update_many(
                {"id": {"$in": [item["id"] for item in STARTING_WRITING_PROMPTS]}, "is_seeded": {"$exists": False}},
                {"$set": {"is_seeded": True}},
            )

        if await db.practice_speaking_scenarios.count_documents({}) == 0:
            await db.practice_speaking_scenarios.insert_many([{**item, "is_seeded": True} for item in STARTING_SPEAKING_SCENARIOS])
            logger.info(f"Seeded {len(STARTING_SPEAKING_SCENARIOS)} speaking practice scenarios.")
        else:
            await db.practice_speaking_scenarios.update_many(
                {"id": {"$in": [item["id"] for item in STARTING_SPEAKING_SCENARIOS]}, "is_seeded": {"$exists": False}},
                {"$set": {"is_seeded": True}},
            )

    except Exception as e:
        logger.error("Error seeding practice data (%s).", type(e).__name__)


async def seed_goethe_mock_tests():
    """Insert original starter tests once; never overwrite admin-edited content."""
    try:
        from app.data.goethe_mock_tests import get_initial_goethe_tests

        tests = get_initial_goethe_tests()
        now = datetime.now(timezone.utc)
        collection = get_db().goethe_mock_tests
        updates = []
        for test in tests:
            test["created_at"] = now
            test["updated_at"] = now
            test["published_at"] = now
            updates.append(UpdateOne(
                {"test_id": test["test_id"]}, {"$setOnInsert": test}, upsert=True,
            ))
        if updates:
            await collection.bulk_write(updates, ordered=False)
        logger.info("Goethe practice content ready (%s original tests).", len(tests))
    except Exception as exc:
        logger.exception("Could not seed Goethe mock tests (%s).", type(exc).__name__)
