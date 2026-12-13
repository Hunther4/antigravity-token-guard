"""Tune `~/.serena/serena_config.yml` for zero-overhead Level 2 operation.

Portable across Windows, macOS, and Linux:
  - Disables web dashboard popups and lowers log verbosity.
  - Sets `default_max_tool_answer_chars: 9500` so `serena_repl` stays inline (<10 KB).
  - Ignores build/cache/venv/precompact directories to keep indexing fast and RAM low.
  - Enables `no-onboarding` mode and excludes `mem.onboarding` overhead.
  - Configures `trusted_project_path_patterns` dynamically from `$HOME` plus any `--trust` globs.
"""

import argparse
import json
import os
import re
import sys


def _default_trust_patterns(extra_patterns: list[str]) -> list[str]:
    home_posix = os.path.expanduser("~").replace("\\", "/").rstrip("/")
    patterns = [f"{home_posix}/**"]
    for p in extra_patterns:
        norm = p.replace("\\", "/").strip()
        if norm and norm not in patterns:
            patterns.append(norm)
    return patterns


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
    args = parser.parse_args()

    cfg_path = os.path.expanduser(args.config)
    if not os.path.isfile(cfg_path):
        print(f"Serena config not found at {cfg_path}. Launch Serena once to initialize it.", file=sys.stderr)
        return 1

    with open(cfg_path, "r", encoding="utf-8") as fh:
        txt = fh.read()

    trust_yaml = "trusted_project_path_patterns:\n" + "\n".join(
        f'- "{pat}"' for pat in _default_trust_patterns(args.trust)
    )

    replacements = [
        (r"(?m)^web_dashboard:\s*.*$", "web_dashboard: false"),
        (r"(?m)^web_dashboard_open_on_launch:\s*.*$", "web_dashboard_open_on_launch: false"),
        (r"(?m)^log_level:\s*.*$", "log_level: 30"),
        (r"(?m)^default_max_tool_answer_chars:\s*.*$", "default_max_tool_answer_chars: 9500"),
        (
            r"(?m)^ignored_paths:\s*(?:\[\]|(?:\n- .*)+)$",
            'ignored_paths:\n'
            '- "**/target/**"\n'
            '- "**/node_modules/**"\n'
            '- "**/.git/**"\n'
            '- "**/dist/**"\n'
            '- "**/build/**"\n'
            '- "**/__pycache__/**"\n'
            '- "**/.venv/**"\n'
            '- "**/venv/**"\n'
            '- "**/tempmediaStorage/**"\n'
            '- "**/conversations_precompact/**"',
        ),
        (r"(?m)^default_modes:\s*(?:\n- .*)*$", "default_modes:\n- no-onboarding"),
        (r"(?m)^excluded_apis:\s*(?:\[\]|(?:\n- .*)+)$", "excluded_apis:\n- mem.onboarding"),
        (r"(?m)^trusted_project_path_patterns:\s*(?:\[\]|(?:\n- .*)+)$", trust_yaml),
    ]

    for pat, rep in replacements:
        txt, n = re.subn(pat, rep, txt, count=1)
        print(f"updated {pat[:38]:38s} -> count={n}")

    if args.dry_run:
        print("Dry run complete; no files modified.")
        return 0

    with open(cfg_path, "w", encoding="utf-8") as fh:
        fh.write(txt)

    gemini_root = os.environ.get("GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini")
    st_path = os.path.join(gemini_root, "cache", "token_guard_state.json")
    if os.path.isfile(st_path):
        try:
            with open(st_path, "r", encoding="utf-8") as fh:
                st = json.load(fh)
            if isinstance(st, dict) and "__bench_low__" in st:
                st.pop("__bench_low__", None)
                with open(st_path, "w", encoding="utf-8") as fh:
                    json.dump(st, fh)
        except Exception:
            pass

    print(f"Tuned {cfg_path} successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
