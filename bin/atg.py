"""Unified CLI for the Antigravity Token-Saving Pipeline (`atg`).

Provides a single entry point for every layer of the pipeline:
  - atg doctor      : Verify hooks, binaries, Python, Serena MCP, statusline, and fail-open health (--json)
  - atg stats       : Live hook telemetry (reads capped, duplicates blocked, estimated tokens saved) (--json/--reset)
  - atg test        : Run the full zero-quality-loss regression, concurrency, and benchmark suite
  - atg report      : Cross-surface (App/IDE/CLI/ACP) daily token, cache-hit, and top-tool audit
  - atg outline     : Fast [Lstart-Lend] AST/structure outliner for code, JSON, YAML, TOML, diffs, logs
  - atg run         : Lossless bounded command runner with spill-to-file + error extraction
  - atg compact     : Silent background idle conversation compactor (supports --dry-run)
  - atg serena      : Tune ~/.serena/serena_config.yml for zero-overhead Level 2 LSP operation
  - atg statusline  : Live context window + cache-hit + quota statusline (stdin JSON)
  - atg guard       : Deterministic PreInvocation / PreToolUse hook entrypoint (stdin JSON)
  - atg version     : Print Antigravity Token Guard version
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

ATG_VERSION = "1.1.0"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)


def _gemini_root() -> str:
    return os.environ.get("GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini")


def _cmd_doctor(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="atg doctor", description="Verify Token Guard installation health")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON")
    args = parser.parse_args(argv)

    gemini_root = _gemini_root()
    checks: list[tuple[str, bool, str]] = []

    checks.append(("Python >= 3.10", sys.version_info >= (3, 10), sys.version.split()[0]))

    for rel in (
        "GEMINI.md",
        os.path.join("config", "hooks.json"),
        os.path.join("bin", "token_guard.py"),
        os.path.join("bin", "outline.py"),
        os.path.join("bin", "run_bounded.py"),
        os.path.join("bin", "token_report.py"),
        os.path.join("bin", "idle_compact.py"),
        os.path.join("bin", "configure_serena.py"),
        os.path.join("antigravity-cli", "statusline.py"),
    ):
        full = os.path.join(gemini_root, rel)
        checks.append((f"File: ~/.gemini/{rel.replace(os.sep, '/')}", os.path.isfile(full), "present" if os.path.isfile(full) else "MISSING"))

    # Verify hooks.json parses cleanly
    hooks_p = os.path.join(gemini_root, "config", "hooks.json")
    if os.path.isfile(hooks_p):
        try:
            with open(hooks_p, "r", encoding="utf-8") as fh:
                hd = json.load(fh)
            has_tg = "token-guard" in hd
            checks.append(("hooks.json valid & token-guard registered", has_tg, "ok" if has_tg else "missing token-guard key"))
        except Exception as exc:
            checks.append(("hooks.json valid JSON", False, str(exc)))

    # Check agy binary
    agy_names = ("agy.exe", "agy") if os.name == "nt" else ("agy", "agy.exe")
    agy_path = next(
        (os.path.join(gemini_root, "bin", n) for n in agy_names if os.path.isfile(os.path.join(gemini_root, "bin", n))),
        None,
    ) or next((shutil.which(n) for n in agy_names if shutil.which(n)), None)
    checks.append(("Antigravity CLI (agy)", bool(agy_path), "detected" if agy_path else "not found (optional for hooks)"))

    # Check Serena binary & config
    serena_names = ("serena.exe", "serena") if os.name == "nt" else ("serena", "serena.exe")
    serena_path = next(
        (os.path.expanduser(f"~/.local/bin/{n}") for n in serena_names if os.path.isfile(os.path.expanduser(f"~/.local/bin/{n}"))),
        None,
    ) or next((shutil.which(n) for n in serena_names if shutil.which(n)), None)
    checks.append(("Serena LSP MCP binary", bool(serena_path), "detected" if serena_path else "not installed (optional)"))

    serena_cfg = os.path.expanduser("~/.serena/serena_config.yml")
    checks.append(("Serena config (~/.serena/serena_config.yml)", os.path.isfile(serena_cfg), "present" if os.path.isfile(serena_cfg) else "not initialized"))

    # Smoke-test token_guard.py fail-open
    tg_path = os.path.join(gemini_root, "bin", "token_guard.py")
    if os.path.isfile(tg_path):
        try:
            proc = subprocess.run(
                [sys.executable, tg_path],
                input=b"{}",
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=5,
            )
            ok = proc.returncode == 0 and proc.stdout.strip() == b"{}"
            checks.append(("token_guard.py fail-open smoke test", ok, f"rc={proc.returncode}"))
        except Exception as exc:
            checks.append(("token_guard.py fail-open smoke test", False, str(exc)))

    failed = 0
    rows = []
    for label, ok, detail in checks:
        status = "PASS" if ok else "WARN"
        if not ok and label.startswith(("Python", "File:", "hooks.json", "token_guard")):
            status = "FAIL"
            failed += 1
        rows.append({"label": label, "status": status, "ok": ok, "detail": detail})

    if args.as_json:
        print(
            json.dumps(
                {
                    "version": ATG_VERSION,
                    "healthy": failed == 0,
                    "passed": len(checks) - failed,
                    "total": len(checks),
                    "failures": failed,
                    "checks": rows,
                },
                indent=2,
            )
        )
        return 0 if failed == 0 else 1

    print("=== Antigravity Token Guard Doctor ===")
    for r in rows:
        print(f"  [{r['status']}] {r['label']} ({r['detail']})")

    print(f"\nDoctor summary: {len(checks) - failed}/{len(checks)} core checks healthy, {failed} failure(s).")
    return 0 if failed == 0 else 1


def _cmd_stats(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="atg stats", description="Show live Token Guard hook telemetry")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    parser.add_argument("--reset", action="store_true", help="Reset accumulated hook telemetry counters")
    args = parser.parse_args(argv)

    gemini_root = _gemini_root()
    state_path = os.environ.get("TOKEN_GUARD_STATE") or os.path.join(gemini_root, "cache", "token_guard_state.json")
    state = {}
    if os.path.isfile(state_path):
        try:
            with open(state_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                state = loaded
        except Exception:
            state = {}

    if args.reset:
        state["__stats__"] = {}
        os.makedirs(os.path.dirname(state_path), exist_ok=True)
        with open(state_path, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        if args.as_json:
            print(json.dumps({"reset": True}))
        else:
            print("Token Guard telemetry counters reset.")
        return 0

    raw_stats = state.get("__stats__") if isinstance(state.get("__stats__"), dict) else {}
    tracked_convs = sum(1 for k in state.keys() if k != "__stats__")
    lines_saved = int(raw_stats.get("lines_saved_est") or 0)
    bytes_saved = int(raw_stats.get("bytes_saved_est") or 0)
    est_tokens_saved = (lines_saved * 12) + (bytes_saved // 4)

    summary = {
        "version": ATG_VERSION,
        "tracked_conversations": tracked_convs,
        "reads_capped": int(raw_stats.get("reads_capped") or 0),
        "dup_reads_blocked": int(raw_stats.get("dup_reads_blocked") or 0),
        "single_line_blocked": int(raw_stats.get("single_line_blocked") or 0),
        "board_capped": int(raw_stats.get("board_capped") or 0),
        "subagents_annotated": int(raw_stats.get("subagents_annotated") or 0),
        "prefix_edits_guarded": int(raw_stats.get("prefix_edits_guarded") or 0),
        "ui_tips_emitted": int(raw_stats.get("ui_tips_emitted") or 0),
        "idle_tips_emitted": int(raw_stats.get("idle_tips_emitted") or 0),
        "model_warnings_emitted": int(raw_stats.get("model_warnings_emitted") or 0),
        "serena_hints_emitted": int(raw_stats.get("serena_hints_emitted") or 0),
        "lines_saved_est": lines_saved,
        "bytes_saved_est": bytes_saved,
        "est_tokens_saved": est_tokens_saved,
        "updated_at": str(raw_stats.get("updated_at") or ""),
    }

    if args.as_json:
        print(json.dumps(summary, indent=2))
        return 0

    print(f"=== Antigravity Token Guard Live Telemetry (v{ATG_VERSION}) ===")
    print(f"  Tracked conversations : {summary['tracked_conversations']}")
    print(f"  Oversized reads capped: {summary['reads_capped']}")
    print(f"  Duplicate reads caught: {summary['dup_reads_blocked']}")
    print(f"  Single-line spills    : {summary['single_line_blocked']}")
    print(f"  Board reads bounded   : {summary['board_capped']}")
    print(f"  Subagents annotated   : {summary['subagents_annotated']}")
    print(f"  Prefix edits guarded  : {summary['prefix_edits_guarded']}")
    print(
        f"  Alerts emitted        : {summary['ui_tips_emitted']} UI tips | "
        f"{summary['idle_tips_emitted']} idle tips | {summary['model_warnings_emitted']} >=240k warnings"
    )
    print(f"  Estimated saved       : ~{summary['est_tokens_saved']:,d} tokens ({lines_saved:,d} lines, {bytes_saved:,d} spill bytes)")
    if summary["updated_at"]:
        print(f"  Last updated          : {summary['updated_at']}")
    return 0


def _print_help() -> None:
    print(
        f"Antigravity Token Guard v{ATG_VERSION} - Unified Zero-Quality-Loss Pipeline CLI\n\n"
        "Usage: python atg.py <command> [args...]\n\n"
        "Commands:\n"
        "  doctor        Verify hooks, files, binaries, Serena MCP, and fail-open health (--json)\n"
        "  stats         Show live hook telemetry & estimated tokens saved (--json, --reset)\n"
        "  test          Run full regression, concurrency, Serena probe, and benchmark suite\n"
        "  report        Cross-surface daily token, cache-hit, cold-miss, and top-tool audit\n"
        "  outline       Fast [Lstart-Lend] symbol/structure outliner for large files\n"
        "  run           Lossless bounded command runner with spill-to-file & error extraction\n"
        "  compact       Silent idle conversation compactor (supports --dry-run)\n"
        "  serena        Tune ~/.serena/serena_config.yml for Level 2 operation\n"
        "  statusline    Antigravity CLI live statusLine formatter (reads JSON from stdin)\n"
        "  guard         PreInvocation / PreToolUse hook entrypoint (reads JSON from stdin)\n"
        "  version       Print version information\n"
    )


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        _print_help()
        return 0

    cmd = sys.argv[1].lower()
    if cmd in ("version", "-v", "--version"):
        print(f"Antigravity Token Guard v{ATG_VERSION}")
        return 0

    if cmd == "doctor":
        return _cmd_doctor(sys.argv[2:])

    if cmd == "stats":
        return _cmd_stats(sys.argv[2:])

    sub_argv = [f"atg {cmd}"] + sys.argv[2:]
    module_map = {
        "guard": "token_guard",
        "outline": "outline",
        "run": "run_bounded",
        "report": "token_report",
        "compact": "idle_compact",
        "serena": "configure_serena",
        "statusline": "statusline",
        "test": "test_level2_suite",
    }

    mod_name = module_map.get(cmd)
    if not mod_name:
        print(f"Unknown command: {cmd}\n", file=sys.stderr)
        _print_help()
        return 2

    sys.argv = sub_argv
    if mod_name == "statusline":
        cli_dir = os.path.join(_gemini_root(), "antigravity-cli")
        if os.path.isdir(cli_dir) and cli_dir not in sys.path:
            sys.path.insert(0, cli_dir)
    mod = __import__(mod_name)
    return int(mod.main() or 0)


if __name__ == "__main__":
    raise SystemExit(main())
