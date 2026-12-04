#!/usr/bin/env python3
"""Step 7: Obsidian vault plus the vault-mcp server (schema enforced on every write)."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

ap = c.parser(__doc__)
ap.add_argument("--vault-root", help="default: ~/Documents/Vault")
ap.add_argument("--install-missing", action="store_true")
ap.add_argument("--skip-obsidian", action="store_true")
ap.add_argument("--skip-mcp-registration", action="store_true", help="used by tests that target a throwaway --claude-home")
ap.add_argument("--skip-packages", action="store_true", help="skip the venv, pip install and the pytest run (same use)")
args = c.start(ap)

vault_root = os.path.abspath(os.path.expanduser(args.vault_root or "~/Documents/Vault"))
assets = os.path.join(c.ASSETS, "vault-mcp")
mcp_home = os.path.join(args.claude_home, "vault-mcp")
# The server and its hooks run from their own venv: Homebrew's Python refuses pip installs outside one.
venv = os.path.join(mcp_home, ".venv")
venv_py = os.path.join(venv, "bin", "python")


def modern_python():
    """A Python 3.10+ interpreter (the mcp package needs it), or None. The Command Line Tools ship 3.9."""
    names = ["python3", "python3.13", "python3.12", "python3.11", "python3.10", "python3.14"]
    for path in [sys.executable] + [c.which(n) for n in names if c.have(n)]:
        try:
            probe = subprocess.run([path, "-c", "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"],
                                   capture_output=True)
        except OSError:
            continue
        if probe.returncode == 0:
            return path
    return None


c.step("prerequisites")
py = modern_python()
if not py and args.install_missing:
    c.brew_install("python@3.13")
    py = modern_python()
if py:
    c.ok("Python 3.10+ found: " + py)
elif not args.install_missing:
    c.warn("Python 3.10 or newer is missing. Re-run with --install-missing to run: brew install python@3.13")
if not py and not c.DRY and not args.skip_packages:
    sys.exit("Python 3.10 or newer is required for this step.")
if not args.skip_obsidian:
    if c.app_installed("Obsidian"):
        c.ok("Obsidian found")
    elif args.install_missing:
        c.brew_install("obsidian", cask=True)
    else:
        c.warn("Obsidian is missing. Re-run with --install-missing to run: brew install --cask obsidian")

c.step("vault-mcp files")
for part in ("src", "hooks", "tests"):
    c.copy_tree(os.path.join(assets, part), os.path.join(mcp_home, part))
c.copy_asset(os.path.join(assets, "requirements.txt"), os.path.join(mcp_home, "requirements.txt"))

config_path = os.path.join(mcp_home, "config.json")
if os.path.isfile(config_path):
    c.note("  kept existing config: " + config_path)
else:
    cfg = c.read_json(os.path.join(assets, "config.json"))
    cfg["vault_root"] = vault_root
    c.save_json(config_path, cfg)

if c.DRY and not args.skip_packages:
    c.plan("create the venv {} and pip install -r requirements.txt into it".format(venv))
elif not args.skip_packages:
    c.step("python packages")
    if not os.path.isfile(venv_py) and c.run([py, "-m", "venv", venv]) != 0:
        sys.exit("could not create the venv " + venv)
    if c.run([venv_py, "-m", "pip", "install", "-q", "-r", os.path.join(mcp_home, "requirements.txt")]) != 0:
        sys.exit("pip install failed")

c.step("vault folder " + vault_root)
for d in ("sessions", "projects", "guides", "reference", "research", "inbox"):
    c.ensure_dir(os.path.join(vault_root, d))
obs = os.path.join(vault_root, ".obsidian")
if not os.path.exists(obs):
    c.copy_asset(os.path.join(assets, "obsidian", "app.json"), os.path.join(obs, "app.json"))
    c.copy_asset(os.path.join(assets, "obsidian", "core-plugins.json"), os.path.join(obs, "core-plugins.json"))
if not os.path.exists(os.path.join(vault_root, "CLAUDE.md")):
    c.copy_asset(os.path.join(assets, "vault-CLAUDE.md"), os.path.join(vault_root, "CLAUDE.md"))

c.step("hooks (second layer for direct file writes)")
settings_path = os.path.join(args.claude_home, "settings.json")
settings = c.read_json(settings_path)
hook = '"{}" "{}" '.format(venv_py, os.path.join(mcp_home, "hooks", "vault_hook.py"))
stamp_match = "mcp__vault-mcp__write_note|mcp__vault-mcp__set_frontmatter_field"
check_match = stamp_match + "|mcp__vault-mcp__replace_section|mcp__vault-mcp__append_to_note"
c.add_hook(settings, "PreToolUse", "Write", hook + "guard", 5)
c.add_hook(settings, "PostToolUse", stamp_match, hook + "stamp", 5)
c.add_hook(settings, "PostToolUse", check_match, hook + "validate", 10)
c.save_json(settings_path, settings)

if not args.skip_mcp_registration:
    c.step("register the MCP server")
    claude = c.which("claude")
    if not claude:
        c.warn("claude not on PATH; register by hand")
    elif c.DRY:
        c.plan("claude mcp add --scope user vault-mcp -- <venv python> <server.py>")
    elif "vault-mcp" in c.output([claude, "mcp", "list"]):
        c.ok("vault-mcp already registered")
    else:
        c.run([claude, "mcp", "add", "--scope", "user", "vault-mcp", "--", venv_py, os.path.join(mcp_home, "src", "server.py")])

if not c.DRY and not args.skip_packages:
    c.step("tests")
    if c.run([venv_py, "-m", "pytest", os.path.join(mcp_home, "tests"), "-q", "-p", "no:cacheprovider"]) != 0:
        sys.exit("vault-mcp tests failed")
c.note("Verify: restart Claude Code, then ask it to write a note with type: banana. It is rejected with the reason.")
c.note("Open the vault in Obsidian: " + vault_root)
c.note("Edit schema.domains in ~/.claude/vault-mcp/config.json to add your own domains.")
