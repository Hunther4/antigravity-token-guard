<p align="center">
  <img src="assets/banner.svg" alt="Antigravity Token Guard — Unified Zero-Quality-Loss Token-Saving Pipeline" width="100%">
</p>

<p align="center">
  <a href="https://github.com/zackruce/antigravity-token-guard/releases/latest"><img src="https://img.shields.io/badge/Release-v1.2.0-22c55e?style=for-the-badge&logo=github&logoColor=white" alt="Release v1.2.0"></a>
  <a href="#benchmarks-real-measured-data"><img src="https://img.shields.io/badge/Total_Tokens-4.15x_Less_(-75.9%25)-0ea5e9?style=for-the-badge" alt="4.15x Total Token Reduction"></a>
  <a href="#benchmarks-real-measured-data"><img src="https://img.shields.io/badge/Uncached_Burn-3.75x_Less_(-73.4%25)-6366f1?style=for-the-badge" alt="3.75x Uncached Burn Reduction"></a>
  <a href="#zero-quality-loss--zero-issues-guarantee"><img src="https://img.shields.io/badge/Quality_Loss-0%25_(Full--Res_Vision)-10b981?style=for-the-badge" alt="Zero Quality Loss"></a>
  <a href="#verification--test-suite"><img src="https://img.shields.io/badge/Test_Suite-50%2F50_Passed_(0_Issues)-22c55e?style=for-the-badge" alt="50/50 Tests Passed"></a>
  <a href="AGENTS.md"><img src="https://img.shields.io/badge/AI_Ready-AGENTS.md_%7C_llms.txt-a855f7?style=for-the-badge" alt="AI Ready"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B_(stdlib_only)-3776ab?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Platform-Windows_%7C_macOS_%7C_Linux-334155?style=for-the-badge" alt="Cross-Platform">
</p>

<p align="center">
  <strong>Cut Google Antigravity token consumption by 3.75x–4.15x with zero reasoning, code, or vision quality loss.</strong><br>
  One unified CLI · One cross-platform installer · Zero third-party Python dependencies · Works across <strong>App, CLI, IDE, and ACP</strong>.
</p>

---

## Why This Exists

In production Antigravity usage, **two silent failure modes burn >75% of your token quota** without improving answer quality by a single bit:

1. **Unbounded File Reads & Noisy Command Output:** Reading a 6,000-line file (`~29,075 tokens`) just to inspect a 40-line function—or dumping a 200-line compiler spam log into context—inflates the conversation window past `160k–200k` tokens, where every subsequent turn re-pays for that bloat.
2. **Prompt-Cache Cold Misses:** Editing `GEMINI.md` mid-session or pausing >5 minutes at `>100k` context invalidates the cached prefix. In our real 30-day audit of **7,913 steps**, **206 cold misses alone accounted for 46.9M uncached tokens (50.6% of all uncached burn)**.

**Antigravity Token Guard** solves both automatically through a unified **5-layer pipeline** that enforces surgical reads, routes code discovery through **Serena LSP REPL** and **`outline.py`**, bounds command output while preserving middle error hunks, protects prompt-cache prefixes, and compacts idle conversations—**all while guaranteeing 100% full-resolution Vision/media passthrough and fail-open reliability**.

<p align="center">
  <img src="assets/benchmark-savings.svg" alt="Measured Before vs After Token Consumption Benchmarks" width="100%">
</p>

---

## Benchmarks (Real Measured Data)

All numbers below were measured directly on real production Antigravity transcripts and live benchmarks via `atg test` and `atg report 30 --by-tool`:

### 1. Real 100-Session Production Replay (4,308 Steps)

| Metric | Baseline (Unguarded) | Antigravity Token Guard (L2) | Measured Improvement |
| :--- | ---: | ---: | :---: |
| **Total Input Tokens** | `886,354,723 tok` | `213,628,470 tok` | **4.15x smaller (-75.9%)** |
| **Uncached Tokens (Primary Cost)** | `57,536,510 tok` | `15,323,447 tok` | **3.75x smaller (-73.4%)** |
| **Cached Input Tokens** | `828,818,213 tok` | `198,305,023 tok` | **4.18x smaller (-76.1%)** |
| **Average Context Window / Step** | `205,746 tok` | `49,588 tok` | **4.15x leaner (-75.9%)** |
| **Hard-Cap Payload Savings Alone** | `46.8M chars` raw reads | `12.05M chars` shed directly | **`read_file` -23.3%, `read_board` -251k, `run_cmd` -892k** |

