"""Unified CLI for the Antigravity Token-Saving Pipeline (`atg`).

Provides a single entry point for every layer of the pipeline:
  - atg install     : Cross-platform setup of hooks, GEMINI.md, statusline, and optional scheduler
  - atg doctor      : Verify hooks, binaries, Python, Serena MCP, statusline, and scheduler health
  - atg test        : Run the full zero-quality-loss regression, concurrency, and benchmark suite
  - atg report      : Cross-surface (App/IDE/CLI/ACP) daily token, cache-hit, and top-tool audit
  - atg outline     : Fast [Lstart-Lend] AST/structure outliner for code, JSON, YAML, TOML, diffs, logs
  - atg run         : Lossless bounded command runner with spill-to-file + error extraction
  - atg compact     : Silent background idle conversation compactor (supports --dry-run)
  - atg serena      : Tune ~/.serena/serena_config.yml for zero-overhead Level 2 LSP operation
  - atg statusline  : Live context window + cache-hit + quota statusline (stdin JSON)
  - atg guard       : Deterministic PreInvocation / PreToolUse hook entrypoint (stdin JSON)
"""

import json
import os
import shutil
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)


def _cmd_doctor() -> int:
    gemini_root = os.environ.get("GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini")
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
            hd = json.load(open(hooks_p, "r", encoding="utf-8"))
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

    print("=== Antigravity Token Guard Doctor ===")
    failed = 0
    for label, ok, detail in checks:
        status = "PASS" if ok else "WARN"
        if not ok and label.startswith(("Python", "File:", "hooks.json", "token_guard")):
            status = "FAIL"
            failed += 1
        print(f"  [{status}] {label} ({detail})")

    print(f"\nDoctor summary: {len(checks) - failed}/{len(checks)} core checks healthy, {failed} failure(s).")
    return 0 if failed == 0 else 1


def _print_help() -> None:
    print(
        "Antigravity Token Guard — Unified Zero-Quality-Loss Pipeline CLI\n\n"
        "Usage: python atg.py <command> [args...]\n\n"
        "Commands:\n"
        "  doctor        Verify hooks, files, binaries, Serena MCP, and fail-open health\n"
        "  test          Run full regression, concurrency, Serena probe, and benchmark suite\n"
        "  report        Cross-surface daily token, cache-hit, cold-miss, and top-tool audit\n"
        "  outline       Fast [Lstart-Lend] symbol/structure outliner for large files\n"
        "  run           Lossless bounded command runner with spill-to-file & error extraction\n"
        "  compact       Silent idle conversation compactor (supports --dry-run)\n"
        "  serena        Tune ~/.serena/serena_config.yml for Level 2 operation\n"
        "  statusline    Antigravity CLI live statusLine formatter (reads JSON from stdin)\n"
        "  guard         PreInvocation / PreToolUse hook entrypoint (reads JSON from stdin)\n"
    )


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        _print_help()
        return 0

    cmd = sys.argv[1].lower()
    sub_argv = [f"atg {cmd}"] + sys.argv[2:]

    if cmd == "doctor":
        return _cmd_doctor()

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
        gemini_root = os.environ.get("GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini")
        cli_dir = os.path.join(gemini_root, "antigravity-cli")
        if os.path.isdir(cli_dir) and cli_dir not in sys.path:
            sys.path.insert(0, cli_dir)
    mod = __import__(mod_name)
    return int(mod.main() or 0)


if __name__ == "__main__":
    raise SystemExit(main())
