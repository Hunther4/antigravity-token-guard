"""Antigravity CLI custom statusLine showing live context window, cache hit %, and quota status.

Supports both Antigravity's native nested JSON schema (`context_window.current_usage`, `quota`)
and flat shorthand keys (`context_tokens`, `cache_hit_pct`, `quota_pct`) for easy testing/scripting.
Pass `--compact` for an ultra-short HUD format.
"""

import argparse
import json
import sys


def _safe_int(val, default: int = 0) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _safe_float(val, default: float | None = None) -> float | None:
    if val is None or isinstance(val, bool):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def format_statusline(data: dict, compact: bool = False) -> str:
    parts: list[str] = []
    cw = data.get("context_window") or {}
    used_pct = _safe_float(cw.get("used_percentage")) if isinstance(cw, dict) else None
    cur = cw.get("current_usage") if isinstance(cw, dict) else None
    in_tok = _safe_int(cur.get("input_tokens")) if isinstance(cur, dict) else 0
    raw_cache = (
        (cur.get("cache_read_input_tokens") or cur.get("cache_read_tokens") or cw.get("cache_read_tokens"))
        if isinstance(cur, dict)
        else None
    )
    cache_tok = _safe_int(raw_cache)
    ctx_now = in_tok + cache_tok
    if ctx_now == 0 and data.get("context_tokens") is not None:
        ctx_now = _safe_int(data.get("context_tokens"))

    hit_pct: float | None = None
    if ctx_now > 0 and cache_tok > 0:
        hit_pct = (cache_tok / ctx_now) * 100.0
    elif data.get("cache_hit_pct") is not None:
        hit_pct = _safe_float(data.get("cache_hit_pct"))

    if ctx_now > 0:
        if compact:
            parts.append(f"{ctx_now // 1000}k")
            if hit_pct is not None:
                parts.append(f"c{hit_pct:.0f}%")
        else:
            pct_str = f" ({used_pct:.0f}%)" if used_pct is not None else ""
            parts.append(f"ctx:{ctx_now // 1000}k{pct_str}")
            if hit_pct is not None:
                parts.append(f"cache:{hit_pct:.0f}%")
    elif used_pct is not None:
        parts.append(f"{used_pct:.0f}%" if compact else f"ctx:{used_pct:.0f}%")

    if data.get("exceeds_200k_tokens") or ctx_now >= 200_000:
        parts.append("[/compact]" if compact else "[>200k: /compact]")
    elif ctx_now >= 160_000:
        parts.append("[/compact?]" if compact else "[>160k: /compact soon]")

    quota = data.get("quota") or {}
    quota_pct: float | None = None
    if isinstance(quota, dict) and quota:
        fracs: list[float] = []
        for v in quota.values():
            if isinstance(v, dict) and v.get("remaining_fraction") is not None:
                frac = _safe_float(v.get("remaining_fraction"))
                if frac is not None:
                    fracs.append(frac)
        if fracs:
            quota_pct = min(fracs) * 100.0
    elif data.get("quota_pct") is not None:
        quota_pct = _safe_float(data.get("quota_pct"))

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
