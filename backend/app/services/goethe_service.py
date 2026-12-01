"""Server-authoritative Goethe-format exam tests and learner attempts."""
import json
import logging
import re
import uuid
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.config import settings
from app.database import get_db
from app.security import current_user, current_user_id
from app.services.ollama_service import OllamaService
from app.services.subscription_service import has_active_subscription

logger = logging.getLogger("german_app.goethe")
MODULES = ("hoeren", "lesen", "schreiben", "sprechen")
LEVELS = {"A1", "A2", "B1"}
_SPACE = re.compile(r"\s+")


def _now():
    return datetime.now(timezone.utc)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """PyMongo returns UTC datetimes as naive values unless tz_aware is enabled."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _iso_utc(value: Optional[datetime]) -> Optional[str]:
    normalized = _as_utc(value)
    return normalized.isoformat() if normalized else None


def _normalize(value: Any) -> str:
    return _SPACE.sub(" ", re.sub(r"[^\wäöüß ]", "", str(value).lower())).strip()


def public_test(document: dict, reveal_answers: bool = False) -> dict:
    """Copy test content and remove all scoring keys for learner responses."""
    test = deepcopy(document)
    test.pop("_id", None)
    if not reveal_answers:
        for module in test.get("modules", {}).values():
            for task in module.get("tasks", []):
                for question in task.get("questions", []):
                    question.pop("correct_answer", None)
                    question.pop("explanation_en", None)
    return test


def validate_test_content(level: str, modules: dict) -> tuple[bool, str]:
    if level not in LEVELS or not isinstance(modules, dict) or set(modules) != set(MODULES):
        return False, "A test must define Hören, Lesen, Schreiben, and Sprechen modules."
    seen_ids = set()
    for module_id in MODULES:
        module = modules.get(module_id)
        if (not isinstance(module, dict) or not isinstance(module.get("tasks"), list)
                or not module["tasks"] or not isinstance(module.get("duration_minutes"), int)
                or module["duration_minutes"] < 1 or module["duration_minutes"] > 200):
            return False, f"{module_id} must contain at least one task."
        module_points = 0
        for task in module["tasks"]:
            if not isinstance(task, dict) or not task.get("task_id") or not task.get("instructions"):
                return False, f"Every {module_id} task needs a task_id and instructions."
            if task["task_id"] in seen_ids:
                return False, "Task IDs must be unique in a mock test."
            seen_ids.add(task["task_id"])
            if module_id == "hoeren" and not task.get("audio_script"):
                return False, "Each listening task needs an original audio script."
            if module_id == "lesen" and not task.get("source_text"):
                return False, "Each reading task needs a source text."
            if module_id in {"schreiben", "sprechen"} and not task.get("rubric"):
                return False, f"Each {module_id} task needs a scoring rubric."
            questions = task.get("questions", [])
            if module_id in {"hoeren", "lesen"} and not questions:
                return False, f"Each {module_id} task needs questions."
            for question in questions:
                if not all(question.get(key) is not None for key in ("id", "prompt", "correct_answer")):
                    return False, "Objective questions need an ID, prompt, and answer key."
                question_type = question.get("type", "multiple_choice")
                options = question.get("options", [])
                if question_type not in {"multiple_choice", "true_false", "matching", "fill_blank"}:
                    return False, "Unsupported objective question type."
                if question_type != "fill_blank" and (not isinstance(options, list) or not options or not any(_normalize(option) == _normalize(question["correct_answer"]) for option in options)):
                    return False, "Objective answer keys must match one of the provided options."
                if question_type == "fill_blank" and options:
                    return False, "Fill-in-the-blank questions should not provide answer options."
                points = question.get("points", 1)
                if not isinstance(points, (int, float)) or points <= 0:
                    return False, "Question points must be positive."
                module_points += points
                if question["id"] in seen_ids:
                    return False, "Task and question IDs must be unique."
                seen_ids.add(question["id"])
        if module_id in {"hoeren", "lesen"} and module_points != 25:
            return False, f"{module_id} objective questions must total 25 points."
    return True, "Valid mock test content."


def _attempt_owned(attempt_id: str):
    return get_db().goethe_mock_attempts.find_one({"_id": attempt_id, "user_id": current_user_id()})


def _question_ids(test: dict) -> set[str]:
    identifiers = set()
    for module in test.get("modules", {}).values():
        for task in module.get("tasks", []):
            identifiers.add(task["task_id"])
            identifiers.update(question["id"] for question in task.get("questions", []))
    return identifiers


def _validate_answer_ids(answers: dict, test: dict) -> dict:
    allowed = _question_ids(test)
    unknown = set(answers) - allowed
    if unknown:
        raise HTTPException(status_code=422, detail="One or more answer IDs do not belong to this test.")
    return answers


async def get_levels() -> dict:
    user_id = current_user_id()
    db = get_db()
    submitted = await db.goethe_mock_attempts.find(
        {"user_id": user_id, "status": "submitted"},
        {"level": 1, "total_score": 1, "score_percent": 1},
    ).to_list(length=1000)
    active = await db.goethe_mock_attempts.find(
        {"user_id": user_id, "status": "in_progress"}, {"level": 1, "_id": 1, "mock_test_id": 1}
    ).to_list(length=10)
    progress = {}
    for level in LEVELS:
        results = [item for item in submitted if item.get("level") == level]
        percentages = [item["score_percent"] for item in results if isinstance(item.get("score_percent"), (int, float))]
        progress[level] = {
            "free_test_limit": 3,
            "submitted_attempts": len(results),
            "free_attempts_remaining": max(0, 3 - len(results)),
            "completed_tests": len(results),
            "average_score": round(sum(percentages) / len(percentages)) if percentages else None,
            "in_progress_attempt_id": next((item["_id"] for item in active if item.get("level") == level), None),
            "in_progress_test_id": next((item["mock_test_id"] for item in active if item.get("level") == level), None),
        }
    premium = await has_active_subscription(user_id)
    return {"levels": progress, "premium_active": premium}


async def list_tests(level: Optional[str] = None) -> list[dict]:
    if level and level.upper() not in LEVELS:
        raise HTTPException(status_code=422, detail="Level must be A1, A2, or B1.")
    user_id = current_user_id()
    query = {"status": "published"}
    if level:
        query["level"] = level.upper()
    tests = await get_db().goethe_mock_tests.find(query, {"modules": 0}).sort([("level", 1), ("test_number", 1)]).to_list(length=200)
    submitted = await get_db().goethe_mock_attempts.find(
        {"user_id": user_id, "status": "submitted"},
        {"mock_test_id": 1, "level": 1, "score_percent": 1, "submitted_at": 1},
    ).sort("submitted_at", -1).to_list(length=1000)
    attempts_by_test: Dict[str, list] = {}
    for attempt in submitted:
        attempts_by_test.setdefault(attempt.get("mock_test_id"), []).append(attempt)
    result = []
    for test in tests:
        attempts = attempts_by_test.get(test["test_id"], [])
        latest = attempts[0] if attempts else None
        result.append({
            "test_id": test["test_id"], "level": test["level"],
            "test_number": test["test_number"], "title": test["title"],
            "theme": test.get("theme"), "description": test.get("description"),
            "duration_minutes": test.get("duration_minutes"),
            "is_premium": bool(test.get("is_premium") or test.get("test_number", 1) > 3),
            "content_version": test.get("content_version", 1),
            "completed_attempts": len(attempts),
            "latest_score": latest.get("score_percent") if latest else None,
            "latest_submitted_at": _iso_utc(latest.get("submitted_at")) if latest else None,
        })
    return result


def _attempt_response(attempt: dict, test: dict) -> dict:
    now = _now()
    deadline = _as_utc(attempt.get("deadline_at"))
    remaining = max(0, int((deadline - now).total_seconds())) if deadline else 0
    result = {
        "attempt_id": attempt["_id"], "test_id": attempt["mock_test_id"],
        "level": attempt["level"], "status": attempt["status"],
        "attempt_number": attempt.get("attempt_number"),
        "started_at": _iso_utc(attempt.get("started_at")),
        "deadline_at": _iso_utc(deadline),
        "remaining_seconds": remaining,
        "answers": attempt.get("answers", {}),
        "test": public_test(test),
    }
    if attempt.get("status") == "submitted":
        result["result"] = attempt.get("result")
        result["submitted_at"] = _iso_utc(attempt.get("submitted_at"))
    return result


async def start_attempt(test_id: str) -> dict:
    user_id = current_user_id()
    db = get_db()
    test = await db.goethe_mock_tests.find_one({"test_id": test_id, "status": "published"})
    if not test:
        raise HTTPException(status_code=404, detail="This mock test is not available.")

    active = await db.goethe_mock_attempts.find_one({"user_id": user_id, "level": test["level"], "status": "in_progress"})
    if active:
        if active["mock_test_id"] == test_id:
            return _attempt_response(active, test)
        raise HTTPException(status_code=409, detail={"code": "active_attempt_exists", "attempt_id": active["_id"], "test_id": active["mock_test_id"], "message": "Resume or submit your existing mock test before starting another."})

    completed_count = await db.goethe_mock_attempts.count_documents({"user_id": user_id, "level": test["level"], "status": "submitted"})
    has_premium = await has_active_subscription(user_id)
    needs_premium = bool(test.get("is_premium") or test.get("test_number", 1) > 3 or completed_count >= 3)
    if needs_premium and not has_premium:
        raise HTTPException(status_code=403, detail={
            "code": "premium_required", "level": test["level"],
            "completed_free_tests": min(completed_count, 3), "free_test_limit": 3,
            "message": f"You have completed all 3 free mock tests at {test['level']}. Premium unlocks additional practice across A1, A2, and B1.",
        })

    now = _now()
    duration = int(test.get("duration_minutes") or sum(int(test["modules"][key].get("duration_minutes", 0)) for key in MODULES))
    attempt = {
        "_id": uuid.uuid4().hex, "user_id": user_id, "mock_test_id": test_id,
        "level": test["level"], "attempt_number": completed_count + 1,
        "status": "in_progress", "started_at": now,
        "deadline_at": now + timedelta(minutes=max(1, duration)),
        "answers": {}, "module_scores": {}, "total_score": None,
        "result": None, "created_at": now, "updated_at": now,
    }
    try:
        await db.goethe_mock_attempts.insert_one(attempt)
    except DuplicateKeyError:
        active = await db.goethe_mock_attempts.find_one({"user_id": user_id, "level": test["level"], "status": "in_progress"})
        if active and active["mock_test_id"] == test_id:
            return _attempt_response(active, test)
        raise HTTPException(status_code=409, detail="Another test at this level is already in progress.")
    return _attempt_response(attempt, test)


async def get_attempt(attempt_id: str) -> dict:
    attempt = await _attempt_owned(attempt_id)
    if not attempt:
        raise HTTPException(status_code=404, detail="Mock test attempt not found.")
    test = await get_db().goethe_mock_tests.find_one({"test_id": attempt["mock_test_id"]})
    if not test:
        raise HTTPException(status_code=404, detail="The test content for this attempt is unavailable.")
    return _attempt_response(attempt, test)


async def save_attempt(attempt_id: str, answers: dict) -> dict:
    attempt = await _attempt_owned(attempt_id)
    if not attempt:
        raise HTTPException(status_code=404, detail="Mock test attempt not found.")
    if attempt["status"] != "in_progress":
        raise HTTPException(status_code=409, detail="This mock test has already been submitted.")
    deadline = _as_utc(attempt.get("deadline_at"))
    if deadline and _now() >= deadline:
        raise HTTPException(status_code=409, detail={"code": "time_expired", "message": "Time is up. Submit the answers already saved to this attempt."})
    test = await get_db().goethe_mock_tests.find_one({"test_id": attempt["mock_test_id"]})
    if not test:
        raise HTTPException(status_code=404, detail="The test content for this attempt is unavailable.")
    answers = _validate_answer_ids(answers, test)
    await get_db().goethe_mock_attempts.update_one(
        {"_id": attempt_id, "user_id": current_user_id(), "status": "in_progress"},
        {"$set": {"answers": answers, "updated_at": _now()}},
    )
    updated = await _attempt_owned(attempt_id)
    return {"saved": True, "remaining_seconds": _attempt_response(updated, test)["remaining_seconds"]}


async def _subjective_review(level: str, module_key: str, task: dict, answer: str) -> dict:
    system = (
        "You are a careful German CEFR practice assessor. Assess only the supplied learner response against the task and its listed rubric. "
        "Consider task completion, grammar, vocabulary, sentence structure, coherence, tone, and spelling for writing; consider task completion, "
        "fluency, grammar, vocabulary, intelligibility, and interaction for speaking. Give actionable level-appropriate feedback. "
        "Return one JSON object with score (integer 0-25), strengths (array of short strings), corrections (array of objects with original, correction, explanation), "
        "improved_version (string), and summary (string). Do not claim official Goethe scoring or certification."
    )
    prompt = json.dumps({"level": level, "module": module_key, "task": task, "learner_response": answer}, ensure_ascii=False)
    try:
        raw = await OllamaService.generate_chat([{"role": "user", "content": prompt}], system_prompt=system, temperature=0.1, timeout=60)
        payload = raw.strip()
        if payload.startswith("```"):
            payload = re.sub(r"^```(?:json)?\s*|\s*```$", "", payload, flags=re.I)
        review = json.loads(payload)
        score = max(0, min(25, int(review.get("score", 0))))
        return {"status": "evaluated", "score": score,
                "strengths": review.get("strengths", [])[:6],
                "corrections": review.get("corrections", [])[:12],
                "improved_version": str(review.get("improved_version", ""))[:5000],
                "summary": str(review.get("summary", "Practice feedback from the configured AI provider."))[:1200],
                "is_ai_evaluated": True, "is_official_score": False}
    except Exception as exc:
        logger.warning("Goethe practice evaluation unavailable (%s).", type(exc).__name__)
        return {"status": "feedback_unavailable", "score": None, "strengths": [], "corrections": [],
                "improved_version": "", "summary": "AI practice feedback is temporarily unavailable. Your objective answers are saved; retry feedback later.",
                "is_ai_evaluated": False, "is_official_score": False}


async def _score_test(test: dict, answers: dict) -> dict:
    module_scores: dict = {}
    question_results = []
    for module_key in ("hoeren", "lesen"):
        module = test["modules"][module_key]
        points, possible = 0, 0
        for task in module.get("tasks", []):
            for question in task.get("questions", []):
                earned = int(question.get("points", 1))
                possible += earned
                response = answers.get(question["id"], "")
                correct = _normalize(response) == _normalize(question["correct_answer"])
                if correct:
                    points += earned
                question_results.append({
                    "question_id": question["id"], "module": module_key,
                    "prompt": question.get("prompt"), "answer": response,
                    "correct_answer": question.get("correct_answer"),
                    "is_correct": correct, "points_earned": earned if correct else 0,
                    "points_possible": earned, "explanation": question.get("explanation_en"),
                })
        module_scores[module_key] = {"score": points, "out_of": possible, "percentage": round(points / possible * 100) if possible else 0}

    feedback = {}
    for module_key in ("schreiben", "sprechen"):
        module = test["modules"][module_key]
        evaluations = []
        for task in module.get("tasks", []):
            evaluations.append(await _subjective_review(test["level"], module_key, task, str(answers.get(task["task_id"], ""))))
        scores = [item["score"] for item in evaluations if isinstance(item.get("score"), int)]
        module_scores[module_key] = {"score": round(sum(scores) / len(scores)) if scores else None, "out_of": 25,
                                     "percentage": round(sum(scores) / len(scores) / 25 * 100) if scores else None}
        feedback[module_key] = evaluations

    all_scored = all(module_scores[key]["score"] is not None for key in MODULES)
    total_score = sum(module_scores[key]["score"] or 0 for key in MODULES)
    score_percent = round(total_score) if all_scored else None
    return {
        "level": test["level"],
        "total_score": total_score, "total_possible": 100, "score_percent": score_percent,
        "grading_status": "complete" if all_scored else "partial_ai_feedback_unavailable",
        "module_scores": module_scores, "objective_results": question_results,
        "writing_feedback": feedback["schreiben"], "speaking_feedback": feedback["sprechen"],
        "practice_disclaimer": "Independent practice feedback only. This is not an official Goethe-Institut examination result.",
        "completed_at": _now().isoformat(),
    }


async def submit_attempt(attempt_id: str, final_answers: dict) -> dict:
    db = get_db()
    attempt = await _attempt_owned(attempt_id)
    if not attempt:
        raise HTTPException(status_code=404, detail="Mock test attempt not found.")
    if attempt["status"] == "submitted":
        return {"attempt_id": attempt_id, **(attempt.get("result") or {})}
    test = await db.goethe_mock_tests.find_one({"test_id": attempt["mock_test_id"]})
    if not test:
        raise HTTPException(status_code=404, detail="The test content for this attempt is unavailable.")
    now = _now()
    stored_answers = attempt.get("answers", {})
    deadline = _as_utc(attempt.get("deadline_at"))
    if not deadline or now < deadline:
        stored_answers = {**stored_answers, **_validate_answer_ids(final_answers, test)}
    # Once computed, a result is persisted only by this conditional transition.
    result = await _score_test(test, stored_answers)
    submitted_at = _now()
    update = await db.goethe_mock_attempts.update_one(
        {"_id": attempt_id, "user_id": current_user_id(), "status": "in_progress"},
        {"$set": {
            "status": "submitted", "answers": stored_answers, "submitted_at": submitted_at,
            "module_scores": result["module_scores"], "total_score": result["total_score"],
            "score_percent": result["score_percent"], "result": result, "updated_at": submitted_at,
        }},
    )
    saved = await _attempt_owned(attempt_id)
    if not update.modified_count and saved and saved.get("status") == "submitted":
        return {"attempt_id": attempt_id, **(saved.get("result") or {})}
    return {"attempt_id": attempt_id, **result}


async def attempt_history(limit: int = 100) -> list[dict]:
    attempts = await get_db().goethe_mock_attempts.find(
        {"user_id": current_user_id(), "status": "submitted"}
    ).sort("submitted_at", -1).limit(limit).to_list(length=limit)
    results = []
    for attempt in attempts:
        test = await get_db().goethe_mock_tests.find_one({"test_id": attempt["mock_test_id"]}, {"modules": 0})
        results.append({
            "attempt_id": attempt["_id"], "test_id": attempt["mock_test_id"],
            "title": (test or {}).get("title", "Goethe-format practice test"),
            "level": attempt["level"], "attempt_number": attempt.get("attempt_number"),
            "total_score": attempt.get("total_score"), "score_percent": attempt.get("score_percent"),
            "grading_status": (attempt.get("result") or {}).get("grading_status"),
            "submitted_at": _iso_utc(attempt.get("submitted_at")),
        })
    return results


def _admin():
    if current_user().get("username", "").lower() not in settings.admin_username_list:
        raise HTTPException(status_code=403, detail="Admin access is required.")


async def admin_list_tests(level: Optional[str] = None, status: Optional[str] = None) -> list[dict]:
    _admin()
    query: dict = {}
    if level:
        if level.upper() not in LEVELS:
            raise HTTPException(status_code=422, detail="Level must be A1, A2, or B1.")
        query["level"] = level.upper()
    if status:
        if status not in {"draft", "published", "archived"}:
            raise HTTPException(status_code=422, detail="Invalid mock test status.")
        query["status"] = status
    tests = await get_db().goethe_mock_tests.find(query).sort([("level", 1), ("test_number", 1)]).to_list(length=500)
    return [{**public_test(test, reveal_answers=True), "attempt_count": await get_db().goethe_mock_attempts.count_documents({"mock_test_id": test["test_id"], "status": "submitted"})} for test in tests]


async def admin_create_test(level: str, title: str, modules: dict, *, source="admin_authored", theme="") -> dict:
    _admin()
    valid, reason = validate_test_content(level, modules)
    if not valid:
        raise HTTPException(status_code=422, detail=reason)
    db = get_db()
    last = await db.goethe_mock_tests.find({"level": level}, {"test_number": 1}).sort("test_number", -1).limit(1).to_list(length=1)
    number = (last[0].get("test_number", 0) if last else 0) + 1
    now = _now()
    test = {"test_id": f"goethe-{level.lower()}-{uuid.uuid4().hex[:10]}", "level": level,
            "test_number": number, "title": title, "theme": theme, "description": "Original Goethe-format practice material.",
            "format_version": "goethe-adult-reference-2025-09",
            "module_order": (["hoeren", "lesen", "schreiben", "sprechen"] if level == "A1" else (["lesen", "schreiben", "hoeren", "sprechen"] if level == "A2" else ["lesen", "hoeren", "schreiben", "sprechen"])),
            "content_version": 1,
            "generation_source": source, "status": "draft", "is_premium": number > 3,
            "total_score": 100, "duration_minutes": sum(int(modules[key].get("duration_minutes", 0)) for key in MODULES),
            "modules": modules, "created_at": now, "updated_at": now, "published_at": None,
            "created_by": current_user_id()}
    await db.goethe_mock_tests.insert_one(test)
    return public_test(test, reveal_answers=True)


async def generate_admin_test(level: str, theme: Optional[str] = None) -> dict:
    _admin()
    topic = (theme or "everyday life, work, travel, and community").strip()
    prompt = (
        f"Create original JSON content for a Goethe-format adult {level} German mock test about {topic!r}. "
        "Do not copy Goethe exam papers. Return exactly one JSON object with title and modules. Modules must have keys "
        "hoeren, lesen, schreiben, sprechen. Include module_order using adult sequence (A1 Hören-Lesen-Schreiben-Sprechen; "
        "A2 Lesen-Schreiben-Hören-Sprechen; B1 Lesen-Hören-Schreiben-Sprechen). Each module has title, duration_minutes, tasks. "
        "Use reference module minutes A1 20/25/20/15, A2 Hören/Lesen/Schreiben/Sprechen 30/30/30/15, B1 Hören/Lesen/Schreiben/Sprechen 40/65/60/15. Each task has task_id, type, "
        "instructions; Hören tasks also audio_script and questions; Lesen tasks also source_text and questions; Schreiben/Sprechen "
        "tasks need rubric arrays. Hören and Lesen questions each need id, prompt, options array, correct_answer, explanation_en, points. "
        "Use at least 3 questions in both objective modules whose points sum to 25, and rubrics worth 25 points per subjective module. Keep all content level-appropriate, "
        "original, answer keys accurate. A1 uses short common words and sentences; A2 uses everyday connected language; B1 uses opinions, "
        "longer informational texts, formal/informal communication, and reasons."
    )
    try:
        raw = await OllamaService.generate_chat([{"role": "user", "content": prompt}], system_prompt="Return valid JSON only. Original educational test authoring.", temperature=0.4, timeout=120)
        payload = raw.strip()
        if payload.startswith("```"):
            payload = re.sub(r"^```(?:json)?\s*|\s*```$", "", payload, flags=re.I)
        generated = json.loads(payload)
    except Exception as exc:
        logger.warning("Goethe mock test generation failed (%s).", type(exc).__name__)
        raise HTTPException(status_code=503, detail="The configured AI provider could not generate a test. Existing published tests remain available.") from exc
    return await admin_create_test(level, str(generated.get("title") or f"AI draft {level}: {topic}")[:120], generated.get("modules"), source="existing_ai_provider", theme=topic)


async def admin_update_test(test_id: str, payload: dict) -> dict:
    _admin()
    db = get_db()
    test = await db.goethe_mock_tests.find_one({"test_id": test_id})
    if not test:
        raise HTTPException(status_code=404, detail="Mock test not found.")
    if test.get("status") == "published":
        raise HTTPException(status_code=409, detail="Unpublish or archive this test before editing published content.")
    updates = {key: value for key, value in payload.items() if value is not None}
    if "modules" in updates:
        valid, reason = validate_test_content(test["level"], updates["modules"])
        if not valid:
            raise HTTPException(status_code=422, detail=reason)
        updates["duration_minutes"] = sum(int(updates["modules"][key].get("duration_minutes", 0)) for key in MODULES)
        updates["content_version"] = int(test.get("content_version", 1)) + 1
    if updates:
        updates["updated_at"] = _now()
        await db.goethe_mock_tests.update_one({"test_id": test_id}, {"$set": updates})
    return public_test(await db.goethe_mock_tests.find_one({"test_id": test_id}), reveal_answers=True)


async def admin_set_test_status(test_id: str, status: str) -> dict:
    _admin()
    if status not in {"published", "archived", "draft"}:
        raise HTTPException(status_code=422, detail="Invalid mock test status.")
    db = get_db()
    test = await db.goethe_mock_tests.find_one({"test_id": test_id})
    if not test:
        raise HTTPException(status_code=404, detail="Mock test not found.")
    if status == "published":
        valid, reason = validate_test_content(test["level"], test.get("modules"))
        if not valid:
            raise HTTPException(status_code=422, detail=reason)
    now = _now()
    await db.goethe_mock_tests.update_one({"test_id": test_id}, {"$set": {
        "status": status, "published_at": now if status == "published" else test.get("published_at"), "updated_at": now,
    }})
    return public_test(await db.goethe_mock_tests.find_one({"test_id": test_id}), reveal_answers=True)


async def admin_overview() -> dict:
    _admin()
    db = get_db()
    tests = await db.goethe_mock_tests.find({}, {"modules": 0}).sort([("level", 1), ("test_number", 1)]).to_list(length=500)
    aggregates = await db.goethe_mock_attempts.aggregate([
        {"$group": {
            "_id": "$mock_test_id", "attempts": {"$sum": 1},
            "submitted": {"$sum": {"$cond": [{"$eq": ["$status", "submitted"]}, 1, 0]}},
            "unique_learners": {"$addToSet": {"$cond": [{"$eq": ["$status", "submitted"]}, "$user_id", None]}},
            "average_score": {"$avg": {"$cond": [{"$eq": ["$status", "submitted"]}, "$score_percent", None]}},
            "hoeren_average": {"$avg": "$module_scores.hoeren.percentage"},
            "lesen_average": {"$avg": "$module_scores.lesen.percentage"},
            "schreiben_average": {"$avg": "$module_scores.schreiben.percentage"},
            "sprechen_average": {"$avg": "$module_scores.sprechen.percentage"},
        }},
    ]).to_list(length=1000)
    stats_by_test = {row["_id"]: row for row in aggregates}
    global_rows = await db.goethe_mock_attempts.aggregate([
        {"$match": {"status": "submitted"}},
        {"$group": {"_id": None, "total_attempts": {"$sum": 1}, "learners": {"$addToSet": "$user_id"}, "average_score": {"$avg": "$score_percent"}}},
    ]).to_list(length=1)
    hardest = await db.goethe_mock_attempts.aggregate([
        {"$match": {"status": "submitted"}},
        {"$unwind": "$result.objective_results"},
        {"$group": {
            "_id": "$result.objective_results.question_id",
            "level": {"$first": "$level"}, "module": {"$first": "$result.objective_results.module"},
            "prompt": {"$first": "$result.objective_results.prompt"},
            "correct_rate": {"$avg": {"$cond": [{"$eq": ["$result.objective_results.is_correct", True]}, 1, 0]}},
            "attempts": {"$sum": 1},
        }},
        {"$sort": {"correct_rate": 1, "attempts": -1}}, {"$limit": 20},
    ]).to_list(length=20)
    test_stats = []
    for test in tests:
        row = stats_by_test.get(test["test_id"], {})
        unique = [user_id for user_id in row.get("unique_learners", []) if user_id]
        submitted = row.get("submitted", 0)
        test_stats.append({"test_id": test["test_id"], "level": test["level"], "title": test["title"],
                           "status": test["status"], "is_premium": test.get("is_premium", False),
                           "attempts": submitted, "started_attempts": row.get("attempts", 0),
                           "unique_learners": len(unique),
                           "completion_rate": round(submitted / row["attempts"] * 100) if row.get("attempts") else None,
                           "average_score": round(row["average_score"]) if row.get("average_score") is not None else None,
                           "module_averages": {key: round(row[value]) if row.get(value) is not None else None for key, value in {
                               "hoeren": "hoeren_average", "lesen": "lesen_average", "schreiben": "schreiben_average", "sprechen": "sprechen_average"}.items()}})
    global_stats = global_rows[0] if global_rows else {}
    return {"tests": test_stats, "total_attempts": global_stats.get("total_attempts", 0),
            "unique_learners": len(global_stats.get("learners", [])),
            "average_score": round(global_stats["average_score"]) if global_stats.get("average_score") is not None else None,
            "hardest_questions": [{"question_id": row.get("_id"), "level": row.get("level"), "module": row.get("module"),
                                   "prompt": row.get("prompt"), "correct_rate": round(row.get("correct_rate", 0) * 100), "attempts": row.get("attempts", 0)} for row in hardest]}
