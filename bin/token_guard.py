"""Level 2 deterministic PreInvocation + PreToolUse token-saving hook for Antigravity (App, IDE, CLI, ACP).

Automatic behaviors (100% quality-preserving, zero vision/binary interference, fail-open):
1. PreInvocation:
   - Zero tokens added on normal turns (outputs {}).
   - Progressive tail scan (256 KB -> up to 2 MB) with chunked transcript fallback prevents tail-miss blind spots.
   - Auto-resets crossed thresholds & read cache whenever context shrinks < 70% (after /compact).
   - At 100k and 160k context tokens (once per cycle): UI-only user_markdown tip (systemMessage="", 0 model tokens).
   - At 240k and 360k context tokens (once per cycle): concise systemMessage + UI warning.
   - Idle cache alert (>=80k context and >=5m idle, once per idle gap): UI-only /compact tip (0 model tokens).
   - Auto-enables read-only Serena LSP on fresh "file tools only / no commands" worker briefs.
2. PreToolUse:
   - invoke_subagent: appends concise-return reminder without changing model or effort.
   - read_file / view_file:
       * Skips media/binary/vision files completely (0 interference with Vision + LLM).
       * Caps unbounded reads (>250 lines) to 200 lines, and caps oversized bounded spans (>250 lines) to 250 lines.
       * Byte-caps dense files (JSON/logs/minified) to ~16 KB per read (minimum 1 full line).
       * Guards giant single-line files (>20 KB on one line) once with actionable guidance (immediate retry allowed).
       * Blocks accidental duplicate reads of unchanged exact OR strictly contained sub-slices within 15 steps
         (allows immediate retry so no capability is ever lost).
   - read_board: defaults omitted `limit` to 25 (when `seqs` is also omitted) to stop 45 KB board dumps.
   - write_file / edit_file / replace_file_content / multi_replace_file_content:
       * Asks before editing global `~/.gemini/GEMINI.md` or `~/.gemini/config/*` mid-thread on >=80k chats
         to prevent accidental 200k+ prompt-cache invalidation.
"""

from datetime import datetime, timezone
import glob
import json
import os
import re
import sys
import time

SOFT_UI_THRESHOLDS = (100_000, 160_000)
MODEL_THRESHOLDS = (240_000, 360_000)
ALL_THRESHOLDS = SOFT_UI_THRESHOLDS + MODEL_THRESHOLDS

IDLE_CACHE_THRESHOLD_TOKENS = int(os.environ.get("TOKEN_GUARD_IDLE_TOKENS", "80000"))
IDLE_CACHE_TTL_SECONDS = int(os.environ.get("TOKEN_GUARD_IDLE_TTL_SECONDS", "300"))

MAX_UNBOUNDED_FILE_LINES = int(os.environ.get("TOKEN_GUARD_MAX_UNBOUNDED_LINES", "250"))
UNBOUNDED_CAP_LINES = int(os.environ.get("TOKEN_GUARD_UNBOUNDED_CAP_LINES", "200"))
MAX_BOUNDED_SPAN_LINES = int(os.environ.get("TOKEN_GUARD_MAX_BOUNDED_SPAN", "250"))
MAX_READ_BYTES = int(os.environ.get("TOKEN_GUARD_MAX_READ_BYTES", "16384"))
MAX_SINGLE_LINE_BYTES = int(os.environ.get("TOKEN_GUARD_MAX_SINGLE_LINE_BYTES", "20480"))

READ_BOARD_DEFAULT_LIMIT = int(os.environ.get("TOKEN_GUARD_BOARD_LIMIT", "25"))
PREFIX_PROTECT_TOKENS = int(os.environ.get("TOKEN_GUARD_PREFIX_PROTECT_TOKENS", "80000"))
DUP_READ_STEP_WINDOW = int(os.environ.get("TOKEN_GUARD_DUP_WINDOW", "15"))
MAX_TRACKED_READS = 40

INITIAL_TAIL_BYTES = 262_144
MAX_TAIL_BYTES = 2_097_152

