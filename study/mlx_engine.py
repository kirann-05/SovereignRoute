"""McEngine on Apple Silicon, using MLX.

Loads a model from the local Hugging Face cache only (HF_HUB_OFFLINE is forced on), so a collection
run makes no network calls. The few-shot prefix of each subject is run once and its attention cache
is reused for every question in that subject; after each question the cache is trimmed back to the
prefix. Models whose cache cannot be trimmed (recurrent layers, for example Qwen 3.5) run every question
as one full uncached pass instead, because their MLX implementation gives different probabilities when a
prompt is processed in two pieces (measured: up to 0.25 in log-probability on Qwen 3.5 2B).
Letter probabilities come from the full-vocabulary log-softmax, so nothing is truncated.
"""

from __future__ import annotations

import hashlib
import os
import platform
import time
from collections.abc import Sequence
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

from study.prefix_cache import PrefixCacheLRU
from study.prompts import build_prefix, build_query
from study.records import LETTERS, McItem, McQuestion


def _weights_digest(directory: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(directory.glob("*.safetensors")):
        with open(f, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
    return h.hexdigest()[:40]


class MlxMcEngine:
    def __init__(self, repo: str, config_id: str, prefix_cache_tokens: int = 4096):
        import importlib.metadata as md

        import mlx.core as mx
        from huggingface_hub import snapshot_download
        from mlx_lm import load
        from mlx_lm.models.cache import can_trim_prompt_cache, make_prompt_cache, trim_prompt_cache

        self.mx = mx
        self._make_cache, self._trim = make_prompt_cache, trim_prompt_cache
        self.repo, self.config_id = repo, config_id

        # MLX keeps freed GPU buffers for reuse. Prompts of ever-changing length make that pool grow without limit
        # (measured: 11 GB on Qwen 3.5 2B), so it is capped.
        mx.set_cache_limit(256 * 1024 * 1024)

        t0 = time.perf_counter()
        if Path(repo).is_dir():  # a build made on this machine (for example by mlx_lm.quant.awq)
            path = repo
            self.revision = "local-" + _weights_digest(Path(repo))
        else:
            path = snapshot_download(repo, local_files_only=True)
            self.revision = Path(path).name
        self.model, self.tok, self.model_config = load(path, return_config=True)
        self.load_seconds = time.perf_counter() - t0
        self.weights_gb = mx.get_active_memory() / 1e9
        self._versions = {"mlx": md.version("mlx"), "mlx-lm": md.version("mlx-lm")}

        # Models whose cache can be rewound (plain attention) reuse the prefix by trimming the question off it.
        # The others run prefix + question as one uncached pass (see the module docstring).
        probe = self._make_cache(self.model)
        self.trimmable = bool(can_trim_prompt_cache(probe))
        del probe

        self._letter_ids = self._find_letter_ids()
        self._cache = None
        self._prefix_ids: list[int] = []
        self.prefix_tokens = 0
        # Several subjects' prefixes stay cached (least recently used dropped beyond the token budget), so moving
        # between subjects reuses them instead of rebuilding one on every switch.
        self._prefixes = PrefixCacheLRU(prefix_cache_tokens)

    def _find_letter_ids(self) -> dict[str, list[int]]:
        ids: dict[str, list[int]] = {}
        for letter in LETTERS:
            variants = set()
            for text in (f" {letter}", letter):
                enc = self.tok.encode(text, add_special_tokens=False)
                if len(enc) == 1:
                    variants.add(int(enc[0]))
            if not variants:
                raise RuntimeError(f"no single-token encoding for answer letter {letter!r}")
            ids[letter] = sorted(variants)
        flat = [i for v in ids.values() for i in v]
        if len(flat) != len(set(flat)):
            raise RuntimeError(f"answer letters share token ids: {ids}")
        return ids

    def _encode_prefix(self, text: str) -> list[int]:
        ids = list(self.tok.encode(text))
        bos = getattr(self.tok, "bos_token_id", None)
        if bos is not None and (not ids or ids[0] != bos):
            ids = [bos] + ids
        return ids

    def _forward(self, ids: Sequence[int], cache):
        mx = self.mx
        logits = self.model(mx.array(list(ids))[None], cache=cache)
        last = logits[0, -1, :].astype(mx.float32)
        return last - mx.logsumexp(last)

    def _letters_from(self, logp) -> dict[str, float]:
        mx = self.mx
        return {letter: float(mx.logsumexp(logp[mx.array(v)])) for letter, v in self._letter_ids.items()}

    def start_subject(self, subject: str, shots: Sequence[McItem]) -> None:
        mx = self.mx
        if not self.trimmable:
            self._prefix_ids = self._encode_prefix(build_prefix(subject, shots))
            self.prefix_tokens = len(self._prefix_ids)
            return

        def build():
            ids = self._encode_prefix(build_prefix(subject, shots))
            cache = self._make_cache(self.model)
            mx.eval(self._forward(ids, cache))
            mx.eval([c.state for c in cache])
            return cache, len(ids)

        self._cache, self.prefix_tokens, _ = self._prefixes.get(subject, build)

    def letter_logprobs(self, item: McQuestion) -> tuple[dict[str, float], int]:
        mx = self.mx
        ids = self.tok.encode(build_query(item), add_special_tokens=False)
        if not self.trimmable:
            out = self._letters_from(self._forward(self._prefix_ids + list(ids), self._make_cache(self.model)))
            mx.clear_cache()
            return out, len(ids)
        out = self._letters_from(self._forward(ids, self._cache))
        mx.eval([c.state for c in self._cache])
        trimmed = self._trim(self._cache, len(ids))
        if trimmed != len(ids):
            raise RuntimeError(f"cache trim removed {trimmed} tokens, expected {len(ids)}")
        return out, len(ids)

    def letter_logprobs_uncached(self, item: McQuestion, shots: Sequence[McItem]) -> dict[str, float]:
        """Same prompt in one pass with a fresh cache. Used only to verify the cached path."""
        ids = self._encode_prefix(build_prefix(item.subject, shots)) + list(
            self.tok.encode(build_query(item), add_special_tokens=False)
        )
        return self._letters_from(self._forward(ids, self._make_cache(self.model)))

    def describe(self) -> dict:
        mx = self.mx
        cfg = self.model_config
        return {
            "engine": "mlx",
            "repo": self.repo,
            "revision": self.revision,
            "config_id": self.config_id,
            "model_type": cfg.get("model_type"),
            "quantization": cfg.get("quantization"),
            "prefix_reuse": "trim" if self.trimmable else "none (full pass per question)",
            "load_seconds": round(self.load_seconds, 2),
            "weights_gb": round(self.weights_gb, 2),
            "peak_memory_gb": round(mx.get_peak_memory() / 1e9, 2),
            "letter_token_ids": self._letter_ids,
            "versions": {**self._versions, "python": platform.python_version(), "macos": platform.mac_ver()[0]},
            "device": {
                k: v
                for k, v in mx.device_info().items()
                if k in ("device_name", "memory_size", "max_recommended_working_set_size")
            },
        }

    def close(self) -> None:
        self._cache = None
        self._prefixes.clear()
        self.model = None
        self.mx.clear_cache()
