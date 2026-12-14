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

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")

ERR_RE = re.compile(
    r"(?i)\b(error(?:\[E\d+\])?:|panicked at|FAIL(?:ED)?|traceback|exception:|fatal:|thread '.+' panicked)"
)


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
        sys.stdout.write(partial[-args.max_chars:])
        print(f"\n[run_bounded] Command timed out after {args.timeout}s", file=sys.stderr)
        return 124

    raw = proc.stdout.decode("utf-8", errors="replace")

    if len(raw) <= args.max_chars:
        sys.stdout.write(raw)
        return proc.returncode

    strip_ansi = not args.no_ansi_strip
    raw_lines = raw.splitlines()
    deduped_lines = _dedupe_consecutive(raw_lines, strip_ansi=strip_ansi)
    deduped_text = "\n".join(deduped_lines) + ("\n" if raw.endswith("\n") else "")
    if len(deduped_text) <= args.max_chars:
        sys.stdout.write(deduped_text)
        return proc.returncode

    log_dir = os.path.join(tempfile.gettempdir(), "agy_cmd_logs")
    os.makedirs(log_dir, exist_ok=True)
    _prune_old_logs(log_dir)
    log_path = os.path.join(log_dir, f"cmd_{int(time.time())}_{os.getpid()}.log")
    with open(log_path, "w", encoding="utf-8", errors="replace") as fh:
        fh.write(raw)

    total_lines = len(raw_lines)
    head_n = max(1, args.head)
    tail_n = max(1, args.tail)
    head = raw_lines[:head_n]
    tail = raw_lines[-tail_n:] if total_lines > head_n else []
    tail_start_idx = max(head_n, total_lines - tail_n)

    mid_errors: list[str] = []
    for idx in range(head_n, tail_start_idx):
        candidate = _strip_ansi(raw_lines[idx]) if strip_ansi else raw_lines[idx]
        if ERR_RE.search(candidate):
            mid_errors.append(f"L{idx + 1}: {candidate[:220]}")
            if len(mid_errors) >= MAX_ERR_LINES:
                break

    print(
        f"[run_bounded] Output spilled to {log_path} "
        f"({total_lines} lines, {len(raw):,} chars, exit={proc.returncode})"
    )
    print(f"--- HEAD (lines 1-{len(head)}) ---")
    print("\n".join(head))
    if mid_errors:
        print(f"--- EXTRACTED ERRORS/PANICS IN MIDDLE ({len(mid_errors)} shown) ---")
        print("\n".join(mid_errors))
    print(f"--- TAIL (lines {tail_start_idx + 1}-{total_lines}) ---")
    print("\n".join(tail))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
