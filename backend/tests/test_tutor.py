import pytest
from unittest.mock import patch, AsyncMock, Mock
from bson import ObjectId

from app.config import settings
from app.database import get_db
from app.services.chunking_service import ChunkingService
from app.services.embedding_service import EmbeddingService
from app.services.retrieval_service import RetrievalService
from app.services.ollama_service import (
    OllamaService,
    OllamaNotRunningError,
    OllamaModelMissingError,
    OllamaError,
    AIQuotaExceededError,
)
from app.services.ai_exercise_service import AiExerciseService
from app.services.tutor_service import TutorService
from app.security import _current_user_id


@pytest.mark.asyncio
async def test_cloudflare_chat_uses_openai_compatible_contract_and_caps(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "cloudflare-workers-ai")
    monkeypatch.setattr(settings, "CLOUDFLARE_WORKERS_FREE_CONFIRMED", True)
    monkeypatch.setattr(settings, "AI_API_BASE_URL", "https://api.cloudflare.com/client/v4/accounts/acct/ai/v1")
    monkeypatch.setattr(settings, "AI_API_KEY", "test-only-token")
    monkeypatch.setattr(settings, "AI_MODEL", "@cf/zai-org/glm-4.7-flash")
    monkeypatch.setattr(settings, "AI_EMBED_MODEL", "@cf/google/embeddinggemma-2")
    monkeypatch.setattr(settings, "CLOUDFLARE_ACCOUNT_ID", "acct")
    monkeypatch.setattr("app.services.ollama_service._cloudflare_chat_verified_at", None)
    monkeypatch.setattr(settings, "AI_MAX_OUTPUT_TOKENS", 128)
    monkeypatch.setattr("app.services.ollama_service.reserve_ai_request", AsyncMock())
    response = Mock()
    response.raise_for_status = Mock()
    response.json.return_value = {"choices": [{"message": {"content": "Guten Tag."}}]}
    client = AsyncMock()
    client.post.return_value = response
    context = AsyncMock()
    context.__aenter__.return_value = client

    with patch("app.services.ollama_service.httpx.AsyncClient", return_value=context):
        result = await OllamaService.generate_chat([{"role": "user", "content": "Hallo"}], "Teach A1 German")

    assert result == "Guten Tag."
    payload = client.post.await_args.kwargs["json"]
    assert payload["model"] == "@cf/zai-org/glm-4.7-flash"
    assert payload["max_completion_tokens"] == 128
    assert payload["options"] == {"rejectIfBusy": True}
    assert payload["chat_template_kwargs"] == {"enable_thinking": False}
    status = await OllamaService.check_status()
    assert status["configuration_valid"] is True
    assert status["live_verified"] is True
    assert status["is_ready"] is True


def test_cloudflare_chat_parser_accepts_structured_text_content():
    payload = {
        "choices": [{
            "message": {
                "role": "assistant",
                "content": [{"type": "text", "text": "Guten Tag."}],
            }
        }]
    }

    assert OllamaService._extract_chat_response_text(payload) == "Guten Tag."


def test_cloudflare_chat_parser_handles_null_content_without_attribute_error():
    payload = {"choices": [{"message": {"role": "assistant", "content": None}}]}

    assert OllamaService._extract_chat_response_text(payload) == ""


@pytest.mark.asyncio
async def test_cloudflare_status_does_not_claim_ready_from_configuration_alone(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "cloudflare-workers-ai")
    monkeypatch.setattr(settings, "CLOUDFLARE_WORKERS_FREE_CONFIRMED", True)
    monkeypatch.setattr(settings, "CLOUDFLARE_ACCOUNT_ID", "acct")
    monkeypatch.setattr(settings, "AI_API_BASE_URL", "https://api.cloudflare.com/client/v4/accounts/acct/ai/v1")
    monkeypatch.setattr(settings, "AI_API_KEY", "test-only-token")
    monkeypatch.setattr(settings, "AI_MODEL", "@cf/zai-org/glm-4.7-flash")
    monkeypatch.setattr(settings, "AI_EMBED_MODEL", "@cf/google/embeddinggemma-2")
    monkeypatch.setattr("app.services.ollama_service._cloudflare_chat_verified_at", None)

    status = await OllamaService.check_status()

    assert status["status"] == "configured"
    assert status["configuration_valid"] is True
    assert status["live_verified"] is False
    assert status["is_ready"] is False


