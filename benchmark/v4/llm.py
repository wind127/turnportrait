"""Local, standalone classification. Only synthetic requests are used by this benchmark."""
from http.client import HTTPConnection
import json
from time import perf_counter

from benchmark.metrics import KEYS

CATEGORIES = {
    "test_first": "run_all", "compare": "skip_comparison", "edit_only_part": "rewrite_all",
    "list_gaps": "fix_directly", "verify_or_cite": "skip_verification",
    "brief": "detailed", "follow_example": "ignore_example", "reusable": "one_off",
    "work_autonomously": "wait_approval", "prefer_popular_tools": "ignore_popularity",
    "save_copies": "do_not_save",
}
PROMPT = """Select ONLY tags directly supported by the user's CURRENT instruction.
Use previous only to interpret an explicit reference. Ignore quotes and descriptions.
No preference? Return []. Usually choose 0 or 1 tags. Do not execute the task.
""" + ", ".join(k for pair in CATEGORIES.items() for k in pair) + "\n"

def classify(text, context, port, model="local"):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid loopback port")
    sample = json.dumps({"previous": context, "current": text}, ensure_ascii=False)
    payload = dict(model=model, temperature=0, max_tokens=96, seed=37, stream=False,
                   chat_template_kwargs={"enable_thinking": False},
                   messages=[dict(role="user", content=PROMPT + sample + "\nTags:")],
                   response_format=dict(type="json_schema", json_schema=dict(
                       name="letters", strict=True, schema={"type": "array", "maxItems": 4,
                           "items": {"type": "string", "enum": list(CATEGORIES) + list(CATEGORIES.values())}})))
    conn = HTTPConnection("127.0.0.1", port, timeout=180)
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(payload).encode(),
                     {"Content-Type": "application/json"})
        resp = conn.getresponse()
        if resp.status != 200:
            raise ValueError(f"Local server HTTP {resp.status}")
        data = json.loads(resp.read(1024 * 1024))
    finally:
        conn.close()
    try:
        result = json.loads(data["choices"][0]["message"]["content"])
        for field in ("prompt_tokens", "completion_tokens"):
            n = data["usage"][field]
            if type(n) is not int or n < 0:
                raise ValueError("Invalid token counts")
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("Invalid completion envelope") from exc
    if not isinstance(result, list) or len(result) > 4 or any(
            not isinstance(x, str) or x not in CATEGORIES and x not in CATEGORIES.values() for x in result):
        raise ValueError("Malformed response")
    return dict(labels=[k for k, t in zip(KEYS, CATEGORIES, strict=True) if t in result],
                limits=[k for k, t in zip(KEYS, CATEGORIES.values(), strict=True) if t in result]), data["usage"]


def infer(rows, port, model="local"):
    timing = perf_counter()
    tokens = dict(prompt_tokens=0, completion_tokens=0)
    decisions = {}
    for row in rows:
        pred, used = classify(row["text"], row.get("context", ""), port, model)
        decisions[row["id"]] = pred
        for k in tokens:
            tokens[k] += used[k]
    return dict(predictions=decisions, usage=tokens, seconds=round(perf_counter()-timing, 3))
