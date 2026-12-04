"""Frontmatter and path schema for the vault. The single source of truth for the server and the hooks.

The allowed values live in config.json under "schema". Nothing here is hardcoded to a domain list.
"""
import datetime
import os
import re

import yaml

from config import get_config

FM_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DRIVE_RE = re.compile(r"^[A-Za-z]:")

# File stems that are not notes and carry no frontmatter.
EXEMPT_STEMS = {"claude", "readme"}


def schema() -> dict:
    return get_config()["schema"]


def split_frontmatter(content: str):
    """Return (frontmatter dict, body, error). error is None when the block parsed."""
    m = FM_RE.match(content)
    if not m:
        return None, content, "missing frontmatter block (--- ... --- at the top of the file)"
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except (yaml.YAMLError, ValueError) as e:  # ValueError: YAML builds a date from 2026-13-45 and fails
        return None, content, "frontmatter is not valid YAML (check dates are real): " + str(e).replace("\n", " ")
    if not isinstance(fm, dict):
        return None, content, "frontmatter must be a key: value mapping"
    return fm, content[m.end():], None


def as_text(value) -> str:
    """YAML turns an unquoted 2026-01-31 into a date object; turn it back into text."""
    if isinstance(value, datetime.datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, datetime.date):
        return value.isoformat()
    return "" if value is None else str(value)


def validate_frontmatter(fm: dict) -> list:
    s = schema()
    errors = []

    for field in s["required_fields"]:
        if field not in fm or fm[field] is None:
            errors.append("missing required field: " + field)
        elif field != "tags" and as_text(fm[field]).strip() == "":
            errors.append("empty required field: " + field)

    for field, key in (("type", "types"), ("status", "statuses"), ("domain", "domains")):
        if field in fm and fm[field] is not None:
            val = as_text(fm[field])
            if val not in s[key]:
                errors.append("invalid {} '{}'; allowed: {}".format(field, val, ", ".join(s[key])))

    if "summary" in fm and fm["summary"] is not None:
        summary = as_text(fm["summary"])
        if "\n" in summary.strip():
            errors.append("summary must be one line")

    if "updated" in fm and fm["updated"] is not None:
        upd = as_text(fm["updated"])
        ok = bool(DATE_RE.match(upd))
        if ok:
            try:
                datetime.datetime.strptime(upd, "%Y-%m-%d")
            except ValueError:
                ok = False
        if not ok:
            errors.append("invalid updated '{}'; must be a real date as YYYY-MM-DD".format(upd))

    if "tags" in fm and fm["tags"] is not None:
        tags = fm["tags"]
        if not isinstance(tags, list):
            errors.append("tags must be a list, e.g. [alpha, beta-gamma]")
        else:
            for t in tags:
                if not isinstance(t, str) or not KEBAB_RE.match(t):
                    errors.append("tag '{}' is not lowercase kebab-case".format(t))

    return errors


def is_exempt_file(relative_path: str) -> bool:
    name = relative_path.replace("\\", "/").split("/")[-1]
    stem = name[:-3] if name.lower().endswith(".md") else name
    return name.startswith("_") or stem.lower() in EXEMPT_STEMS


def name_ok(name: str) -> bool:
    if name.startswith("_") or name.lower() in EXEMPT_STEMS:
        return True
    for pattern in schema().get("name_exempt_patterns", []):
        if re.match(pattern, name):
            return True
    return bool(KEBAB_RE.match(name))


def validate_relative_path(relative_path: str) -> list:
    errors = []
    norm = relative_path.replace("\\", "/")
    if norm.startswith("/") or DRIVE_RE.match(norm) or os.path.isabs(relative_path):
        errors.append("path must be vault-relative")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return errors + ["path is empty"]
    if ".." in parts:
        errors.append("path must not contain '..'")
    if not parts[-1].lower().endswith(".md"):
        errors.append("note files must end in .md")
    for d in parts[:-1]:
        if not name_ok(d):
            errors.append("directory name not kebab-case: " + d)
    stem = parts[-1][:-3] if parts[-1].lower().endswith(".md") else parts[-1]
    if not name_ok(stem):
        errors.append("file name not kebab-case: " + parts[-1])
    return errors


def validate_note(relative_path: str, content: str) -> list:
    """All errors for a note about to be written at relative_path with this content."""
    errors = validate_relative_path(relative_path)
    if is_exempt_file(relative_path):
        return errors
    fm, _body, err = split_frontmatter(content)
    if err:
        return errors + [err]
    return errors + validate_frontmatter(fm)
