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


def _iter_conversation_transcripts(root: str, cutoff_mtime: float):
    """Yield (conversation_id, list_of_jsonl_paths) for each active conversation under brain root."""
    if not os.path.isdir(root):
        return
    for cid in os.listdir(root):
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

        chunks = sorted(glob.glob(os.path.join(log_dir, "chunks", "transcript_full", "*.jsonl")))
        if not chunks:
            std_p = os.path.join(log_dir, "transcript.jsonl")
            if os.path.isfile(std_p) and os.path.getsize(std_p) > 0:
                chunks = [std_p]
        if not chunks:
            continue
        try:
            newest_mtime = max(os.path.getmtime(p) for p in chunks)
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
    cutoff_mtime = time.time() - (max(1, days) + 2) * 86400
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

                            day = (d.get("created_at") or last_day)[:10]
                            if day != "unknown":
                                last_day = day

                            tcs = d.get("tool_calls") or []
                            if tcs and isinstance(tcs, list):
                                last_tool = str((tcs[-1] or {}).get("name") or "")

                            if d.get("type") == "GENERIC" and last_tool:
                                sz = len(str(d.get("content") or ""))
                                by_day_surface[(day, surface)]["tool_chars"][last_tool] += sz
                                global_tool_chars[last_tool] += sz

                            if not has_tok:
                                continue

                            in_t = int(d.get("input_tokens") or 0)
                            ca_t = int(d.get("cache_read_tokens") or 0)
                            out_t = int(d.get("output_tokens") or 0)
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

    tot_steps = sum(r["steps"] for r in rows)
    tot_in = sum(r["uncached"] for r in rows)
    tot_ca = sum(r["cached"] for r in rows)
    tot_cold = sum(r["cold_miss"] for r in rows)
    tot_cold_tok = sum(r["cold_tokens"] for r in rows)
    tot_hi_steps = sum(
        by_day_surface[(r["day"], r["surface"])]["hi160"] for r in rows
    )
    avg_cold_tok = round(tot_cold_tok / tot_cold) if tot_cold else 0
    cold_share_pct = round((tot_cold_tok / tot_in * 100.0), 1) if tot_in else 0.0
    # Estimate cold-miss tokens if average cold miss is kept at <=50k via /compact + bounding
    lean_cold_target = 50_000
    est_lean_cold_tok = sum(
        min(avg_cold_tok, lean_cold_target) for _ in range(tot_cold)
    )
    est_cold_savings = max(0, tot_cold_tok - est_lean_cold_tok)

    if as_json:
        if by_tool:
            tools_payload = [
                {
                    "tool": tool_name,
                    "chars": chars,
                    "est_tokens": chars // 4,
                }
                for tool_name, chars in global_tool_chars.most_common(max(1, top_tools))
            ]
            grand = tot_in + tot_ca
            print(
                json.dumps(
                    {
                        "days": rows,
                        "summary": {
                            "window_days": days,
                            "steps": tot_steps,
                            "avg_ctx": round(grand / tot_steps) if tot_steps else 0,
                            "uncached": tot_in,
                            "unc_per_step": round(tot_in / tot_steps) if tot_steps else 0,
                            "cached": tot_ca,
                            "hit_pct": round((tot_ca / grand * 100.0), 1) if grand else 0.0,
                            "cold_misses": tot_cold,
                            "cold_tokens": tot_cold_tok,
                            "hi160_pct": round((tot_hi_steps / tot_steps * 100.0), 1) if tot_steps else 0.0,
                        },
                        "cold_miss_impact": {
                            "cold_misses": tot_cold,
                            "cold_tokens": tot_cold_tok,
                            "avg_tokens_per_cold_miss": avg_cold_tok,
                            "pct_of_uncached_burn": cold_share_pct,
                            "est_savings_at_50k_ctx": est_cold_savings,
                        },
                        "tools": tools_payload,
                    },
                    indent=2,
                )
            )
        else:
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

    if tot_steps:
        print("-" * len(header))
        grand = tot_in + tot_ca
        print(
            f"TOTAL ({days}d): steps={tot_steps:,d} | avg_ctx={(grand/tot_steps)/1000:.1f}k | "
            f"uncached={tot_in:,d} ({tot_in//tot_steps:,d}/step) | hit={tot_ca/grand*100:.1f}% | "
            f"cold_misses={tot_cold} ({tot_cold_tok:,d} tok) | >=160k={tot_hi_steps/tot_steps*100:.1f}%"
        )
        if tot_cold > 0:
            print(
                f"COLD-MISS IMPACT: {tot_cold} cold misses = {tot_cold_tok:,d} uncached tok "
                f"({cold_share_pct:.1f}% of uncached burn, avg {avg_cold_tok/1000:.1f}k/miss)"
                + (
                    f" -> keeping avg ctx <=50k saves ~{est_cold_savings:,d} cold-miss tok"
                    if est_cold_savings > 0
                    else " -> cold misses already lean (<=50k avg)"
                )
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