### 2. Per-Task Discovery & Output Compression

| Task | Raw Unbounded Read | With Token Guard | Reduction | Measured Latency |
| :--- | ---: | ---: | :---: | :---: |
| **6,000-line Rust module (`outline.py --filter`)** | `116,303 chars` (`~29,075 tok`) | `281 chars` (`~70 tok`) | **413.9x smaller** | `50 ms` |
| **6,000-line Rust module (Serena LSP REPL)** | `116,303 chars` (`~29,075 tok`) | `7,395 chars` (`~1,848 tok`) | **15.7x smaller** | `200 ms` |
| **194 KB JSON telemetry map (`outline.py`)** | `193,800 chars` (`~48,450 tok`) | `267 chars` (`~66 tok`) | **725.8x smaller** | `37 ms` |
| **22 KB noisy build log (`run_bounded.py`)** | `22,000 chars` | `9,819 chars` (`exit=7` + middle `error[E0308]` kept) | **2.24x smaller** | `< 20 ms` |
| **200x repeated compiler progress lines** | `200 lines` | `1 line + [x200 repeated]` | **200x smaller** | `< 5 ms` |
| **8-way parallel `PreToolUse` hook stress** | — | **0 lock errors, 0 dropped updates** | **Fail-open** | `32.5 ms` median / `57.3 ms` max |

### 3. Where Tokens Actually Go (30-Day Telemetry Audit)

<p align="center">
  <img src="assets/tool-payload-breakdown.svg" alt="30-Day Production Tool Payload Breakdown" width="100%">
</p>

---

## Architecture & How Every Layer Works

<p align="center">
  <img src="assets/pipeline-architecture.svg" alt="Unified 5-Layer Pipeline Architecture" width="100%">
</p>

```mermaid
flowchart LR
    U[User Prompt / Turn] --> L1[Layer 1: PreInvocation Hook<br/>token_guard.py]
    L1 -->|>=100k / 160k / Idle >=5m| UI[UI-Only Tip<br/>0 Model Tokens]
    L1 -->|>=240k Context| SM[Concise Compact Warning]
    L1 --> A[Antigravity Agent]

    A --> T{Tool Call}
    T -->|Image / PDF / Video / ByteOffset| V[100% Full-Res Bypass<br/>Zero Quality Loss]
    T -->|read_file / view_file| L2[Layer 2: PreToolUse Hook<br/>200/250L · 16KB Cap · Sub-Slice Dedupe]
    T -->|edit_file on GEMINI.md @>=80k| P[Prefix-Edit Cache Guard<br/>Ask Before Busting Cache]
    T -->|Code Discovery| L3[Layer 3: Serena LSP REPL<br/>or outline.py AST/Schema]
    T -->|Builds / Tests / Logs| L4[Layer 4: run_bounded.py<br/>8KB Cap · Spam Collapse · Spill Log]

    L2 & L3 & L4 & V --> R[Lean, High-Signal Context]
    R --> L5[Layer 5: statusline.py · idle_compact.py · token_report.py]
```

### Layer 1: `PreInvocation` Context & Cache Guard (`bin/token_guard.py`)
- **Zero-Token UI Nudges:** Scans the tail of `transcript_full.jsonl` (including rotated `chunks/transcript_full/*.jsonl` and `antigravity-acp` sessions) in `<15ms`. At **100k** and **160k** context—or after **>=5 minutes idle at >=80k** (prompt-cache TTL expiry)—it emits a `userMessage` **UI-only tip** that costs **0 model tokens**.
- **240k Hard Warning:** Only at `>=240k` does it inject a concise one-line `systemMessage` telling the model to finish the current step and recommend `/compact`.
- **Auto-Re-arm on `/compact`:** Automatically detects context drops after `/compact` and re-arms thresholds cleanly.
- **Headless Serena Auto-Enable:** If a prompt says *"file tools only"* or *"no shell commands"*, it reminds the agent once per session that `mcp(serena/*)` is globally pre-approved and safe to use for read-only LSP discovery.

