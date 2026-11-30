"""Tests for the API endpoints: health, models, stats, chat, cache, fallback."""

import json
import os

from fastapi.testclient import TestClient

from llm_gateway.app import create_app
from tests.conftest import EASY_PROMPT, HARD_PROMPT, two_models


def test_root_lists_service_and_endpoints(client):
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "llm-gateway"
    assert "POST /chat" in body["endpoints"]
    assert body["cheap_model"] == "gateway-fast"
    assert body["strong_model"] == "gateway-strong"


def test_health_reports_models(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["models_loaded"] == 2
    assert body["stub_mode"] is True


def test_models_lists_cheap_and_strong(client):
    response = client.get("/models")
    assert response.status_code == 200
    models = response.json()
    assert [m["id"] for m in models] == ["gateway-fast", "gateway-strong"]
    assert [m["tier"] for m in models] == ["cheap", "strong"]
    assert all(m["input_price_per_1k_tokens_usd"] > 0 for m in models)


def test_chat_easy_goes_to_cheap(client):
    response = client.post("/chat", json={"prompt": EASY_PROMPT})
    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "gateway-fast"
    assert body["cached"] is False
    assert body["fallback"] is False
    assert "cheap" in body["route_reason"]
    assert body["reply"]
    assert body["input_tokens"] == len(EASY_PROMPT.split())
    assert body["cost_usd"] > 0


def test_chat_hard_goes_to_strong(client):
    response = client.post("/chat", json={"prompt": HARD_PROMPT})
    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "gateway-strong"
    assert body["fallback"] is False
    assert "strong" in body["route_reason"]
    assert body["cost_usd"] > 0


def test_chat_repeat_is_cache_hit_and_free(client):
    first = client.post("/chat", json={"prompt": EASY_PROMPT}).json()
    second = client.post("/chat", json={"prompt": EASY_PROMPT})
    assert second.status_code == 200
    body = second.json()
    assert body["cached"] is True
    assert body["cost_usd"] == 0.0
    assert body["reply"] == first["reply"]
    assert body["model"] == first["model"]


def test_chat_same_prompt_different_model_is_not_a_hit(client):
    client.post("/chat", json={"prompt": EASY_PROMPT, "model": "gateway-fast"})
    response = client.post("/chat", json={"prompt": EASY_PROMPT, "model": "gateway-strong"})
    assert response.json()["cached"] is False


def test_chat_force_fail_falls_back(client):
    response = client.post("/chat", json={"prompt": EASY_PROMPT, "force_fail": True})
    assert response.status_code == 200
    body = response.json()
    assert body["fallback"] is True
    assert body["fallback_from"] == "gateway-fast"
    assert body["model"] == "gateway-strong"
    assert body["fallback_reason"]


def test_chat_unavailable_model_falls_back(config_path, log_path):
    path = config_path(two_models(cheap_available=False))
    app = create_app(config_path=path, log_path=log_path)
    test_client = TestClient(app)
    response = test_client.post("/chat", json={"prompt": EASY_PROMPT})
    assert response.status_code == 200
    body = response.json()
    assert body["fallback"] is True
    assert body["fallback_from"] == "gateway-fast"
    assert body["model"] == "gateway-strong"


def test_chat_force_fail_on_cached_prompt_still_falls_back(client):
    client.post("/chat", json={"prompt": EASY_PROMPT})
    response = client.post("/chat", json={"prompt": EASY_PROMPT, "force_fail": True})
    body = response.json()
    assert body["cached"] is False
    assert body["fallback"] is True
    assert body["model"] == "gateway-strong"


def test_chat_unknown_model_is_404(client):
    response = client.post("/chat", json={"prompt": EASY_PROMPT, "model": "no-such-model"})
    assert response.status_code == 404


def test_chat_rejects_blank_prompt(client):
    response = client.post("/chat", json={"prompt": "   "})
    assert response.status_code == 422


def test_stats_counts_requests_cache_and_cost(client):
    client.post("/chat", json={"prompt": EASY_PROMPT})
    client.post("/chat", json={"prompt": EASY_PROMPT})
    client.post("/chat", json={"prompt": HARD_PROMPT})
    response = client.get("/stats")
    assert response.status_code == 200
    body = response.json()
    assert body["total_requests"] == 3
    assert body["cache_hits"] == 1
    assert body["cache_misses"] == 2
    assert body["cache_size"] == 2
    assert body["total_cost_usd"] > 0
    assert body["cost_per_model"]["gateway-fast"] > 0
    assert body["cost_per_model"]["gateway-strong"] > 0
    assert body["requests_per_model"]["gateway-fast"] == 2
    assert body["requests_per_model"]["gateway-strong"] == 1


def test_stats_fresh_is_zero(client):
    body = client.get("/stats").json()
    assert body["total_requests"] == 0
    assert body["cache_hits"] == 0
    assert body["total_cost_usd"] == 0.0
    assert body["fallback_count"] == 0


def test_chat_logs_to_jsonl(client, log_path):
    client.post("/chat", json={"prompt": EASY_PROMPT})
    assert os.path.exists(log_path)
    with open(log_path, encoding="utf-8") as handle:
        line = json.loads(handle.readline())
    assert line["model"] == "gateway-fast"
    assert line["prompt"] == EASY_PROMPT
    assert line["cached"] is False
    assert line["cost_usd"] > 0


def test_chat_forced_model_is_used(client):
    response = client.post("/chat", json={"prompt": EASY_PROMPT, "model": "gateway-strong"})
    assert response.status_code == 200
    assert response.json()["model"] == "gateway-strong"
