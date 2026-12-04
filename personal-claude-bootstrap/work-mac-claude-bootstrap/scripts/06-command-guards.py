#!/usr/bin/env python3
"""Step 6: block recursive force deletes and commits on protected branches."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

ap = c.parser(__doc__)
ap.add_argument("--install-missing", action="store_true")
args = c.start(ap)

c.step("command guards")
if not c.ensure_tool("git", "git", args.install_missing) and not c.DRY:
    sys.exit("git is required for this step.")

hook = os.path.join(args.claude_home, "hooks", "command-guards.py")
c.copy_asset(os.path.join(c.ASSETS, "hooks", "command-guards.py"), hook)

settings_path = os.path.join(args.claude_home, "settings.json")
settings = c.read_json(settings_path)
c.add_hook(settings, "PreToolUse", "Bash", 'python3 "{}"'.format(hook), 5)
c.save_json(settings_path, settings)

if not c.DRY:
    c.note("  self-test:")
    if subprocess.run([sys.executable, hook, "--self-test"]).returncode != 0:
        sys.exit("command-guards self-test failed")
c.note("Verify: in a scratch repo on main, a git commit is blocked; on a feature branch it is allowed.")
