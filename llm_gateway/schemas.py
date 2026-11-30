"""Request and response shapes for the gateway API."""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """One chat request."""

    prompt: str = Field(..., min_length=1, description="The prompt to send")
    model: str | None = Field(default=None, description="Force a model id, or leave blank to route")
    force_fail: bool = Field(default=False, description="Simulate a failure of the chosen model, to test fallback")


class ChatResponse(BaseModel):
    """One chat reply, with routing, cache, fallback and cost detail."""

    reply: str
    model: str
    route_reason: str
    complexity_score: int
    cached: bool
    fallback: bool
    fallback_from: str | None = None
    fallback_reason: str | None = None
    input_tokens: int
    output_tokens: int
    cost_usd: float


class HealthResponse(BaseModel):
    """Health check reply."""

    status: str
    models_loaded: int
    cheap_model: str
    strong_model: str
    stub_mode: bool


class ModelInfo(BaseModel):
    """One model from config/models.json."""

    id: str
    name: str
    tier: str
    description: str = ""
    available: bool = True
    input_price_per_1k_tokens_usd: float
    output_price_per_1k_tokens_usd: float


class StatsResponse(BaseModel):
    """Usage and cost stats from GET /stats."""

    total_requests: int
    cache_hits: int
    cache_misses: int
    cache_size: int
    cache_hit_rate: float
    total_cost_usd: float
    cost_per_model: dict
    requests_per_model: dict
    fallback_count: int
