#!/usr/bin/env python3
"""Step 5: global CLAUDE.md, the analytical output style and a Ctrl+Enter newline binding."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

args = c.start(c.parser(__doc__))
home = args.claude_home

c.step("global CLAUDE.md")
claude_md = os.path.join(home, "CLAUDE.md")
if os.path.exists(claude_md):
    # Never overwrite an existing CLAUDE.md: leave the new one beside it to merge by hand.
    c.copy_asset(os.path.join(c.ASSETS, "claude", "CLAUDE.md"), os.path.join(home, "CLAUDE.generic.md"))
    c.warn("CLAUDE.md already exists and was kept. The generic version is CLAUDE.generic.md; merge it by hand.")
else:
    c.copy_asset(os.path.join(c.ASSETS, "claude", "CLAUDE.md"), claude_md)

c.step("output style: analytical")
c.copy_asset(os.path.join(c.ASSETS, "output-styles", "analytical.md"), os.path.join(home, "output-styles", "analytical.md"))
settings_path = os.path.join(home, "settings.json")
settings = c.read_json(settings_path)
settings["outputStyle"] = "analytical"
c.save_json(settings_path, settings)

c.step("keybinding: Ctrl+Enter inserts a newline")
kb = os.path.join(home, "keybindings.json")
if os.path.exists(kb):
    c.warn("kept existing " + kb + "; add the Ctrl+Enter binding from assets/claude/keybindings.json by hand")
else:
    c.copy_asset(os.path.join(c.ASSETS, "claude", "keybindings.json"), kb)

c.note("Verify: start a new session. Replies are terse and diagnosis-first. Ctrl+Enter starts a new line.")
c.note("Unverified: whether this Mac's terminal passes Ctrl+Enter through. If it does not, run /terminal-setup.")
