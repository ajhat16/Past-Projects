#!/usr/bin/env python
"""PreToolUse guard for the Bash and PowerShell tools.

Blocks two things:
  1. recursive force deletes (rm -rf and its PowerShell, cmd equivalents)
  2. git commit while the target repo is on main, master, develop or development

Exit code 2 plus a message on stderr is how a hook blocks a tool call. Any internal error allows the call.
A command that merely mentions rm -rf inside a quoted string is blocked too; that is deliberate.

A repo listed in EXEMPT_REPOS can be let off either rule. Off the delete rule, a recursive force
delete run from inside that repo is allowed when every path it names lies inside the repo (never
the repo itself or its .git) or inside the temp folder (never the temp folder itself). A path that
cannot be worked out for certain -- a wildcard, a variable that is not set, a command substitution,
a relative path after a cd, paths handed in by xargs or find -exec -- is still blocked.

Run `python command-guards.py --self-test` to check the rules without Claude.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile

PROTECTED = {"main", "master", "develop", "development"}
# Repos (top-level paths) and the rules each is let off: "commit" allows direct commits to a
# protected branch, "delete" allows recursive force deletes inside the repo and the temp folder.
EXEMPT_REPOS = {}  # e.g. {r"D:\code\my-repo": {"commit", "delete"}}

BLOCK_DELETE = "BLOCKED: recursive force delete. Confirm the exact path with the user first."


def _norm(path):
    return os.path.normcase(os.path.normpath(path))

_PS_RECURSE = re.compile(r"^-r(e(c(u(r(s(e)?)?)?)?)?)?$", re.IGNORECASE)
_PS_FORCE = re.compile(r"^-fo(r(c(e)?)?)?$", re.IGNORECASE)


def recursive_force_delete(cmd):
    return bool(force_delete_segments(cmd))


def force_delete_segments(cmd):
    """The parts of cmd (split at ; & | and newlines) that are recursive force deletes."""
    return [raw for raw in re.split(r"[;&|\n]+", cmd) if raw.strip() and _is_force_delete(raw.split())]


def _is_force_delete(tokens):
    for i, tok in enumerate(tokens):
        name = re.split(r"[\\/]", tok)[-1].lower()
        rest = tokens[i + 1:]
        flags = [t for t in rest if t.startswith("-") or t.startswith("/")]
        if name in ("rm", "rm.exe"):
            short = "".join(f[1:] for f in flags if f.startswith("-") and not f.startswith("--"))
            recursive = "r" in short.lower() or "--recursive" in flags
            force = "f" in short or "--force" in flags
            # PowerShell aliases rm to Remove-Item: -Recurse and -Force
            if not (recursive and force):
                recursive = recursive or any(_PS_RECURSE.match(f) for f in flags)
                force = force or any(_PS_FORCE.match(f) for f in flags)
            if recursive and force:
                return True
        elif name in ("remove-item", "ri", "del", "erase"):
            if any(_PS_RECURSE.match(f) for f in flags) and any(_PS_FORCE.match(f) for f in flags):
                return True
        elif name in ("rmdir", "rd"):
            low = [f.lower() for f in flags]
            if "/s" in low and "/q" in low:
                return True
    return False


_DELETERS = {"rm", "rm.exe", "remove-item", "ri", "del", "erase", "rmdir", "rd"}
_CHANGES_DIR = re.compile(r"(^|[;&|\n(]\s*)(cd|chdir|pushd|set-location|sl|push-location)\b", re.IGNORECASE)
_UNSURE = re.compile(r"[$`*?\[\]{}<>,\0]")


def _unquote(tok):
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'":
        return tok[1:-1]
    return tok


def _expand(tok):
    """A path as the shell would read it, or None when that is not certain."""
    tok = re.sub(r"\$env:(\w+)", lambda m: os.environ.get(m.group(1), "\0"), tok, flags=re.IGNORECASE)
    tok = re.sub(r"\$\{(\w+)\}|\$(\w+)|%(\w+)%", lambda m: os.environ.get(next(g for g in m.groups() if g), "\0"), tok)
    if _UNSURE.search(tok):
        return None
    if tok.startswith("~"):
        tok = os.path.expanduser(tok)
    if tok == "/tmp" or tok.startswith("/tmp/"):
        tok = tempfile.gettempdir() + tok[4:]
    m = re.match(r"^/([a-zA-Z])(/.*)?$", tok)  # Git Bash: /c/Users -> C:/Users
    if m:
        tok = m.group(1) + ":" + (m.group(2) or "/")
    return tok


def _inside(path, root):
    return path != root and path.startswith(root.rstrip(os.sep) + os.sep)


def _delete_allowed(raw, cwd, cmd, repo):
    """True when every path this delete names lies inside the repo or the temp folder."""
    try:
        lexer = shlex.shlex(raw, posix=False)
        lexer.whitespace_split = True
        tokens = [_unquote(t) for t in lexer]
    except ValueError:
        return False
    if not tokens or re.split(r"[\\/]", tokens[0])[-1].lower() not in _DELETERS:
        return False  # the delete is handed to another command (xargs, find, sudo)
    cmd_style = tokens[0].lower() in ("rmdir", "rd")
    relative_ok = not _CHANGES_DIR.search(cmd)
    temp = _norm(os.path.realpath(tempfile.gettempdir()))
    targets = [t for t in tokens[1:] if not (t.startswith("-") or (cmd_style and re.match(r"^/[a-zA-Z]$", t)))]
    if not targets:
        return False
    for tok in targets:
        path = _expand(tok)
        if path is None:
            return False
        if re.match(r"^[a-zA-Z]:[\\/]", path):
            full = path
        elif re.match(r"^[a-zA-Z]:|^[\\/]", path) or not relative_ok:
            return False
        else:
            full = os.path.join(cwd, path)
        real = _norm(os.path.realpath(full))
        # Never the repo itself, anything holding it, or its history, wherever it lives.
        if real == repo or _inside(repo, real) or real == _norm(os.path.join(repo, ".git")) or _inside(real, _norm(os.path.join(repo, ".git"))):
            return False
        if not (_inside(real, repo) or _inside(real, temp)):
            return False
    return True


def _repo_top(path):
    try:
        top = subprocess.run(["git", "-C", path, "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=3)
        return _norm(top.stdout.strip()) if top.returncode == 0 and top.stdout.strip() else None
    except Exception:
        return None


def _exempt(top, rule):
    return top is not None and any(_norm(p) == top and rule in rules for p, rules in EXEMPT_REPOS.items())


def _commit_target_dir(cmd, cwd):
    m = re.search(r"\bgit\s+(?:-\w+\s+\S+\s+)*?-C\s+(?:\"([^\"]+)\"|'([^']+)'|(\S+))", cmd)
    if m:
        return next(g for g in m.groups() if g)
    m = re.search(r"\bcd\s+(?:\"([^\"]+)\"|'([^']+)'|([^\s&;]+))\s*(?:&&|;)", cmd)
    if m:
        return next(g for g in m.groups() if g)
    return cwd or "."


def commit_branch(cmd, cwd):
    """Branch name if cmd contains a git commit in a non-exempt repo, else None."""
    if not re.search(r"\bgit\b[^;&|\n]*\bcommit\b", cmd):
        return None
    target = _commit_target_dir(cmd, cwd)
    try:
        if _exempt(_repo_top(target), "commit"):
            return None
        out = subprocess.run(["git", "-C", target, "branch", "--show-current"],
                             capture_output=True, text=True, timeout=3)
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:
        return None


def check(cmd, cwd):
    """Return a block message, or None to allow."""
    deletes = force_delete_segments(cmd)
    if deletes:
        repo = _repo_top(cwd or ".")
        if not (_exempt(repo, "delete") and all(_delete_allowed(d, cwd or ".", cmd, repo) for d in deletes)):
            return BLOCK_DELETE
    branch = commit_branch(cmd, cwd)
    if branch in PROTECTED:
        return "BLOCKED: direct commit to protected branch '{}'. Create a feature branch first.".format(branch)
    return None


def _self_test():
    blocked = ["rm -rf /tmp/x", "rm -fr x", "rm -r -f x", "rm --recursive --force x", "ls && rm -rf build",
               "Remove-Item -Recurse -Force C:\\x", "Remove-Item C:\\x -r -fo", "rmdir /s /q C:\\x",
               "rm -Recurse -Force x"]
    allowed = ["rm file.txt", "rm -f file.txt", "rm -r emptydir", "Remove-Item x.txt", "Remove-Item x -Recurse",
               "echo form", "git status"]
    bad = [c for c in blocked if not recursive_force_delete(c)] + [c for c in allowed if recursive_force_delete(c)]
    if bad:
        print("self-test FAILED on:", bad)
        return 1
    tmp = tempfile.mkdtemp(prefix="guard-test-")
    subprocess.run(["git", "init", "-q", "-b", "main", tmp], check=True)
    if not check('git commit -m "x"', tmp):
        print("self-test FAILED: commit on main was allowed")
        return 1
    if not check("rm -rf build", tmp):
        print("self-test FAILED: delete in a repo that is not exempt was allowed")
        return 1
    EXEMPT_REPOS[tmp] = {"commit", "delete"}
    if check('git commit -m "x"', tmp):
        print("self-test FAILED: commit on main in an exempt repo was blocked")
        return 1
    if not _delete_cases():
        return 1
    del EXEMPT_REPOS[tmp]
    subprocess.run(["git", "-C", tmp, "switch", "-q", "-c", "feature/x"], check=True)
    if check('git commit -m "x"', tmp):
        print("self-test FAILED: commit on a feature branch was blocked")
        return 1
    if check("git status", tmp):
        print("self-test FAILED: non-commit command was blocked")
        return 1
    print("self-test OK")
    return 0


def _delete_cases():
    # A repo and a temp folder side by side, so a path next to either is outside both.
    base = tempfile.mkdtemp(prefix="guard-delete-")
    tmp = os.path.join(base, "repo")
    temp = os.path.join(base, "temp")
    os.makedirs(temp)
    subprocess.run(["git", "init", "-q", "-b", "main", tmp], check=True)
    saved = (tempfile.tempdir, os.environ.get("TEMP"))
    tempfile.tempdir = temp
    os.environ["TEMP"] = temp
    EXEMPT_REPOS[tmp] = {"delete"}
    try:
        return _delete_checks(tmp)
    finally:
        del EXEMPT_REPOS[tmp]
        tempfile.tempdir = saved[0]
        if saved[1] is None:
            os.environ.pop("TEMP", None)
        else:
            os.environ["TEMP"] = saved[1]


def _delete_checks(tmp):
    sub = os.path.join(tmp, "sub dir")
    inside = ["rm -rf build", 'rm -rf "{}"'.format(sub.replace("\\", "/")), 'rm -rf "$TEMP/scratch-x"',
              "rm -rf /tmp/scratch-x", 'Remove-Item -Recurse -Force "{}"'.format(sub),
              'Remove-Item -Recurse -Force -LiteralPath "$env:TEMP\\x"', "rm -rf a b/c", "git status && rm -rf out/x"]
    outside = ["rm -rf .", 'rm -rf "{}"'.format(tmp), "rm -rf .git", "rm -rf .git/objects", 'rm -rf "$TEMP"',
               "rm -rf /tmp", "rm -rf C:/Windows/x", "rm -rf ..", "rm -rf ../other", "rm -rf *", "rm -rf build/*",
               "rm -rf $NOT_SET_ANYWHERE_X/x", "rm -rf $(pwd)", "cd .. && rm -rf x", "find . -name x -exec rm -rf {} \\;",
               "ls | xargs rm -rf", "rm -rf", "sudo rm -rf x", "rm -rf ~/x", "Remove-Item -Recurse -Force a,C:\\x",
               "rmdir /s /q C:\\x", "rm -rf /x", "rm -rf build; rm -rf C:/x"]
    for c in inside:
        if check(c, tmp):
            print("self-test FAILED: delete inside the repo or temp was blocked:", c)
            return False
    for c in outside:
        if not check(c, tmp):
            print("self-test FAILED: delete outside the repo and temp was allowed:", c)
            return False
    return True


def main():
    if "--self-test" in sys.argv:
        return _self_test()
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") not in ("Bash", "PowerShell"):
            return 0
        message = check(data.get("tool_input", {}).get("command", ""), data.get("cwd") or os.getcwd())
    except Exception:
        return 0
    if message:
        print(message, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
