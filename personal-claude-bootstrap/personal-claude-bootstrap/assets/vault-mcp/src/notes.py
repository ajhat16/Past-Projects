import os
import re
import shutil

import yaml

import schema as schema_mod
from config import get_config

# A targeted edit that would shrink a note below this fraction of its old size is refused.
_MIN_SIZE_RATIO = 0.5


def longpath(path: str) -> str:
    """Extended-length prefix so open() works past Windows' 260-char limit. No-op elsewhere."""
    if os.name != "nt":
        return path
    ap = os.path.abspath(path)
    if ap.startswith("\\\\"):
        return ap
    return "\\\\?\\" + ap


def _vault_root() -> str:
    return get_config()["vault_root"]


def _excluded_dirs() -> list:
    return get_config()["excluded_dirs"]


def _is_excluded(path: str, vault_root: str, excluded: list) -> bool:
    rel = os.path.relpath(path, vault_root)
    parts = rel.replace("\\", "/").split("/")
    for ex in excluded:
        ex_parts = ex.strip("/").split("/")
        if parts[: len(ex_parts)] == ex_parts:
            return True
    return False


def _resolve(relative_path: str) -> str:
    """Absolute path for a vault-relative path. Refuses anything that escapes the vault or
    lands in an excluded directory."""
    if os.path.isabs(relative_path) or schema_mod.DRIVE_RE.match(relative_path) or relative_path.startswith(("/", "\\")):
        raise ValueError("Path must be vault-relative: " + relative_path)
    root = os.path.normpath(_vault_root())
    full = os.path.normpath(os.path.join(root, relative_path))

    def inside(child, parent):
        c, p = os.path.normcase(child), os.path.normcase(parent)
        return c == p or c.startswith(p + os.sep)

    if not inside(full, root) or not inside(os.path.realpath(full), os.path.realpath(root)):
        raise ValueError("Path escapes the vault: " + relative_path)
    if _is_excluded(full, root, _excluded_dirs()):
        raise ValueError("Path is in an excluded directory: " + relative_path)
    return full