@pytest.mark.asyncio
async def test_cloudflare_whisper_uses_model_specific_audio_schema(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "cloudflare-workers-ai")
    monkeypatch.setattr(settings, "CLOUDFLARE_WORKERS_FREE_CONFIRMED", True)
    monkeypatch.setattr(settings, "CLOUDFLARE_ACCOUNT_ID", "acct")
    monkeypatch.setattr(settings, "AI_API_KEY", "test-only-token")
    monkeypatch.setattr(settings, "AI_WHISPER_MODEL", "@cf/openai/whisper-large-v3-turbo")
    monkeypatch.setattr("app.services.ollama_service.reserve_ai_request", AsyncMock())
    response = Mock()
    response.raise_for_status = Mock()
    response.json.return_value = {"result": {"text": "Guten Morgen"}, "success": True, "errors": []}
    client = AsyncMock()
    client.post.return_value = response
    context = AsyncMock()
    context.__aenter__.return_value = client

    with patch("app.services.ollama_service.httpx.AsyncClient", return_value=context):
        result = await OllamaService.transcribe_audio(b"abc")

    assert result == "Guten Morgen"
    client.post.assert_awaited_once_with(
        "https://api.cloudflare.com/client/v4/accounts/acct/ai/run/@cf/openai/whisper-large-v3-turbo",
        headers={"Authorization": "Bearer test-only-token"},
        json={"audio": "YWJj", "task": "transcribe", "language": "de"},
    )


@pytest.mark.asyncio
async def test_cloudflare_embedding_uses_multilingual_model_and_query_prefix(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "cloudflare-workers-ai")
    monkeypatch.setattr(settings, "CLOUDFLARE_WORKERS_FREE_CONFIRMED", True)
    monkeypatch.setattr(settings, "AI_API_BASE_URL", "https://api.cloudflare.com/client/v4/accounts/acct/ai/v1")
    monkeypatch.setattr(settings, "CLOUDFLARE_ACCOUNT_ID", "acct")
    monkeypatch.setattr(settings, "AI_API_KEY", "test-only-token")
    monkeypatch.setattr(settings, "AI_EMBED_MODEL", "@cf/google/embeddinggemma-2")
    monkeypatch.setattr("app.services.ollama_service.reserve_ai_request", AsyncMock())
    vector = [0.01] * 768
    response = Mock()
    response.raise_for_status = Mock()
    response.json.return_value = {"result": {"data": [{"embedding": vector}]}}
    client = AsyncMock()
    client.post.return_value = response
    context = AsyncMock()
    context.__aenter__.return_value = client

    with patch("app.services.ollama_service.httpx.AsyncClient", return_value=context):
        result = await OllamaService.generate_embeddings(["Wo ist der Bahnhof?"], task="query")

    assert result == [vector]
    client.post.assert_awaited_once_with(
        "https://api.cloudflare.com/client/v4/accounts/acct/ai/run/@cf/google/embeddinggemma-2",
        headers={"Authorization": "Bearer test-only-token"},
        json={"input": ["task: search result | query: Wo ist der Bahnhof?"]},
    )


