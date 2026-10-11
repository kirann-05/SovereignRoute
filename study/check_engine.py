"""Smoke test for the real engine on this machine, before any long run.

    uv run python -m study.check_engine --repo mlx-community/Llama-3.2-3B-Instruct-4bit

Uses eight hand-written test questions, each after five worked examples (no dataset needed), and
checks the three things that would silently corrupt every number downstream:
  1. the prompt works on this model: most probability sits on the four answer letters (valid_mass);
  2. the cached few-shot prefix gives the same letter probabilities as one uncached pass;
  3. the answer-letter token ids are what we think they are.
"""

from __future__ import annotations

import argparse
import math
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")

from study.records import LETTERS, McItem

_MATH = (
    "elementary_mathematics",
    "stem",
    [
        ("What is 7 + 5?", ("10", "11", "12", "13"), "C"),
        ("What is 9 x 3?", ("24", "27", "30", "18"), "B"),
        ("Which number is a prime number?", ("9", "15", "17", "21"), "C"),
        ("What is half of 50?", ("20", "25", "30", "15"), "B"),
        ("What is 100 - 37?", ("53", "63", "73", "67"), "B"),
    ],
    [
        ("What is 8 x 6?", ("42", "48", "54", "56"), "B"),
        ("What is 15 + 27?", ("41", "42", "43", "52"), "B"),
        ("Which of these is an even number?", ("7", "13", "20", "25"), "C"),
        ("What is 144 divided by 12?", ("10", "11", "12", "14"), "C"),
    ],
)
_GEO = (
    "high_school_geography",
    "social_sciences",
    [
        ("Which continent is Egypt in?", ("Asia", "Africa", "Europe", "South America"), "B"),
        ("What is the longest river in South America?", ("Amazon", "Nile", "Danube", "Ganges"), "A"),
        ("Which ocean lies between Africa and Australia?", ("Atlantic", "Pacific", "Indian", "Arctic"), "C"),
        ("What is the capital of Japan?", ("Seoul", "Beijing", "Tokyo", "Bangkok"), "C"),
        ("Which desert is the largest hot desert?", ("Gobi", "Sahara", "Kalahari", "Thar"), "B"),
    ],
    [
        ("What is the capital of Australia?", ("Sydney", "Melbourne", "Canberra", "Perth"), "C"),
        ("On which continent is Brazil located?", ("Africa", "South America", "Asia", "Europe"), "B"),
        ("Which mountain range separates Europe from Asia?", ("Andes", "Alps", "Urals", "Rockies"), "C"),
        ("What is the largest ocean on Earth?", ("Atlantic", "Indian", "Arctic", "Pacific"), "D"),
    ],
)


def _items(subject, group, rows, tag):
    return [
        McItem(dataset="smoke", item_id=f"smoke/{tag}/{subject}/{i}", subject=subject, group=group, question=q, choices=c, gold=g)
        for i, (q, c, g) in enumerate(rows)
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--config-id", default="check")
    a = ap.parse_args()

    from study.mlx_engine import MlxMcEngine

    engine = MlxMcEngine(a.repo, a.config_id)
    print(f"{a.repo}  revision {engine.revision[:10]}  weights {engine.weights_gb:.2f} GB  loaded in {engine.load_seconds:.1f}s")
    print(f"answer-letter token ids: {engine._letter_ids}")

    correct = total = 0
    worst_diff, masses = 0.0, []
    for subject, group, shots, tests in (_MATH, _GEO):
        shot_items, test_items = _items(subject, group, shots, "shot"), _items(subject, group, tests, "test")
        engine.start_subject(subject, shot_items)
        print(f"\n{subject}: prefix {engine.prefix_tokens} tokens")
        for item in test_items:
            cached, n_tok = engine.letter_logprobs(item)
            full = engine.letter_logprobs_uncached(item, shot_items)
            diff = max(abs(cached[letter] - full[letter]) for letter in LETTERS)
            mass = sum(math.exp(v) for v in cached.values())
            pred = max(cached, key=cached.get)
            p = {letter: math.exp(cached[letter]) / mass for letter in LETTERS}
            correct += pred == item.gold
            total += 1
            worst_diff = max(worst_diff, diff)
            masses.append(mass)
            print(
                f"  gold {item.gold} pred {pred}  p_top {p[pred]:.3f}  valid_mass {mass:.3f}  "
                f"cached-vs-full {diff:.4f}  ({n_tok} tok)  {item.question[:44]}"
            )

    print(
        f"\naccuracy {correct}/{total} | valid_mass min {min(masses):.3f} mean {sum(masses) / len(masses):.3f} | "
        f"worst cached-vs-uncached log-prob gap {worst_diff:.4f}"
    )
    verdicts = [
        ("valid_mass >= 0.90 on every question", min(masses) >= 0.90),
        ("cached prefix matches one full pass (gap < 0.1)", worst_diff < 0.1),
        (f"sanity: gets at least 75% of these easy questions right ({correct}/{total})", correct >= 0.75 * total),
    ]
    for text, ok in verdicts:
        print(f"  [{'ok' if ok else 'FAIL'}] {text}")
    print("peak memory", f"{engine.mx.get_peak_memory() / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
