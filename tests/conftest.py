"""Fixtures: a test client pointed at the shipped config and a temp log."""

import json
import os

import pytest
from fastapi.testclient import TestClient

from llm_gateway.app import create_app

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(REPO_ROOT, "config", "models.json")

EASY_PROMPT = "What is the capital of France?"
HARD_PROMPT = (
    "Explain how to write a Python function that solves a quadratic equation, "
    "compare it with a matrix method, and derive the proof step by step. "
    "First show the algorithm, second show the code, and third explain why it works."
)


@pytest.fixture()
def log_path(tmp_path):
    """A temp cost log, fresh for each test."""
    return str(tmp_path / "requests.jsonl")


@pytest.fixture()
def client(log_path):
    """A test client using the shipped config and a temp log."""
    app = create_app(config_path=CONFIG_PATH, log_path=log_path)
    return TestClient(app)


@pytest.fixture()
def config_path(tmp_path):
    """Write a custom two-model config into a temp file and return its path."""
    def _write(models):
        path = str(tmp_path / "models.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"models": models}, handle)
        return path
    return _write


def two_models(cheap_available=True, strong_available=True):
    """Two sample models matching the shipped config prices."""
    return [
        {
            "id": "gateway-fast",
            "name": "Gateway Fast",
            "tier": "cheap",
            "description": "Cheap model",
            "available": cheap_available,
            "input_price_per_1k_tokens_usd": 0.0005,
            "output_price_per_1k_tokens_usd": 0.0015,
        },
        {
            "id": "gateway-strong",
            "name": "Gateway Strong",
            "tier": "strong",
            "description": "Strong model",
            "available": strong_available,
            "input_price_per_1k_tokens_usd": 0.003,
            "output_price_per_1k_tokens_usd": 0.009,
        },
    ]
