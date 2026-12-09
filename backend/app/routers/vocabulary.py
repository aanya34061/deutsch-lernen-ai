from typing import Optional, List
from datetime import datetime, timezone
from pydantic import BaseModel
from fastapi import APIRouter, HTTPException, Query, status
from app.models.vocabulary import (
    VocabularyCreate,
    VocabularyBatchCreate,
    VocabularyUpdate,
    VocabularyResponse,
    ExtractVocabularyResponse
    , VocabularyCatalogEntryInput, VocabularyCatalogProgressUpdate, VocabularyReviewSubmission
)
from app.services.vocabulary_service import VocabularyService
from app.services.vocabulary_catalog_service import VocabularyCatalogService
from app.database import get_db
from app.security import current_user_id, current_user
from app.config import settings
from bson import ObjectId
from pymongo import UpdateOne

router = APIRouter(prefix="/vocabulary", tags=["Vocabulary Management"])

class ExtractFromMaterialRequest(BaseModel):
    material_id: Optional[str] = None
    text: Optional[str] = None

class CatalogImportRequest(BaseModel):
    entries: List[VocabularyCatalogEntryInput]
    update_existing: bool = False

def _require_admin():
    if current_user().get("username", "").lower() not in settings.admin_username_list:
        raise HTTPException(status_code=403, detail="Admin access is required.")

@router.get("/library/summary")
async def vocabulary_library_summary():
    return await VocabularyCatalogService.summary()

@router.get("/library")
async def vocabulary_library(
    level: Optional[str] = Query(None, pattern="^(A1|A2|B1)$"),
    topic: Optional[str] = None,
    word_type: Optional[str] = None,
    status: Optional[str] = Query(None, pattern="^(new|learning|learned|needs_revision)$"),
    favorite: Optional[bool] = None,
    search: Optional[str] = None,
    sort: str = Query("alphabetical", pattern="^(alphabetical|recent)$"),
    offset: int = Query(0, ge=0),
    limit: int = Query(40, ge=1, le=100),
):
    return await VocabularyCatalogService.list_entries(
        level=level, topic=topic, word_type=word_type, status=status,
        favorite=favorite, search=search, sort=sort, offset=offset, limit=limit,
    )

@router.get("/library/revision")
async def vocabulary_revision(
    level: Optional[str] = Query(None, pattern="^(A1|A2|B1)$"),
    offset: int = Query(0, ge=0), limit: int = Query(40, ge=1, le=100),
):
    return await VocabularyCatalogService.list_entries(level=level, due_only=True, offset=offset, limit=limit)

