import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(HERE, "..", "src"))
HOOK = os.path.abspath(os.path.join(HERE, "..", "hooks", "vault_hook.py"))
sys.path.insert(0, SRC)

GOOD = (
    "---\ntype: guide\nstatus: active\ndomain: general\nsummary: One line\n"
    "updated: 2026-01-31\ntags: [alpha, beta-gamma]\n---\n# Title\n\nBody text about widgets.\n"
)


@pytest.fixture()
def vault(tmp_path, monkeypatch):
    root = tmp_path / "vault"
    root.mkdir()
    cfg = {
        "vault_root": str(root),
        "excluded_dirs": [".obsidian"],
        "max_results": 10,
        "schema": {
            "required_fields": ["type", "status", "domain", "summary", "updated", "tags"],
            "types": ["guide", "log"],
            "statuses": ["active", "draft", "archived"],
            "domains": ["general"],
            "name_exempt_patterns": [r"^session-\d{4}-\d{2}-\d{2}(_\d+)?$"],
        },
    }
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setenv("VAULT_MCP_CONFIG", str(cfg_path))

    import config
    import search
    config.reset_config()
    search.invalidate_index()
    import notes
    return notes, root, str(cfg_path)


def test_valid_note_round_trips_and_is_searchable(vault):
    notes, root, _ = vault
    notes.write_note("guides/widgets.md", GOOD)
    assert (root / "guides" / "widgets.md").exists()
    assert "Body text about widgets" in notes.get_note("guides/widgets.md")["raw_content"]
    import search
    search.invalidate_index()
    hits = search.search_vault("widgets")
    assert hits and hits[0]["relative_path"] == "guides/widgets.md"


@pytest.mark.parametrize("old,new,fragment", [
    ("type: guide", "type: banana", "invalid type"),
    ("status: active", "status: done", "invalid status"),
    ("domain: general", "domain: elsewhere", "invalid domain"),
    ("updated: 2026-01-31", "updated: 31/01/2026", "invalid updated"),
    ("updated: 2026-01-31", "updated: 2026-13-45", "not valid YAML"),
    ("updated: 2026-01-31", "updated: 2026-02-30", "not valid YAML"),
    ("tags: [alpha, beta-gamma]", "tags: [Not Kebab]", "kebab-case"),
    ("tags: [alpha, beta-gamma]", "tags: alpha", "tags must be a list"),
])
def test_bad_frontmatter_is_rejected_before_touching_disk(vault, old, new, fragment):
    notes, root, _ = vault
    with pytest.raises(ValueError) as exc:
        notes.write_note("bad.md", GOOD.replace(old, new))
    assert fragment in str(exc.value)
    assert not (root / "bad.md").exists()


def test_missing_field_and_missing_block_are_rejected(vault):
    notes, _, _ = vault
    with pytest.raises(ValueError, match="missing required field: summary"):
        notes.write_note("a.md", GOOD.replace("summary: One line\n", ""))
    with pytest.raises(ValueError, match="missing frontmatter"):
        notes.write_note("b.md", "# no frontmatter\n")


@pytest.mark.parametrize("path", ["../evil.md", "..\\evil.md", "a/../../evil.md", "/abs/evil.md", "C:\\evil.md"])
def test_paths_that_escape_the_vault_are_rejected(vault, path):
    notes, root, _ = vault
    with pytest.raises(ValueError):
        notes.write_note(path, GOOD)
    assert not (root.parent / "evil.md").exists()


def test_reads_and_edits_cannot_escape_either(vault):
    notes, _, _ = vault
    for fn in (lambda: notes.get_note("../x.md"),
               lambda: notes.set_frontmatter_field("../x.md", "status", "draft"),
               lambda: notes.replace_section("../x.md", "H", "x"),
               lambda: notes.append_to_note("../x.md", "x"),
               lambda: notes.delete_note("../x.md")):
        with pytest.raises(ValueError):
            fn()


