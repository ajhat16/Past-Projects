#!/usr/bin/env python3
"""PreToolUse guard registered by the /afk skill for the rest of that session.

Blocks outward or hard-to-undo shell commands while the user is away: push, PR, release, publish and
history-discarding git. Writes under .claude are not guarded.

Exit code 2 plus a message on stderr is how a hook blocks a tool call. Any internal error allows the call.
A command that merely mentions a blocked command inside a quoted string is blocked too; that is deliberate.

Run `python3 away-guards.py --self-test` to check the rules without Claude.
"""
import json
import re
import sys

DEFER = "AFK: deferred ({}). Record the exact action in the deferred list and move on. Do not retry it in another form."

# git, then any global options (-C dir, -c k=v, --flag, --flag=value), then the subcommand
_GIT = r"\bgit(?:\.exe)?(?:\s+-[cC]\s+(?:\"[^\"]*\"|'[^']*'|\S+)|\s+--[\w-]+(?:=\S+)?)*\s+"

SHELL_RULES = [
    ("git push", re.compile(_GIT + r"push\b")),
    ("git reset --hard", re.compile(_GIT + r"reset\b.*--hard\b")),
    ("git clean -f", re.compile(_GIT + r"clean\b.*(?:\s-[a-zA-Z]*f|--force\b)")),
    ("git branch -D", re.compile(_GIT + r"branch\b.*(?:\s-[a-zA-Z]*D\b|--delete\b.*--force\b|--force\b.*--delete\b)")),
    ("git stash drop/clear", re.compile(_GIT + r"stash\s+(?:drop|clear)\b")),
    ("gh pr create/merge", re.compile(r"\bgh(?:\.exe)?\s+pr\s+(?:create|merge)\b")),
    ("gh release", re.compile(r"\bgh(?:\.exe)?\s+release\s+(?:create|delete|upload|edit)\b")),
    ("gh repo change", re.compile(r"\bgh(?:\.exe)?\s+repo\s+(?:create|delete|edit|rename|archive)\b")),
    ("package publish", re.compile(r"\b(?:npm|pnpm|yarn)(?:\.cmd)?\s+publish\b")),
    ("twine upload", re.compile(r"\btwine\s+upload\b")),
    ("docker push", re.compile(r"\bdocker\s+push\b")),
]


def _segments(cmd):
    return [s for s in re.split(r"[;&|\n]+", cmd) if s.strip()]


def shell_block(cmd):
    """Rule name if cmd should be deferred, else None."""
    for seg in _segments(cmd):
        for name, rx in SHELL_RULES:
            if rx.search(seg):
                return name
    return None


def check(data):
    if data.get("tool_name") not in ("Bash", "PowerShell"):
        return None
    reason = shell_block((data.get("tool_input") or {}).get("command", ""))
    return DEFER.format(reason) if reason else None


def _self_test():
    blocked = ["git push", "git push origin afk/x", "git -C repo push", "git -c a=b push -u origin x",
               "cd x && git push", "gh pr create --fill", "gh pr merge 3", "gh release create v1",
               "gh repo delete me/x", "npm publish", "pnpm publish", "twine upload dist/*", "docker push img",
               "git reset --hard HEAD~1", "git clean -fd", "git clean --force", "git branch -D old",
               "git stash drop", "git stash clear"]
    allowed = ["git status", "git log --grep push", "git commit -m 'push later'", "git switch -c afk/x",
               "git branch -d merged", "git stash", "git reset --soft HEAD~1", "gh pr view 3", "gh pr list",
               "npm test", "npm install", "docker build .", "Get-Content ~/.claude/settings.json",
               "cat CLAUDE.md", "python -m pytest", "python -I repo/.claude/skills/x/fetch.py 2>&1 | head",
               "mkdir -p ~/.claude/plans 2>/dev/null"]
    bad = [c for c in blocked if not shell_block(c)] + [c for c in allowed if shell_block(c)]
    bad += [t for t in ("Write", "Edit") if check({"tool_name": t, "tool_input": {"file_path": "/u/.claude/hooks/x"}})]
    if bad:
        print("self-test FAILED on:", bad)
        return 1
    print("self-test OK")
    return 0


def main():
    if "--self-test" in sys.argv:
        return _self_test()
    try:
        message = check(json.load(sys.stdin))
    except Exception:
        return 0
    if message:
        print(message, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
