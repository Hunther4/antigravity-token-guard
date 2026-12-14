"""Cross-platform installer & uninstaller for the Antigravity Token-Saving Pipeline (Windows, macOS, Linux).

Installs into `~/.gemini/` (or `$GEMINI_HOME`):
  - `GEMINI.md` (backs up existing file to `GEMINI.md.bak` if different)
  - `bin/{atg,token_guard,outline,run_bounded,token_report,idle_compact,configure_serena,test_level2_suite}.py`
  - `antigravity-cli/statusline.py`
  - Merges `token-guard` into `config/hooks.json` without clobbering user hooks
  - Optionally configures `antigravity-cli/settings.json` statusLine
  - Optionally tunes `~/.serena/serena_config.yml` (`--configure-serena`)
  - Optionally registers a silent background idle-compact schedule (`--schedule`)
  - Supports `--uninstall` to cleanly remove hooks, scripts, and restore `GEMINI.md.bak`
"""

import argparse
from datetime import datetime, timezone
import glob
import json
import os
import platform
import shutil
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))

BIN_SCRIPTS = (
    "atg.py",
    "token_guard.py",
    "outline.py",
    "run_bounded.py",
    "token_report.py",
    "idle_compact.py",
    "configure_serena.py",
    "test_level2_suite.py",
)


