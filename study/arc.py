"""ARC-Challenge loader (allenai/ai2_arc): a second dataset, used to test the deployed policy off MMLU.

Expected layout: data/arc/ARC-Challenge/test-00000-of-00001.parquet, pinned below and verified on load.
Columns: id (str), question (str), choices {text: [str], label: [str]}, answerKey (str).

ARC questions carry no MMLU subject, but the service needs one to pick its five worked examples. Every question is
sent as MMLU's general-knowledge category, `miscellaneous` (chosen before any ARC result was seen): what an operator
would do with a question outside the taxonomy. Questions without exactly four options are skipped, because the
service takes four; the count is reported. Labels written 1-4 are mapped to A-D by position.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pyarrow.parquet as pq

from study.mmlu import GROUP_OF_SUBJECT
from study.records import LETTERS, McItem

DATASET = "arc_challenge"
REVISION = "210d026faf9955653af8916fad021475a3f00453"  # huggingface.co/datasets/allenai/ai2_arc, CC-BY-SA-4.0
FILES = {
    "test": ("ARC-Challenge/test-00000-of-00001.parquet", "62f03257e737aed263f55c6abf87c7bb0028a44a6bdd2a26eb1279eb42c1d1e9")
}
DEFAULT_SUBJECT = "miscellaneous"


def url(split: str = "test") -> str:
    return f"https://huggingface.co/datasets/allenai/ai2_arc/resolve/{REVISION}/{FILES[split][0]}"


def load_arc(
    root: Path | str, split: str = "test", subject: str = DEFAULT_SUBJECT, verify: bool = True
) -> tuple[list[McItem], int]:
    """(four-option items, number skipped). `root` holds ARC-Challenge/; the file's SHA-256 is checked."""
    rel, sha = FILES[split]
    path = Path(root) / rel
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing; download it from {url(split)}")
    if verify and hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError(f"{path} does not match the pinned checksum; re-download it from {url(split)}")
    if subject not in GROUP_OF_SUBJECT:
        raise KeyError(f"{subject!r} is not an MMLU subject")
    items, skipped = [], 0
    for row in pq.read_table(path).to_pylist():
        labels, texts = row["choices"]["label"], row["choices"]["text"]
        if len(texts) != 4 or row["answerKey"] not in labels:
            skipped += 1
            continue
        items.append(
            McItem(
                dataset=DATASET,
                item_id=f"{DATASET}/{split}/{row['id']}",
                subject=subject,
                group=GROUP_OF_SUBJECT[subject],
                question=row["question"],
                choices=tuple(texts),
                gold=LETTERS[labels.index(row["answerKey"])],
            )
        )
    return items, skipped
