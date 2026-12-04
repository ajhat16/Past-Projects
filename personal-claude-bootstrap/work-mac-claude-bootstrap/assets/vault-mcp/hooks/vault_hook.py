#!/usr/bin/env python3
"""Second layer for the vault schema. The server already rejects bad writes; these hooks cover
direct file Writes and report on MCP writes.

Usage (wired into settings.json by the install script):
  vault_hook.py guard      PreToolUse on Write: deny a vault note that breaks the schema
  vault_hook.py stamp      PostToolUse on vault-mcp writes: set updated: to today
  vault_hook.py validate   PostToolUse on vault-mcp writes: report problems with the touched note
  vault_hook.py check-all  run by hand: report on the whole vault
"""
import datetime
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import schema as schema_mod  # noqa: E402
from config import get_config  # noqa: E402
from notes import get_all_notes, longpath  # noqa: E402


def _root() -> str:
    return os.path.normpath(get_config()["vault_root"])


def _relative(file_path: str):
    """Vault-relative path (forward slashes) if file_path is inside the vault, else None."""
    fp = os.path.normcase(os.path.normpath(file_path))
    root = os.path.normcase(_root())
    if not fp.startswith(root + os.sep):
        return None
    return os.path.relpath(os.path.normpath(file_path), _root()).replace("\\", "/")


def _excluded(rel: str) -> bool:
    parts = rel.split("/")
    return any(parts[: len(e.strip("/").split("/"))] == e.strip("/").split("/") for e in get_config()["excluded_dirs"])


def _stdin() -> dict:
    try:
        return json.loads(sys.stdin.read())
    except Exception:
        return {}


def guard() -> int:
    data = _stdin()
    if data.get("tool_name") != "Write":
        return 0
    ti = data.get("tool_input", {})
    path, content = ti.get("file_path", ""), ti.get("content", "")
    rel = _relative(path) if path.lower().endswith(".md") else None
    if rel is None or _excluded(rel):
        return 0
    errors = schema_mod.validate_note(rel, content)
    if not errors:
        return 0
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "Vault note rejected ({}):\n{}".format(rel, "\n".join("  - " + e for e in errors)),
    }}))
    return 0


def _touched_note(data: dict):
    ti = data.get("tool_input", {})
    rel = ti.get("relative_path") or ti.get("new_path") or ""
    if not rel:
        return None, None
    full = os.path.normpath(os.path.join(_root(), rel))
    return rel, full


def stamp() -> int:
    data = _stdin()
    if data.get("tool_name") not in ("mcp__vault-mcp__write_note", "mcp__vault-mcp__set_frontmatter_field"):
        return 0
    if data.get("tool_input", {}).get("field") == "updated":
        return 0
    rel, full = _touched_note(data)
    if not rel or not os.path.exists(longpath(full)) or schema_mod.is_exempt_file(rel):
        return 0
    today = datetime.date.today().isoformat()
    try:
        with open(longpath(full), "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError:
        return 0
    m = schema_mod.FM_RE.match(raw)
    if not m:
        return 0
    block = m.group(1)
    found = re.search(r"^updated:\s*(.+)$", block, re.MULTILINE)
    if found and found.group(1).strip().strip("'\"") == today:
        return 0
    new_block = re.sub(r"^updated:.*$", "updated: " + today, block, flags=re.MULTILINE) if found \
        else block.rstrip("\n") + "\nupdated: " + today
    try:
        with open(longpath(full), "w", encoding="utf-8") as f:
            f.write("---\n{}\n---\n{}".format(new_block, raw[m.end():]))
    except OSError:
        pass
    return 0


def validate() -> int:
    data = _stdin()
    rel, full = _touched_note(data)
    if not rel or not os.path.exists(longpath(full)):
        return 0
    try:
        with open(longpath(full), "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except OSError:
        return 0
    errors = schema_mod.validate_note(rel, content)
    if errors:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": "[vault] {} has problems:\n{}".format(rel, "\n".join("  - " + e for e in errors)),
        }}))
    return 0


def check_all() -> int:
    problems, hashes = [], {}
    for note in get_all_notes():
        rel = note["relative_path"]
        if schema_mod.is_exempt_file(rel):
            continue
        for e in schema_mod.validate_note(rel, note["raw_content"]):
            problems.append("{}: {}".format(rel, e))
        _fm, body, _err = schema_mod.split_frontmatter(note["raw_content"])
        digest = hashlib.sha256(body.strip().encode("utf-8", errors="replace")).hexdigest()
        hashes.setdefault(digest, []).append(rel)
    for paths in hashes.values():
        if len(paths) > 1:
            problems.append("duplicate content: " + " == ".join(sorted(paths)))
    print("Vault OK" if not problems else "{} problem(s):\n{}".format(len(problems), "\n".join("  - " + p for p in problems)))
    return 0


COMMANDS = {"guard": guard, "stamp": stamp, "validate": validate, "check-all": check_all}

if __name__ == "__main__":
    cmd = COMMANDS.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if cmd is None:
        print("usage: vault_hook.py guard|stamp|validate|check-all", file=sys.stderr)
        sys.exit(1)
    try:
        sys.exit(cmd())
    except Exception as exc:  # a hook must never break the session
        print("vault_hook {} error: {}".format(sys.argv[1], exc), file=sys.stderr)
        sys.exit(0)
