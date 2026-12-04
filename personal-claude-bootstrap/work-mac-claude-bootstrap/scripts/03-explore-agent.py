#!/usr/bin/env python3
"""Step 3: Explore agent pinned to the Haiku model (read-only searches cost less)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

args = c.start(c.parser(__doc__))

c.step("Explore agent on Haiku")
c.copy_asset(os.path.join(c.ASSETS, "agents", "explore.md"), os.path.join(args.claude_home, "agents", "explore.md"))
c.note("Verify: run /agents. Explore is listed with model haiku.")