def _read(full_path: str) -> str:
    with open(longpath(full_path), "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def _safe_write(full_path: str, old_raw: str, new_raw: str, allow_shrink: bool = False) -> None:
    """Back up old_raw to a .bak sidecar, refuse an accidental shrink, then replace the file atomically."""
    if not allow_shrink and len(old_raw) > 200 and len(new_raw) < len(old_raw) * _MIN_SIZE_RATIO:
        raise ValueError(
            "Refusing write to {}: new content is {} bytes, down from {} ({:.0%}). This looks like "
            "accidental data loss. For an intended shrink, read the note and use write_note on a new path.".format(
                full_path, len(new_raw), len(old_raw), len(new_raw) / max(len(old_raw), 1)))

    with open(longpath(full_path + ".bak"), "w", encoding="utf-8") as f:
        f.write(old_raw)
    tmp = full_path + ".tmp"
    with open(longpath(tmp), "w", encoding="utf-8") as f:
        f.write(new_raw)
    os.replace(longpath(tmp), longpath(full_path))


def get_all_notes() -> list:
    vault_root = _vault_root()
    excluded = _excluded_dirs()
    results = []

    for dirpath, dirnames, filenames in os.walk(vault_root):
        dirnames[:] = [d for d in dirnames if not _is_excluded(os.path.join(dirpath, d), vault_root, excluded)]
        for fname in filenames:
            if not fname.endswith(".md"):
                continue
            full_path = os.path.join(dirpath, fname)
            results.append({
                "path": full_path,
                "relative_path": os.path.relpath(full_path, vault_root).replace("\\", "/"),
                "filename": fname,
                "folder": os.path.relpath(dirpath, vault_root).replace("\\", "/"),
                "raw_content": _read(full_path),
            })
    return results


def parse_frontmatter(raw_content: str) -> dict:
    """Lenient parse for listing and search: a broken note still shows up, with empty fields."""
    result = {"title": "", "tags": [], "summary": "", "type": "", "status": "", "domain": "",
              "created": "", "updated": "", "body": raw_content}
    fm, body, err = schema_mod.split_frontmatter(raw_content)
    if err:
        return result
    tags = fm.get("tags") or []
    result["tags"] = [str(t) for t in tags] if isinstance(tags, list) else []
    for key in ("summary", "type", "status", "domain", "created", "updated"):
        result[key] = schema_mod.as_text(fm.get(key))
    result["title"] = schema_mod.as_text(fm.get("title"))
    if not result["title"]:
        m = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
        result["title"] = m.group(1).strip() if m else ""
    result["body"] = body
    return result


def get_note(relative_path: str, metadata_only: bool = False) -> dict:
    full = _resolve(relative_path)
    if not os.path.exists(longpath(full)):
        raise FileNotFoundError("Note not found: " + relative_path)
    raw = _read(full)
    parsed = parse_frontmatter(raw)
    parsed["relative_path"] = os.path.relpath(full, _vault_root()).replace("\\", "/")
    parsed["path"] = full
    if metadata_only:
        parsed.pop("body", None)
    else:
        parsed["raw_content"] = raw
    return parsed


def validate_note(relative_path: str, content: str) -> list:
    return schema_mod.validate_note(relative_path, content)


def write_note(relative_path: str, content: str) -> dict:
    full = _resolve(relative_path)
    errors = schema_mod.validate_note(relative_path, content)
    if errors:
        raise ValueError("Schema validation failed: " + "; ".join(errors))
    os.makedirs(longpath(os.path.dirname(full)), exist_ok=True)
    try:
        with open(longpath(full), "x", encoding="utf-8") as f:
            f.write(content)
    except FileExistsError:
        raise FileExistsError("Note already exists: " + relative_path)
    return {"success": True, "path": full}


def set_frontmatter_field(relative_path: str, field: str, value: str) -> dict:
    full = _resolve(relative_path)
    if not os.path.exists(longpath(full)):
        raise FileNotFoundError("Note not found: " + relative_path)
    raw = _read(full)

    fm, body, err = schema_mod.split_frontmatter(raw)
    if err:
        raise ValueError("{} in {}".format(err, relative_path))

    if field == "tags":
        try:
            parsed_value = yaml.safe_load(value)
        except yaml.YAMLError as e:
            raise ValueError("tags value is not valid YAML: " + str(e))
        if not isinstance(parsed_value, list):
            raise ValueError("tags must be a list, e.g. [alpha, beta-gamma]")
        fm[field] = parsed_value
    else:
        fm[field] = value

    errors = schema_mod.validate_frontmatter(fm)
    if errors:
        raise ValueError("Schema validation failed: " + "; ".join(errors))

    block = yaml.safe_dump(fm, default_flow_style=False, allow_unicode=True, sort_keys=False).rstrip("\n")
    _safe_write(full, raw, "---\n{}\n---\n{}".format(block, body))
    return {"success": True, "path": full}


def replace_section(relative_path: str, heading: str, new_content: str) -> dict:
    full = _resolve(relative_path)
    if not os.path.exists(longpath(full)):
        raise FileNotFoundError("Note not found: " + relative_path)
    raw = _read(full)

    normalized = heading.lstrip("#").strip().lower()
    lines = raw.splitlines(keepends=True)

    def heading_info(line, in_fence):
        stripped = line.rstrip("\r\n")
        if in_fence or not stripped.startswith("#"):
            return None
        return len(stripped) - len(stripped.lstrip("#")), stripped.lstrip("#").strip().lower()

    start_idx, depth0, in_fence = None, 0, False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        info = heading_info(line, in_fence)
        if info and info[1] == normalized:
            start_idx, depth0 = i, info[0]
            break
    if start_idx is None:
        raise ValueError("Heading '{}' not found in: {}".format(heading, relative_path))

    end_idx, in_fence = len(lines), False
    for i in range(start_idx + 1, len(lines)):
        if lines[i].lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        info = heading_info(lines[i], in_fence)
        # An H1 is unique per document, so only a deeper-or-equal heading closes a section below it;
        # for an H1 section, any heading closes it so the subsections after it are not swallowed.
        if info and (info[0] <= depth0 or depth0 == 1):
            end_idx = i
            break

    replacement = new_content if new_content.endswith("\n") else new_content + "\n"
    new_raw = "".join(lines[:start_idx] + [replacement] + lines[end_idx:])
    _safe_write(full, raw, new_raw)
    return {"success": True, "path": full}


def append_to_note(relative_path: str, content: str) -> dict:
    full = _resolve(relative_path)
    if not os.path.exists(longpath(full)):
        raise FileNotFoundError("Note not found: " + relative_path)
    raw = _read(full)
    _safe_write(full, raw, raw + "\n" + content)
    return {"success": True, "path": full}


def rename_note(old_path: str, new_path: str) -> dict:
    full_old = _resolve(old_path)
    full_new = _resolve(new_path)
    errors = schema_mod.validate_relative_path(new_path)
    if errors:
        raise ValueError("Schema validation failed: " + "; ".join(errors))
    if not os.path.exists(longpath(full_old)):
        raise FileNotFoundError("Note not found: " + old_path)
    if os.path.exists(longpath(full_new)):
        raise FileExistsError("Destination already exists: " + new_path)
    os.makedirs(longpath(os.path.dirname(full_new)), exist_ok=True)
    os.rename(longpath(full_old), longpath(full_new))
    return {"success": True, "path": full_new}


def delete_note(relative_path: str) -> dict:
    """Delete a .md note. A copy is kept beside it as a .bak file."""
    full = _resolve(relative_path)
    if not full.lower().endswith(".md"):
        raise ValueError("delete_note only deletes .md notes: " + relative_path)
    if not os.path.isfile(longpath(full)):
        raise FileNotFoundError("Note not found: " + relative_path)
    bak = full + ".bak"
    shutil.copyfile(longpath(full), longpath(bak))
    os.remove(longpath(full))
    return {"success": True, "path": full, "backup": bak}


def get_vault_context() -> dict:
    """Folder map plus the frontmatter template and naming rules, built from config.json."""
    vault_root = _vault_root()
    excluded = _excluded_dirs()
    s = schema_mod.schema()
    folders = {}

    for entry in sorted(os.listdir(vault_root)):
        full = os.path.join(vault_root, entry)
        if entry.startswith(".") or not os.path.isdir(full) or _is_excluded(full, vault_root, excluded):
            continue
        rel_paths, samples = [], []
        for dirpath, dirnames, filenames in os.walk(full):
            dirnames[:] = [d for d in dirnames if not _is_excluded(os.path.join(dirpath, d), vault_root, excluded)]
            for fname in sorted(filenames):
                if not fname.endswith(".md"):
                    continue
                fpath = os.path.join(dirpath, fname)
                rel = os.path.relpath(fpath, vault_root).replace("\\", "/")
                rel_paths.append(rel)
                if len(samples) < 3:
                    parsed = parse_frontmatter(_read(fpath))
                    samples.append({"filename": rel, "title": parsed["title"], "tags": parsed["tags"],
                                    "summary": parsed["summary"]})
        if rel_paths:
            folders[entry] = {"note_count": len(rel_paths), "filenames": rel_paths[:20], "samples": samples}

    template = (
        "---\n"
        "type: <{types}>\n"
        "status: <{statuses}>\n"
        "domain: <{domains}>\n"
        "summary: <one line>\n"
        "updated: <YYYY-MM-DD>\n"
        "tags: [kebab-case-tag]\n"
        "---\n"
    ).format(types=" | ".join(s["types"]), statuses=" | ".join(s["statuses"]), domains=" | ".join(s["domains"]))
    return {
        "vault_root": vault_root,
        "excluded_dirs": excluded,
        "folders": folders,
        "frontmatter_template": template,
        "naming_convention": "Directory and file names are lowercase kebab-case, e.g. build-notes.md. "
                             "Writes that break the frontmatter schema or the naming rule are rejected.",
    }


def list_section(folder: str) -> list:
    full_folder = _resolve(folder) if folder else os.path.normpath(_vault_root())
    if not os.path.isdir(longpath(full_folder)):
        raise FileNotFoundError("Folder not found: " + folder)
    results = []
    for fname in sorted(os.listdir(full_folder)):
        full = os.path.join(full_folder, fname)
        if not fname.endswith(".md") or not os.path.isfile(longpath(full)):
            continue
        parsed = parse_frontmatter(_read(full))
        results.append({
            "relative_path": os.path.relpath(full, _vault_root()).replace("\\", "/"),
            "title": parsed["title"] or fname,
            "summary": parsed["summary"],
            "tags": parsed["tags"],
            "domain": parsed["domain"],
            "updated": parsed["updated"],
        })
    return results