@pytest.mark.asyncio
async def test_cloudflare_quota_failure_is_not_retried_or_faked(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "cloudflare-workers-ai")
    monkeypatch.setattr(settings, "CLOUDFLARE_WORKERS_FREE_CONFIRMED", True)
    monkeypatch.setattr(settings, "AI_API_BASE_URL", "https://api.cloudflare.com/client/v4/accounts/acct/ai/v1")
    monkeypatch.setattr(settings, "AI_API_KEY", "test-only-token")
    monkeypatch.setattr(settings, "AI_MODEL", "@cf/zai-org/glm-4.7-flash")
    monkeypatch.setattr("app.services.ollama_service.reserve_ai_request", AsyncMock())
    response = Mock(status_code=429)
    client = AsyncMock()
    client.post.return_value = response
    context = AsyncMock()
    context.__aenter__.return_value = client

    with patch("app.services.ollama_service.httpx.AsyncClient", return_value=context):
        with pytest.raises(AIQuotaExceededError, match="temporarily unavailable"):
            await OllamaService.generate_chat([{"role": "user", "content": "Hallo"}])
    client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_cloudflare_provider_unavailable_is_reported_without_fallback(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "cloudflare-workers-ai")
    monkeypatch.setattr(settings, "CLOUDFLARE_WORKERS_FREE_CONFIRMED", True)
    monkeypatch.setattr(settings, "AI_API_BASE_URL", "https://api.cloudflare.com/client/v4/accounts/acct/ai/v1")
    monkeypatch.setattr(settings, "AI_API_KEY", "test-only-token")
    monkeypatch.setattr(settings, "AI_MODEL", "@cf/zai-org/glm-4.7-flash")
    monkeypatch.setattr("app.services.ollama_service.reserve_ai_request", AsyncMock())
    client = AsyncMock()
    client.post.side_effect = __import__("httpx").ConnectError("connection unavailable")
    context = AsyncMock()
    context.__aenter__.return_value = client

    with patch("app.services.ollama_service.httpx.AsyncClient", return_value=context):
        with pytest.raises(OllamaError, match="could not complete this request"):
            await OllamaService.generate_chat([{"role": "user", "content": "Hallo"}])
    client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_openai_compatible_chat_request_contract(monkeypatch):
    """Verify the hosted-provider request contract without contacting a vendor."""
    monkeypatch.setattr(settings, "AI_PROVIDER", "openai-compatible")
    monkeypatch.setattr(settings, "AI_API_BASE_URL", "https://example.invalid/account/ai/v1/")
    monkeypatch.setattr(settings, "AI_API_KEY", "test-only-token")
    monkeypatch.setattr(settings, "AI_MODEL", "@cf/zai-org/glm-4.7-flash")

    response = Mock()
    response.raise_for_status = Mock()
    response.json.return_value = {"choices": [{"message": {"content": "Guten Tag."}}]}
    client = AsyncMock()
    client.post.return_value = response
    context = AsyncMock()
    context.__aenter__.return_value = client

    with patch("app.services.ollama_service.httpx.AsyncClient", return_value=context):
        result = await OllamaService.generate_chat(
            [{"role": "user", "content": "Say hello in German."}],
            system_prompt="You are a German tutor.",
        )

    assert result == "Guten Tag."
    client.post.assert_awaited_once_with(
        "https://example.invalid/account/ai/v1/chat/completions",
        headers={"Authorization": "Bearer test-only-token"},
        json={
            "model": "@cf/zai-org/glm-4.7-flash",
            "messages": [
                {"role": "system", "content": "You are a German tutor."},
                {"role": "user", "content": "Say hello in German."},
            ],
            "temperature": 0.3,
        },
    )


@pytest.mark.asyncio
async def test_openai_compatible_embedding_request_contract(monkeypatch):
    """Verify hosted multilingual embedding path and response parsing."""
    monkeypatch.setattr(settings, "AI_PROVIDER", "openai-compatible")
    monkeypatch.setattr(settings, "AI_API_BASE_URL", "https://example.invalid/account/ai/v1")
    monkeypatch.setattr(settings, "AI_API_KEY", "test-only-token")
    monkeypatch.setattr(settings, "AI_EMBED_MODEL", "@cf/baai/bge-m3")

    response = Mock()
    response.raise_for_status = Mock()
    response.json.return_value = {
        "data": [{"embedding": [0.1, 0.2]}, {"embedding": [0.3, 0.4]}]
    }
    client = AsyncMock()
    client.post.return_value = response
    context = AsyncMock()
    context.__aenter__.return_value = client

    with patch("app.services.ollama_service.httpx.AsyncClient", return_value=context):
        result = await OllamaService.generate_embeddings(["der Apfel", "die Schule"])

    assert result == [[0.1, 0.2], [0.3, 0.4]]
    client.post.assert_awaited_once_with(
        "https://example.invalid/account/ai/v1/embeddings",
        headers={"Authorization": "Bearer test-only-token"},
        json={"model": "@cf/baai/bge-m3", "input": ["der Apfel", "die Schule"]},
    )


