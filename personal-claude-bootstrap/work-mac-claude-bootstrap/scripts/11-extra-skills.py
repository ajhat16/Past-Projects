#!/usr/bin/env python3
"""Step 11 (optional): extra skills. browser-bookmarks edits Brave, Chrome or Edge bookmarks with backups."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

args = c.start(c.parser(__doc__))

c.step("extra skills")
c.copy_tree(os.path.join(c.ASSETS, "extra-skills"), os.path.join(args.claude_home, "skills"))
c.note('Verify: ask Claude Code "list my Chrome bookmark profiles". It runs bookmarks.py profiles.')
