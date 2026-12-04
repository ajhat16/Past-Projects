"""Shared helpers for the step scripts. Runs on Python 3.9, the python3 of the Xcode Command Line Tools.

Every writer honors --dry-run through the module-level DRY flag, which start() sets.
"""
import argparse
import filecmp
import json
import os
import shutil
import subprocess
import sys

DRY = False
BUNDLE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ASSETS = os.path.join(BUNDLE, "assets")
BREW_DIRS = ["/opt/homebrew/bin", "/usr/local/bin"]


def parser(description):
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--dry-run", action="store_true", help="show what would change, write nothing")
    ap.add_argument("--claude-home", help="default: ~/.claude")
    return ap


def start(ap):
    global DRY
    args = ap.parse_args()
    DRY = args.dry_run
    args.claude_home = os.path.abspath(os.path.expanduser(args.claude_home or "~/.claude"))
    return args


def _say(text, color):
    print("\033[{}m{}\033[0m".format(color, text) if sys.stdout.isatty() else text, flush=True)


def step(msg): _say("[step] " + msg, "36")
def ok(msg): _say("  ok: " + msg, "32")
def warn(msg): _say("  warn: " + msg, "33")
def plan(msg): _say("  dry-run: " + msg, "90")
def note(msg): print(msg, flush=True)


# ---- files -------------------------------------------------------------------------------------

def ensure_dir(path):
    if os.path.isdir(path):
        return
    if DRY:
        plan("create folder " + path)
        return
    os.makedirs(path)


def read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_text(path, text):
    if DRY:
        plan("write " + path)
        return
    ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def backup_file(path):
    if not os.path.isfile(path):
        return
    n = 1
    while os.path.exists("{}.bak-{}".format(path, n)):
        n += 1
    dest = "{}.bak-{}".format(path, n)
    if DRY:
        plan("back up {} -> {}".format(path, dest))
        return
    shutil.copy2(path, dest)


def copy_asset(source, dest):
    if os.path.isfile(dest):
        if filecmp.cmp(source, dest, shallow=False):
            note("  unchanged: " + dest)
            return
        backup_file(dest)
    if DRY:
        plan("copy {} -> {}".format(source, dest))
        return
    ensure_dir(os.path.dirname(dest))
    shutil.copyfile(source, dest)
    ok("wrote " + dest)


def copy_tree(source_dir, dest_dir, exclude_names=()):
    for folder, dirs, files in os.walk(source_dir):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".pytest_cache"))
        for name in sorted(files):
            if name.endswith(".pyc") or name == ".DS_Store" or name in exclude_names:
                continue
            src = os.path.join(folder, name)
            copy_asset(src, os.path.join(dest_dir, os.path.relpath(src, source_dir)))


# ---- JSON (settings files) ---------------------------------------------------------------------

def read_json(path):
    if not os.path.isfile(path):
        return {}
    raw = read_text(path)
    return json.loads(raw) if raw.strip() else {}


def _json_text(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def save_json(path, obj):
    """Write obj unless the file already holds the same data. Returns True when it changed."""
    text = _json_text(obj)
    if os.path.isfile(path):
        if _json_text(read_json(path)) == text:
            note("  unchanged: " + path)
            return False
        backup_file(path)
    write_text(path, text)
    if not DRY:
        ok("wrote " + path)
    return True


def add_hook(settings, event, matcher, command, timeout):
    """Add a command hook to settings.hooks.<event> unless the same command is already registered."""
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        hooks = settings["hooks"] = {}
    entries = hooks.get(event)
    if not isinstance(entries, list):
        entries = hooks[event] = []
    for entry in entries:
        for h in (entry.get("hooks") or []) if isinstance(entry, dict) else []:
            if h.get("command") == command:
                note("  hook already present: " + command)
                return
    entries.append({"matcher": matcher, "hooks": [{"type": "command", "command": command, "timeout": timeout}]})


# ---- tools -------------------------------------------------------------------------------------

def which(tool):
    return shutil.which(tool) or next((os.path.join(d, tool) for d in BREW_DIRS if os.path.isfile(os.path.join(d, tool))), None)


def command_line_tools():
    try:
        return subprocess.run(["xcode-select", "-p"], capture_output=True).returncode == 0
    except OSError:
        return False


def have(tool):
    path = which(tool)
    if not path:
        return False
    # /usr/bin/git and /usr/bin/python3 are stubs that open an install dialog until the Command Line Tools exist.
    if os.path.dirname(path) == "/usr/bin" and tool in ("git", "python3"):
        return command_line_tools()
    return True


def run(cmd):
    """Run a command with its output on the console. Returns the exit code."""
    return subprocess.run(cmd).returncode


def output(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
    except OSError:
        return ""
    return (p.stdout or "") + (p.stderr or "")


def brew_install(package, cask=False):
    """Install through Homebrew. Returns True when brew ran and succeeded."""
    cmd = ["brew", "install"] + (["--cask"] if cask else []) + [package]
    if DRY:
        plan(" ".join(cmd))
        return False
    brew = which("brew")
    if not brew:
        warn("Homebrew is not available. Install {} by hand or through the company software portal.".format(package))
        return False
    done = run([brew] + cmd[1:]) == 0
    for d in BREW_DIRS:   # a tool installed just now is not on this process's PATH yet
        if os.path.isdir(d) and d not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + d
    return done


def ensure_tool(tool, package, install):
    """True when the tool is usable afterwards. Installs through Homebrew only when --install-missing was given."""
    if have(tool):
        ok(tool + " found")
        return True
    if not install:
        warn("{} is missing. Re-run with --install-missing to run: brew install {}".format(tool, package))
        return False
    brew_install(package)
    if have(tool):
        ok(tool + " installed")
        return True
    if not DRY:
        warn(tool + " still not found after install; open a new terminal and re-run this step")
    return False


def app_installed(name):
    return any(os.path.isdir(os.path.join(d, name + ".app")) for d in ("/Applications", os.path.expanduser("~/Applications")))
