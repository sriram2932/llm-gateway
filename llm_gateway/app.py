"""The FastAPI app: one API in front of your models.

Endpoints:

- GET /         Service info and the endpoint list.
- GET /health   Is the service up, and which models are loaded.
- GET /models   The models from config/models.json, with sample prices.
- GET /stats    Total requests, cache hits, total cost, cost per model.
- POST /chat    Send a prompt. The gateway routes it, checks the
  cache, calls the model (or the stub), falls back if it fails,
  and logs the cost.

Routing is a deterministic heuristic in router.py. Caching is an
in-memory dict keyed by prompt plus model. Fallback tries the next
model when the chosen one is unavailable or force_fail is set.
Every request is appended to a JSONL log (logs/requests.jsonl by
default, or the path in LLM_GATEWAY_LOG_PATH), one line per request.
Logging never breaks a response.
"""

import datetime as dt
import json
import os

from fastapi import FastAPI, HTTPException

from .cache import ResponseCache
from .config import cheap_model, find_model, load_models, other_model, strong_model
from .costs import estimate_cost_usd, estimate_tokens
from .llm_client import LLMClient, ModelUnavailableError
from .router import complexity_score, route
from .schemas import ChatRequest, ChatResponse, HealthResponse, ModelInfo, StatsResponse

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(PACKAGE_DIR)
DEFAULT_LOG_PATH = os.path.join(REPO_ROOT, "logs", "requests.jsonl")
FORCE_FAIL_MARKER = "[force-fail]"


def _log_request(log_path, record):
    """Append one request to the JSONL log. Never raises."""
    try:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
    except OSError:
        pass


def create_app(config_path=None, log_path=None, client=None):
    """Build the FastAPI app, loading the model config at startup."""
    models = load_models(config_path)
    log_path = log_path or os.environ.get("LLM_GATEWAY_LOG_PATH") or DEFAULT_LOG_PATH
    llm_client = client or LLMClient()
    cache = ResponseCache()
    stats = {
        "total_requests": 0,
        "total_cost_usd": 0.0,
        "cost_per_model": {},
        "requests_per_model": {},
        "fallback_count": 0,
    }

    def _record(model_id, cost):
        stats["total_requests"] += 1
        stats["total_cost_usd"] = round(stats["total_cost_usd"] + cost, 6)
        stats["cost_per_model"][model_id] = round(
            stats["cost_per_model"].get(model_id, 0.0) + cost, 6
        )
        stats["requests_per_model"][model_id] = stats["requests_per_model"].get(model_id, 0) + 1

    app = FastAPI(
        title="llm-gateway",
        description="One API in front of your models: routing, caching, fallback and cost tracking.",
        version="1.0.0",
    )

    @app.get("/")
    def index():
        return {
            "service": "llm-gateway",
            "description": "Route easy vs hard prompts, cache repeats, fall back, track cost.",
            "cheap_model": cheap_model(models)["id"],
            "strong_model": strong_model(models)["id"],
            "stub_mode": not llm_client.use_remote,
            "endpoints": [
                "GET /health",
                "GET /models",
                "GET /stats",
                "POST /chat",
            ],
        }

    @app.get("/health", response_model=HealthResponse)
    def health():
        return HealthResponse(
            status="ok",
            models_loaded=len(models),
            cheap_model=cheap_model(models)["id"],
            strong_model=strong_model(models)["id"],
            stub_mode=not llm_client.use_remote,
        )

    @app.get("/models", response_model=list[ModelInfo])
    def list_models():
        return [ModelInfo(**item) for item in models]

    @app.get("/stats", response_model=StatsResponse)
    def get_stats():
        cache_stats = cache.stats()
        return StatsResponse(
            total_requests=stats["total_requests"],
            cache_hits=cache_stats["cache_hits"],
            cache_misses=cache_stats["cache_misses"],
            cache_size=cache_stats["cache_size"],
            cache_hit_rate=cache_stats["cache_hit_rate"],
            total_cost_usd=stats["total_cost_usd"],
            cost_per_model=stats["cost_per_model"],
            requests_per_model=stats["requests_per_model"],
            fallback_count=stats["fallback_count"],
        )

    @app.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest):
        prompt = request.prompt.strip()
        if not prompt:
            raise HTTPException(status_code=422, detail="Prompt must not be blank.")

        # Pick the model: forced, or routed by the heuristic.
        if request.model:
            chosen = find_model(models, request.model)
            if chosen is None:
                available = ", ".join(m["id"] for m in models)
                raise HTTPException(
                    status_code=404,
                    detail=f"Unknown model {request.model!r}. Available models: {available}.",
                )
            score, reasons = complexity_score(prompt)
            route_reason = f"model forced to {chosen['id']} (score {score})"
        else:
            chosen, score, route_reason = route(prompt, models)

        # Cache check, before any model call. A forced failure, a
        # failure marker, or an unavailable model skips the cache,
        # so fallback can actually be tested on a repeated prompt.
        should_fail = request.force_fail or FORCE_FAIL_MARKER in prompt
        cached_reply = None
        if not should_fail and chosen.get("available", True):
            cached_reply = cache.get(prompt, chosen["id"])
        if cached_reply is not None:
            _record(chosen["id"], 0.0)
            _log_request(
                log_path,
                {
                    "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                    "prompt": prompt,
                    "model": chosen["id"],
                    "cached": True,
                    "fallback": False,
                    "input_tokens": cached_reply["input_tokens"],
                    "output_tokens": cached_reply["output_tokens"],
                    "cost_usd": 0.0,
                },
            )
            return ChatResponse(
                reply=cached_reply["reply"],
                model=chosen["id"],
                route_reason=route_reason,
                complexity_score=score,
                cached=True,
                fallback=False,
                input_tokens=cached_reply["input_tokens"],
                output_tokens=cached_reply["output_tokens"],
                cost_usd=0.0,
            )

        # Call the model, falling back to the next one on failure.
        # should_fail was worked out above, before the cache check.
        fallback = False
        fallback_from = None
        fallback_reason = None
        reply = None
        used_model = chosen
        try:
            if should_fail:
                raise ModelUnavailableError(f"Simulated failure for {chosen['id']}")
            reply = llm_client.generate(prompt, chosen)
        except ModelUnavailableError as exc:
            fallback_from = chosen["id"]
            fallback_reason = str(exc)
            nxt = other_model(models, chosen["id"])
            if nxt is None:
                raise HTTPException(status_code=502, detail=f"Model failed and no fallback exists: {exc}")
            try:
                reply = llm_client.generate(prompt, nxt)
            except ModelUnavailableError as exc2:
                raise HTTPException(status_code=502, detail=f"Both models failed: {exc2}")
            used_model = nxt
            fallback = True
            stats["fallback_count"] += 1

        input_tokens = estimate_tokens(prompt)
        output_tokens = estimate_tokens(reply)
        cost = estimate_cost_usd(used_model, input_tokens, output_tokens)
        cache.put(prompt, used_model["id"], {"reply": reply, "input_tokens": input_tokens, "output_tokens": output_tokens})
        _record(used_model["id"], cost)
        _log_request(
            log_path,
            {
                "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "prompt": prompt,
                "model": used_model["id"],
                "cached": False,
                "fallback": fallback,
                "fallback_from": fallback_from,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": cost,
            },
        )
        return ChatResponse(
            reply=reply,
            model=used_model["id"],
            route_reason=route_reason,
            complexity_score=score,
            cached=False,
            fallback=fallback,
            fallback_from=fallback_from,
            fallback_reason=fallback_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost,
        )

    return app
