"""Background idle conversation compactor using native `agy conversations compact`.

Runs silently without popping up console windows, keeps native `--undo` backups intact,
prunes stale precompact backups older than N days, and logs activity to `~/.gemini/logs/idle_compact.log`.
Supports `--status` (with optional `--json`) to inspect backup footprint and recent log entries without compacting.
Cross-platform: resolves `agy` / `agy.exe` from `~/.gemini/bin` or PATH.
"""

import argparse
from datetime import datetime, timezone
import json
import os
import shutil
import subprocess
import sys

GEMINI_ROOT = os.environ.get("GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini")
LOG_PATH = os.path.join(GEMINI_ROOT, "logs", "idle_compact.log")
MAX_LOG_BYTES = 200_000
SURFACES = ("antigravity", "antigravity-cli", "antigravity-ide", "antigravity-acp")


def _find_agy_binary() -> str | None:
    bin_dir = os.path.join(GEMINI_ROOT, "bin")
    names = ("agy.exe", "agy.cmd", "agy.bat", "agy") if os.name == "nt" else ("agy", "agy.exe")
    for name in names:
        candidate = os.path.join(bin_dir, name)
        if os.path.isfile(candidate):
            return candidate
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def _append_log(msg: str) -> None:
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        if os.path.isfile(LOG_PATH) and os.path.getsize(LOG_PATH) > MAX_LOG_BYTES:
            with open(LOG_PATH, "rb") as fh:
                fh.seek(-MAX_LOG_BYTES // 2, os.SEEK_END)
                tail = fh.read()
            nl = tail.find(b"\n")
            if nl != -1:
                tail = tail[nl + 1:]
            else:
                i = 0
                while i < len(tail) and (tail[i] & 0xC0) == 0x80:
                    i += 1
                tail = tail[i:]
            with open(LOG_PATH, "wb") as fh:
                fh.write(tail)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(LOG_PATH, "a", encoding="utf-8", errors="replace") as fh:
            fh.write(f"[{ts}] {msg}\n")
    except OSError:
        pass


def _inspect_backups(max_age_days: int = 7) -> dict:
    cutoff = datetime.now(timezone.utc).timestamp() - (max(0, max_age_days) * 86400)
    total_files = 0
    total_bytes = 0
    stale_files = 0
    stale_bytes = 0
    for surf in SURFACES:
        backup_dir = os.path.join(GEMINI_ROOT, surf, "conversations_precompact")
        if not os.path.isdir(backup_dir):
            continue
        try:
            entries = os.listdir(backup_dir)
        except OSError:
            continue
        for name in entries:
            path = os.path.join(backup_dir, name)
            try:
                if not os.path.isfile(path):
                    continue
                st = os.stat(path)
            except OSError:
                continue
            total_files += 1
            total_bytes += st.st_size
            if max_age_days > 0 and st.st_mtime < cutoff:
                stale_files += 1
                stale_bytes += st.st_size
    return {
        "total_files": total_files,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "stale_files": stale_files,
        "stale_mb": round(stale_bytes / (1024 * 1024), 2),
        "prune_threshold_days": max_age_days,
    }


def _prune_stale_backups(max_age_days: int, dry_run: bool = False) -> tuple[int, int]:
    """Remove conversations_precompact backups older than max_age_days so re-compaction isn't blocked."""
    if max_age_days <= 0:
        return 0, 0
    cutoff = datetime.now(timezone.utc).timestamp() - (max_age_days * 86400)
    removed_files = 0
    reclaimed_bytes = 0
    for surf in SURFACES:
        backup_dir = os.path.join(GEMINI_ROOT, surf, "conversations_precompact")
        if not os.path.isdir(backup_dir):
            continue
        try:
            entries = os.listdir(backup_dir)
        except OSError:
            continue
        for name in entries:
            path = os.path.join(backup_dir, name)
            try:
                if not os.path.isfile(path):
                    continue
                st = os.stat(path)
                if st.st_mtime < cutoff:
                    if not dry_run:
                        os.remove(path)
                    removed_files += 1
                    reclaimed_bytes += st.st_size
            except OSError:
                continue
    return removed_files, reclaimed_bytes


def _recent_log_lines(limit: int = 5) -> list[str]:
    if not os.path.isfile(LOG_PATH):
        return []
    try:
        with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as fh:
            lines = [ln.strip() for ln in fh if ln.strip()]
        return lines[-limit:]
    except OSError:
        return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Silent background Antigravity conversation compactor")
    parser.add_argument("--dry-run", action="store_true", help="Preview conversations eligible for compaction")
    parser.add_argument("--status", action="store_true", help="Show backup footprint and recent compaction log without running")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output (with --status)")
    parser.add_argument("--timeout", type=int, default=300, help="Subprocess timeout in seconds (default: 300)")
    parser.add_argument(
        "--prune-backups-days",
        type=int,
        default=7,
        help="Prune conversations_precompact backups older than N days (default: 7, 0 to disable)",
    )
    args = parser.parse_args()

    agy_bin = _find_agy_binary()
    if args.status:
        info = {
            "agy_detected": bool(agy_bin),
            "backups": _inspect_backups(args.prune_backups_days),
            "log_exists": os.path.isfile(LOG_PATH),
            "recent_logs": _recent_log_lines(5),
        }
        if args.as_json:
            print(json.dumps(info, indent=2))
            return 0
        b = info["backups"]
        print("=== Antigravity Idle Compactor Status ===")
        print(f"  agy CLI detected   : {'yes' if info['agy_detected'] else 'no'}")
        print(f"  Precompact backups : {b['total_files']} file(s) ({b['total_mb']:.2f} MB)")
        print(f"  Stale (>{b['prune_threshold_days']}d)       : {b['stale_files']} file(s) ({b['stale_mb']:.2f} MB)")
        if info["recent_logs"]:
            print("  Recent log entries :")
            for ln in info["recent_logs"]:
                print(f"    {ln}")
        else:
            print("  Recent log entries : (none)")
        return 0

    if not agy_bin:
        msg = f"ERROR: agy binary not found in {os.path.join(GEMINI_ROOT, 'bin')} or PATH"
        _append_log(msg)
        if args.dry_run:
            print(msg, file=sys.stderr)
        return 1

    pruned_n, pruned_bytes = _prune_stale_backups(args.prune_backups_days, dry_run=args.dry_run)
    if pruned_n > 0:
        note = (
            f"{'Would prune' if args.dry_run else 'Pruned'} {pruned_n} stale precompact backup(s) "
            f"({pruned_bytes / (1024 * 1024):.1f} MB, >{args.prune_backups_days}d old)"
        )
        if args.dry_run:
            print(note)
        else:
            _append_log(note)

    cmd = [agy_bin, "conversations", "compact", "--dry-run" if args.dry_run else "--yes"]
    kwargs: dict = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "timeout": max(30, args.timeout),
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        )

    try:
        proc = subprocess.run(cmd, **kwargs)
        out = proc.stdout.decode("utf-8", errors="replace").strip()
        summary = " | ".join(line.strip() for line in out.splitlines()[:6])
        if args.dry_run:
            print(out)
        else:
            if "0 conversation" not in out.lower() and "no conversation" not in out.lower() and out:
                _append_log(f"exit={proc.returncode} {summary}")
        return proc.returncode
    except Exception as exc:
        _append_log(f"EXCEPTION: {exc}")
        if args.dry_run:
            print(f"EXCEPTION: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