SKIP_MEDIA_BINARY_EXTS = frozenset({
    # Images & Vision inputs (never touch — always full-resolution passthrough)
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".svg", ".tif", ".tiff",
    ".avif", ".heic", ".heif", ".psd", ".ai", ".eps", ".raw", ".cr2", ".nef", ".dng",
    # Documents, Audio, Video
    ".pdf", ".mp4", ".mov", ".webm", ".avi", ".mkv", ".mp3", ".wav", ".flac", ".ogg",
    # 3D, Fonts, Archives, Executables, Databases, ML Weights
    ".glb", ".gltf", ".fbx", ".blend", ".obj", ".stl", ".woff", ".woff2", ".ttf", ".otf",
    ".zip", ".7z", ".rar", ".tar", ".gz", ".xz", ".bz2", ".zst",
    ".exe", ".dll", ".pyd", ".so", ".dylib", ".wasm", ".bin", ".pdb",
    ".sqlite", ".sqlite3", ".db", ".pb", ".parquet", ".arrow",
    ".npy", ".npz", ".pt", ".pth", ".onnx", ".safetensors", ".gguf",
})

GEMINI_ROOT = os.path.normcase(
    os.path.abspath(
        os.environ.get("GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini")
    )
)
GEMINI_CONFIG_DIR = os.path.normcase(os.path.join(GEMINI_ROOT, "config"))
GEMINI_GLOBAL_MD = os.path.normcase(os.path.join(GEMINI_ROOT, "GEMINI.md"))

STATE_PATH = os.environ.get(
    "TOKEN_GUARD_STATE",
    os.path.join(GEMINI_ROOT, "cache", "token_guard_state.json"),
)
CONCISE_SUBAGENT_NOTE = (
    "\n\n[Token-Save Rule]: Return only concise findings with exact file paths "
    "and line ranges; never dump raw file contents."
)
BRIEF_FILE_ONLY_RE = re.compile(
    r"(?i)(?:file\s+tools\s+only|only\s+file\s+read|no\s+(?:shell\s+)?commands|no\s+run_command)"
)
SERENA_HEADLESS_OVERRIDE_MSG = (
    "Token Guard: mcp(serena/*) is globally pre-approved in config.json and will NOT auto-deny "
    "in headless mode. Even when a brief says 'file tools only' or 'no commands', you may use "
    "initial_instructions + serena_repl (read-only s.lsp.* queries via facade s) alongside file "
    "tools instead of paginated read_file loops, while still strictly obeying no shell commands "
    "and all file-scope constraints."
)

SURFACE_DIRS = ("antigravity", "antigravity-cli", "antigravity-ide", "antigravity-acp")


def _resolve_transcript_candidates(transcript_path: str, conv_id: str = "") -> list[str]:
    """Return ordered existing transcript JSONL candidates, including chunked logs."""
    candidates: list[str] = []
    if transcript_path:
        log_dir = os.path.dirname(transcript_path)
        candidates.append(os.path.join(log_dir, "transcript_full.jsonl"))
        candidates.append(transcript_path)
        # Newer Antigravity builds also rotate logs into chunks/transcript_full/*.jsonl
        for chunk_sub in ("transcript_full", "transcript"):
            chunk_glob = os.path.join(log_dir, "chunks", chunk_sub, "*.jsonl")
            chunks = sorted(glob.glob(chunk_glob), reverse=True)
            if chunks:
                candidates.append(chunks[0])
    elif conv_id:
        # Fallback lookup by conversationId across surfaces when transcriptPath is omitted
        for surf in SURFACE_DIRS:
            log_dir = os.path.join(GEMINI_ROOT, surf, "brain", conv_id, ".system_generated", "logs")
            if os.path.isdir(log_dir):
                candidates.append(os.path.join(log_dir, "transcript_full.jsonl"))
                candidates.append(os.path.join(log_dir, "transcript.jsonl"))
                for chunk_sub in ("transcript_full", "transcript"):
                    chunks = sorted(glob.glob(os.path.join(log_dir, "chunks", chunk_sub, "*.jsonl")), reverse=True)
                    if chunks:
                        candidates.append(chunks[0])
                break

    seen: set[str] = set()
    existing: list[str] = []
    for p in candidates:
        if not p:
            continue
        norm = os.path.normcase(os.path.abspath(p))
        if norm in seen:
            continue
        seen.add(norm)
        if os.path.isfile(p) and os.path.getsize(p) > 0:
            existing.append(p)
    return existing


