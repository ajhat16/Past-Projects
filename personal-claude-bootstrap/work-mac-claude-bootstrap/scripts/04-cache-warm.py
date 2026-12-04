#!/usr/bin/env python3
"""Step 4: install the warm-cache mod (idle cache warming plus a resume note at the cap)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

ap = c.parser(__doc__)
ap.add_argument("--skip-install", action="store_true",
                help="copy the files but do not register or install the plugin (used by tests)")
args = c.start(ap)

mod_dest = os.path.join(args.claude_home, "mods", "warm-cache")

c.step("warm-cache mod")
c.copy_tree(os.path.join(c.ASSETS, "mod", "warm-cache"), mod_dest)

# Idle compaction fires at about 54 minutes on a large conversation, the same slot as the first warm-up.
settings_path = os.path.join(args.claude_home, "settings.json")
settings = c.read_json(settings_path)
settings["idleCompaction"] = False
c.save_json(settings_path, settings)

claude = c.which("claude")
if not claude:
    c.warn("claude is not on PATH; install the mod by hand (see README.md in the mod folder)")
    sys.exit(0)
c.note("  claude version: " + (c.output([claude, "--version"]).strip().splitlines() or [""])[0])

if args.skip_install:
    c.note("  skipped plugin install (--skip-install)")
    sys.exit(0)
if c.DRY:
    c.plan("claude plugin marketplace add " + mod_dest)
    c.plan("claude plugin install warm-cache@local-mods")
    sys.exit(0)

if "local-mods" in c.output([claude, "plugin", "marketplace", "list"]):
    c.ok("marketplace local-mods already added")
else:
    c.run([claude, "plugin", "marketplace", "add", mod_dest])

if "warm-cache" in c.output([claude, "plugin", "list"]):
    c.ok("warm-cache already installed")
else:
    c.run([claude, "plugin", "install", "warm-cache@local-mods"])

c.note("")
c.note("Verify, in a real session after a restart:")
c.note('  1. A row above the prompt shows "cache [#######---] 41m" once you have sent a prompt. /warm-cache prints it as text.')
c.note("  2. After a real idle stretch (54 minutes on a 1 hour cache) one warm-up fires. Its usage shows cache_read_input_tokens")
c.note("     close to the prompt size and the transcript gains no entry.")
c.note("These two checks need a live session; the mod tests cannot prove them. Report the result to the owner.")
c.note("Warm-ups are unattended API calls billed to the work account. Turn them off with cache_warming = false under pluginConfigs.")
