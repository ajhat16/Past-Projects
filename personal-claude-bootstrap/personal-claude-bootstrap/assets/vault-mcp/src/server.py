import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(__file__))

try:
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # older SDKs
    from mcp.server.fastmcp import FastMCP as _Server

import notes as notes_mod
import search as search_mod


def _staleness_flag(updated_str: str) -> str:
    """Warning text based on the updated: frontmatter field."""
    if not updated_str:
        return ""
    try:
        updated = datetime.strptime(updated_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        return ""
    months_old = (date.today() - updated).days / 30.0
    if months_old > 12:
        return " WARNING {}y{}m old -- background context only; verify facts".format(
            int(months_old // 12), int(months_old % 12))
    if months_old > 6:
        return " WARNING {}m old -- verify key points still current".format(int(months_old))
    return ""


mcp = _Server(
    "vault-mcp",
    instructions=(
        "Personal knowledge vault: markdown notes with a typed frontmatter schema. "
        "Use search_vault to find notes, get_note to read one, validate_note to dry-run a note, "
        "write_note to create, set_frontmatter_field and replace_section for surgical edits. "
        "Writes that break the schema or the kebab-case naming rule are rejected with the reasons."
    ),
)


@mcp.tool()
def search_vault(query: str, top_k: int = 5, summary_only: bool = False) -> str:
    """Search the vault with TF-IDF. Returns path, score, summary, tags and updated date per result. Set summary_only=True to skip body excerpts when you only need to locate a note."""
    try:
        results = search_mod.search_vault(query, top_k=top_k, summary_only=summary_only)
        if not results:
            return "No results found for query: " + query
        lines = []
        for i, r in enumerate(results, 1):
            lines.append("[{}] {}  (score: {})".format(i, r["relative_path"], r["score"]))
            lines.append("    title:   " + r["title"])
            lines.append("    updated: {}{}".format(r.get("updated") or "?", _staleness_flag(r.get("updated", ""))))
            lines.append("    domain:  " + (r.get("domain") or "-"))
            lines.append("    status:  " + (r.get("status") or "-"))
            lines.append("    tags:    " + (", ".join(r["tags"]) if r["tags"] else "-"))
            lines.append("    summary: " + (r["summary"] or "-"))
            if "excerpt" in r:
                lines.append("    excerpt: " + r["excerpt"])
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return "ERROR in search_vault: {}".format(e)


@mcp.tool()
def get_note(relative_path: str, metadata_only: bool = False) -> str:
    """Return a vault note. Set metadata_only=True to return only the frontmatter fields without the body."""
    try:
        note = notes_mod.get_note(relative_path, metadata_only=metadata_only)
        if metadata_only:
            lines = []
            for key in ("relative_path", "type", "status", "domain", "summary", "updated", "tags"):
                val = note.get(key)
                if val:
                    lines.append("{}: {}".format(key, val))
            return "\n".join(lines)
        return note["raw_content"]
    except Exception as e:
        return "ERROR in get_note: {}".format(e)


@mcp.tool()
def list_section(folder: str) -> str:
    """List all notes in a vault folder (non-recursive) with title and summary. Use an empty string for the vault root."""
    try:
        items = notes_mod.list_section(folder)
        if not items:
            return "No notes found in folder: " + folder
        lines = []
        for item in items:
            lines.append(item["relative_path"])
            lines.append("  title:   " + item["title"])
            lines.append("  summary: " + (item["summary"] or "-"))
            lines.append("  tags:    " + (", ".join(item["tags"]) if item["tags"] else "-"))
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return "ERROR in list_section: {}".format(e)


@mcp.tool()
def validate_note(relative_path: str, content: str) -> str:
    """Dry-run the schema check for a note at relative_path with this content. Nothing is written."""
    try:
        errors = notes_mod.validate_note(relative_path, content)
        return "OK" if not errors else "INVALID:\n" + "\n".join("  - " + e for e in errors)
    except Exception as e:
        return "ERROR in validate_note: {}".format(e)


@mcp.tool()
def write_note(relative_path: str, content: str) -> str:
    """Create a new note at the given vault-relative path. Fails if the file exists or if the path or frontmatter breaks the schema."""
    try:
        result = notes_mod.write_note(relative_path, content)
        search_mod.invalidate_index()
        return "Note created successfully at: " + result["path"]
    except Exception as e:
        return "ERROR in write_note: {}".format(e)


@mcp.tool()
def set_frontmatter_field(relative_path: str, field: str, value: str) -> str:
    """Set one frontmatter field in an existing note without touching the body. The result must still satisfy the schema. For tags pass a list such as [a, b]."""
    try:
        result = notes_mod.set_frontmatter_field(relative_path, field, value)
        search_mod.invalidate_index()
        return "Field '{}' updated in: {}".format(field, result["path"])
    except Exception as e:
        return "ERROR in set_frontmatter_field: {}".format(e)


@mcp.tool()
def replace_section(relative_path: str, heading: str, new_content: str) -> str:
    """Replace a markdown section (heading plus body) in an existing note. The heading is matched case-insensitively by its text."""
    try:
        result = notes_mod.replace_section(relative_path, heading, new_content)
        search_mod.invalidate_index()
        return "Section '{}' replaced in: {}".format(heading, result["path"])
    except Exception as e:
        return "ERROR in replace_section: {}".format(e)


@mcp.tool()
def append_to_note(relative_path: str, content: str) -> str:
    """Append content to an existing note after a newline."""
    try:
        result = notes_mod.append_to_note(relative_path, content)
        search_mod.invalidate_index()
        return "Content appended successfully to: " + result["path"]
    except Exception as e:
        return "ERROR in append_to_note: {}".format(e)


@mcp.tool()
def rename_note(old_path: str, new_path: str) -> str:
    """Rename or move a note. Both paths are vault-relative and the new path must satisfy the naming rule."""
    try:
        result = notes_mod.rename_note(old_path, new_path)
        search_mod.invalidate_index()
        return "Note renamed from '{}' to: {}".format(old_path, result["path"])
    except Exception as e:
        return "ERROR in rename_note: {}".format(e)


@mcp.tool()
def delete_note(relative_path: str) -> str:
    """Delete a note (.md only). A copy is kept beside it as a .bak file first."""
    try:
        result = notes_mod.delete_note(relative_path)
        search_mod.invalidate_index()
        return "Note deleted: {} (backup: {})".format(result["path"], result["backup"])
    except Exception as e:
        return "ERROR in delete_note: {}".format(e)


@mcp.tool()
def get_vault_context() -> str:
    """Folder map with note counts and filenames, plus the frontmatter template and naming rule. Call only when the target folder is genuinely unknown; use search_vault to find existing notes."""
    try:
        ctx = notes_mod.get_vault_context()
        lines = ["VAULT ROOT: " + ctx["vault_root"],
                 "EXCLUDED:   " + ", ".join(ctx["excluded_dirs"]),
                 "",
                 "NAMING CONVENTION: " + ctx["naming_convention"],
                 "",
                 "FRONTMATTER TEMPLATE:",
                 ctx["frontmatter_template"],
                 "FOLDERS:",
                 ""]
        for folder, info in ctx["folders"].items():
            lines.append("  {}/  ({} notes)".format(folder, info["note_count"]))
            lines.append("  filenames (sample): " + ", ".join(info["filenames"][:10]))
            for s in info["samples"]:
                lines.append("    - " + s.get("filename", ""))
                if s.get("title"):
                    lines.append("      title:   " + s["title"])
                if s.get("summary"):
                    lines.append("      summary: " + s["summary"][:80])
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return "ERROR in get_vault_context: {}".format(e)


if __name__ == "__main__":
    mcp.run()
