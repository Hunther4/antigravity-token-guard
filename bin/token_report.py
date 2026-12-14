"""Fast cross-surface daily token, cache-hit, cold-miss, high-context, and top-tool audit report.

Covers all Antigravity surfaces (App, IDE, CLI, ACP) and supports both monolithic
`transcript_full.jsonl` and rotated `chunks/transcript_full/*.jsonl` logs.
"""

import argparse
from collections import Counter, defaultdict
import csv
import glob
import json
import os
import sys
import time

GEMINI_ROOT = os.environ.get("GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini")

SURFACES = (
    ("App", os.path.join(GEMINI_ROOT, "antigravity", "brain")),
    ("IDE", os.path.join(GEMINI_ROOT, "antigravity-ide", "brain")),
    ("CLI", os.path.join(GEMINI_ROOT, "antigravity-cli", "brain")),
    ("ACP", os.path.join(GEMINI_ROOT, "antigravity-acp", "brain")),
)

CSV_FIELDS = (
    "day",
    "surface",
    "convs",
    "steps",
    "avg_ctx",
    "uncached",
    "unc_per_step",
    "cached",
    "hit_pct",
    "cold_miss",
    "cold_tokens",
    "hi160_pct",
    "output",
    "top_tool",
)


def _safe_mtime(path: str) -> tuple[float, str]:
    try:
        return (os.stat(path).st_mtime, path)
    except OSError:
        return (0.0, path)


def _iter_conversation_transcripts(root: str, cutoff_mtime: float):
    """Yield (conversation_id, list_of_jsonl_paths) for each active conversation under brain root."""
    if not os.path.isdir(root):
        return
    try:
        conv_ids = os.listdir(root)
    except OSError:
        return
    for cid in conv_ids:
        log_dir = os.path.join(root, cid, ".system_generated", "logs")
        if not os.path.isdir(log_dir):
            continue
        full_p = os.path.join(log_dir, "transcript_full.jsonl")
        if os.path.isfile(full_p) and os.path.getsize(full_p) > 0:
            try:
                if os.path.getmtime(full_p) >= cutoff_mtime:
                    yield cid, [full_p]
            except OSError:
                pass
            continue

        chunks = glob.glob(os.path.join(log_dir, "chunks", "transcript_full", "*.jsonl"))
        if not chunks:
            chunks = glob.glob(os.path.join(log_dir, "chunks", "transcript", "*.jsonl"))
        if not chunks:
            std_p = os.path.join(log_dir, "transcript.jsonl")
            if os.path.isfile(std_p) and os.path.getsize(std_p) > 0:
                chunks = [std_p]
        if not chunks:
            continue
        chunks.sort(key=_safe_mtime)
        try:
            newest_mtime = max(os.stat(p).st_mtime for p in chunks)
            if newest_mtime >= cutoff_mtime:
                yield cid, chunks
        except OSError:
            pass


