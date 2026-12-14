# Global Token-Preservation Rules (App, IDE, CLI `agy`, ACP)

Apply without losing accuracy, code precision, or Vision fidelity:

1. **Serena LSP (`serena_repl`) first on code (`.rs`, `.ts`, `.tsx`, `.js`, `.py`, `.go`):**
   - Run `initial_instructions` once (`activate_project` only if unactivated), then batch `s` facade queries (`s.lsp.get_symbols_overview`, `find_symbol`, `find_referencing_symbols`, `s.edit.replace_symbol_body`) in 1 turn instead of 300-800L reads; return objects/lists directly.
   - Filter in Python (`<9.5 KB`); pass `max_answer_chars=30000` only for a needed verbatim body `>9.5 KB`.
   - On `"file tools only"` / `"no commands"` briefs, `mcp(serena/*)` is pre-approved: use read-only `s.lsp.*` while obeying no shell commands and edit scope.
   - Skip Serena for non-code, Vision, or `<80L` slices.
2. **Outline `[start-end]` before reads:**
   - For non-LSP files `>200L` or large JSON/YAML/TOML/diffs/logs/md, run `python ~/.gemini/bin/outline.py "<file>" [--filter <term>]` (`%USERPROFILE%\.gemini\bin\outline.py` on cmd), then read only `[start-end]`. Never re-read unchanged lines.
3. **Batch & bound commands:**
   - Parallelize independent checks/reads in 1 turn.
   - Run noisy builds/tests/greps (`cargo`, `pytest`, `npm test`, `rg`) with quiet flags or `python ~/.gemini/bin/run_bounded.py -c "<cmd>"` (spills logs to `agy_cmd_logs/`, keeping head/tail/errors/exit).
4. **Subagents & swarm:**
   - Never start `/swarm` unless requested. Use `research` subagents for broad discovery with `path:start-end` outputs only.
5. **Context, cache & Vision:**
   - Avoid large code echoes; `/compact` or 30L `HANDOFF.md` at milestones or ~100k-160k tokens.
   - Never edit `~/.gemini/GEMINI.md` or `~/.gemini/config/*` mid-thread on large chats (breaks prompt cache).
   - Keep Vision, images, screenshots, and PDFs full-resolution and unmodified.
