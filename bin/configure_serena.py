"""Tune `~/.serena/serena_config.yml` for zero-overhead Level 2 operation.

Portable across Windows, macOS, and Linux:
  - Disables web dashboard popups and lowers log verbosity.
  - Sets `default_max_tool_answer_chars: 9500` so `serena_repl` stays inline (<10 KB).
  - Ignores build/cache/venv/precompact directories to keep indexing fast and RAM low.
  - Enables `no-onboarding` mode and excludes `mem.onboarding` overhead.
  - Configures `trusted_project_path_patterns` dynamically from `$HOME` plus any `--trust` globs.
  - Supports `--check` drift detection (exits 0 if already tuned, 1 if updates are needed).
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time


_TOP_KEY_RE = re.compile(r"^([A-Za-z0-9_.-]+)\s*:(?:\s+(.*)|\s*)$")


class _FileLock:
    """Lightweight cross-platform advisory file lock with fail-open timeout."""

    def __init__(self, lock_path: str, timeout_s: float = 0.25) -> None:
        self._lock_path = lock_path
        self._timeout = timeout_s
        self._fh = None

    def __enter__(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self._lock_path)), exist_ok=True)
            self._fh = open(self._lock_path, "a+b")
            deadline = time.monotonic() + self._timeout
            while True:
                try:
                    if os.name == "nt":
                        import msvcrt
                        self._fh.seek(0)
                        msvcrt.locking(self._fh.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        break
                    time.sleep(0.01)
        except Exception:
            self._fh = None
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        try:
            self._fh.close()
        except Exception:
            pass
        self._fh = None


def _atomic_write_text(path: str, content: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        delay = 0.02
        for attempt in range(4):
            try:
                os.replace(tmp_path, path)
                return
            except PermissionError:
                if attempt == 3 or os.name != "nt":
                    raise
                time.sleep(delay)
                delay *= 2
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise


def _default_trust_patterns(extra_patterns: list[str]) -> list[str]:
    home_posix = os.path.expanduser("~").replace("\\", "/").rstrip("/")
    patterns = [f"{home_posix}/**"]
    for p in extra_patterns:
        norm = p.replace("\\", "/").strip()
        if norm and norm not in patterns:
            patterns.append(norm)
    return patterns


def _flow_bracket_delta(text: str) -> int:
    delta = 0
    in_single = False
    in_double = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_single:
            if ch == "'":
                if i + 1 < n and text[i + 1] == "'":
                    i += 2
                    continue
                in_single = False
        elif in_double:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_double = False
        else:
            if ch == "#":
                break
            if ch == "'":
                in_single = True
            elif ch == '"':
                in_double = True
            elif ch in "[{":
                delta += 1
            elif ch in "]}":
                delta -= 1
        i += 1
    return delta


def _block_end(lines: list[str], start: int, inline_rest: str) -> int:
    last_content = start
    depth = _flow_bracket_delta(inline_rest)
    j = start + 1
    while j < len(lines) and depth > 0:
        depth += _flow_bracket_delta(lines[j])
        last_content = j
        j += 1
    while j < len(lines):
        nxt = lines[j]
        if nxt.strip() == "" or nxt.lstrip().startswith("#"):
            j += 1
            continue
        if nxt[0].isspace() or (nxt.startswith("-") and (len(nxt) == 1 or nxt[1].isspace())):
            last_content = j
            j += 1
            continue
        break
    return last_content + 1


def _desired_blocks(extra_trust: list[str]) -> dict[str, list[str]]:
    return {
        "web_dashboard": ["web_dashboard: false"],
        "web_dashboard_open_on_launch": ["web_dashboard_open_on_launch: false"],
        "log_level": ["log_level: 30"],
        "default_max_tool_answer_chars": ["default_max_tool_answer_chars: 9500"],
        "ignored_paths": [
            "ignored_paths:",
            '- "**/target/**"',
            '- "**/node_modules/**"',
            '- "**/.git/**"',
            '- "**/dist/**"',
            '- "**/build/**"',
            '- "**/__pycache__/**"',
            '- "**/.venv/**"',
            '- "**/venv/**"',
            '- "**/tempmediaStorage/**"',
            '- "**/conversations_precompact/**"',
        ],
        "default_modes": [
            "default_modes:",
            "- no-onboarding",
        ],
        "excluded_apis": [
            "excluded_apis:",
            "- mem.onboarding",
        ],
        "trusted_project_path_patterns": [
            "trusted_project_path_patterns:",
            *(f'- "{pat}"' for pat in _default_trust_patterns(extra_trust)),
        ],
    }


def _apply_tuning(txt: str, extra_trust: list[str]) -> tuple[str, list[tuple[str, int]]]:
    desired = _desired_blocks(extra_trust)
    nl = "\r\n" if "\r\n" in txt else "\n"
    lines = txt.splitlines()
    out_lines: list[str] = []
    seen: set[str] = set()

    i = 0
    while i < len(lines):
        line = lines[i]
        m = _TOP_KEY_RE.match(line)
        if m and m.group(1) in desired:
            key = m.group(1)
            end = _block_end(lines, i, m.group(2) or "")
            if key not in seen:
                out_lines.extend(desired[key])
                seen.add(key)
            i = end
        else:
            out_lines.append(line)
            i += 1

    missing = [key for key in desired if key not in seen]
    if missing:
        tail_marker = out_lines.pop() if out_lines and out_lines[-1].strip() == "..." else None
        for key in missing:
            out_lines.extend(desired[key])
        if tail_marker is not None:
            out_lines.append(tail_marker)

    counts = [(key, 1) for key in desired]
    if out_lines == lines:
        return txt, counts
    updated = (nl.join(out_lines) + nl) if out_lines else ""
    return updated, counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Tune ~/.serena/serena_config.yml for Level 2 Token Guard")
    parser.add_argument(
        "--trust",
        action="append",
        default=[],
        help="Additional trusted project path glob(s), e.g. --trust 'D:/**' or --trust '/workspace/**'",
    )
    parser.add_argument(
        "--config",
        default=os.path.expanduser("~/.serena/serena_config.yml"),
        help="Path to serena_config.yml (default: ~/.serena/serena_config.yml)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Show planned updates without writing")
    parser.add_argument("--check", action="store_true", help="Check for config drift (exit 0 if tuned, 1 if changes needed)")
    args = parser.parse_args()

    cfg_path = os.path.expanduser(args.config)
    if not os.path.isfile(cfg_path):
        print(f"Serena config not found at {cfg_path}. Launch Serena once to initialize it.", file=sys.stderr)
        return 1

    with open(cfg_path, "r", encoding="utf-8") as fh:
        orig_txt = fh.read()

    updated_txt, counts = _apply_tuning(orig_txt, args.trust)

    if args.check:
        if updated_txt == orig_txt:
            print(f"OK: {cfg_path} matches Level 2 Token Guard tuning.")
            return 0
        print(f"DRIFT: {cfg_path} requires tuning (run `atg serena`).")
        return 1

    for pat_label, n in counts:
        print(f"updated {pat_label:38s} -> count={n}")

    if args.dry_run:
        print("Dry run complete; no files modified.")
        return 0

    bak_path = cfg_path + ".bak"
    if not os.path.exists(bak_path):
        try:
            shutil.copy2(cfg_path, bak_path)
        except OSError:
            pass
    _atomic_write_text(cfg_path, updated_txt)

    gemini_root = os.environ.get("GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini")
    cache_dir = os.path.join(gemini_root, "cache")
    st_path = os.path.join(cache_dir, "token_guard_state.json")
    if os.path.isfile(st_path):
        try:
            with _FileLock(st_path + ".lock"):
                with open(st_path, "r", encoding="utf-8") as fh:
                    st = json.load(fh)
                if isinstance(st, dict) and "__bench_low__" in st:
                    st.pop("__bench_low__", None)
                    _atomic_write_text(st_path, json.dumps(st))
        except Exception:
            pass

    bench_digest = hashlib.sha256(b"__bench_low__").hexdigest()[:16]
    bench_conv_path = os.path.join(cache_dir, f"conv_{bench_digest}.json")
    if os.path.isfile(bench_conv_path):
        try:
            with _FileLock(bench_conv_path + ".lock"):
                if os.path.isfile(bench_conv_path):
                    os.remove(bench_conv_path)
        except Exception:
            pass

    print(f"Tuned {cfg_path} successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