def collect(
    days: int = 14,
    as_json: bool = False,
    as_csv: bool = False,
    surface_filter: str = "",
    by_tool: bool = False,
    top_tools: int = 10,
) -> None:
    days = max(1, days)
    cutoff_mtime = time.time() - (days + 2) * 86400
    by_day_surface = defaultdict(
        lambda: {
            "convs": set(),
            "steps": 0,
            "in": 0,
            "cache": 0,
            "out": 0,
            "cold_miss": 0,
            "cold_tokens": 0,
            "hi160": 0,
            "tool_chars": Counter(),
        }
    )
    global_tool_chars: Counter = Counter()

    active_surfaces = [
        (s, r) for s, r in SURFACES
        if not surface_filter or s.lower() == surface_filter.lower()
    ]

    for surface, root in active_surfaces:
        for cid, paths in _iter_conversation_transcripts(root, cutoff_mtime):
            last_tool = ""
            last_day = "unknown"
            for path in paths:
                try:
                    with open(path, "r", encoding="utf-8", errors="replace") as fh:
                        for line in fh:
                            has_tok = ('"input_tokens"' in line or '"cache_read_tokens"' in line)
                            has_tc = ('"tool_calls"' in line)
                            is_gen = ('"GENERIC"' in line)

                            if not (has_tok or has_tc or is_gen):
                                continue

                            if is_gen and not has_tok and not has_tc:
                                if last_tool and last_day != "unknown":
                                    sz = max(0, len(line) - 140)
                                    by_day_surface[(last_day, surface)]["tool_chars"][last_tool] += sz
                                    global_tool_chars[last_tool] += sz
                                continue

                            try:
                                d = json.loads(line)
                            except Exception:
                                continue
                            if not isinstance(d, dict):
                                continue

                            try:
                                raw_created = d.get("created_at")
                                day = (str(raw_created) if raw_created is not None else last_day)[:10] or last_day
                                if day != "unknown":
                                    last_day = day

                                tcs = d.get("tool_calls") or []
                                if tcs and isinstance(tcs, list):
                                    last_tc = tcs[-1]
                                    if isinstance(last_tc, dict):
                                        last_tool = str(last_tc.get("name") or "")

                                if d.get("type") == "GENERIC" and last_tool:
                                    sz = len(str(d.get("content") or ""))
                                    by_day_surface[(day, surface)]["tool_chars"][last_tool] += sz
                                    global_tool_chars[last_tool] += sz

                                if not has_tok:
                                    continue

                                in_t = int(d.get("input_tokens") or 0)
                                ca_t = int(d.get("cache_read_tokens") or 0)
                                out_t = int(d.get("output_tokens") or 0)
                            except (TypeError, ValueError, AttributeError):
                                continue
                            ctx = in_t + ca_t

                            b = by_day_surface[(day, surface)]
                            b["convs"].add(cid)
                            b["steps"] += 1
                            b["in"] += in_t
                            b["cache"] += ca_t
                            b["out"] += out_t
                            if ca_t == 0 and in_t > 30_000:
                                b["cold_miss"] += 1
                                b["cold_tokens"] += in_t
                            if ctx >= 160_000:
                                b["hi160"] += 1
                except OSError:
                    continue

    all_days = sorted({day for day, _ in by_day_surface.keys() if day != "unknown"}, reverse=True)[:days]

    rows = []
    for day in all_days:
        for surface, _ in active_surfaces:
            s = by_day_surface.get((day, surface))
            if not s or s["steps"] == 0:
                continue
            tot = s["in"] + s["cache"]
            rows.append({
                "day": day,
                "surface": surface,
                "convs": len(s["convs"]),
                "steps": s["steps"],
                "avg_ctx": round(tot / s["steps"]),
                "uncached": s["in"],
                "unc_per_step": round(s["in"] / s["steps"]),
                "cached": s["cache"],
                "hit_pct": round((s["cache"] / tot * 100.0) if tot else 0.0, 1),
                "cold_miss": s["cold_miss"],
                "cold_tokens": s["cold_tokens"],
                "hi160_pct": round(s["hi160"] / s["steps"] * 100.0, 1),
                "output": s["out"],
                "top_tool": s["tool_chars"].most_common(1)[0][0] if s["tool_chars"] else "-",
            })

    if as_json:
        print(json.dumps(rows, indent=2))
        return

    if as_csv:
        writer = csv.DictWriter(sys.stdout, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow(r)
        return

    header = (
        f"{'Day':10s} | {'Surf':4s} | {'Conv':>4s} | {'Steps':>5s} | {'AvgCtx':>7s} | "
        f"{'Uncached':>10s} | {'Unc/St':>6s} | {'Hit%':>5s} | {'Cold':>4s} | {'>=160k':>6s} | {'TopTool':12s}"
    )
    print(header)
    print("-" * len(header))

    tot_steps = tot_in = tot_ca = tot_out = tot_cold = tot_cold_tok = tot_hi = 0
    for day in all_days:
        for surface, _ in active_surfaces:
            s = by_day_surface.get((day, surface))
            if not s or s["steps"] == 0:
                continue
            tot = s["in"] + s["cache"]
            hit = (s["cache"] / tot * 100.0) if tot else 0.0
            avg_ctx_k = (tot / s["steps"]) / 1000.0
            unc_st = s["in"] // s["steps"]
            hi_pct = s["hi160"] / s["steps"] * 100.0
            top_t = s["tool_chars"].most_common(1)[0][0] if s["tool_chars"] else "-"
            print(
                f"{day:10s} | {surface:4s} | {len(s['convs']):4d} | {s['steps']:5d} | {avg_ctx_k:6.1f}k | "
                f"{s['in']:10,d} | {unc_st:6,d} | {hit:4.1f}% | {s['cold_miss']:4d} | {hi_pct:5.1f}% | {top_t[:12]:12s}"
            )
            tot_steps += s["steps"]
            tot_in += s["in"]
            tot_ca += s["cache"]
            tot_out += s["out"]
            tot_cold += s["cold_miss"]
            tot_cold_tok += s["cold_tokens"]
            tot_hi += s["hi160"]

    if tot_steps:
        print("-" * len(header))
        grand = tot_in + tot_ca
        tot_hit = (tot_ca / grand * 100.0) if grand else 0.0
        print(
            f"TOTAL ({days}d): steps={tot_steps:,d} | avg_ctx={(grand/tot_steps)/1000:.1f}k | "
            f"uncached={tot_in:,d} ({tot_in//tot_steps:,d}/step) | hit={tot_hit:.1f}% | "
            f"cold_misses={tot_cold} ({tot_cold_tok:,d} tok) | >=160k={tot_hi/tot_steps*100:.1f}%"
        )
    else:
        print("(No transcript token records found in the requested window)")

    if by_tool and global_tool_chars:
        print("\nTop Tool Payloads (est. tokens):")
        for tool_name, chars in global_tool_chars.most_common(max(1, top_tools)):
            print(f"  {tool_name:24s} {chars:12,d} chars (~{chars // 4:,d} tok)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity cross-surface token usage auditor")
    parser.add_argument("days", nargs="?", type=int, default=14)
    parser.add_argument("--json", action="store_true", help="Emit JSON array output")
    parser.add_argument("--csv", action="store_true", help="Emit RFC 4180 CSV output")
    parser.add_argument("--surface", default="", help="Filter by surface (App, IDE, CLI, ACP)")
    parser.add_argument("--by-tool", action="store_true", help="Show top tool payload breakdown")
    parser.add_argument("--top", type=int, default=10, help="Number of top tools to show with --by-tool (default: 10)")
    args = parser.parse_args()
    collect(
        args.days,
        as_json=args.json,
        as_csv=args.csv,
        surface_filter=args.surface,
        by_tool=args.by_tool,
        top_tools=args.top,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