def test_location_question_is_answered_from_exact_retrieved_sentence():
    answer = TutorService._source_location_answer(
        "According to my notes, where does Anna live?",
        [{
            "text": "--- Page 1 ---\nIch bin Anna.\nWir wohnen in Berlin. (We live in Berlin.)",
            "source_title": "A1 Introductions", "page_number": 1,
        }],
    )
    assert answer is not None
    assert "Wir wohnen in Berlin" in answer
    assert "inference" in answer
    assert "A1 Introductions, page 1" in answer

@pytest.mark.asyncio
async def test_text_chunking_and_metadata_preservation():
    """Verify that ChunkingService splits text, handles overlap, and preserves page numbers."""
    paged_text = (
        "--- Page 1 ---\n"
        "Der Apfel ist eine Frucht. Er schmeckt süß und frisch. Die Banane ist gelb.\n\n"
        "--- Page 2 ---\n"
        "Das Auto fährt auf der Straße. Der Zug fährt auf den Schienen.\n"
        "Wir reisen gerne nach Berlin."
    )
    chunks = ChunkingService.chunk_material(
        material_id="mat_123",
        text=paged_text,
        title="Test Grammar Note",
        original_filename="grammar.pdf",
        cefr_level="A1",
        topic="Vocabulary",
        chunk_size=120,
        chunk_overlap=20
    )

    assert len(chunks) >= 2
    # Check first chunk metadata
    assert chunks[0]["material_id"] == "mat_123"
    assert chunks[0]["page_number"] == 1
    assert chunks[0]["cefr_level"] == "A1"
    assert chunks[0]["topic"] == "Vocabulary"
    assert "Apfel" in chunks[0]["text"]
    assert chunks[0]["content_hash"] != ""

    # Check that page 2 chunk has page_number 2
    page2_chunks = [c for c in chunks if c["page_number"] == 2]
    assert len(page2_chunks) > 0
    assert "Auto" in page2_chunks[0]["text"]

@pytest.mark.asyncio
async def test_embedding_and_cosine_similarity():
    """Verify deterministic local vector embeddings and cosine similarity properties."""
    v1 = await EmbeddingService.embed_text("der Apfel und das Buch")
    v2 = await EmbeddingService.embed_text("der Apfel und das Buch")
    v3 = await EmbeddingService.embed_text("der Zug fährt schnell nach München")

    # Identical texts must have similarity == 1.0
    sim_identical = EmbeddingService.cosine_similarity(v1, v2)
    assert pytest.approx(sim_identical, 0.001) == 1.0

    # Dissimilar texts should have much lower similarity
    sim_different = EmbeddingService.cosine_similarity(v1, v3)
    assert sim_different < sim_identical

@pytest.mark.asyncio
async def test_content_hash_prevents_duplicate_embedding():
    """Verify that materials with unchanged content are not re-embedded."""
    db = get_db()
    mat_doc = {
        "title": "Unchanged Notes",
        "user_id": "default",
        "file_type": "txt",
        "source_type": "upload",
        "cefr_level": "A1",
        "topic": "Grammar",
        "status": "ready",
        "extracted_text": "Die Katze schläft auf dem Sofa. Der Hund spielt im Garten."
    }
    insert_res = await db.materials.insert_one(mat_doc)
    mat_id = str(insert_res.inserted_id)

    # Keep this content-hash regression independent of whether a local Ollama
    # embedding model happens to be installed on the test machine.
    with patch.object(EmbeddingService, "expected_model", return_value="test-embedding-model"), \
            patch.object(EmbeddingService, "embed_texts_with_model", new=AsyncMock(return_value=([[0.1, 0.2]], "test-embedding-model"))):
        # First indexing
        res1 = await RetrievalService.index_material(mat_id)
        assert res1["status"] == "indexed"
        assert res1.get("skipped") is not True

        # Second indexing without force should skip
        res2 = await RetrievalService.index_material(mat_id, force=False)
        assert res2["status"] == "indexed"
        assert res2.get("skipped") is True

    # Cleanup
    await db.materials.delete_one({"_id": insert_res.inserted_id})
    await RetrievalService.delete_material_chunks(mat_id)

