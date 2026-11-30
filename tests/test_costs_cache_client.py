"""Tests for cost maths, the cache, and the stub LLM client."""

from llm_gateway.cache import ResponseCache, cache_key
from llm_gateway.config import load_models
from llm_gateway.costs import estimate_cost_usd, estimate_tokens
from llm_gateway.llm_client import LLMClient, ModelUnavailableError
from tests.conftest import CONFIG_PATH


def test_estimate_tokens_counts_words():
    assert estimate_tokens("one two three") == 3
    assert estimate_tokens("") == 0
    assert estimate_tokens("   ") == 0
    assert estimate_tokens("hello") == 1


def test_cost_math_cheap_model():
    models = load_models(CONFIG_PATH)
    cheap = [m for m in models if m["tier"] == "cheap"][0]
    # 1000 input tokens at 0.0005, 1000 output tokens at 0.0015 = 0.002
    assert estimate_cost_usd(cheap, 1000, 1000) == 0.002


def test_cost_math_strong_model_costs_more():
    models = load_models(CONFIG_PATH)
    cheap = [m for m in models if m["tier"] == "cheap"][0]
    strong = [m for m in models if m["tier"] == "strong"][0]
    assert estimate_cost_usd(strong, 1000, 1000) > estimate_cost_usd(cheap, 1000, 1000)
    assert estimate_cost_usd(strong, 1000, 1000) == 0.012


def test_cost_is_zero_for_zero_tokens():
    models = load_models(CONFIG_PATH)
    assert estimate_cost_usd(models[0], 0, 0) == 0.0


def test_cache_key_differs_by_model():
    assert cache_key("hello", "gateway-fast") != cache_key("hello", "gateway-strong")
    assert cache_key("hello", "gateway-fast") == cache_key("hello", "gateway-fast")
    assert cache_key("hello", "gateway-fast") != cache_key("goodbye", "gateway-fast")


def test_cache_miss_then_hit():
    cache = ResponseCache()
    assert cache.get("hello", "gateway-fast") is None
    cache.put("hello", "gateway-fast", {"reply": "hi", "input_tokens": 1, "output_tokens": 1})
    assert cache.get("hello", "gateway-fast")["reply"] == "hi"
    stats = cache.stats()
    assert stats["cache_hits"] == 1
    assert stats["cache_misses"] == 1
    assert stats["cache_size"] == 1
    assert stats["cache_hit_rate"] == 0.5


def test_stub_reply_echoes_prompt_topic():
    models = load_models(CONFIG_PATH)
    client = LLMClient()
    assert client.use_remote is False
    reply = client.generate("What is the capital of France?", models[0])
    assert "capital" in reply
    assert "gateway-fast" in reply
    assert "stub" in reply.lower()


def test_stub_reply_is_deterministic():
    models = load_models(CONFIG_PATH)
    client = LLMClient()
    assert client.generate("Hello world", models[0]) == client.generate("Hello world", models[0])


def test_unavailable_model_raises():
    models = load_models(CONFIG_PATH)
    model = dict(models[0], available=False)
    client = LLMClient()
    try:
        client.generate("Hello", model)
    except ModelUnavailableError as exc:
        assert "unavailable" in str(exc)
    else:
        raise AssertionError("Expected ModelUnavailableError")