@router.get("/library/{entry_id}")
async def vocabulary_library_detail(entry_id: str):
    entry = await VocabularyCatalogService.get_entry(entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Vocabulary entry not found.")
    return entry

@router.patch("/library/{entry_id}/progress")
async def update_vocabulary_library_progress(entry_id: str, body: VocabularyCatalogProgressUpdate):
    if body.status == "learned":
        raise HTTPException(status_code=422, detail="A word is marked learned after five consecutive correct reviews.")
    entry = await VocabularyCatalogService.update_progress(entry_id, status=body.status, favorite=body.favorite)
    if not entry:
        raise HTTPException(status_code=404, detail="Vocabulary entry not found.")
    return entry

@router.post("/library/{entry_id}/review")
async def submit_vocabulary_review(entry_id: str, body: VocabularyReviewSubmission):
    entry = await VocabularyCatalogService.submit_review(entry_id, body.correct)
    if not entry:
        raise HTTPException(status_code=404, detail="Vocabulary entry not found.")
    return entry

@router.get("/admin/catalog")
async def admin_vocabulary_catalog(
    level: Optional[str] = Query(None, pattern="^(A1|A2|B1)$"), topic: Optional[str] = None,
    search: Optional[str] = None, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
):
    _require_admin()
    return await VocabularyCatalogService.admin_list(level=level, topic=topic, search=search, offset=offset, limit=limit)

@router.patch("/admin/catalog/{entry_id}")
async def update_admin_vocabulary_entry(entry_id: str, body: VocabularyCatalogEntryInput):
    _require_admin()
    db = get_db()
    query = {"_id": ObjectId(entry_id)} if ObjectId.is_valid(entry_id) else {"canonical_word": entry_id}
    existing = await db.vocabulary_catalog.find_one(query)
    if not existing:
        raise HTTPException(status_code=404, detail="Vocabulary entry not found.")
    data = body.model_dump(exclude_none=True)
    data["canonical_word"] = f"{(data.get('article') or '').casefold()}:{(data.get('base_word') or data['word']).strip().casefold()}"
    data["updated_at"] = datetime.now(timezone.utc)
    data["is_manually_edited"] = True
    await db.vocabulary_catalog.update_one({"_id": existing["_id"]}, {"$set": data})
    updated = await db.vocabulary_catalog.find_one({"_id": existing["_id"]})
    updated["id"] = str(updated.pop("_id"))
    return updated

@router.post("/admin/import/preview")
async def preview_vocabulary_import(body: CatalogImportRequest):
    _require_admin()
    db = get_db()
    seen = set()
    duplicates = []
    valid = []
    for entry in body.entries:
        data = entry.model_dump(exclude_none=True)
        canonical = f"{(data.get('article') or '').casefold()}:{(data.get('base_word') or data['word']).strip().casefold()}"
        if canonical in seen:
            duplicates.append({"word": data["word"], "reason": "duplicate_in_upload"})
            continue
        seen.add(canonical)
        existing = await db.vocabulary_catalog.find_one({"canonical_word": canonical}, {"_id": 1, "levels": 1})
        if existing and not body.update_existing:
            duplicates.append({"word": data["word"], "reason": "already_exists", "existing_levels": existing.get("levels", [])})
            continue
        data["canonical_word"] = canonical
        valid.append(data)
    return {"valid_count": len(valid), "duplicate_count": len(duplicates), "entries": valid, "duplicates": duplicates}

@router.post("/admin/import")
async def import_vocabulary_catalog(body: CatalogImportRequest):
    _require_admin()
    db = get_db()
    now = datetime.now(timezone.utc)
    if not body.update_existing:
        entries = {}
        for entry in body.entries:
            data = entry.model_dump(exclude_none=True)
            canonical = f"{(data.get('article') or '').casefold()}:{(data.get('base_word') or data['word']).strip().casefold()}"
            entries.setdefault(canonical, {**data, "canonical_word": canonical, "created_at": now, "updated_at": now})
        inserted = 0
        if entries:
            result = await db.vocabulary_catalog.bulk_write([
                UpdateOne({"canonical_word": canonical}, {"$setOnInsert": data}, upsert=True)
                for canonical, data in entries.items()
            ], ordered=False)
            inserted = result.upserted_count
        return {"inserted": inserted, "updated": 0, "duplicates_skipped": len(body.entries) - inserted, "total_received": len(body.entries)}

    inserted = updated = duplicates = 0
    seen = set()
    for entry in body.entries:
        data = entry.model_dump(exclude_none=True)
        canonical = f"{(data.get('article') or '').casefold()}:{(data.get('base_word') or data['word']).strip().casefold()}"
        if canonical in seen:
            duplicates += 1
            continue
        seen.add(canonical)
        old = await db.vocabulary_catalog.find_one({"canonical_word": canonical})
        data.update({"canonical_word": canonical, "created_at": old.get("created_at", now) if old else now, "updated_at": now})
        await db.vocabulary_catalog.update_one({"canonical_word": canonical}, {"$set": data}, upsert=True)
        if old: updated += 1
        else: inserted += 1
    return {"inserted": inserted, "updated": updated, "duplicates_skipped": duplicates, "total_received": len(body.entries)}

@router.get("", response_model=List[VocabularyResponse])
async def list_vocabulary(
    level: Optional[str] = Query(None, description="Filter by CEFR level (A1, A2, B1)"),
    topic: Optional[str] = Query(None, description="Filter by topic keyword"),
    status: Optional[str] = Query(None, description="Filter by status: new, learning, mastered"),
    search: Optional[str] = Query(None, description="Search term in word, translation, topic"),
    limit: int = Query(200, ge=1, le=500)
):
    """Retrieve learner vocabulary cards with search and filters."""
    return await VocabularyService.list_vocabulary(
        level=level,
        topic=topic,
        status=status,
        search=search,
        limit=limit
    )

@router.post("", response_model=VocabularyResponse, status_code=status.HTTP_201_CREATED)
async def create_vocabulary(data: VocabularyCreate):
    """Manually add a vocabulary word or phrase."""
    return await VocabularyService.create_vocabulary(data)

@router.post("/batch", status_code=status.HTTP_201_CREATED)
async def batch_create_vocabulary(data: VocabularyBatchCreate):
    """Save multiple vocabulary words from a lesson or reviewed material."""
    count = await VocabularyService.batch_create_vocabulary(data)
    return {"message": f"Successfully saved {count} vocabulary items.", "saved_count": count}

@router.patch("/{vocab_id}", response_model=VocabularyResponse)
async def update_vocabulary(vocab_id: str, data: VocabularyUpdate):
    """Update vocabulary status, mastery score, article, or meaning."""
    updated = await VocabularyService.update_vocabulary(vocab_id, data)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Vocabulary item '{vocab_id}' not found"
        )
    return updated

@router.delete("/{vocab_id}")
async def delete_vocabulary(vocab_id: str):
    """Remove a vocabulary item."""
    success = await VocabularyService.delete_vocabulary(vocab_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Vocabulary item '{vocab_id}' not found"
        )
    return {"message": "Vocabulary deleted successfully", "id": vocab_id}

@router.post("/extract-from-material", response_model=ExtractVocabularyResponse)
async def extract_vocabulary_from_material(req: ExtractFromMaterialRequest):
    """
    Rule-based extraction of candidate vocabulary from an uploaded material or raw text.
    Returns candidate items for learner review without fabricating translations or articles.
    """
    raw_text = req.text
    material_title = None

    if req.material_id:
        db = get_db()
        mat_query = ({"_id": ObjectId(req.material_id)} if ObjectId.is_valid(req.material_id) else {"id": req.material_id})
        mat_query["user_id"] = current_user_id()
        mat = await db.materials.find_one(mat_query)
        if mat:
            material_title = mat.get("title")
            raw_text = raw_text or mat.get("extracted_text")

    if not raw_text:
        return ExtractVocabularyResponse(items=[], total_found=0, material_id=req.material_id, material_title=material_title)

    return VocabularyService.extract_vocabulary_from_text(
        text=raw_text,
        material_id=req.material_id,
        material_title=material_title
    )
