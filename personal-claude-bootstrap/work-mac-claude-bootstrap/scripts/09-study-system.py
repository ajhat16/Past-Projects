#!/usr/bin/env python3
"""Step 9: the study system (flashcard-creator skill, card list, reference material).

Open Claude Code inside the destination folder to use the project-level skill.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

ap = c.parser(__doc__)
ap.add_argument("--destination", help="default: ~/Documents/study-system")
args = c.start(ap)

dest = os.path.abspath(os.path.expanduser(args.destination or "~/Documents/study-system"))
src = os.path.join(c.ASSETS, "study-system")
# Your own data is never overwritten: these two files are copied only when they do not exist yet.
user_data = ("existing_cards.txt", "flashcards_output.txt")

c.step("study system -> " + dest)
c.copy_tree(src, dest, user_data)
for name in user_data:
    target = os.path.join(dest, name)
    if os.path.exists(target):
        c.note("  kept existing: " + target)
    elif os.path.isfile(os.path.join(src, name)):
        c.copy_asset(os.path.join(src, name), target)
    else:
        c.write_text(target, "")
        if not c.DRY:
            c.ok("created empty " + target)
c.note("Verify: cd into the folder, start Claude Code, and ask it to create flashcards from a short concept list.")
