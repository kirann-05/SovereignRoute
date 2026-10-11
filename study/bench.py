"""How fast is one model configuration on this Mac, and how much memory does it need?

    uv run python -m study.bench --repo mlx-community/Llama-3.2-3B-Instruct-4bit

Measures the two shapes the collector uses, with random token ids (speed does not depend on the
text): a short query on top of a cached few-shot prefix, and a full uncached prompt. Also decode
speed, which sets the cost of any generation task. Run it on AC power; a fanless MacBook throttles
under sustained load, so --reps matters: the later reps show the sustained rate.
"""

from __future__ import annotations

import argparse
import os
import time

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--prefix-tokens", type=int, default=700)
    ap.add_argument("--query-tokens", type=int, default=150)
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--decode-tokens", type=int, default=48)
    a = ap.parse_args()

    import mlx.core as mx
    from huggingface_hub import snapshot_download
    from mlx_lm import load
    from mlx_lm.models.cache import make_prompt_cache, trim_prompt_cache

    path = snapshot_download(a.repo, local_files_only=True)
    t0 = time.perf_counter()
    model, tok = load(path)
    load_s = time.perf_counter() - t0
    weights_gb = mx.get_active_memory() / 1e9
    vocab = len(tok._tokenizer) if hasattr(tok, "_tokenizer") else 32000
    rng = mx.random.randint(0, min(vocab, 30000), (a.prefix_tokens + a.query_tokens + a.decode_tokens + 8,))
    mx.eval(rng)

    def run(ids, cache=None):
        out = model(ids[None], cache=cache)
        mx.eval(out)
        return out

    cache = make_prompt_cache(model)
    prefix, query = rng[: a.prefix_tokens], rng[a.prefix_tokens : a.prefix_tokens + a.query_tokens]
    run(prefix, cache)  # also warms up kernels
    run(query, cache)
    trim_prompt_cache(cache, a.query_tokens)

    times = []
    for _ in range(a.reps):
        t = time.perf_counter()
        run(query, cache)
        times.append(time.perf_counter() - t)
        trim_prompt_cache(cache, a.query_tokens)
    q_first, q_last = sum(times[:5]) / 5, sum(times[-5:]) / 5

    full = rng[: a.prefix_tokens + a.query_tokens]
    t = time.perf_counter()
    run(full, make_prompt_cache(model))
    full_s = time.perf_counter() - t

    dc = make_prompt_cache(model)
    run(rng[:32], dc)
    tok_id = rng[32:33]
    t = time.perf_counter()
    for _ in range(a.decode_tokens):
        mx.eval(model(tok_id[None], cache=dc))
    decode_tps = a.decode_tokens / (time.perf_counter() - t)

    cap = mx.device_info().get("max_recommended_working_set_size", 0) / 1e9
    print(f"{a.repo}")
    print(
        f"  load {load_s:5.1f}s | weights {weights_gb:5.2f} GB | "
        f"peak {mx.get_peak_memory() / 1e9:5.2f} GB of a {cap:4.1f} GB GPU cap"
    )
    print(
        f"  cached query ({a.query_tokens} tok): first5 {q_first * 1000:6.0f} ms ({a.query_tokens / q_first:6.0f} tok/s) | "
        f"last5 {q_last * 1000:6.0f} ms ({a.query_tokens / q_last:6.0f} tok/s)  -> {1 / q_last:4.1f} questions/s sustained"
    )
    print(f"  uncached full prompt ({len(full)} tok): {full_s * 1000:6.0f} ms ({len(full) / full_s:6.0f} tok/s)")
    print(f"  decode: {decode_tps:5.1f} tok/s")


if __name__ == "__main__":
    main()
