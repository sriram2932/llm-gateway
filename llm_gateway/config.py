"""Load the model list from config/models.json.

The file holds at least one cheap model and one strong model, each
with sample input and output prices per 1,000 tokens. The prices are
samples, not real provider prices. Change them to match your provider.
"""

import json
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(PACKAGE_DIR)
DEFAULT_CONFIG_PATH = os.path.join(REPO_ROOT, "config", "models.json")


def load_models(config_path=None):
    """Load models from JSON. Returns a list of model dicts."""
    path = config_path or DEFAULT_CONFIG_PATH
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    models = data["models"]
    if not models:
        raise ValueError("config/models.json holds no models")
    for model in models:
        for key in ("id", "tier", "input_price_per_1k_tokens_usd", "output_price_per_1k_tokens_usd"):
            if key not in model:
                raise ValueError(f"Model {model.get('id', '?')} is missing {key!r}")
        model.setdefault("available", True)
        model.setdefault("name", model["id"])
        model.setdefault("description", "")
    return models


def cheap_model(models):
    """Return the first available cheap model, or the first cheap one."""
    cheap = [m for m in models if m["tier"] == "cheap"]
    if not cheap:
        return models[0]
    for model in cheap:
        if model.get("available", True):
            return model
    return cheap[0]


def strong_model(models):
    """Return the first available strong model, or the first strong one."""
    strong = [m for m in models if m["tier"] == "strong"]
    if not strong:
        return models[-1]
    for model in strong:
        if model.get("available", True):
            return model
    return strong[0]


def find_model(models, model_id):
    """Return the model with this id, or None."""
    for model in models:
        if model["id"] == model_id:
            return model
    return None


def other_model(models, model_id):
    """Return a different model to fall back to, or None if there is only one."""
    for model in models:
        if model["id"] != model_id:
            return model
    return None