def _read_latest_context_tokens(transcript_path: str, conv_id: str = "") -> tuple[int, str, str]:
    targets = _resolve_transcript_candidates(transcript_path, conv_id=conv_id)
    for target in targets:
        try:
            with open(target, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                window = INITIAL_TAIL_BYTES
                while True:
                    start = max(0, size - window)
                    fh.seek(start)
                    chunk = fh.read(min(window, size - start)).decode("utf-8", errors="replace")
                    for line in reversed(chunk.splitlines()):
                        line = line.strip()
                        if not line or ("input_tokens" not in line and "cache_read_tokens" not in line):
                            continue
                        try:
                            entry = json.loads(line)
                        except Exception:
                            continue
                        if "input_tokens" in entry or "cache_read_tokens" in entry:
                            in_tok = int(entry.get("input_tokens") or 0)
                            cache_tok = int(entry.get("cache_read_tokens") or 0)
                            model = str(entry.get("model") or "")
                            created_at = str(entry.get("created_at") or "")
                            return in_tok + cache_tok, model, created_at
                    if start == 0 or window >= MAX_TAIL_BYTES:
                        break
                    window = min(window * 2, MAX_TAIL_BYTES)
        except OSError:
            continue
    return 0, "", ""


LOCK_PATH = STATE_PATH + ".lock"


class _state_lock:
    """Lightweight cross-platform advisory file lock with fail-open timeout."""

    def __init__(self, timeout_s: float = 0.25) -> None:
        self._timeout = timeout_s
        self._fh = None

    def __enter__(self):
        try:
            os.makedirs(os.path.dirname(LOCK_PATH), exist_ok=True)
            self._fh = open(LOCK_PATH, "a+b")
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


def _load_state() -> dict:
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(state: dict) -> None:
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    if len(state) > 200:
        keys = list(state.keys())[-100:]
        state = {k: state[k] for k in keys}
    tmp_path = f"{STATE_PATH}.{os.getpid()}.{time.time_ns()}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        for attempt in range(4):
            try:
                os.replace(tmp_path, STATE_PATH)
                return
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.015 * (attempt + 1))
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _parse_conv_state(raw) -> dict:
    if isinstance(raw, dict):
        reads = raw.get("seen_reads")
        return {
            "threshold": int(raw.get("threshold") or 0),
            "last_idle_ts": str(raw.get("last_idle_ts") or ""),
            "last_ctx": int(raw.get("last_ctx") or 0),
            "seen_reads": reads if isinstance(reads, dict) else {},
            "serena_brief_hint": bool(raw.get("serena_brief_hint", False)),
        }
    try:
        return {
            "threshold": int(raw or 0),
            "last_idle_ts": "",
            "last_ctx": 0,
            "seen_reads": {},
            "serena_brief_hint": False,
        }
    except Exception:
        return {
            "threshold": 0,
            "last_idle_ts": "",
            "last_ctx": 0,
            "seen_reads": {},
            "serena_brief_hint": False,
        }


def _idle_seconds(created_at: str) -> float:
    if not created_at:
        return 0.0
    try:
        dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return 0.0
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
    except Exception:
        return 0.0


