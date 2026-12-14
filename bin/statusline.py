"""Antigravity CLI custom statusLine showing live context window, cache hit %, and quota status.

Supports both Antigravity's native nested JSON schema (`context_window.current_usage`, `quota`)
and flat shorthand keys (`context_tokens`, `cache_hit_pct`, `quota_pct`) for easy testing/scripting.
Pass `--compact` for an ultra-short HUD format.
"""

import argparse
import json
import sys


def format_statusline(data: dict, compact: bool = False) -> str:
    parts: list[str] = []
    cw = data.get("context_window") or {}
    used_pct = cw.get("used_percentage") if isinstance(cw, dict) else None
    cur = cw.get("current_usage") if isinstance(cw, dict) else None
    in_tok = int(cur.get("input_tokens") or 0) if isinstance(cur, dict) else 0
    cache_tok = (
        int(cur.get("cache_read_input_tokens") or cur.get("cache_read_tokens") or cw.get("cache_read_tokens") or 0)
        if isinstance(cur, dict)
        else 0
    )
    ctx_now = in_tok + cache_tok
    if ctx_now == 0 and data.get("context_tokens") is not None:
        try:
            ctx_now = int(data["context_tokens"])
        except (TypeError, ValueError):
            ctx_now = 0

    hit_pct: float | None = None
    if ctx_now > 0 and cache_tok > 0:
        hit_pct = (cache_tok / ctx_now) * 100.0
    elif data.get("cache_hit_pct") is not None:
        try:
            hit_pct = float(data["cache_hit_pct"])
        except (TypeError, ValueError):
            hit_pct = None

    if ctx_now > 0:
        if compact:
            parts.append(f"{ctx_now // 1000}k")
            if hit_pct is not None:
                parts.append(f"c{hit_pct:.0f}%")
        else:
            pct_str = f" ({used_pct:.0f}%)" if isinstance(used_pct, (int, float)) else ""
            parts.append(f"ctx:{ctx_now // 1000}k{pct_str}")
            if hit_pct is not None:
                parts.append(f"cache:{hit_pct:.0f}%")
    elif isinstance(used_pct, (int, float)):
        parts.append(f"{used_pct:.0f}%" if compact else f"ctx:{used_pct:.0f}%")

    if data.get("exceeds_200k_tokens") or ctx_now >= 200_000:
        parts.append("[/compact]" if compact else "[>200k: /compact]")
    elif ctx_now >= 160_000:
        parts.append("[/compact?]" if compact else "[>160k: /compact soon]")

    idle_raw = data.get("idle_seconds")
    if idle_raw is not None and ctx_now >= 80_000:
        try:
            idle_s = float(idle_raw)
        except (TypeError, ValueError):
            idle_s = 0.0
        if idle_s >= 300:
            parts.append("[cold!]" if compact else f"[cache:cold ~{ctx_now // 1000}k]")
        elif idle_s >= 240:
            rem = max(1, int(300 - idle_s))
            parts.append(f"[ttl:{rem}s]" if compact else f"[cache:expiring {rem}s]")

    quota = data.get("quota") or {}
    quota_pct: float | None = None
    if isinstance(quota, dict) and quota:
        fracs = [
            float(v["remaining_fraction"])
            for v in quota.values()
            if isinstance(v, dict) and v.get("remaining_fraction") is not None
        ]
        if fracs:
            quota_pct = min(fracs) * 100.0
    elif data.get("quota_pct") is not None:
        try:
            quota_pct = float(data["quota_pct"])
        except (TypeError, ValueError):
            quota_pct = None

    if quota_pct is not None:
        parts.append(f"q{quota_pct:.0f}%" if compact else f"quota:{quota_pct:.0f}%")

    return (" ".join(parts) if compact else " | ".join(parts)) if parts else ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity CLI live statusLine formatter")
    parser.add_argument("--compact", action="store_true", help="Emit ultra-short HUD format")
    args = parser.parse_args()

    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            return 0
    except Exception:
        return 0

    out = format_statusline(data, compact=args.compact)
    if out:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
