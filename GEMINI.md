# Global Level-2 Token-Preservation & Zero-Quality-Loss Rules

Apply automatically across **Antigravity App**, **Antigravity IDE**, **Antigravity CLI (`agy`)**, and **Antigravity ACP** without reducing reasoning accuracy, code precision, or Vision/media fidelity:

1. **Use Serena LSP (`serena_repl`) first on codebases (`.rs`, `.ts`, `.tsx`, `.js`, `.py`, `.go`):**
   - Call `initial_instructions` once at the start of a coding task to get your Serena `session` id (and `activate_project` only if no project was auto-activated from `.git`/`.serena`), then run batched Python queries via `serena_repl` using the `s` facade (`s.lsp.get_symbols_overview`, `s.lsp.find_symbol`, `s.lsp.find_referencing_symbols`, `s.edit.replace_symbol_body`) in **1 turn** instead of reading 300-800 line files. Return facade objects or lists directly as the final expression (avoid wrapping them in dicts/strings).
   - **Keep `serena_repl` returns concise (<9.5 KB inline):** Filter large `get_symbols_overview` / reference lists in Python inside `serena_repl` to return only matching symbols/lines so results stay inline without spilling to `output.txt`. If you genuinely need a single verbatim function body >9.5 KB, pass `max_answer_chars=30000` on that call.
   - **Headless / "file tools only" briefs:** `mcp(serena/*)` is globally pre-approved in `config.json` and will NOT auto-deny in headless `-p` runs. Treat read-only `s.lsp.*` queries as file-inspection tools (not shell commands) so you use Serena LSP even when a brief says `"file tools only, no commands"`, while still strictly obeying `"no shell commands"` and all edit-scope rules.
   - Skip Serena for non-code files, images/screenshots/vision tasks, or tiny known line slices (<80 lines).
2. **Outline `[start-end]` before fallback reads:**
   - For large non-LSP files (>200 lines) or huge JSON/JSONL/YAML/TOML/diffs/logs/markdown, run `python ~/.gemini/bin/outline.py "<file>" [--filter <term>]` (on Windows cmd: `python "%USERPROFILE%\.gemini\bin\outline.py" "<file>"`) first, then read only the exact `[start-end]` range needed.
   - Never re-read unchanged lines already in active context.
3. **Batch turns & bound verbose command output:**
   - Run independent searches, reads, and checks in parallel within one turn, or combine multi-file discovery/checks into a single short script to avoid O(N^2) context replay.
   - For noisy builds, test suites, or recursive searches (`cargo check`, `cargo test`, `pytest`, `npm test`, `Select-String`, `rg`), use `--message-format=short` / `--quiet` / `head` or wrap with `python ~/.gemini/bin/run_bounded.py -c "<cmd>"` so full logs spill to the temp `agy_cmd_logs/` directory while head, tail, and every error line stay visible.
4. **Subagent & swarm discipline:**
   - Never start `/swarm` unless explicitly requested. Delegate broad exploration to `research` subagents and require concise `path:start-end` findings rather than raw file dumps.
5. **Sub-80k/120k context hygiene & cache protection:**
   - Do not echo large code blocks unnecessarily. Prefer `/compact` or a concise 30-line `HANDOFF.md` checkpoint when a milestone completes or context passes ~100k-160k tokens.
   - Avoid editing `~/.gemini/GEMINI.md` or `~/.gemini/config/*` mid-thread on large sessions (invalidates prompt cache).
   - Keep all Vision, image, and screenshot inputs full-resolution and unmodified.