def _format_duration(seconds: float) -> str:
    mins = max(1, int(seconds // 60))
    if mins < 60:
        return f"{mins}m"
    hours, rem = divmod(mins, 60)
    return f"{hours}h {rem}m" if rem else f"{hours}h"


def _handle_pre_invocation(payload: dict) -> dict:
    conv_id = str(payload.get("conversationId") or "")
    transcript_path = str(payload.get("transcriptPath") or "")
    model_hint = str(payload.get("modelName") or "")

    ctx_tokens, model_from_log, last_ts = _read_latest_context_tokens(transcript_path, conv_id=conv_id)
    if not conv_id:
        return {}

    state = _load_state()
    conv_state = _parse_conv_state(state.get(conv_id))
    dirty = False

    # Post-compaction reset: if context dropped significantly below last notified tier or last_ctx
    last_notified = conv_state["threshold"]
    prev_ctx = conv_state["last_ctx"]
    if ctx_tokens > 0 and (
        (last_notified > 0 and ctx_tokens < int(last_notified * 0.70))
        or (prev_ctx >= 60_000 and ctx_tokens < int(prev_ctx * 0.65))
    ):
        new_floor = 0
        for t in ALL_THRESHOLDS:
            if ctx_tokens >= t:
                new_floor = t
        conv_state["threshold"] = new_floor
        conv_state["seen_reads"] = {}
        last_notified = new_floor
        dirty = True

    if ctx_tokens > 0 and ctx_tokens != prev_ctx:
        conv_state["last_ctx"] = ctx_tokens
        dirty = True

    # Auto-enable read-only Serena LSP on fresh "file tools only / no commands" worker briefs
    last_input = str(payload.get("lastUserInput") or "")
    if (
        not conv_state["serena_brief_hint"]
        and ctx_tokens < 40_000
        and last_input
        and BRIEF_FILE_ONLY_RE.search(last_input)
    ):
        conv_state["serena_brief_hint"] = True
        state[conv_id] = conv_state
        _save_state(state)
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": SERENA_HEADLESS_OVERRIDE_MSG,
                    }
                }
            ]
        }

    if ctx_tokens < min(SOFT_UI_THRESHOLDS[0], IDLE_CACHE_THRESHOLD_TOKENS):
        if dirty:
            state[conv_id] = conv_state
            _save_state(state)
        return {}

    crossed = 0
    for t in ALL_THRESHOLDS:
        if ctx_tokens >= t and t > last_notified:
            crossed = t

    idle_secs = _idle_seconds(last_ts) if ctx_tokens >= IDLE_CACHE_THRESHOLD_TOKENS else 0.0
    idle_hit = (
        ctx_tokens >= IDLE_CACHE_THRESHOLD_TOKENS
        and idle_secs >= IDLE_CACHE_TTL_SECONDS
        and bool(last_ts)
        and last_ts != conv_state["last_idle_ts"]
    )

    if not crossed and not idle_hit:
        if dirty:
            state[conv_id] = conv_state
            _save_state(state)
        return {}

    if crossed:
        conv_state["threshold"] = crossed
    if idle_hit:
        conv_state["last_idle_ts"] = last_ts
    state[conv_id] = conv_state
    _save_state(state)

    model_label = model_from_log or model_hint or "current model"
    k_tokens = ctx_tokens // 1000
    idle_note = (
        f" (idle ~{_format_duration(idle_secs)}; prompt cache likely cold)"
        if idle_hit
        else ""
    )

    if not crossed:
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": "",
                        "metadata": {
                            "user_markdown": (
                                f"> [!TIP] **Token Guard:** Context is **~{k_tokens}k tokens** (`{model_label}`) "
                                f"and idle **~{_format_duration(idle_secs)}** (prompt cache likely expired). "
                                "Running `/compact` keeps this same conversation while shrinking the cold rebuild."
                            )
                        },
                    }
                }
            ]
        }

    if crossed < MODEL_THRESHOLDS[0]:
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": "",
                        "metadata": {
                            "user_markdown": (
                                f"> [!TIP] **Token Guard:** Context is **~{k_tokens}k tokens** (`{model_label}`){idle_note}. "
                                "Running `/compact` at your next milestone keeps replay costs low and responses fast."
                            )
                        },
                    }
                }
            ]
        }

    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": (
                        f"Token Guard: context is ~{k_tokens}k tokens ({model_label}). "
                        "Keep remaining steps minimal and suggest /compact or a concise HANDOFF.md "
                        "checkpoint once the current step finishes."
                    ),
                    "metadata": {
                        "user_markdown": (
                            f"> [!WARNING] **Token Guard:** Context reached **~{k_tokens}k tokens** "
                            f"(`{model_label}`){idle_note}. Run `/compact` to keep this chat lean or checkpoint to a fresh chat."
                        )
                    },
                }
            }
        ]
    }


def _inspect_slice(path: str, start_line: int, req_end: int | None, line_cap: int, max_bytes: int) -> tuple[int, bool, int, int]:
    """Scan [start_line .. end] and compute safe (capped_end_line, needs_cap, total_seen_lines, first_line_bytes).

    Never reads past start_line + max(req_span, MAX_UNBOUNDED_FILE_LINES) + 2 lines.
    """
    hard_scan_end = (
        max(req_end, start_line + line_cap)
        if req_end is not None
        else start_line + MAX_UNBOUNDED_FILE_LINES + 1
    )

    bytes_acc = 0
    byte_fit_end = start_line - 1
    byte_exceeded = False
    actual_last_line = 0
    first_line_bytes = 0

    with open(path, "rb") as fh:
        for idx, raw_line in enumerate(fh, 1):
            actual_last_line = idx
            if idx < start_line:
                continue
            if idx == start_line:
                first_line_bytes = len(raw_line)
            if idx <= (req_end if req_end is not None else start_line + line_cap - 1):
                if not byte_exceeded:
                    if bytes_acc + len(raw_line) <= max_bytes or idx == start_line:
                        bytes_acc += len(raw_line)
                        byte_fit_end = idx
                    else:
                        byte_exceeded = True
            if idx >= hard_scan_end:
                break

    if actual_last_line < start_line:
        return start_line, False, actual_last_line, 0

    # Determine line-based cap
    if req_end is None:
        remaining = actual_last_line - start_line + 1
        line_capped = remaining > MAX_UNBOUNDED_FILE_LINES
        target_end = (start_line + line_cap - 1) if line_capped else actual_last_line
    else:
        clamped_req = min(req_end, actual_last_line)
        span = clamped_req - start_line + 1
        line_capped = span > line_cap
        target_end = (start_line + line_cap - 1) if line_capped else clamped_req

    if byte_exceeded and byte_fit_end >= start_line and byte_fit_end < target_end:
        return byte_fit_end, True, actual_last_line, first_line_bytes

    return target_end, line_capped, actual_last_line, first_line_bytes