def _backup_path(dst: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{dst}.bak.{ts}"


def _portable_python_cmd() -> str:
    if os.name == "nt":
        return "python"
    if shutil.which("python3"):
        return "python3"
    if shutil.which("python"):
        return "python"
    return f'"{sys.executable}"'


def _copy_file(src: str, dst: str, backup: bool = False) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if backup and os.path.isfile(dst):
        try:
            with open(src, "rb") as f_src, open(dst, "rb") as f_dst:
                if f_src.read() != f_dst.read():
                    shutil.copy2(dst, _backup_path(dst))
        except OSError:
            pass
    shutil.copy2(src, dst)


def _localize_hook_commands(hook_group: dict, py_cmd: str) -> dict:
    """Replace leading `python ` in hook commands with the platform's runnable interpreter."""
    data = json.loads(json.dumps(hook_group))
    for entry in data.get("PreInvocation", []):
        if isinstance(entry, dict) and str(entry.get("command") or "").startswith("python "):
            entry["command"] = f"{py_cmd} " + entry["command"][len("python "):]
    for group in data.get("PreToolUse", []):
        if not isinstance(group, dict):
            continue
        for entry in group.get("hooks", []):
            if isinstance(entry, dict) and str(entry.get("command") or "").startswith("python "):
                entry["command"] = f"{py_cmd} " + entry["command"][len("python "):]
    return data


def _merge_hooks(hooks_src: str, hooks_dst: str) -> None:
    os.makedirs(os.path.dirname(hooks_dst), exist_ok=True)
    with open(hooks_src, "r", encoding="utf-8") as fh:
        new_hooks = json.load(fh)
    if os.path.isfile(hooks_dst):
        try:
            with open(hooks_dst, "r", encoding="utf-8") as fh:
                existing = json.load(fh)
            if not isinstance(existing, dict):
                existing = {}
        except Exception:
            shutil.copy2(hooks_dst, _backup_path(hooks_dst))
            existing = {}
    else:
        existing = {}
    py_cmd = _portable_python_cmd()
    existing["token-guard"] = _localize_hook_commands(new_hooks["token-guard"], py_cmd)
    with open(hooks_dst, "w", encoding="utf-8") as fh:
        json.dump(existing, fh, indent=2)
        fh.write("\n")


def _configure_statusline(gemini_root: str) -> None:
    settings_path = os.path.join(gemini_root, "antigravity-cli", "settings.json")
    os.makedirs(os.path.dirname(settings_path), exist_ok=True)
    data = {}
    if os.path.isfile(settings_path):
        try:
            with open(settings_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            shutil.copy2(settings_path, _backup_path(settings_path))

    default_root = os.path.abspath(os.path.join(os.path.expanduser("~"), ".gemini"))
    is_default = os.path.normcase(os.path.abspath(gemini_root)) == os.path.normcase(default_root)
    py_cmd = _portable_python_cmd()
    if is_default:
        if os.name == "nt":
            cmd = 'python "%USERPROFILE%\\.gemini\\antigravity-cli\\statusline.py"'
        else:
            cmd = f'{py_cmd} "$HOME/.gemini/antigravity-cli/statusline.py"'
    else:
        sl_path = os.path.join(os.path.abspath(gemini_root), "antigravity-cli", "statusline.py")
        cmd = f'{py_cmd} "{sl_path}"'

    data["statusLine"] = {
        "type": "command",
        "command": cmd,
        "enabled": True,
        "stack_with_default": True,
    }
    with open(settings_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")


def _install_schedule(gemini_root: str) -> None:
    script = os.path.join(gemini_root, "bin", "idle_compact.py")
    if os.name == "nt":
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        runner = pyw if os.path.isfile(pyw) else sys.executable
        cmd = [
            "schtasks", "/Create", "/F",
            "/SC", "MINUTE", "/MO", "15",
            "/TN", "AntigravityIdleCompact",
            "/TR", f'"{runner}" "{script}"',
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = proc.stdout.decode("utf-8", errors="replace").strip()
        print(f"Windows Scheduled Task setup (rc={proc.returncode}): {out}")
    else:
        py = shutil.which("python3") or sys.executable
        cron_line = f'*/15 * * * * "{py}" "{script}" >/dev/null 2>&1'
        print("Add this line to your crontab (`crontab -e`) for silent 15-minute idle compaction:")
        print(f"  {cron_line}")


def _uninstall(gemini_root: str) -> int:
    print(f"Uninstalling Antigravity Token Guard from {gemini_root}...")
    removed = 0

    for script in BIN_SCRIPTS:
        p = os.path.join(gemini_root, "bin", script)
        if os.path.isfile(p):
            os.remove(p)
            removed += 1

    sl_p = os.path.join(gemini_root, "antigravity-cli", "statusline.py")
    if os.path.isfile(sl_p):
        os.remove(sl_p)
        removed += 1

    hooks_p = os.path.join(gemini_root, "config", "hooks.json")
    if os.path.isfile(hooks_p):
        try:
            with open(hooks_p, "r", encoding="utf-8") as fh:
                existing = json.load(fh)
            if isinstance(existing, dict) and "token-guard" in existing:
                existing.pop("token-guard", None)
                with open(hooks_p, "w", encoding="utf-8") as fh:
                    json.dump(existing, fh, indent=2)
                    fh.write("\n")
                print("Removed token-guard entry from config/hooks.json (other hooks preserved).")
        except Exception as exc:
            print(f"Warning: could not update {hooks_p}: {exc}", file=sys.stderr)

    settings_p = os.path.join(gemini_root, "antigravity-cli", "settings.json")
    if os.path.isfile(settings_p):
        try:
            with open(settings_p, "r", encoding="utf-8") as fh:
                sdata = json.load(fh)
            if (
                isinstance(sdata, dict)
                and isinstance(sdata.get("statusLine"), dict)
                and "statusline.py" in str(sdata["statusLine"].get("command") or "")
            ):
                sdata.pop("statusLine", None)
                with open(settings_p, "w", encoding="utf-8") as fh:
                    json.dump(sdata, fh, indent=2)
                    fh.write("\n")
                print("Removed Token Guard statusLine from antigravity-cli/settings.json.")
        except Exception as exc:
            print(f"Warning: could not update {settings_p}: {exc}", file=sys.stderr)

    gem_md = os.path.join(gemini_root, "GEMINI.md")
    bak_candidates = sorted(
        glob.glob(gem_md + ".bak*"),
        key=lambda p: os.path.getmtime(p),
        reverse=True,
    )
    if bak_candidates:
        latest_bak = bak_candidates[0]
        shutil.move(latest_bak, gem_md)
        print(f"Restored previous GEMINI.md from {os.path.basename(latest_bak)}.")
    elif os.path.isfile(gem_md):
        os.remove(gem_md)
        removed += 1

    print(f"Uninstall complete ({removed} file(s) removed).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Install or uninstall the Antigravity Token-Saving Pipeline")
    parser.add_argument(
        "--target",
        default=os.environ.get("GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini"),
        help="Target .gemini directory (default: ~/.gemini or $GEMINI_HOME)",
    )
    parser.add_argument("--uninstall", action="store_true", help="Cleanly remove Token Guard from --target")
    parser.add_argument("--no-statusline", action="store_true", help="Skip updating antigravity-cli/settings.json")
    parser.add_argument("--configure-serena", action="store_true", help="Also tune ~/.serena/serena_config.yml")
    parser.add_argument("--schedule", action="store_true", help="Register silent 15-minute idle compaction schedule")
    parser.add_argument("--skip-tests", action="store_true", help="Skip running post-install doctor & verification suite")
    args = parser.parse_args()

    target = os.path.abspath(os.path.expanduser(args.target))
    if args.uninstall:
        return _uninstall(target)

    print(f"Installing Antigravity Token Guard into {target} ({platform.system()})...")

    _copy_file(os.path.join(REPO_ROOT, "GEMINI.md"), os.path.join(target, "GEMINI.md"), backup=True)
    for script in BIN_SCRIPTS:
        _copy_file(os.path.join(REPO_ROOT, "bin", script), os.path.join(target, "bin", script))
    _copy_file(
        os.path.join(REPO_ROOT, "bin", "statusline.py"),
        os.path.join(target, "antigravity-cli", "statusline.py"),
    )
    _merge_hooks(
        os.path.join(REPO_ROOT, "config", "hooks.json"),
        os.path.join(target, "config", "hooks.json"),
    )

    if not args.no_statusline:
        _configure_statusline(target)

    if args.configure_serena:
        cfg_script = os.path.join(target, "bin", "configure_serena.py")
        subprocess.run([sys.executable, cfg_script], check=False)

    if args.schedule:
        _install_schedule(target)

    print("Files installed and hooks merged cleanly.")

    if not args.skip_tests:
        atg = os.path.join(target, "bin", "atg.py")
        env = os.environ.copy()
        env["GEMINI_HOME"] = target
        rc_doc = subprocess.run([sys.executable, atg, "doctor"], env=env).returncode
        rc_tst = subprocess.run([sys.executable, atg, "test"], env=env).returncode
        if rc_doc != 0 or rc_tst != 0:
            print("Post-install verification reported issues.", file=sys.stderr)
            return 1

    print("\nInstallation complete! Run `python ~/.gemini/bin/atg.py report` to audit token usage.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