### Layer 2: `PreToolUse` Surgical Read & Prefix Guard (`bin/token_guard.py`)
- **Automatic Read Caps:** Unbounded `read_file`/`view_file` calls on large files (>200 lines) are transparently capped to `1..200` lines; explicit ranges are capped to `<=250` lines; dense/minified files (e.g. 500 B/line JSON) are **byte-capped at `<=16 KB`** so line count can't sneak massive token payloads into context.
- **Single-Line Spill Guard:** Files with >32 KB on a single line (e.g. minified bundles) are denied once with exact `ByteOffset` / `outline.py` instructions; retrying explicitly is allowed so you're never stuck.
- **Duplicate & Sub-Slice Read Dedupe:** Tracks `(path, mtime, size, start..end)` per conversation with a cross-platform advisory file lock (`msvcrt.locking` on Windows / `fcntl.flock` on POSIX). Re-reading an identical or strictly-contained unchanged slice is denied once (telling the model to reuse its existing context); modifying the file or retrying immediately allows it.
- **Prefix-Edit Cache Guard:** Intercepts `edit_file`, `write_to_file`, `replace_file_content`, and `multi_replace_file_content` targeting `GEMINI.md`, `hooks.json`, or `mcp_config.json` when context is `>=80k`, returning `"decision": "ask"` so you never accidentally bust a warm prompt cache mid-session.
- **Subagent Budget Injection & Board Cap:** Automatically appends a compact token-budget rule to `invoke_subagent` prompts (idempotently) and defaults `read_board` to `limit=25` when omitted.

### Layer 3: Symbol-First Discovery (`Serena LSP REPL` + `bin/outline.py`)
- **Serena LSP REPL (`configure_serena.py`):** Exposes just **2 tools** (`initial_instructions` + `serena_repl`, `~1,161 tok` total schema instead of ~25 individual MCP tool schemas) so the agent can batch `get_symbols_overview`, `find_symbol`, and `find_referencing_symbols` in a single `0.20s` round-trip.
- **Zero-Dependency `outline.py`:** Instant local symbol & structure maps with exact `[Lstart-Lend]` line numbers for:
  - **Code:** Python (true `ast`), Rust, TypeScript/JavaScript, Go, C/C++, C#, Java, Kotlin
  - **Data & Config:** JSON, JSONL, YAML, TOML, Markdown
  - **Diffs & Logs:** Unified `.diff`/`.patch` (`+adds/-dels` per file) and `.log` error/traceback extraction
  - Supports `--filter <regex>`, `--depth <N>`, and `--json`.

### Layer 4: Bounded Command Runner (`bin/run_bounded.py`)
- **Lossless Spam Collapsing:** Collapses consecutive identical progress/compiler lines into `line  [x200 repeated]` without losing unique lines.
- **Head + Tail + Middle Error Hunks:** Caps returned stdout/stderr to `8 KB` (configurable via `--head` / `--tail`) while **scanning the omitted middle** for `error`, `failed`, `panic`, `traceback`, `exception`, or `fatal` and preserving that hunk inline.
- **Zero Lost Data:** Always spills the full untruncated output to a temp file (and prints its path), preserves the exact process exit code, and automatically prunes spill logs older than 7 days.

### Layer 5: Lifecycle, HUD & Telemetry (`statusline.py`, `idle_compact.py`, `token_report.py`)
- **`statusline.py`:** Compact CLI status bar showing live context usage, prompt-cache hit %, `/compact` nudges at `>=160k`/`>=200k`, and quota remaining (`ctx:100k (42%) | cache:95% | quota:87%`).
- **`idle_compact.py`:** Silent background compactor using native `agy conversations compact` (no popup windows on Windows), keeps native `--undo` backups, automatically prunes stale backups older than 7 days (`--prune-backups-days 7`) so re-compaction is never blocked, and uses a generous `300s` timeout.
- **`token_report.py`:** Audits daily token burn, average context, uncached/step, cache hit %, cold misses, and `--by-tool` payload breakdown across **App, CLI, IDE, and ACP** (including rotated `chunks/transcript_full/*.jsonl`).

---

## Zero Quality Loss & Zero Issues Guarantee

Why does Antigravity Token Guard save **73%–76% of tokens** without degrading accuracy?