def _is_global_prefix_config(path: str) -> bool:
    if not path:
        return False
    norm = os.path.normcase(os.path.abspath(path))
    if norm == GEMINI_GLOBAL_MD:
        return True
    return norm.startswith(GEMINI_CONFIG_DIR + os.sep)


def _find_covering_read(seen: dict, norm_path: str, start_line: int, eff_end: int, mtime_ns: int, step_idx: int) -> tuple[str, dict] | None:
    """Find an exact or strictly-containing unchanged slice read recently."""
    exact_key = f"{norm_path}|{start_line}|{eff_end}"
    prev = seen.get(exact_key)
    if (
        isinstance(prev, dict)
        and prev.get("mtime_ns") == mtime_ns
        and 0 <= (step_idx - int(prev.get("step", -999))) <= DUP_READ_STEP_WINDOW
    ):
        return exact_key, prev

    prefix = f"{norm_path}|"
    for k, entry in seen.items():
        if not k.startswith(prefix) or not isinstance(entry, dict):
            continue
        if entry.get("mtime_ns") != mtime_ns:
            continue
        if not (0 <= (step_idx - int(entry.get("step", -999))) <= DUP_READ_STEP_WINDOW):
            continue
        parts = k[len(prefix):].split("|")
        if len(parts) != 2:
            continue
        try:
            prev_s, prev_e = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        if prev_s <= start_line and prev_e >= eff_end:
            return k, entry
    return None


