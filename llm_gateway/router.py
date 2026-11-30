"""Route a prompt to the cheap or the strong model.

The rule is a small deterministic heuristic, not a model call. It
scores the prompt on length, question words, code and maths words,
and multi-part structure. A score of 3 or more goes to the strong
model. Anything below that goes to the cheap model.

The score is returned with the reason, so a caller can see why a
prompt was routed the way it was.
"""

import re

QUESTION_WORDS = {
    "why", "how", "explain", "compare", "analyse", "analyze", "evaluate",
    "design", "derive", "prove", "justify", "discuss",
}

CODE_MATH_WORDS = {
    "python", "code", "function", "algorithm", "sql", "regex", "debug",
    "api", "script", "class", "loop", "integral", "derivative", "equation",
    "proof", "theorem", "matrix", "calculus", "optimise", "optimize",
    "complexity", "recursion", "database", "query",
}

MULTI_PART_MARKERS = ("first", "second", "third", "step 1", "step 2", "1.", "2.")


def complexity_score(prompt):
    """Score a prompt. Returns (score, reasons list)."""
    text = prompt.lower()
    words = prompt.split()
    reasons = []
    score = 0

    if len(words) > 60:
        score += 3
        reasons.append(f"long prompt ({len(words)} words)")
    elif len(words) > 30:
        score += 2
        reasons.append(f"medium prompt ({len(words)} words)")
    elif len(words) > 15:
        score += 1
        reasons.append(f"over 15 words ({len(words)} words)")

    found_questions = sorted(set(QUESTION_WORDS) & set(re.findall(r"[a-z]+", text)))
    if found_questions:
        score += 1
        reasons.append("question words: " + ", ".join(found_questions))

    found_technical = sorted(set(CODE_MATH_WORDS) & set(re.findall(r"[a-z]+", text)))
    if found_technical:
        score += 2
        reasons.append("code or maths words: " + ", ".join(found_technical))

    question_marks = prompt.count("?")
    if question_marks >= 2:
        score += 2
        reasons.append(f"{question_marks} questions in one prompt")
    elif question_marks == 1 and len(words) > 15:
        score += 1
        reasons.append("one question in a longer prompt")

    if any(marker in text for marker in MULTI_PART_MARKERS):
        score += 1
        reasons.append("multi-part structure")

    if not reasons:
        reasons.append("short and simple prompt")
    return score, reasons


def route(prompt, models):
    """Pick a model tier for a prompt. Returns (tier, score, reason)."""
    from .config import cheap_model, strong_model

    score, reasons = complexity_score(prompt)
    if score >= 3:
        tier = "strong"
        picked = strong_model(models)
    else:
        tier = "cheap"
        picked = cheap_model(models)
    reason = f"score {score} ({'; '.join(reasons)}), routed to {tier} model"
    return picked, score, reason