| Invariant | How It Is Enforced |
| :--- | :--- |
| **100% Full-Res Vision & Media** | Images (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.bmp`, `.ico`, `.svg`, `.avif`, `.heic`, `.heif`, `.tif`, `.tiff`), documents (`.pdf`), audio/video, archives, databases, and ML weights bypass every read cap immediately (`{"decision": "allow"}`). Screenshots and visual inputs are **never** downscaled, cropped, or truncated. |
| **Exact Code Precision** | We never summarize or lossily paraphrase source code. The agent gets an exact `[Lstart-Lend]` symbol map via Serena LSP or `outline.py`, then reads the **exact, verbatim lines** it needs. |
| **Never Blocks Critical Work** | Every guard is **fail-open** (malformed JSON, empty stdin, missing transcripts, or lock timeouts always return `allow` with exit code `0`). Both duplicate-read and single-line spill guards allow immediate explicit retries. |
| **Preserves Middle Errors & Exit Codes** | `run_bounded.py` never hides a failure buried in the middle of a build log and always propagates the exact exit code. |
| **Zero Concurrency Races** | Cross-platform advisory file locking + atomic temp-file `os.replace` verified under 8-way parallel hook stress (`0` lock errors, `32.5ms` median). |

---

## Download & Releases

Download a standalone release archive directly from **[GitHub Releases (v1.2.0)](https://github.com/zackruce/antigravity-token-guard/releases/latest)** (Python 3.10+ stdlib only, zero `pip install` needed):

- **[`antigravity-token-guard-v1.2.0.zip`](https://github.com/zackruce/antigravity-token-guard/releases/download/v1.2.0/antigravity-token-guard-v1.2.0.zip)** (Windows / cross-platform)
- **[`antigravity-token-guard-v1.2.0.tar.gz`](https://github.com/zackruce/antigravity-token-guard/releases/download/v1.2.0/antigravity-token-guard-v1.2.0.tar.gz)** (macOS / Linux)

> **Prefer automated setup?** Give `https://github.com/zackruce/antigravity-token-guard` to your local AI and ask it to clone and set it up on your PC (it will follow [`AGENTS.md`](AGENTS.md)).

---

## Quick Start & Installation

Requires **Python 3.10+** (standard library only — zero `pip install` needed).

### Windows (PowerShell)
```powershell
git clone https://github.com/zackruce/antigravity-token-guard.git
cd antigravity-token-guard
.\install.ps1
```

### macOS / Linux
```bash
git clone https://github.com/zackruce/antigravity-token-guard.git
cd antigravity-token-guard
chmod +x install.sh && ./install.sh
```

### Direct Python Installer (All Platforms)
```bash
# Standard install (backs up existing files, merges hooks.json non-destructively, runs doctor + test)
python install.py

# Also configure Serena LSP REPL (~/.serena/serena_config.yml) and register background idle compaction
python install.py --configure-serena --schedule

# Dry-run or test into an isolated directory
python install.py --target /tmp/test-gemini-home

# Cleanly uninstall and restore previous GEMINI.md.bak
python install.py --uninstall
```

> **What the installer touches:** Copies the unified scripts into `~/.gemini/bin/`, installs `GEMINI.md`, merges `token_guard.py` hooks into `~/.gemini/config/hooks.json` (preserving any other hooks you already have), installs `statusline.py` into `~/.gemini/antigravity-cli/`, and automatically backs up any overwritten file to `.bak.<timestamp>`.

---

## Unified `atg` CLI Reference

<p align="center">
  <img src="assets/terminal.svg" alt="Antigravity Token Guard — Live atg CLI Showcase (doctor, report, outline, test)" width="100%" />
</p>

Everything in the pipeline is accessible through one unified command:

```bash
python ~/.gemini/bin/atg.py <command> [options]
```

| Command | Description | Example |
| :--- | :--- | :--- |
| `doctor` | Check Python, files, `hooks.json`, `agy`, Serena, and fail-open smoke test (`--json`) | `python ~/.gemini/bin/atg.py doctor --json` |
| `stats` | Live hook telemetry (reads capped, duplicates caught, estimated tokens saved) | `python ~/.gemini/bin/atg.py stats` |
| `config` | Effective thresholds, paths, and active env overrides (`--json`) | `python ~/.gemini/bin/atg.py config` |
| `test` | Run the full 50-check regression, stress, Serena LSP & replay benchmark suite | `python ~/.gemini/bin/atg.py test` |
| `report` | Daily token & prompt-cache audit across App, CLI, IDE & ACP (`--json`, `--csv`, `--top N`) | `python ~/.gemini/bin/atg.py report 30 --by-tool` |
| `outline` | Fast multi-file AST/schema/Shell/SQL/diff/log symbol map with `[Lstart-Lend]` line numbers | `python ~/.gemini/bin/atg.py outline src/app.rs --filter auth` |
| `run` | Bounded command runner with ANSI-safe error scan, spam collapse & spill log | `python ~/.gemini/bin/atg.py run -- pytest -q` |
| `compact` | Silent idle conversation compactor + stale backup pruner (`--status [--json]`) | `python ~/.gemini/bin/atg.py compact --status` |
| `serena` | Configure `~/.serena/serena_config.yml` for REPL-only mode (`--dry-run`, `--check`) | `python ~/.gemini/bin/atg.py serena --check` |
| `statusline` | Render the live CLI statusline from stdin JSON (`--compact`) | `echo '{"context_tokens":100000}' \| python ~/.gemini/bin/atg.py statusline --compact` |

---

## Configuration (Environment Variables)

<details>
<summary><strong>Expand All Configurable Environment Variables &amp; Default Thresholds</strong></summary>

All thresholds are configurable via environment variables without editing code:

| Variable | Default | Purpose |
| :--- | :---: | :--- |
| `GEMINI_HOME` | `~/.gemini` | Override the Antigravity config root directory |
| `ATG_UNBOUNDED_MAX_LINES` | `200` | Max lines for unbounded `read_file` / `view_file` calls |
| `ATG_EXPLICIT_MAX_LINES` | `250` | Max lines for explicit `StartLine..EndLine` slices |
| `ATG_MAX_READ_BYTES` | `16384` | Byte-aware cap (16 KB) for dense/minified text files |
| `ATG_SINGLE_LINE_SPILL_BYTES` | `32768` | Single-line threshold before prompting `ByteOffset` / `outline.py` |
| `ATG_BOARD_DEFAULT_LIMIT` | `25` | Default `limit` injected into unbounded `read_board` calls |
| `ATG_PREFIX_GUARD_CTX` | `80000` | Context threshold above which editing `GEMINI.md` / `hooks.json` asks first |
| `ATG_IDLE_GAP_SECONDS` | `300` | Idle gap (5m) before emitting a 0-token cache-TTL UI tip |

</details>
---

## Optional: Serena LSP MCP Integration

<details>
<summary><strong>Expand Serena LSP REPL Setup &amp; Verification Steps</strong></summary>

To enable 2-tool batched LSP queries (`initial_instructions` + `serena_repl`):
1. Merge `examples/mcp_config.serena.json` into `~/.gemini/config/mcp_config.json` (or `~/.gemini/antigravity/mcp_config.json`).
2. Run `python ~/.gemini/bin/atg.py serena --trust "/path/to/your/repos/**"` to enable `repl_only_mode: true` and disable the browser dashboard.
3. Verify with `python ~/.gemini/bin/atg.py test` — Section 4 runs a live Serena MCP handshake and batched query probe automatically.

</details>
---

## Verification & Test Suite

<details>
<summary><strong>Expand 50-Check Self-Contained Regression, Concurrency &amp; Replay Suite Breakdown</strong></summary>

Run `python ~/.gemini/bin/atg.py test` at any time. The suite is **100% self-contained** (uses synthetic 6,000-line Rust, 194 KB JSON, YAML, TOML, diff, and log fixtures) and verifies:

- **Section 1 (22 checks):** Fail-open handling, `.png`/`.webp`/`.pdf` full-res passthrough, 200/250-line and 16 KB byte caps, duplicate & sub-slice dedupe, single-line 44 KB spill guard, `invoke_subagent` budget injection, `read_board` limit, 256 KB tail scan, chunked transcript fallback, prefix-edit guard, 240k warning, post-`/compact` reset, idle TTL tip, and headless Serena auto-enable.
- **Section 2 (1 check):** 8-way parallel hook concurrency & latency stress test (`0` lock errors, `32.5ms` median).
- **Section 3 (11 checks):** `outline.py` (Python AST, 6,000-line Rust, JSON, YAML, TOML, unified diff `--json`, log errors), `token_report.py --json`, `run_bounded.py` (middle error preservation + exit code + 200x spam collapse), and `statusline.py`.
- **Section 4 (4 checks, auto-enabled when Serena is installed):** `agy mcp list`, live MCP handshake, `initial_instructions` session, and live `serena_repl` batched query.
- **Section 5 (Benchmark):** Live before-vs-after discovery comparison + 100-session transcript replay.

</details>
---

## Troubleshooting

<details>
<summary><strong>Expand Common Troubleshooting &amp; Rollback Tips</strong></summary>

- **Hooks not firing?** Run `python ~/.gemini/bin/atg.py doctor` to verify `hooks.json` syntax and script paths.
- **Need to read a huge minified line?** Pass `ByteOffset` (or `ContentOffset`) — Token Guard always passes offset reads through untouched. Or simply retry the read once.
- **Want to undo a background compaction?** Native `agy conversations compact --undo` works out of the box for any backup within the 7-day retention window.

</details>
---

## FAQ

<details>
<summary><strong>Does this reduce model intelligence, code accuracy, or image/screenshot quality?</strong></summary>
No. Source code is never summarized or paraphrased—the model reads exact verbatim slices after locating them via AST/LSP line ranges. All images, screenshots, PDFs, audio, and video bypass every hook completely untouched at full resolution.
</details>

<details>
<summary><strong>Does it require any third-party Python packages?</strong></summary>
No. Every script in <code>bin/</code> and <code>install.py</code> uses only the Python 3.10+ standard library.
</details>

<details>
<summary><strong>What happens if a hook script encounters a corrupt file or unexpected input?</strong></summary>
Every hook is strictly fail-open: any exception or malformed stdin returns <code>{"decision": "allow"}</code> (or <code>{}</code>) with exit code <code>0</code> so Antigravity is never blocked.
</details>

<details>
<summary><strong>Which Antigravity surfaces are supported?</strong></summary>
All four: Antigravity App (<code>antigravity</code>), CLI (<code>antigravity-cli</code>), IDE (<code>antigravity-ide</code>), and ACP (<code>antigravity-acp</code>), including newer rotated <code>chunks/transcript_full/*.jsonl</code> logs.
</details>

<details>
<summary><strong>Is there an AI-agent-friendly guide for coding agents using this repo?</strong></summary>
Yes — see <a href="AGENTS.md">AGENTS.md</a> and <a href="llms.txt">llms.txt</a>.
</details>

---

## Repository Structure

<details>
<summary><strong>Expand Complete Repository Directory Tree</strong></summary>

```text
antigravity-token-guard/
├── README.md                       # Full documentation, real benchmarks & architecture
├── AGENTS.md                       # Dedicated AI agent operational guide
├── llms.txt                        # LLM & AI-search index
├── LICENSE                         # MIT License
├── GEMINI.md                       # Global Antigravity token-efficiency ruleset
├── install.py                      # Cross-platform installer (backup, merge, doctor, test)
├── install.ps1                     # Windows PowerShell wrapper
├── install.sh                      # macOS / Linux shell wrapper
├── assets/
│   ├── banner.svg                  # Custom dark-mode hero banner
│   ├── benchmark-savings.svg       # Real measured before/after benchmark chart
│   ├── pipeline-architecture.svg   # 5-layer architecture + Vision bypass diagram
│   ├── tool-payload-breakdown.svg  # 30-day production tool payload breakdown chart
│   └── terminal.svg                # Animated atg CLI live session showcase
├── bin/
│   ├── atg.py                      # Unified CLI entrypoint
│   ├── token_guard.py              # PreInvocation + PreToolUse fail-open hook
│   ├── outline.py                  # Multi-language AST/schema/diff/log outliner
│   ├── run_bounded.py              # Bounded command runner + spam collapse + spill logs
│   ├── token_report.py             # Multi-surface daily & --by-tool token auditor
│   ├── idle_compact.py             # Silent background compactor + stale backup pruner
│   ├── statusline.py               # Live CLI HUD (ctx, cache%, quota%)
│   ├── configure_serena.py         # Cross-platform Serena REPL-only configurator
│   └── test_level2_suite.py        # 50-check regression, stress, LSP & replay suite
├── config/
│   └── hooks.json                  # Portable PreInvocation & PreToolUse hook config
└── examples/
    └── mcp_config.serena.json      # Example Serena MCP server config
```

</details>