def _handle_pre_tool_use(payload: dict) -> dict:
    tool_call = payload.get("toolCall") or {}
    name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return {"decision": "allow"}

    if name == "invoke_subagent":
        prompt = str(args.get("Prompt") or "")
        if prompt and "[Token-Save Rule]" not in prompt:
            return {
                "decision": "allow",
                "overwrite": {"Prompt": prompt + CONCISE_SUBAGENT_NOTE},
            }
        return {"decision": "allow"}

    if name == "read_board":
        if args.get("limit") is None and args.get("seqs") is None:
            return {
                "decision": "allow",
                "overwrite": {"limit": READ_BOARD_DEFAULT_LIMIT},
            }
        return {"decision": "allow"}

    if name in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content"):
        path = str(args.get("Path") or args.get("AbsolutePath") or args.get("TargetFile") or "")
        if _is_global_prefix_config(path):
            transcript_path = str(payload.get("transcriptPath") or "")
            conv_id = str(payload.get("conversationId") or "")
            ctx_tokens, _, _ = _read_latest_context_tokens(transcript_path, conv_id=conv_id)
            if ctx_tokens >= PREFIX_PROTECT_TOKENS:
                k_tok = ctx_tokens // 1000
                return {
                    "decision": "ask",
                    "reason": (
                        f"Token Guard: Editing global config ({os.path.basename(path)}) mid-thread "
                        f"at ~{k_tok}k context invalidates the prompt cache and triggers a full cold rebuild. "
                        "Approve if intentional, or make this edit in a fresh chat."
                    ),
                }
        return {"decision": "allow"}

    if name in ("read_file", "view_file"):
        path = str(args.get("Path") or args.get("AbsolutePath") or "")
        byte_offset = args.get("ByteOffset")
        content_offset = args.get("ContentOffset")
        if not path or byte_offset is not None or content_offset is not None or not os.path.isfile(path):
            return {"decision": "allow"}

        ext = os.path.splitext(path)[1].lower()
        if ext in SKIP_MEDIA_BINARY_EXTS:
            return {"decision": "allow"}

        start_val = args.get("StartLine")
        end_val = args.get("EndLine")
        try:
            start_line = max(1, int(start_val)) if start_val is not None else 1
        except (TypeError, ValueError):
            start_line = 1
        try:
            req_end = int(end_val) if end_val is not None else None
        except (TypeError, ValueError):
            req_end = None

        if req_end is not None and req_end < start_line:
            return {"decision": "allow"}

        line_cap = UNBOUNDED_CAP_LINES if req_end is None else MAX_BOUNDED_SPAN_LINES
        eff_end, needs_cap, _, first_line_bytes = _inspect_slice(path, start_line, req_end, line_cap, MAX_READ_BYTES)

        conv_id = str(payload.get("conversationId") or "")
        step_idx_raw = payload.get("stepIdx")
        if conv_id and isinstance(step_idx_raw, int):
            try:
                mtime_ns = os.stat(path).st_mtime_ns
            except OSError:
                mtime_ns = 0
            norm_path = os.path.normcase(os.path.abspath(path))
            state = _load_state()
            conv_state = _parse_conv_state(state.get(conv_id))
            seen = conv_state["seen_reads"]

            # Giant single-line file guard (minified JSON or spilled output.txt >20 KB on one line).
            # Denies once with guidance, allows immediate retry so no capability or data is ever lost.
            if first_line_bytes > MAX_SINGLE_LINE_BYTES:
                sl_key = f"single_line:{norm_path}|{start_line}"
                prev_sl = seen.get(sl_key)
                if not (
                    isinstance(prev_sl, dict)
                    and prev_sl.get("mtime_ns") == mtime_ns
                    and 0 <= (step_idx_raw - int(prev_sl.get("step", -999))) <= DUP_READ_STEP_WINDOW
                    and prev_sl.get("warned", False)
                ):
                    seen[sl_key] = {"mtime_ns": mtime_ns, "step": step_idx_raw, "warned": True}
                    conv_state["seen_reads"] = seen
                    state[conv_id] = conv_state
                    _save_state(state)
                    kb = first_line_bytes / 1024.0
                    return {
                        "decision": "deny",
                        "reason": (
                            f"Token Guard: Line {start_line} of {os.path.basename(path)} is a single {kb:.1f} KB line "
                            "(minified file or spilled tool output). Slice/filter it via serena_repl or Python, "
                            "pass ByteOffset, or retry once if you genuinely need the full raw line."
                        ),
                    }
                seen.pop(sl_key, None)

            # Duplicate unchanged slice (exact or strictly contained sub-slice) detection within recent steps
            read_key = f"{norm_path}|{start_line}|{eff_end}"
            match = _find_covering_read(seen, norm_path, start_line, eff_end, mtime_ns, step_idx_raw)
            if match is not None:
                matched_key, prev = match
                if not prev.get("warned", False):
                    prev["warned"] = True
                    seen[matched_key] = prev
                    conv_state["seen_reads"] = seen
                    state[conv_id] = conv_state
                    _save_state(state)
                    return {
                        "decision": "deny",
                        "reason": (
                            f"Token Guard: Unchanged lines {start_line}-{eff_end} of "
                            f"{os.path.basename(path)} were just read recently and are already in active context. "
                            "Reuse them, read a different range, or retry once if you genuinely need them again."
                        ),
                    }

            seen[read_key] = {"mtime_ns": mtime_ns, "step": step_idx_raw, "warned": False}
            if len(seen) > MAX_TRACKED_READS:
                sorted_keys = sorted(seen.keys(), key=lambda k: int((seen[k] or {}).get("step", 0)))
                for old_k in sorted_keys[:-MAX_TRACKED_READS]:
                    seen.pop(old_k, None)
            conv_state["seen_reads"] = seen
            state[conv_id] = conv_state
            _save_state(state)

        if needs_cap:
            overwrite = {"EndLine": eff_end}
            if start_val is None:
                overwrite["StartLine"] = 1
            return {"decision": "allow", "overwrite": overwrite}

        return {"decision": "allow"}

    return {"decision": "allow"}


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        print("{}")
        return 0

    try:
        event = str(payload.get("hookEventName") or "")
        with _state_lock():
            if event == "PreToolUse":
                result = _handle_pre_tool_use(payload)
            else:
                result = _handle_pre_invocation(payload)
        print(json.dumps(result))
    except Exception:
        # Fail-open: never block or crash Antigravity
        if isinstance(payload, dict) and payload.get("hookEventName") == "PreToolUse":
            print('{"decision": "allow"}')
        else:
            print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
