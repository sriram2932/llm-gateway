"""Token and cost estimates.

These are estimates, not real token counts. There is no tokenizer
here. Input tokens are the word count of the prompt, output tokens
are the word count of the reply. That is rough, and the README says
so. It is good enough to compare cheap and strong model costs in a
demo, and to show how a gateway tracks spend.
"""


def estimate_tokens(text):
    """Rough token estimate: one token per word, at least 1 for non-empty text."""
    if not text or not text.strip():
        return 0
    return max(1, len(text.split()))


def estimate_cost_usd(model, input_tokens, output_tokens):
    """Cost in USD from the model prices in config/models.json."""
    input_cost = (input_tokens / 1000.0) * float(model["input_price_per_1k_tokens_usd"])
    output_cost = (output_tokens / 1000.0) * float(model["output_price_per_1k_tokens_usd"])
    return round(input_cost + output_cost, 6)
