#!/usr/bin/env python3
"""Step 1: session-end and plan skills. No dependencies."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

args = c.start(c.parser(__doc__))

c.step("session-end and plan skills")
c.copy_tree(os.path.join(c.ASSETS, "skills"), os.path.join(args.claude_home, "skills"))
c.ensure_dir(os.path.join(args.claude_home, "plans"))
c.ensure_dir(os.path.join(args.claude_home, "session-logs"))
c.note("Verify: in a scratch folder run /session-end. A log file appears and a resume block prints.")