@pytest.mark.asyncio
async def test_retrieval_relevance_and_selected_source_filtering():
    """Verify retrieval returns relevant chunks and strictly respects material_id filter."""
    db = get_db()
    # Create two materials
    m1 = await db.materials.insert_one({
        "title": "Articles Guide",
        "user_id": "default",
        "cefr_level": "A1",
        "topic": "Articles",
        "extracted_text": "Der Apfel ist maskulin. Die Birne ist feminin. Das Buch ist neutral."
    })
    m1_id = str(m1.inserted_id)
    await RetrievalService.index_material(m1_id)

    m2 = await db.materials.insert_one({
        "title": "Separable Verbs",
        "user_id": "default",
        "cefr_level": "A2",
        "topic": "Verbs",
        "extracted_text": "Aufstehen ist ein trennbares Verb. Ich stehe um 7 Uhr auf."
    })
    m2_id = str(m2.inserted_id)
    await RetrievalService.index_material(m2_id)

    # 1. Search for articles without filter
    res_general = await RetrievalService.retrieve_relevant_chunks(
        query="Welcher Artikel hat Apfel?",
        cefr_level="A1"
    )
    assert len(res_general) > 0
    assert any("Apfel" in c["text"] for c in res_general)

    # 2. Search restricted to m2 (Separable Verbs)
    res_filtered = await RetrievalService.retrieve_relevant_chunks(
        query="Welcher Artikel hat Apfel?",
        material_id=m2_id
    )
    # None of the results should be from m1!
    for c in res_filtered:
        assert c["material_id"] == m2_id

    # Cleanup
    await db.materials.delete_one({"_id": m1.inserted_id})
    await db.materials.delete_one({"_id": m2.inserted_id})
    await RetrievalService.delete_material_chunks(m1_id)
    await RetrievalService.delete_material_chunks(m2_id)

@pytest.mark.asyncio
async def test_deleted_material_cleans_up_chunks(client):
    """Verify that deleting a material removes all its indexed knowledge chunks."""
    db = get_db()
    owner_token = _current_user_id.set(client.user_id)
    try:
        mat = await db.materials.insert_one({
        "title": "Temporary Study Note",
        "user_id": client.user_id,
        "file_type": "txt",
        "source_type": "upload",
        "cefr_level": "A1",
        "topic": "General",
        "status": "ready",
        "extracted_text": "Guten Morgen! Wie geht es Ihnen? Danke, gut."
        })
        mat_id = str(mat.inserted_id)
        await RetrievalService.index_material(mat_id)
    finally:
        _current_user_id.reset(owner_token)

    # Check chunks exist
    chunk_count_before = await db.knowledge_chunks.count_documents({"material_id": mat_id})
    assert chunk_count_before > 0

    # Delete material via API
    del_res = await client.delete(f"/api/v1/library/{mat_id}")
    assert del_res.status_code == 200

    # Verify chunks were wiped
    chunk_count_after = await db.knowledge_chunks.count_documents({"material_id": mat_id})
    assert chunk_count_after == 0

@pytest.mark.asyncio
async def test_tutor_status_endpoint(premium_client):
    """Verify /api/v1/tutor/status reports connection status without failing when Ollama is offline."""
    res = await premium_client.get("/api/v1/tutor/status")
    assert res.status_code == 200
    data = res.json()
    assert "status" in data
    assert data["status"] in ["ready", "model_not_installed", "ollama_not_running", "error", "disabled", "not_configured"]
    assert "configured_model" in data or data["status"] == "disabled"
    assert "indexing" in data
    assert "total_chunks" in data["indexing"]

