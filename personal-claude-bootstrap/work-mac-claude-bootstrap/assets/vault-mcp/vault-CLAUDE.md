# Vault

Work knowledge base. Notes are markdown files with typed frontmatter. The vault-mcp server rejects writes
that break the schema, so write notes through its tools.

## Frontmatter

Every note has these six fields. The allowed values live in the server's `config.json` (`schema`); change them
there, not in this file.

```yaml
---
type: guide | reference | research | log | moc | project
status: active | draft | archived
domain: general
summary: One sentence describing this note
updated: YYYY-MM-DD
tags: [kebab-case-tag]
---
```

## Naming

Directories and files are lowercase kebab-case: `build-notes.md`, `projects/new-site/`. Session logs
(`session-YYYY-MM-DD.md`) are exempt.

## Layout

```
sessions/    logs written by the session-end skill
projects/    one folder per piece of work
guides/      how-to notes
reference/   quick references
research/    investigations
inbox/       unsorted; file it later
```

## Searching

Use `search_vault` first; call `get_vault_context` only when the target folder is unknown. Report each result's
`updated` date. A note older than six months needs its key facts re-verified before acting on them.

## Checking

`~/.claude/vault-mcp/.venv/bin/python ~/.claude/vault-mcp/hooks/vault_hook.py check-all` reports schema, naming and duplicate-content problems.
