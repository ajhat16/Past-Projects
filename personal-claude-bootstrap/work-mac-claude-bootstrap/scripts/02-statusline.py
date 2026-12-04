#!/usr/bin/env python3
"""Step 2: ccstatusline (repo, branch, changes, cwd / model, context bar / 5-hour and weekly limits)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

ap = c.parser(__doc__)
ap.add_argument("--config-root", help="default: ~/.config")
ap.add_argument("--version", default="2.2.34", help="pinned; a floating @latest would run new code on every refresh")
ap.add_argument("--install-missing", action="store_true")
args = c.start(ap)

config_root = os.path.abspath(os.path.expanduser(args.config_root or "~/.config"))
assets = os.path.join(c.ASSETS, "statusline")
cfg_dir = os.path.join(config_root, "ccstatusline")

c.step("ccstatusline " + args.version)
node_ok = c.ensure_tool("node", "node", args.install_missing)
git_ok = c.ensure_tool("git", "git", args.install_missing)
if not (node_ok and git_ok) and not c.DRY:
    sys.exit("node and git are required for this step.")

# sl-extra.js draws the context bar and the 5-hour / weekly usage limits.
extra_dest = os.path.join(cfg_dir, "sl-extra.js")
c.copy_asset(os.path.join(assets, "sl-extra.js"), extra_dest)

cfg = c.read_json(os.path.join(assets, "settings.json"))
for line in cfg["lines"]:
    for widget in line:
        if widget.get("type") == "custom-command":
            widget["commandPath"] = widget["commandPath"].replace("__SL_EXTRA__", "node " + extra_dest)
c.save_json(os.path.join(cfg_dir, "settings.json"), cfg)

settings_path = os.path.join(args.claude_home, "settings.json")
settings = c.read_json(settings_path)
settings["statusLine"] = {"type": "command", "command": "npx -y ccstatusline@" + args.version, "padding": 0}
c.save_json(settings_path, settings)

c.note("Verify: restart Claude Code. Three rows: repo, branch, changes, cwd / model and context bar / 5h and weekly usage.")
c.note("The limits row stays empty while Claude Code sends no rate-limit data (it does on a subscription, after the first reply).")
c.note("npx fetches ccstatusline from the npm registry on first use. Behind a company registry or proxy, check that it resolves.")