@pytest.mark.asyncio
async def test_tutor_status_hides_unexpected_exception_details(premium_client, monkeypatch):
    async def fail_status():
        raise RuntimeError("sensitive internal connection detail")

    monkeypatch.setattr(OllamaService, "check_status", fail_status)
    response = await premium_client.get("/api/v1/tutor/status")
    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Tutor status is temporarily unavailable."
    assert "sensitive internal connection detail" not in response.text

@pytest.mark.asyncio
async def test_tutor_chat_when_ollama_unavailable(premium_client, monkeypatch):
    """Verify clear 503 error with setup message when Ollama is not running."""
    monkeypatch.setattr(settings, "AI_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://test-ollama")
    with patch.object(
        OllamaService,
        "check_status",
        new=AsyncMock(return_value={
            "status": "ollama_not_running",
            "is_ready": False,
            "is_running": False,
            "setup_instructions": "Start Ollama via 'ollama serve'"
        })
    ):
        res = await premium_client.post("/api/v1/tutor/chat", json={
            "message": "Explain the difference between nicht and kein.",
            "cefr_level": "A1"
        })
        assert res.status_code == 503
        data = res.json()
        assert "Ollama is not running" in data["detail"]

@pytest.mark.asyncio
async def test_tutor_chat_when_model_missing(premium_client, monkeypatch):
    """Verify clear 503 error with pull instructions when model is not installed."""
    monkeypatch.setattr(settings, "AI_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://test-ollama")
    with patch.object(
        OllamaService,
        "check_status",
        new=AsyncMock(return_value={
            "status": "model_not_installed",
            "is_ready": False,
            "is_running": True,
            "model_available": False,
            "setup_instructions": f"Run 'ollama pull {settings.OLLAMA_MODEL}'"
        })
    ):
        res = await premium_client.post("/api/v1/tutor/chat", json={
            "message": "Explain der, die, das.",
            "cefr_level": "A1"
        })
        assert res.status_code == 503
        assert f"ollama pull {settings.OLLAMA_MODEL}" in res.json()["detail"]

@pytest.mark.asyncio
async def test_tutor_chat_success_and_source_attribution(premium_client):
    """Verify mocked successful chat with RAG source attribution and conversation persistence."""
    db = get_db()
    # Add indexed material
    owner_token = _current_user_id.set(premium_client.user_id)
    try:
        mat = await db.materials.insert_one({
        "title": "A1 Negation Guide",
        "user_id": premium_client.user_id,
        "cefr_level": "A1",
        "topic": "Negation",
        "extracted_text": "Nicht verneint Verben und Adjektive. Kein verneint Nomen mit unbestimmtem Artikel."
        })
        mat_id = str(mat.inserted_id)
        await RetrievalService.index_material(mat_id)
    finally:
        _current_user_id.reset(owner_token)

    mock_reply = (
        "Here is the simple rule for A1 learners:\n\n"
        "1. **Kein**: used to negate nouns that take 'ein' or no article (e.g., 'Ich habe kein Buch').\n"
        "2. **Nicht**: used to negate verbs, adjectives, or specific nouns with 'der/die/das'.\n\n"
        "According to your uploaded 'A1 Negation Guide': Nicht verneint Verben, kein verneint Nomen."
    )

    with patch.object(
        OllamaService,
        "check_status",
        new=AsyncMock(return_value={
            "status": "ready",
            "is_ready": True,
            "is_running": True,
            "model_available": True
        })
    ), patch.object(
        OllamaService,
        "generate_chat",
        new=AsyncMock(return_value=mock_reply)
    ):
        chat_res = await premium_client.post("/api/v1/tutor/chat", json={
            "message": "Explain the difference between nicht and kein.",
            "cefr_level": "A1",
            "material_id": mat_id
        })
        assert chat_res.status_code == 200
        data = chat_res.json()
        assert data["role"] == "assistant"
        assert "Kein" in data["message"]
        assert data["is_rag"] is True
        assert len(data["sources"]) > 0
        assert data["sources"][0]["material_id"] == mat_id
        assert "conversation_id" in data

        conv_id = data["conversation_id"]

        # Follow-up in the same conversation
        follow_up_res = await premium_client.post("/api/v1/tutor/chat", json={
            "message": "Can you give me an example with 'kein'?",
            "conversation_id": conv_id,
            "cefr_level": "A1"
        })
        assert follow_up_res.status_code == 200
        assert follow_up_res.json()["conversation_id"] == conv_id

        # Verify conversation retrieval endpoint
        get_conv = await premium_client.get(f"/api/v1/tutor/conversations/{conv_id}")
        assert get_conv.status_code == 200
        conv_data = get_conv.json()
        # 2 questions + 2 assistant answers = 4 messages
        assert len(conv_data["messages"]) == 4

        # Delete conversation
        del_conv = await premium_client.delete(f"/api/v1/tutor/conversations/{conv_id}")
        assert del_conv.status_code == 200

    # Cleanup
    await db.materials.delete_one({"_id": mat.inserted_id})
    await RetrievalService.delete_material_chunks(mat_id)

