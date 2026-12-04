#!/usr/bin/env python3
"""Step 10: the /afk skill and its guard hook (unattended work in auto mode, no pushes or publishes)."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

args = c.start(c.parser(__doc__))

c.step("/afk skill and away-guards hook")
hook = os.path.join(args.claude_home, "hooks", "away-guards.py")
c.copy_asset(os.path.join(c.ASSETS, "hooks", "away-guards.py"), hook)

# The hook is registered in the skill's own frontmatter, so it is active only after /afk runs.
skill = os.path.join(args.claude_home, "skills", "afk", "SKILL.md")
text = c.read_text(os.path.join(c.ASSETS, "afk", "SKILL.md")).replace("__AWAY_GUARDS__", hook)
if os.path.isfile(skill) and c.read_text(skill) == text:
    c.note("  unchanged: " + skill)
else:
    c.backup_file(skill)
    c.write_text(skill, text)
    if not c.DRY:
        c.ok("wrote " + skill)

if not c.DRY:
    c.note("  self-test:")
    if subprocess.run([sys.executable, hook, "--self-test"]).returncode != 0:
        sys.exit("away-guards self-test failed")
c.note("Needs step 1 (session-end) and step 6 (command guards).")
c.note("Verify: in a scratch repo, switch to auto mode (Shift+Tab), run /afk <small task>. It works on an afk/ branch")
c.note('and a git push is reported as "AFK: deferred". Start a new session afterwards; the hook stays on in that one.')
