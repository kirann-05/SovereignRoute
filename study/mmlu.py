"""MMLU loader (cais/mmlu, 'all' config), subject groups, and a nested sampler.

Expected layout: a directory holding the parquet files  test-*.parquet  and  dev-*.parquet.
Columns: question (str), subject (str), choices (list of 4 str), answer (int 0..3).
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

import pyarrow.parquet as pq

from study.records import LETTERS, McItem

DATASET = "mmlu"

# The 57 subjects, each in one of the four standard MMLU groups. These groups are the "subject
# shift" axis (calibrate on some groups, deploy on another). A subject missing from this table
# raises at load time, so a mistake here cannot pass silently.
_SUBJECT_SUBCATEGORY = {
    "abstract_algebra": "math",
    "anatomy": "health",
    "astronomy": "physics",
    "business_ethics": "business",
    "clinical_knowledge": "health",
    "college_biology": "biology",
    "college_chemistry": "chemistry",
    "college_computer_science": "computer science",
    "college_mathematics": "math",
    "college_medicine": "health",
    "college_physics": "physics",
    "computer_security": "computer science",
    "conceptual_physics": "physics",
    "econometrics": "economics",
    "electrical_engineering": "engineering",
    "elementary_mathematics": "math",
    "formal_logic": "philosophy",
    "global_facts": "other",
    "high_school_biology": "biology",
    "high_school_chemistry": "chemistry",
    "high_school_computer_science": "computer science",
    "high_school_european_history": "history",
    "high_school_geography": "geography",
    "high_school_government_and_politics": "politics",
    "high_school_macroeconomics": "economics",
    "high_school_mathematics": "math",
    "high_school_microeconomics": "economics",
    "high_school_physics": "physics",
    "high_school_psychology": "psychology",
    "high_school_statistics": "math",
    "high_school_us_history": "history",
    "high_school_world_history": "history",
    "human_aging": "health",
    "human_sexuality": "culture",
    "international_law": "law",
    "jurisprudence": "law",
    "logical_fallacies": "philosophy",
    "machine_learning": "computer science",
    "management": "business",
    "marketing": "business",
    "medical_genetics": "health",
    "miscellaneous": "other",
    "moral_disputes": "philosophy",
    "moral_scenarios": "philosophy",
    "nutrition": "health",
    "philosophy": "philosophy",
    "prehistory": "history",
    "professional_accounting": "other",
    "professional_law": "law",
    "professional_medicine": "health",
    "professional_psychology": "psychology",
    "public_relations": "politics",
    "security_studies": "politics",
    "sociology": "culture",
    "us_foreign_policy": "politics",
    "virology": "health",
    "world_religions": "philosophy",
}
_GROUP_OF_SUBCATEGORY = {
    **dict.fromkeys(["physics", "chemistry", "biology", "computer science", "math", "engineering"], "stem"),
    **dict.fromkeys(["history", "philosophy", "law"], "humanities"),
    **dict.fromkeys(["politics", "culture", "economics", "geography", "psychology"], "social_sciences"),
    **dict.fromkeys(["other", "business", "health"], "other"),
}
GROUP_OF_SUBJECT = {s: _GROUP_OF_SUBCATEGORY[c] for s, c in _SUBJECT_SUBCATEGORY.items()}
GROUPS = ("stem", "humanities", "social_sciences", "other")


def load_split(directory: Path | str, split: str) -> list[McItem]:
    matches = sorted(Path(directory).glob(f"{split}-*.parquet"))
    if len(matches) != 1:
        raise FileNotFoundError(f"expected exactly one {split}-*.parquet in {directory}, found {len(matches)}")
    cols = pq.read_table(matches[0]).to_pydict()
    items = []
    for i, (question, subject, choices, answer) in enumerate(
        zip(cols["question"], cols["subject"], cols["choices"], cols["answer"], strict=True)
    ):
        if subject not in GROUP_OF_SUBJECT:
            raise KeyError(f"subject {subject!r} (row {i} of {matches[0].name}) is not in the MMLU group table")
        if len(choices) != 4:
            raise ValueError(f"row {i} of {matches[0].name} has {len(choices)} choices, expected 4")
        items.append(
            McItem(
                dataset=DATASET,
                item_id=f"{DATASET}/{split}/{i:05d}",
                subject=subject,
                group=GROUP_OF_SUBJECT[subject],
                question=question,
                choices=tuple(choices),
                gold=LETTERS[int(answer)],
            )
        )
    return items


def sample_items(items: Sequence[McItem], n: int, seed: int) -> list[McItem]:
    """Nested, near-proportional sample, returned grouped by subject (that order lets the collector
    reuse each subject's cached few-shot prefix).

    Nested means the n=500 sample is a subset of the n=2000 sample for the same seed, so a pilot run
    is never wasted when the sample grows. Within each subject items are shuffled with the seed and
    given the key (rank + offset) / subject_size; taking the n smallest keys keeps every subject's
    share within one item of proportional."""
    rng = random.Random(seed)
    by_subject: dict[str, list[McItem]] = defaultdict(list)
    for it in items:
        by_subject[it.subject].append(it)
    keyed = []
    for subject in sorted(by_subject):
        order = sorted(by_subject[subject], key=lambda it: it.item_id)
        rng.shuffle(order)
        offset = rng.random()
        keyed += [((rank + offset) / len(order), it.item_id, it) for rank, it in enumerate(order)]
    keyed.sort(key=lambda t: (t[0], t[1]))
    return sorted((it for _, _, it in keyed[:n]), key=lambda it: (it.subject, it.item_id))


def shots_by_subject(dev_items: Sequence[McItem], k: int = 5) -> dict[str, list[McItem]]:
    """The first k dev items of each subject, in file order (MMLU's dev split has five per subject)."""
    out: dict[str, list[McItem]] = defaultdict(list)
    for it in dev_items:
        if len(out[it.subject]) < k:
            out[it.subject].append(it)
    return dict(out)
