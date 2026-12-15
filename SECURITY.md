# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :---: |
| `1.3.x` | Yes |
| `< 1.3.0` | No (upgrade to latest `1.3.x`) |

## Security Architecture Summary

Antigravity Token Guard is designed to run 100% locally with zero third-party dependencies and zero network calls:
- **Zero telemetry / zero AFK pings:** Scripts never contact external endpoints or send background LLM requests.
- **Strict command-wrapping allowlist (`bin/token_guard.py`):** `_is_safe_simple_command()` rejects pipes, redirects, subshells, `$`/`%`/backtick expansions, newlines, NUL bytes, empty `""`, and trailing `\"`, and verifies the target binary resolves before wrapping in `run_bounded.py -- <cmd>` (`shell=False`).
- **Fail-open isolation:** Hooks always exit `0` on malformed JSON or lock contention so Antigravity is never deadlocked, while atomic temp-file writes prevent state corruption.
- **Non-destructive install & clean uninstall:** Existing `GEMINI.md` and custom entries in `config/hooks.json` are backed up / preserved.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, submit a private report via the repository's **Security -> Advisories -> Report a vulnerability** tab on GitHub (`zackruce/antigravity-token-guard`) with:
1. Affected version, OS, and Python version.
2. Minimal reproduction payload or command.
3. Expected vs. actual security behavior.
