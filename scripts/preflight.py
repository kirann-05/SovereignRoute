"""Pre-demo check against the running service: run it after starting the real models, before the review.

    uv run python scripts/preflight.py

Checks, in order: the service is up on the real models with the calibrated policy; every page-facing endpoint
answers; the sovereignty check is clean; every demo question gets the route and answer recorded when it was tested
(this also warms up their prompts); and a second pass over them is fast. Prints PASS or FAIL per check and exits 1
if anything failed. Nothing is changed on disk.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

RESULTS = []


def get(base: str, path: str, timeout: float = 30) -> dict:
    with urllib.request.urlopen(base + path, timeout=timeout) as r:
        return json.load(r)


def post(base: str, path: str, body: dict, timeout: float = 180) -> dict:
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append(ok)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{f'  ({detail})' if detail else ''}", flush=True)
    return ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args(argv)
    base = f"http://127.0.0.1:{a.port}"
    try:
        health = get(base, "/health")
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"  FAIL  the service is not answering on {base}: {e}")
        return 1

    print("service:")
    check("running on the real models", health["backend"] == "mlx", f"{health['small_model']} -> {health['large_model']}")
    policy = get(base, "/policy")
    check("calibrated policy loaded", policy["calibrated"], f"alpha {policy['alpha']}, threshold {policy['threshold']:.4f}")
    page = urllib.request.urlopen(base + "/", timeout=10).read().decode()
    check("workbench page served", "SovereignRoute" in page and "Demo questions" in page)
    res = get(base, "/results")
    check("results available", all(k in res for k in ("comparison", "production", "stress", "live")))
    ev = get(base, "/evaluation/questions?n=5")
    check("held-out questions for Evaluate", ev["available"] and len(ev["questions"]) == 5, f"pool {ev.get('pool')}")
    sov = get(base, "/sovereignty")
    check(
        "sovereignty check clean",
        sov.get("clean") is True,
        f"{sov.get('sockets')} sockets, {len(sov.get('external', []))} outside",
    )
    agent = post(base, "/agent/run", {"subject": "high_school_geography", "question": "What is the capital of Australia?",
                                      "choices": ["Sydney", "Melbourne", "Canberra", "Perth"]})  # fmt: skip
    check(
        "agent workflow answers",
        agent["trace"][0] == "classify" and agent["trace"][-1] == "finalize",
        f"{agent['answer']}, {agent['trace']}",
    )

    demo = get(base, "/demo/questions")["questions"]
    print(f"demo questions ({len(demo)}), first pass (warms each subject):")
    t0 = time.perf_counter()
    for q in demo:
        r = post(base, "/answer", {k: q[k] for k in ("subject", "question", "choices")})
        route = "large" if r["escalated"] else "small"
        check(f"{q['subject']}: {q['question'][:50]}", route == q["expected_route"] and r["answer"] == q["answer_when_tested"],
              f"{route}, {r['answer']}{'' if r['answer'] == q['gold'] else ' (wrong, as tested)'}")  # fmt: skip
    first = time.perf_counter() - t0
    t0 = time.perf_counter()
    times = []
    for q in demo:
        t = time.perf_counter()
        post(base, "/answer", {k: q[k] for k in ("subject", "question", "choices")})
        times.append(time.perf_counter() - t)
    second = time.perf_counter() - t0
    print("demo questions, second pass (from cache):")
    check("each demo question answers in under 3 s once warm", max(times) < 3.0,
          f"first pass {first:.0f} s, second pass {second:.0f} s, slowest {max(times):.1f} s")  # fmt: skip
    sov = get(base, "/sovereignty")
    check("sovereignty still clean after the run", sov.get("clean") is True)

    passed = sum(RESULTS)
    print(f"{'ALL PASSED' if passed == len(RESULTS) else 'FAILED'}: {passed} of {len(RESULTS)} checks")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
