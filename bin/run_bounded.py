"""Lossless bounded command runner for noisy builds, tests, and searches.

- Strips ANSI escape codes before error matching and consecutive spam deduplication (disable with --no-ansi-strip)
  while preserving the complete raw output verbatim in the spilled log file.
- Collapses consecutive identical spam lines (e.g. progress bars) into `[xN repeated]` lossless summaries.
- If output <= 12,000 chars: prints 100% verbatim and preserves exit code.
- If > 12,000 chars: saves the complete raw output to <temp>/agy_cmd_logs/ and prints:
    1) First 40 lines
    2) Up to 40 extracted error/warning/FAIL/panic lines
    3) Last 60 lines (where root causes and test summaries live)
    4) Exact full log path so any middle line can be inspected on demand
- Automatically prunes spill logs older than 7 days to keep temp storage clean.
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time

MAX_VERBATIM_CHARS = 12_000
HEAD_LINES = 40
TAIL_LINES = 60
MAX_ERR_LINES = 40
SPILL_RETENTION_DAYS = 7

ANSI_RE = re.compile(r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))")

ERR_RE = re.compile(
    r"(?i)\b(error(?:\[E\d+\])?:|panicked at|FAIL(?:ED)?|traceback|exception:|fatal:|thread '.+' panicked|"
    r"(?:Syntax|Type|Value|Assertion|Attribute|Key|Index)Error:)"
)

MAX_SUMMARY_LINE_CHARS = 400
MIN_SUMMARY_BUDGET = 512


def _trunc_line(line: str, limit: int = MAX_SUMMARY_LINE_CHARS) -> str:
    return line if len(line) <= limit else line[:limit] + "... [truncated]"


def _strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def _dedupe_consecutive(lines: list[str], strip_ansi: bool = True) -> list[str]:
    """Collapse 3+ consecutive identical lines into a single line with repeat count."""
    if len(lines) < 3:
        return lines
    out: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        cur = lines[i]
        cur_key = _strip_ansi(cur) if strip_ansi else cur
        j = i + 1
        while j < n and ((_strip_ansi(lines[j]) if strip_ansi else lines[j]) == cur_key):
            j += 1
        count = j - i
        if count >= 3:
            display = cur_key if strip_ansi else cur
            out.append(f"{display}  [x{count} repeated]")
        else:
            out.extend(lines[i:j])
        i = j
    return out


def _prune_old_logs(log_dir: str) -> None:
    cutoff = time.time() - SPILL_RETENTION_DAYS * 86400
    try:
        for name in os.listdir(log_dir):
            if not name.startswith("cmd_") or not name.endswith(".log"):
                continue
            p = os.path.join(log_dir, name)
            try:
                if os.path.getmtime(p) < cutoff:
                    os.remove(p)
            except OSError:
                pass
    except OSError:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a shell command with lossless spill-to-file bounding")
    parser.add_argument("-c", "--cmd", help="Shell command string to execute")
    parser.add_argument("--max-chars", type=int, default=MAX_VERBATIM_CHARS)
    parser.add_argument("--head", type=int, default=HEAD_LINES)
    parser.add_argument("--tail", type=int, default=TAIL_LINES)
    parser.add_argument("--timeout", type=int, default=0, help="Optional timeout in seconds (0 = none)")
    parser.add_argument("--no-ansi-strip", action="store_true", help="Keep raw ANSI codes when matching/deduping")
    parser.add_argument("rest", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    if args.cmd:
        cmd = args.cmd
        use_shell = True
    else:
        rest = args.rest
        if rest and rest[0] == "--":
            rest = rest[1:]
        if not rest:
            print('Usage: python run_bounded.py -c "<command>"  OR  python run_bounded.py -- <cmd> [args...]', file=sys.stderr)
            return 2
        cmd = rest
        use_shell = False

    max_chars = max(0, args.max_chars)
    summary_budget = max(args.max_chars, MIN_SUMMARY_BUDGET)

    try:
        proc = subprocess.run(
            cmd,
            shell=use_shell,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=args.timeout if args.timeout > 0 else None,
        )
    except subprocess.TimeoutExpired as exc:
        partial = (exc.stdout or b"").decode("utf-8", errors="replace")
        if max_chars > 0:
            sys.stdout.write(partial[-max_chars:])
        print(f"\n[run_bounded] Command timed out after {args.timeout}s", file=sys.stderr)
        return 124
    except OSError as exc:
        print(f"[run_bounded] Failed to execute command: {exc}", file=sys.stderr)
        return 127

    raw = proc.stdout.decode("utf-8", errors="replace")

    if len(raw) <= max_chars:
        sys.stdout.write(raw)
        return proc.returncode

    strip_ansi = not args.no_ansi_strip
    raw_lines = raw.splitlines()
    deduped_lines = _dedupe_consecutive(raw_lines, strip_ansi=strip_ansi)
    deduped_text = "\n".join(deduped_lines) + ("\n" if raw.endswith("\n") else "")
    if len(deduped_text) <= max_chars:
        sys.stdout.write(deduped_text)
        return proc.returncode

    log_dir = os.path.join(tempfile.gettempdir(), "agy_cmd_logs")
    os.makedirs(log_dir, exist_ok=True)
    _prune_old_logs(log_dir)
    log_path = os.path.join(log_dir, f"cmd_{time.time_ns()}_{os.getpid()}.log")
    with open(log_path, "w", encoding="utf-8", errors="replace") as fh:
        fh.write(raw)

    total_lines = len(raw_lines)
    head_n = min(max(1, args.head), total_lines)
    tail_n = max(1, args.tail)
    tail_start_idx = max(head_n, total_lines - tail_n)
    head = [_trunc_line(line) for line in raw_lines[:head_n]]
    tail = [_trunc_line(line) for line in raw_lines[tail_start_idx:]] if total_lines > head_n else []

    mid_errors: list[str] = []
    for idx in range(head_n, tail_start_idx):
        candidate = _strip_ansi(raw_lines[idx]) if strip_ansi else raw_lines[idx]
        if ERR_RE.search(candidate):
            mid_errors.append(f"L{idx + 1}: {candidate[:220]}")
            if len(mid_errors) >= MAX_ERR_LINES:
                break

    header = (
        f"[run_bounded] Output spilled to {log_path} "
        f"({total_lines} lines, {len(raw):,} chars, exit={proc.returncode})"
    )

    def _render(h: list[str], errs: list[str], t: list[str], t_start: int) -> str:
        parts = [header, f"--- HEAD (lines 1-{len(h)}) ---", *h]
        if errs:
            parts.extend([f"--- EXTRACTED ERRORS/PANICS IN MIDDLE ({len(errs)} shown) ---", *errs])
        if t:
            parts.extend([f"--- TAIL (lines {t_start + 1}-{total_lines}) ---", *t])
        return "\n".join(parts) + "\n"

    shown_tail_start = tail_start_idx
    rendered = _render(head, mid_errors, tail, shown_tail_start)
    while len(rendered) > summary_budget and (len(head) > 1 or len(tail) > 1):
        if len(head) >= len(tail) and len(head) > 1:
            head.pop()
        elif len(tail) > 1:
            tail.pop(0)
            shown_tail_start += 1
        rendered = _render(head, mid_errors, tail, shown_tail_start)
    while len(rendered) > summary_budget and mid_errors:
        mid_errors.pop()
        rendered = _render(head, mid_errors, tail, shown_tail_start)
    if len(rendered) > summary_budget:
        suffix = "... [truncated]\n"
        rendered = rendered[: max(0, summary_budget - len(suffix))] + suffix

    sys.stdout.write(rendered)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
