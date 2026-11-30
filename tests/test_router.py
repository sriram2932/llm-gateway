"""Tests for the routing heuristic: easy goes cheap, hard goes strong."""

from llm_gateway.config import load_models
from llm_gateway.router import complexity_score, route
from tests.conftest import CONFIG_PATH, EASY_PROMPT, HARD_PROMPT


def test_easy_prompt_routes_to_cheap():
    models = load_models(CONFIG_PATH)
    picked, score, reason = route(EASY_PROMPT, models)
    assert picked["tier"] == "cheap"
    assert picked["id"] == "gateway-fast"
    assert score < 3
    assert "gateway-fast" in reason or "cheap" in reason


def test_hard_prompt_routes_to_strong():
    models = load_models(CONFIG_PATH)
    picked, score, reason = route(HARD_PROMPT, models)
    assert picked["tier"] == "strong"
    assert picked["id"] == "gateway-strong"
    assert score >= 3
    assert "strong" in reason


def test_code_prompt_routes_to_strong():
    models = load_models(CONFIG_PATH)
    picked, score, _ = route("Write a Python function to sort a list and explain the algorithm.", models)
    assert picked["tier"] == "strong"
    assert score >= 3


def test_maths_prompt_routes_to_strong():
    models = load_models(CONFIG_PATH)
    picked, score, _ = route("Derive the integral of x squared and prove the result step by step.", models)
    assert picked["tier"] == "strong"
    assert score >= 3


def test_multi_question_prompt_scores_higher():
    short_score, _ = complexity_score("What is rain?")
    multi_score, _ = complexity_score("What is rain? Why does it fall? How is it measured?")
    assert multi_score > short_score


def test_long_prompt_scores_higher_than_short():
    short_score, _ = complexity_score("Hello there.")
    long_score, _ = complexity_score(" ".join(["word"] * 70))
    assert long_score > short_score
    assert long_score >= 3


def test_routing_is_deterministic():
    models = load_models(CONFIG_PATH)
    first = route(HARD_PROMPT, models)
    second = route(HARD_PROMPT, models)
    assert first[0]["id"] == second[0]["id"]
    assert first[1] == second[1]
    assert first[2] == second[2]