@pytest.mark.asyncio
async def test_chat_payload_validation(premium_client):
    """Verify input validation: empty message and oversized message rejected."""
    # Empty message
    res_empty = await premium_client.post("/api/v1/tutor/chat", json={"message": "   "})
    assert res_empty.status_code in [400, 422]

    # Oversized message
    huge_msg = "A" * 2500
    res_huge = await premium_client.post("/api/v1/tutor/chat", json={"message": huge_msg})
    assert res_huge.status_code == 422

@pytest.mark.asyncio
async def test_ai_exercise_generation_and_malformed_handling(premium_client):
    """Malformed AI output may use authored fallback questions, never AI labels."""
    with patch.object(
        OllamaService,
        "check_status",
        new=AsyncMock(return_value={"status": "ready", "is_ready": True})
    ), patch.object(
        OllamaService,
        "generate_chat",
        new=AsyncMock(return_value="I am an AI and here are some thoughts without valid JSON at all!")
    ):
        gen_res = await premium_client.post("/api/v1/tutor/exercises/generate", json={
            "cefr_level": "A1",
            "count": 3
        })
        assert gen_res.status_code == 200
        generated_ids = [item["id"] for item in gen_res.json()]
        assert len(generated_ids) == 3
        fallback_docs = await get_db().exercises.find({"id": {"$in": generated_ids}}).to_list(length=3)
        assert len(fallback_docs) == 3
        assert all(item["is_ai_generated"] is False for item in fallback_docs)
        await get_db().exercises.delete_many({"id": {"$in": generated_ids}})

@pytest.mark.asyncio
async def test_index_rebuild_and_retry_endpoints(premium_client):
    """Verify /api/v1/tutor/index/rebuild and /api/v1/tutor/index/retry/{id}."""
    db = get_db()
    mat = await db.materials.insert_one({
        "title": "Index Test Document",
        "user_id": premium_client.user_id,
        "file_type": "txt",
        "source_type": "upload",
        "cefr_level": "A1",
        "topic": "General",
        "extracted_text": "Das ist ein einfacher Testtext für das Indexing."
    })
    mat_id = str(mat.inserted_id)

    # Retry single material index
    retry_res = await premium_client.post(f"/api/v1/tutor/index/retry/{mat_id}")
    assert retry_res.status_code == 200
    assert retry_res.json()["status"] == "indexed"

    # Rebuild all indexes
    rebuild_res = await premium_client.post("/api/v1/tutor/index/rebuild")
    assert rebuild_res.status_code == 200
    assert rebuild_res.json()["total_processed"] >= 1

    # Index status check
    status_res = await premium_client.get("/api/v1/tutor/index/status")
    assert status_res.status_code == 200
    assert status_res.json()["total_chunks"] >= 1

    # Cleanup
    await db.materials.delete_one({"_id": mat.inserted_id})
    await RetrievalService.delete_material_chunks(mat_id)
