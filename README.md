# LLM Gateway

I kept calling models one by one, and the costs and the repeated prompts added up. So I built one API in front of them. Send a prompt to this gateway, and it picks the right model, reuses an answer it already gave, falls back if a model fails, and keeps track of what it all cost.

It runs on port 8001, not 8000, so it does not clash with my model-serving-api on the same machine.

## What it does

- `POST /chat` sends a prompt. Easy prompts go to the cheap model, hard ones go to the strong model, and the reply says which model answered and why.
- `GET /health` says whether the service is up and which models are loaded.
- `GET /models` lists the models from `config/models.json`, with their sample prices.
- `GET /stats` shows total requests, cache hits, total cost, and cost per model.
- Every request is written to a JSONL log (`logs/requests.jsonl`), one line per request, so the service keeps its own record.

## The stub, honestly

By default, no real LLM is called. The built-in client is a local stub. It returns a short deterministic reply that echoes the first words of your prompt, so you can test routing, caching, fallback and cost tracking with no API key and no network.

That means the replies are not real model answers. They are placeholders that prove the gateway works. Do not judge answer quality from them.

To use a real OpenAI-compatible endpoint, set these env vars and restart:

```bash
export LLM_BASE_URL="https://api.openai.com/v1"
export LLM_API_KEY="your-key-here"
export LLM_MODEL="gpt-4o-mini"
```

Never commit a key. Never put one in `config/models.json`. If `LLM_BASE_URL` is not set, the stub runs.

## How routing works

Routing is a small deterministic rule, not a model call. It scores the prompt:

- Length: over 15 words adds 1, over 30 adds 2, over 60 adds 3.
- Question words like why, how, explain, compare, and design add 1.
- Code and maths words like python, function, algorithm, integral, and proof add 2.
- Two or more questions in one prompt add 2. A multi-part structure like first, second, third adds 1.

A score of 3 or more goes to the strong model. Anything below that goes to the cheap model. The reply carries the score and the reason, for example `score 1 (short and simple prompt), routed to cheap model`.

## How caching works

The cache is in memory, keyed by a hash of the prompt plus the model id. Send the same prompt twice to the same model, and the second reply comes back with `cached: true` and costs nothing extra. The same prompt sent to a different model is a different cache entry. Restarting the service clears the cache. See the numbers in `GET /stats`: cache hits, cache misses, cache size, and cache hit rate.

## How fallback works

If the chosen model fails, the gateway tries the next model and reports it. Three ways to make a failure happen:

1. Mark a model `"available": false` in `config/models.json`.
2. Send `"force_fail": true` in the chat request.
3. Put `[force-fail]` in the prompt text.

The reply then has `fallback: true`, `fallback_from` with the model that failed, and `fallback_reason` saying why.

## How cost works

Costs are estimates, not real bills. Token counts are rough: input tokens are the word count of the prompt, output tokens are the word count of the reply. There is no real tokenizer here. Cost is then tokens divided by 1,000, times the price in `config/models.json`.

The prices in `config/models.json` are samples only. They are not real prices from any provider. Change them to match the provider you actually use.

A cached reply costs USD 0, because nothing was called again.

## Models

The file `config/models.json` lists two models:

| Model | Tier | Input price per 1k tokens | Output price per 1k tokens |
| --- | --- | --- | --- |
| gateway-fast | cheap | USD 0.0005 (sample) | USD 0.0015 (sample) |
| gateway-strong | strong | USD 0.003 (sample) | USD 0.009 (sample) |

Add a model by adding an entry with an id, a tier of `cheap` or `strong`, prices, and `available`. The gateway picks the first cheap model and the first strong model it finds.

## How to run it

You need Python 3.10 or newer.

Install the dependencies:

```bash
pip install -r requirements.txt
```

Start the service:

```bash
python -m llm_gateway
```

It listens on `http://127.0.0.1:8001`. Try it:

```bash
curl http://127.0.0.1:8001/health

curl http://127.0.0.1:8001/models

curl -X POST http://127.0.0.1:8001/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is the capital of France?"}'
```

That goes to the cheap model, because it is short and simple. Now a hard one:

```bash
curl -X POST http://127.0.0.1:8001/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Explain how to write a Python function that solves a quadratic equation, compare it with a matrix method, and derive the proof step by step. First show the algorithm, second show the code, and third explain why it works."}'
```

That goes to the strong model, with a higher score and a route reason that lists what made it hard.

Send the easy prompt again, and it comes back cached:

```bash
curl -X POST http://127.0.0.1:8001/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is the capital of France?"}'
```

The reply has `cached: true` and `cost_usd: 0.0`.

Test fallback:

```bash
curl -X POST http://127.0.0.1:8001/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is the capital of France?", "force_fail": true}'
```

The cheap model is forced to fail, so the strong model answers, and the reply says `fallback: true` and `fallback_from: gateway-fast`.

Check the totals:

```bash
curl http://127.0.0.1:8001/stats
```

## Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -v
```

32 tests, covering routing, cache hits, fallback, cost maths, stats, and the endpoints. The tests use the shipped config and a temp log file, so they check the code, not a log that happened to be lying around.

## Scope, honestly

This is a demo gateway for a portfolio, not a production service. The cache lives in memory and clears on restart, it has no auth, it keeps its cost log as a plain file, and by default it calls a stub, not a real model. The routing, caching, fallback and cost tracking are real, and they are the point: they show how one API can sit in front of several models and keep the spend visible.
