"""Antigravity CLI custom statusLine showing live context window, cache hit %, and quota status."""

import json
import sys


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0

    parts = []
    cw = data.get("context_window") or {}
    used_pct = cw.get("used_percentage")
    cur = cw.get("current_usage") or {}
    in_tok = int(cur.get("input_tokens") or 0) if isinstance(cur, dict) else 0
    cache_tok = (
        int(cur.get("cache_read_input_tokens") or cur.get("cache_read_tokens") or cw.get("cache_read_tokens") or 0)
        if isinstance(cur, dict)
        else 0
    )
    ctx_now = in_tok + cache_tok
    if ctx_now > 0:
        pct_str = f" ({used_pct:.0f}%)" if isinstance(used_pct, (int, float)) else ""
        parts.append(f"ctx:{ctx_now // 1000}k{pct_str}")
        if cache_tok > 0:
            hit_pct = (cache_tok / ctx_now) * 100.0
            parts.append(f"cache:{hit_pct:.0f}%")
    elif isinstance(used_pct, (int, float)):
        parts.append(f"ctx:{used_pct:.0f}%")

    if data.get("exceeds_200k_tokens") or ctx_now >= 200_000:
        parts.append("[>200k: /compact]")
    elif ctx_now >= 160_000:
        parts.append("[>160k: /compact soon]")

    quota = data.get("quota") or {}
    if isinstance(quota, dict) and quota:
        fracs = [
            float(v["remaining_fraction"])
            for v in quota.values()
            if isinstance(v, dict) and v.get("remaining_fraction") is not None
        ]
        if fracs:
            parts.append(f"quota:{min(fracs) * 100:.0f}%")

    if parts:
        print(" | ".join(parts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