def test_naming_rule_and_session_exemption(vault):
    notes, root, _ = vault
    with pytest.raises(ValueError, match="kebab-case"):
        notes.write_note("Bad Name.md", GOOD)
    with pytest.raises(ValueError, match="kebab-case"):
        notes.write_note("Bad_Dir/ok.md", GOOD)
    notes.write_note("sessions/my-topic/session-2026-01-31_2.md", GOOD)
    assert (root / "sessions" / "my-topic" / "session-2026-01-31_2.md").exists()


def test_excluded_directory_is_refused(vault):
    notes, _, _ = vault
    with pytest.raises(ValueError, match="excluded"):
        notes.write_note(".obsidian/x.md", GOOD)


def test_write_refuses_to_overwrite(vault):
    notes, _, _ = vault
    notes.write_note("one.md", GOOD)
    with pytest.raises(FileExistsError):
        notes.write_note("one.md", GOOD)


def test_set_frontmatter_field_validates_the_result(vault):
    notes, _, _ = vault
    notes.write_note("one.md", GOOD)
    notes.set_frontmatter_field("one.md", "status", "draft")
    assert "status: draft" in notes.get_note("one.md")["raw_content"]
    with pytest.raises(ValueError, match="invalid type"):
        notes.set_frontmatter_field("one.md", "type", "banana")
    notes.set_frontmatter_field("one.md", "tags", "[x, y-z]")
    assert notes.get_note("one.md")["tags"] == ["x", "y-z"]
    with pytest.raises(ValueError, match="kebab-case"):
        notes.set_frontmatter_field("one.md", "tags", "[Bad Tag]")
    raw = notes.get_note("one.md")["raw_content"]
    assert raw.index("type:") < raw.index("status:") < raw.index("summary:")


def test_replace_section_keeps_neighbours_and_ignores_code_fences(vault):
    notes, _, _ = vault
    body = GOOD + "\n## First\none\n\n```\n## Not a heading\n```\n\n## Second\ntwo\n"
    notes.write_note("one.md", body)
    notes.replace_section("one.md", "First", "## First\nreplaced\n")
    raw = notes.get_note("one.md")["raw_content"]
    assert "replaced" in raw and "## Second\ntwo" in raw and "one\n" not in raw.split("## Second")[0].split("replaced")[1]


def test_shrinking_edit_is_refused(vault):
    notes, _, _ = vault
    notes.write_note("one.md", GOOD + "\n## Big\n" + ("x" * 2000) + "\n")
    with pytest.raises(ValueError, match="accidental data loss"):
        notes.replace_section("one.md", "Big", "## Big\ntiny\n")


def test_delete_keeps_a_backup(vault):
    notes, root, _ = vault
    notes.write_note("one.md", GOOD)
    notes.delete_note("one.md")
    assert not (root / "one.md").exists() and (root / "one.md.bak").exists()


def _run_hook(mode, payload, cfg_path):
    env = dict(os.environ, VAULT_MCP_CONFIG=cfg_path)
    return subprocess.run([sys.executable, HOOK, mode], input=json.dumps(payload), capture_output=True,
                          text=True, env=env, timeout=30)


def test_write_hook_denies_bad_vault_notes_and_ignores_the_rest(vault, tmp_path):
    _, root, cfg = vault
    bad = {"tool_name": "Write", "tool_input": {"file_path": str(root / "x.md"), "content": "# nope\n"}}
    out = _run_hook("guard", bad, cfg)
    assert out.returncode == 0 and '"permissionDecision": "deny"' in out.stdout
    good = {"tool_name": "Write", "tool_input": {"file_path": str(root / "x.md"), "content": GOOD}}
    assert _run_hook("guard", good, cfg).stdout.strip() == ""
    elsewhere = {"tool_name": "Write", "tool_input": {"file_path": str(tmp_path / "x.md"), "content": "# nope\n"}}
    assert _run_hook("guard", elsewhere, cfg).stdout.strip() == ""
