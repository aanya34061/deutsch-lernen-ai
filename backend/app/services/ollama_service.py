import base64
import logging
import time
from typing import List, Dict, Any, Optional
import httpx
from app.config import settings
from app.rate_limit import reserve_ai_request, AIRequestLimitExceeded

logger = logging.getLogger("german_app.ollama")
_cloudflare_chat_verified_at: Optional[float] = None

class OllamaError(Exception):
    """Base exception for Ollama errors."""
    pass

class OllamaNotRunningError(OllamaError):
    """Raised when Ollama server is unreachable."""
    pass

class OllamaModelMissingError(OllamaError):
    """Raised when the configured model is not installed in Ollama."""
    pass

class OllamaTimeoutError(OllamaError):
    """Raised when an Ollama request times out."""
    pass

class AIQuotaExceededError(OllamaError):
    """A free-tier/app request limit prevented an AI call."""
    pass

class OllamaService:
    @staticmethod
    def _provider() -> str:
        return (settings.AI_PROVIDER or "disabled").strip().lower()

    @staticmethod
    def _normalize_model_name(name: str) -> str:
        """Strip :latest or tag for flexible matching."""
        if ":" in name:
            return name
        return f"{name}:latest"

    @staticmethod
    def _extract_chat_response_text(payload: Any) -> str:
        """Extract displayable text from OpenAI-compatible chat responses."""
        choices = payload.get("choices") if isinstance(payload, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return ""
        choice = choices[0]
        message = choice.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            parts = []
            for part in content:
                if isinstance(part, str):
                    parts.append(part)
                elif isinstance(part, dict):
                    text_part = part.get("text")
                    if isinstance(text_part, str):
                        parts.append(text_part)
            return "".join(parts).strip()
        # Some OpenAI-compatible servers use the legacy completion text field.
        legacy_text = choice.get("text")
        return legacy_text.strip() if isinstance(legacy_text, str) else ""

    @classmethod
    async def check_status(cls) -> Dict[str, Any]:
        """
        Check whether Ollama is running and whether configured models are available.
        Does not throw; returns a structured status object.
        """
        provider = cls._provider()
        if provider == "disabled":
            return {
                "status": "disabled", "provider": "disabled", "is_ready": False,
                "is_running": False, "model_available": False,
                "message": "AI features are unavailable in this deployment.",
                "setup_instructions": "A hosted AI provider can be configured by the application owner.",
            }
        if provider == "cloudflare-workers-ai":
            live_verified = bool(
                _cloudflare_chat_verified_at
                and time.monotonic() - _cloudflare_chat_verified_at < 600
            )
            configured = bool(
                settings.AI_API_BASE_URL and settings.AI_API_KEY and settings.AI_MODEL
                and settings.AI_EMBED_MODEL and settings.CLOUDFLARE_ACCOUNT_ID
                and settings.CLOUDFLARE_WORKERS_FREE_CONFIRMED
            )
            return {
                "status": "configured" if configured else "not_configured",
                "provider": "cloudflare-workers-ai",
                "is_ready": configured and live_verified,
                "is_running": configured and live_verified,
                "model_available": configured and live_verified,
                "configuration_valid": configured,
                "live_verified": live_verified,
                "configured_model": settings.AI_MODEL if configured else None,
                "configured_embed_model": settings.AI_EMBED_MODEL if configured else None,
                "configured_speech_model": settings.AI_WHISPER_MODEL if configured else None,
                "message": ("Cloudflare Workers AI inference succeeded recently." if live_verified else "Cloudflare Workers AI is configured; send a request to verify live availability.") if configured else "Cloudflare settings or Workers Free plan confirmation are missing; AI requests are disabled.",
            }
        if provider in {"openai-compatible", "hosted"}:
            configured = bool(settings.AI_API_BASE_URL and settings.AI_API_KEY and settings.AI_MODEL)
            return {
                "status": "ready" if configured else "not_configured",
                "provider": "hosted", "is_ready": configured, "is_running": configured,
                "model_available": configured,
                "configured_model": settings.AI_MODEL if configured else None,
                "message": "Hosted AI is configured." if configured else "Hosted AI is not fully configured.",
            }
        if provider != "ollama" or not settings.OLLAMA_BASE_URL:
            return {
                "status": "disabled", "provider": "disabled", "is_ready": False,
                "is_running": False, "model_available": False,
                "message": "AI features are unavailable in this deployment.",
                "setup_instructions": "A hosted AI provider can be configured by the application owner.",
            }

        base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        configured_model = settings.OLLAMA_MODEL
        configured_embed = settings.OLLAMA_EMBED_MODEL

        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                res = await client.get(f"{base_url}/api/tags")
                if res.status_code != 200:
                    return {
                        "status": "ollama_not_running",
                        "is_ready": False,
                        "is_running": False,
                        "configured_model": configured_model,
                        "configured_embed_model": configured_embed,
                        "model_available": False,
                        "embed_model_available": False,
                        "installed_models": [],
                        "base_url": base_url,
                        "message": f"Ollama returned HTTP {res.status_code}",
                        "setup_instructions": "Check that Ollama is running and accessible at " + base_url
                    }

                data = res.json()
                raw_models = data.get("models", [])
                installed_names = [m.get("name", "") for m in raw_models]

                # Match model name (e.g. qwen2.5:3b matches qwen2.5:3b or qwen2.5:3b:latest)
                def matches(model_req: str, installed_list: List[str]) -> bool:
                    req_norm = model_req.strip().lower()
                    req_base = req_norm.split(":")[0]
                    for inst in installed_list:
                        inst_norm = inst.strip().lower()
                        inst_base = inst_norm.split(":")[0]
                        if req_norm == inst_norm:
                            return True
                        if req_base == inst_base and (":latest" in inst_norm or ":" not in model_req):
                            return True
                    return False

                model_found = matches(configured_model, installed_names)
                embed_found = matches(configured_embed, installed_names)

                if model_found:
                    return {
                        "status": "ready",
                        "is_ready": True,
                        "is_running": True,
                        "configured_model": configured_model,
                        "configured_embed_model": configured_embed,
                        "model_available": True,
                        "embed_model_available": embed_found,
                        "installed_models": installed_names,
                        "base_url": base_url,
                        "message": f"Ollama is ready with model '{configured_model}'",
                        "setup_instructions": None
                    }
                else:
                    return {
                        "status": "model_not_installed",
                        "is_ready": False,
                        "is_running": True,
                        "configured_model": configured_model,
                        "configured_embed_model": configured_embed,
                        "model_available": False,
                        "embed_model_available": embed_found,
                        "installed_models": installed_names,
                        "base_url": base_url,
                        "message": f"Ollama is running, but configured model '{configured_model}' is not installed.",
                        "setup_instructions": f"Run 'ollama pull {configured_model}' in your terminal."
                    }

        except (httpx.ConnectError, httpx.ConnectTimeout):
            return {
                "status": "ollama_not_running",
                "is_ready": False,
                "is_running": False,
                "configured_model": configured_model,
                "configured_embed_model": configured_embed,
                "model_available": False,
                "embed_model_available": False,
                "installed_models": [],
                "base_url": base_url,
                "message": "Ollama is not running. Please start Ollama locally.",
                "setup_instructions": f"Start the Ollama app or run 'ollama serve' in your terminal."
            }
        except httpx.TimeoutException:
            return {
                "status": "ollama_not_running",
                "is_ready": False,
                "is_running": False,
                "configured_model": configured_model,
                "configured_embed_model": configured_embed,
                "model_available": False,
                "embed_model_available": False,
                "installed_models": [],
                "base_url": base_url,
                "message": "Connection to Ollama timed out.",
                "setup_instructions": "Ensure Ollama is responsive on " + base_url
            }
        except Exception as e:
            logger.warning("Error checking Ollama status (%s).", type(e).__name__)
            return {
                "status": "error",
                "is_ready": False,
                "is_running": False,
                "configured_model": configured_model,
                "configured_embed_model": configured_embed,
                "model_available": False,
                "embed_model_available": False,
                "installed_models": [],
                "base_url": base_url,
                "message": "The configured AI service could not be checked.",
                "setup_instructions": "Check Ollama installation and connection settings."
            }

    @classmethod
    async def generate_chat(
        cls,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        timeout: Optional[float] = None,
        structured_output: bool = False,
    ) -> str:
        """
        Send a conversation history to Ollama and return the assistant response string.
        """
        provider = cls._provider()
        if provider == "disabled":
            raise OllamaNotRunningError("AI tutoring is unavailable because no AI provider is configured.")
        if provider in {"cloudflare-workers-ai", "openai-compatible", "hosted"}:
            if provider == "cloudflare-workers-ai" and not settings.CLOUDFLARE_WORKERS_FREE_CONFIRMED:
                raise OllamaNotRunningError("AI requests are disabled until the Cloudflare account is confirmed to be on Workers Free.")
            if not (settings.AI_API_BASE_URL and settings.AI_API_KEY and settings.AI_MODEL):
                raise OllamaNotRunningError("AI tutoring is unavailable because the hosted provider is not fully configured.")
            if provider == "cloudflare-workers-ai" and settings.AI_MODEL != "@cf/zai-org/glm-4.7-flash":
                raise OllamaNotRunningError("The configured chat model is not on the approved Cloudflare Workers Free model list.")
            formatted_messages = ([{"role": "system", "content": system_prompt}] if system_prompt else []) + [
                {"role": message.get("role", "user"), "content": message.get("content", "")}
                for message in messages if message.get("content")
            ]
            input_limit = min(max(1, settings.AI_MAX_INPUT_CHARS), 20_000) if provider == "cloudflare-workers-ai" else settings.AI_MAX_INPUT_CHARS
            if sum(len(item["content"]) for item in formatted_messages) > input_limit:
                raise OllamaError("This request contains too much text for the AI service. Shorten it and try again.")
            if provider == "cloudflare-workers-ai":
                try:
                    await reserve_ai_request()
                except AIRequestLimitExceeded as exc:
                    raise AIQuotaExceededError(str(exc)) from exc
            try:
                chat_payload = {
                    "model": settings.AI_MODEL,
                    "messages": formatted_messages,
                    "temperature": max(0.0, min(1.0, temperature)),
                }
                if provider == "cloudflare-workers-ai":
                    output_limit = max(1, min(settings.AI_MAX_OUTPUT_TOKENS, 512))
                    # Structured study artifacts need room for JSON keys and values.
                    chat_payload["max_completion_tokens"] = output_limit * (2 if structured_output else 1)
                    chat_payload["options"] = {"rejectIfBusy": True}
                    # GLM-4.7-Flash enables reasoning by default. With the app's
                    # strict output cap, reasoning can consume the entire budget
                    # and return finish_reason="length" with content=null.
                    chat_payload["chat_template_kwargs"] = {"enable_thinking": False}
                async with httpx.AsyncClient(timeout=timeout or settings.AI_REQUEST_TIMEOUT_SECONDS) as client:
                    res = await client.post(
                        f"{settings.AI_API_BASE_URL.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {settings.AI_API_KEY}"},
                        json=chat_payload,
                    )
                    if provider == "cloudflare-workers-ai" and res.status_code == 429:
                        raise AIQuotaExceededError("Cloudflare Workers AI Free quota is exhausted or temporarily at capacity. AI is temporarily unavailable; try again later.")
                    if provider == "cloudflare-workers-ai" and res.status_code == 403:
                        raise OllamaNotRunningError("Cloudflare rejected the configured model or account. No paid model or fallback was attempted.")
                    res.raise_for_status()
                    response_payload = res.json()
                    message = None
                    choices = response_payload.get("choices") if isinstance(response_payload, dict) else None
                    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
                        message = choices[0].get("message")
                    content = cls._extract_chat_response_text(response_payload)
                    if not content:
                        logger.warning(
                            "Hosted AI provider returned no displayable chat text (content_type=%s, finish_reason=%s).",
                            type(message.get("content") if isinstance(message, dict) else None).__name__,
                            choices[0].get("finish_reason", "unavailable") if isinstance(choices, list) and choices and isinstance(choices[0], dict) else "unavailable",
                        )
                        raise OllamaError("The AI service returned an empty response. Please try again.")
                    if provider == "cloudflare-workers-ai":
                        global _cloudflare_chat_verified_at
                        _cloudflare_chat_verified_at = time.monotonic()
                    return content
            except (AIQuotaExceededError, OllamaNotRunningError, OllamaError):
                raise
            except httpx.TimeoutException as exc:
                raise OllamaTimeoutError("The hosted AI provider timed out. Please try again.") from exc
            except httpx.HTTPStatusError as exc:
                response = exc.response
                provider_code = None
                try:
                    errors = response.json().get("errors", [])
                    if errors and isinstance(errors[0], dict):
                        candidate = errors[0].get("code")
                        if isinstance(candidate, (int, str)) and str(candidate).isdigit():
                            provider_code = str(candidate)[:8]
                except (ValueError, TypeError, AttributeError):
                    pass
                logger.warning(
                    "Hosted AI provider rejected chat request (http_status=%s, provider_code=%s).",
                    response.status_code,
                    provider_code or "unavailable",
                )
                if response.status_code == 401:
                    raise OllamaNotRunningError(
                        "Cloudflare rejected the AI credentials. Check the Preview token's Workers AI permissions."
                    ) from exc
                if response.status_code == 404:
                    raise OllamaNotRunningError(
                        "Cloudflare could not find the configured AI account endpoint or model."
                    ) from exc
                if response.status_code == 400:
                    raise OllamaError(
                        "Cloudflare rejected the AI request format. Please try again or contact support."
                    ) from exc
                raise OllamaError("The hosted AI provider could not complete this request.") from exc
            except Exception as exc:
                logger.warning("Hosted AI request failed (%s).", type(exc).__name__)
                raise OllamaError("The hosted AI provider could not complete this request.") from exc
        if provider != "ollama" or not settings.OLLAMA_BASE_URL:
            raise OllamaNotRunningError("AI tutoring is unavailable because no AI provider is configured.")

        status_info = await cls.check_status()
        if not status_info["is_running"]:
            raise OllamaNotRunningError(
                f"Ollama is not running at {settings.OLLAMA_BASE_URL}. "
                f"Please start Ollama ({status_info.get('setup_instructions', '')})."
            )
        if not status_info["model_available"]:
            raise OllamaModelMissingError(
                f"Model '{settings.OLLAMA_MODEL}' is not installed in Ollama. "
                f"Run 'ollama pull {settings.OLLAMA_MODEL}' to install it."
            )

        base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        req_timeout = timeout or settings.OLLAMA_TIMEOUT_SECONDS

        formatted_messages = []
        if system_prompt:
            formatted_messages.append({"role": "system", "content": system_prompt})
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "")
            if role in ["user", "assistant", "system"] and content:
                formatted_messages.append({"role": role, "content": content})

        payload = {
            "model": settings.OLLAMA_MODEL,
            "messages": formatted_messages,
            "stream": False,
            "options": {
                "temperature": max(0.0, min(1.0, temperature))
            }
        }

        try:
            async with httpx.AsyncClient(timeout=req_timeout) as client:
                res = await client.post(f"{base_url}/api/chat", json=payload)
                if res.status_code != 200:
                    raise OllamaError(f"Ollama chat error (HTTP {res.status_code}): {res.text}")
                data = res.json()
                assistant_msg = data.get("message", {}).get("content", "")
                return assistant_msg.strip()
        except httpx.TimeoutException:
            raise OllamaTimeoutError(
                f"Ollama response timed out after {req_timeout}s. "
                "Consider selecting a lighter model (e.g. qwen2.5:3b or gemma2:2b)."
            )
        except httpx.ConnectError:
            raise OllamaNotRunningError(f"Lost connection to Ollama at {base_url}.")
        except (OllamaError, OllamaNotRunningError, OllamaModelMissingError, OllamaTimeoutError):
            raise
        except Exception as e:
            raise OllamaError(f"Unexpected error calling Ollama chat: {str(e)}")

    @classmethod
    async def generate_embeddings(cls, texts: List[str], task: str = "query") -> Optional[List[List[float]]]:
        """
        Request embeddings from Ollama. Returns None if Ollama is unreachable or
        embed model is unavailable, allowing callers to fall back cleanly.
        """
        if not texts:
            return []

        if cls._provider() == "disabled":
            return None
        if cls._provider() in {"cloudflare-workers-ai", "openai-compatible", "hosted"}:
            if cls._provider() == "cloudflare-workers-ai" and not settings.CLOUDFLARE_WORKERS_FREE_CONFIRMED:
                raise OllamaNotRunningError("Personal Library AI requests are disabled until the Cloudflare Workers Free plan is confirmed.")
            if not (settings.AI_API_BASE_URL and settings.AI_API_KEY and settings.AI_EMBED_MODEL):
                if cls._provider() == "cloudflare-workers-ai":
                    raise OllamaNotRunningError("Personal Library retrieval is temporarily unavailable because Cloudflare embeddings are not configured.")
                return None
            if cls._provider() == "cloudflare-workers-ai" and settings.AI_EMBED_MODEL != "@cf/google/embeddinggemma-2":
                raise OllamaNotRunningError("The configured embedding model is not the approved Cloudflare Workers Free model.")
            input_limit = min(max(1, settings.AI_MAX_INPUT_CHARS), 20_000) if cls._provider() == "cloudflare-workers-ai" else settings.AI_MAX_INPUT_CHARS
            if any(len(text) > input_limit for text in texts):
                raise OllamaError("Study text is too large to embed safely.")
            cloudflare = cls._provider() == "cloudflare-workers-ai"
            url = f"{settings.AI_API_BASE_URL.rstrip('/')}/embeddings"
            request_data = {"model": settings.AI_EMBED_MODEL, "input": texts}
            if cloudflare:
                url = (
                    "https://api.cloudflare.com/client/v4/accounts/"
                    f"{settings.CLOUDFLARE_ACCOUNT_ID}/ai/run/{settings.AI_EMBED_MODEL}"
                )
                request_data = {"input": [
                    (f"task: search result | query: {text}" if task == "query" else f"title: none | text: {text}")
                    for text in texts
                ]}
                try:
                    await reserve_ai_request()
                except AIRequestLimitExceeded as exc:
                    raise AIQuotaExceededError(str(exc)) from exc
            try:
                async with httpx.AsyncClient(timeout=settings.AI_REQUEST_TIMEOUT_SECONDS) as client:
                    res = await client.post(
                        url,
                        headers={"Authorization": f"Bearer {settings.AI_API_KEY}"},
                        json=request_data,
                    )
                    if cloudflare and res.status_code == 429:
                        raise AIQuotaExceededError("Cloudflare Workers AI Free quota is exhausted or temporarily at capacity.")
                    if cloudflare and res.status_code == 403:
                        raise OllamaNotRunningError("Cloudflare rejected the configured embedding model or account. No paid fallback was attempted.")
                    res.raise_for_status()
                    payload = res.json()
                    if cloudflare:
                        payload = payload.get("result", payload)
                    data = payload.get("data", [])
                    embeddings = [row.get("embedding") for row in data]
                    unexpected_cloudflare_dimensions = cls._provider() == "cloudflare-workers-ai" and any(
                        not isinstance(vector, list) or len(vector) != 768 for vector in embeddings
                    )
                    if len(embeddings) != len(texts) or unexpected_cloudflare_dimensions:
                        logger.warning("Embedding response had an unexpected vector count or dimension")
                        if cls._provider() == "cloudflare-workers-ai":
                            raise OllamaError("Cloudflare returned embeddings with an unexpected dimension or count. Personal Library retrieval is unavailable.")
                        return None
                    return embeddings
            except (AIQuotaExceededError, OllamaNotRunningError, OllamaError):
                raise
            except Exception as exc:
                logger.info("Hosted embeddings unavailable (%s).", type(exc).__name__)
                if cls._provider() == "cloudflare-workers-ai":
                    if isinstance(exc, httpx.TimeoutException):
                        raise OllamaTimeoutError("Cloudflare embeddings timed out. Personal Library retrieval is temporarily unavailable.") from exc
                    raise OllamaError("Cloudflare embeddings are temporarily unavailable. Personal Library retrieval is unavailable.") from exc
                return None
        if cls._provider() != "ollama" or not settings.OLLAMA_BASE_URL:
            return None

        base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        embed_model = settings.OLLAMA_EMBED_MODEL

        # Try /api/embed first (Ollama v0.1.44+)
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                embed_res = await client.post(
                    f"{base_url}/api/embed",
                    json={"model": embed_model, "input": texts}
                )
                if embed_res.status_code == 200:
                    data = embed_res.json()
                    embeddings = data.get("embeddings", [])
                    if len(embeddings) == len(texts):
                        return embeddings

                # Fallback to single-item /api/embeddings endpoint
                results = []
                for t in texts:
                    res = await client.post(
                        f"{base_url}/api/embeddings",
                        json={"model": embed_model, "prompt": t}
                    )
                    if res.status_code == 200:
                        results.append(res.json().get("embedding", []))
                    else:
                        return None
                return results if len(results) == len(texts) else None
        except Exception as e:
            logger.debug(f"Ollama embeddings unavailable ({e}); falling back to local vectors.")
            return None

    @classmethod
    async def transcribe_audio(cls, audio: bytes, language: str = "de") -> str:
        """Transcribe short learner audio via Cloudflare's model-specific REST API."""
        if cls._provider() != "cloudflare-workers-ai":
            raise OllamaNotRunningError("Cloudflare speech recognition is not configured.")
        if not settings.CLOUDFLARE_WORKERS_FREE_CONFIRMED:
            raise OllamaNotRunningError("Speech recognition is disabled until the Cloudflare account is confirmed to be on Workers Free.")
        if settings.AI_WHISPER_MODEL != "@cf/openai/whisper-large-v3-turbo":
            raise OllamaNotRunningError("The configured speech model is not the approved Cloudflare Workers Free model.")
        if not audio or len(audio) > min(max(1, settings.AI_MAX_AUDIO_BYTES), 2_000_000):
            raise OllamaError("Audio is empty or exceeds the maximum supported upload size.")
        if not (settings.CLOUDFLARE_ACCOUNT_ID and settings.AI_API_KEY):
            raise OllamaNotRunningError("Cloudflare speech recognition is not fully configured.")
        try:
            await reserve_ai_request()
        except AIRequestLimitExceeded as exc:
            raise AIQuotaExceededError(str(exc)) from exc

        run_url = (
            "https://api.cloudflare.com/client/v4/accounts/"
            f"{settings.CLOUDFLARE_ACCOUNT_ID}/ai/run/{settings.AI_WHISPER_MODEL}"
        )
        payload = {"audio": base64.b64encode(audio).decode("ascii"), "task": "transcribe", "language": language}
        try:
            async with httpx.AsyncClient(timeout=settings.AI_REQUEST_TIMEOUT_SECONDS) as client:
                response = await client.post(
                    run_url,
                    headers={"Authorization": f"Bearer {settings.AI_API_KEY}"},
                    json=payload,
                )
                if response.status_code == 429:
                    raise AIQuotaExceededError("Cloudflare Workers AI Free quota is exhausted or temporarily at capacity. AI is temporarily unavailable; try again later.")
                if response.status_code == 403:
                    raise OllamaNotRunningError("Cloudflare rejected the configured speech model or account. No paid fallback was attempted.")
                response.raise_for_status()
                payload = response.json()
                result = payload.get("result", payload) if isinstance(payload, dict) else {}
                transcript = result.get("text", "").strip() if isinstance(result, dict) else ""
                if not transcript:
                    raise OllamaError("No German speech was detected. Please try again or type your response.")
                return transcript
        except (AIQuotaExceededError, OllamaNotRunningError, OllamaError):
            raise
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError("Speech transcription timed out. Try a shorter recording or type your response.") from exc
        except Exception as exc:
            logger.warning("Cloudflare speech transcription failed (%s).", type(exc).__name__)
            raise OllamaError("Speech transcription is temporarily unavailable. Please type your response.") from exc
