#!/usr/bin/env python3
"""PreToolUse guard for the Bash tool.

Blocks two things:
  1. recursive force deletes (rm -rf in any spelling)
  2. git commit while the target repo is on main, master, develop or development

Exit code 2 plus a message on stderr is how a hook blocks a tool call. Any internal error allows the call.
A command that merely mentions rm -rf inside a quoted string is blocked too; that is deliberate.

A repo listed in EXEMPT_REPOS can be let off either rule. Off the delete rule, a recursive force
delete run from inside that repo is allowed when every path it names lies inside the repo (never
the repo itself or its .git) or inside a temp folder ($TMPDIR or /tmp, never the folder itself). A
path that cannot be worked out for certain -- a wildcard, a variable that is not set, a command
substitution, a relative path after a cd, paths handed in by xargs or find -exec -- is still blocked.

Run `python3 command-guards.py --self-test` to check the rules without Claude.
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
# protected branch, "delete" allows recursive force deletes inside the repo and the temp folders.
EXEMPT_REPOS = {}  # e.g. {"/Users/me/code/my-repo": {"commit", "delete"}}

BLOCK_DELETE = "BLOCKED: recursive force delete. Confirm the exact path with the user first."

_TEMP_ROOTS = None  # set by the self-test; None means $TMPDIR and /tmp


def _norm(path):
    """Symlinks resolved (/tmp and /var are links on macOS); case folded, as the default volume ignores case."""
    real = os.path.normcase(os.path.realpath(path))
    return real.casefold() if sys.platform == "darwin" else real


def recursive_force_delete(cmd):
    return bool(force_delete_segments(cmd))


def force_delete_segments(cmd):
    """The parts of cmd (split at ; & | and newlines) that are recursive force deletes."""
    return [raw for raw in re.split(r"[;&|\n]+", cmd) if raw.strip() and _is_force_delete(raw.split())]


def _is_force_delete(tokens):
    for i, tok in enumerate(tokens):
        if tok.split("/")[-1] != "rm":
            continue
        flags = [t for t in tokens[i + 1:] if t.startswith("-")]
        short = "".join(f[1:] for f in flags if not f.startswith("--"))
        if ("r" in short.lower() or "--recursive" in flags) and ("f" in short or "--force" in flags):
            return True
    return False


_CHANGES_DIR = re.compile(r"(^|[;&|\n(]\s*)(cd|pushd|popd)\b")
_UNSURE = re.compile(r"[$`*?\[\]{}<>,\0]")


def _expand(tok):
    """A path as the shell would read it, or None when that is not certain."""
    tok = re.sub(r"\$\{(\w+)\}|\$(\w+)", lambda m: os.environ.get(m.group(1) or m.group(2), "\0"), tok)
    if _UNSURE.search(tok):
        return None
    if tok.startswith("~"):
        tok = os.path.expanduser(tok)
    return tok


def _temp_roots():
    if _TEMP_ROOTS is not None:
        return _TEMP_ROOTS
    return [_norm(tempfile.gettempdir()), _norm("/tmp")]


def _inside(path, root):
    return path != root and path.startswith(root.rstrip(os.sep) + os.sep)


def _delete_allowed(raw, cwd, cmd, repo):
    """True when every path this delete names lies inside the repo or a temp folder."""
    try:
        tokens = shlex.split(raw)
    except ValueError:
        return False
    if not tokens or tokens[0].split("/")[-1] != "rm":
        return False  # the delete is handed to another command (xargs, find, sudo)
    relative_ok = not _CHANGES_DIR.search(cmd)
    targets = [t for t in tokens[1:] if not t.startswith("-")]
    if not targets:
        return False
    git_dir = _norm(os.path.join(repo, ".git"))
    for tok in targets:
        path = _expand(tok)
        if path is None:
            return False
        if os.path.isabs(path):
            full = path
        elif not relative_ok:
            return False
        else:
            full = os.path.join(cwd, path)
        real = _norm(full)
        # Never the repo itself, anything holding it, or its history, wherever it lives.
        if real == repo or _inside(repo, real) or real == git_dir or _inside(real, git_dir):
            return False
        if not (_inside(real, repo) or any(_inside(real, t) for t in _temp_roots())):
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
    blocked = ["rm -rf /tmp/x", "rm -fr x", "rm -r -f x", "rm -Rf x", "rm --recursive --force x", "ls && rm -rf build",
               "/bin/rm -rf x", "sudo rm -rf x"]
    allowed = ["rm file.txt", "rm -f file.txt", "rm -r emptydir", "echo form", "git status"]
    bad = [c for c in blocked if not recursive_force_delete(c)] + [c for c in allowed if recursive_force_delete(c)]
    if bad:
        print("self-test FAILED on:", bad)
        return 1
    if not any(_inside(_norm("/tmp/x"), t) for t in _temp_roots()):
        print("self-test FAILED: /tmp/x is not inside a temp folder")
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
    global _TEMP_ROOTS
    base = tempfile.mkdtemp(prefix="guard-delete-")
    tmp = os.path.join(base, "repo")
    temp = os.path.join(base, "temp")
    os.makedirs(temp)
    subprocess.run(["git", "init", "-q", "-b", "main", tmp], check=True)
    saved = os.environ.get("TMPDIR")
    os.environ["TMPDIR"] = temp.replace("\\", "/")
    _TEMP_ROOTS = [_norm(temp)]
    EXEMPT_REPOS[tmp] = {"delete"}
    try:
        return _delete_checks(tmp)
    finally:
        del EXEMPT_REPOS[tmp]
        _TEMP_ROOTS = None
        if saved is None:
            os.environ.pop("TMPDIR", None)
        else:
            os.environ["TMPDIR"] = saved


def _delete_checks(tmp):
    sub = os.path.join(tmp, "sub dir").replace("\\", "/")
    inside = ["rm -rf build", 'rm -rf "{}"'.format(sub), 'rm -rf "$TMPDIR/scratch-x"', "rm -rf ${TMPDIR}/scratch-x",
              "rm -rf a b/c", "git status && rm -rf out/x", "/bin/rm -rf build"]
    outside = ["rm -rf .", 'rm -rf "{}"'.format(tmp.replace("\\", "/")), "rm -rf .git", "rm -rf .git/objects",
               'rm -rf "$TMPDIR"', "rm -rf /tmp", "rm -rf /Users/x", "rm -rf ..", "rm -rf ../other", "rm -rf *",
               "rm -rf build/*", "rm -rf $NOT_SET_ANYWHERE_X/x", "rm -rf $(pwd)", "cd .. && rm -rf x",
               "find . -name x -exec rm -rf {} \\;", "ls | xargs rm -rf", "rm -rf", "sudo rm -rf x", "rm -rf ~/x",
               "rm -rf /x", "rm -rf build; rm -rf /x"]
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
        if data.get("tool_name") != "Bash":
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
