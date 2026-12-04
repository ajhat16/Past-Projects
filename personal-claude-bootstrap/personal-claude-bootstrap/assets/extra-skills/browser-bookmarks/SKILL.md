---
name: browser-bookmarks
description: Use when the user wants to view, search, organize, rename, move, sort, dedupe, add or delete bookmarks in Brave, Chrome or Edge on this Windows machine, for any profile, and have the changes land back in the browser. Edits the profile's Bookmarks file directly with backups.
---

# Browser bookmarks (Brave, Chrome, Edge)

Script: `~/.claude/skills/browser-bookmarks/scripts/bookmarks.py` (Python, stdlib only).
Run it as `python "$env:USERPROFILE\.claude\skills\browser-bookmarks\scripts\bookmarks.py" <cmd> ...`.

## How it works
- Each profile stores bookmarks in `%LOCALAPPDATA%\<browser>\User Data\<Profile dir>\Bookmarks` (JSON).
- The browser rewrites that file on exit, so writes require the browser closed. The script refuses to
  write while it runs unless `--close` is passed (closes every window of that browser; tabs restore).
- Newer Brave/Edge also keep `EncryptedBookmarks2` (app-bound `v20`, not decryptable). On write the script
  moves those files into the backup folder so the browser loads the plain file and regenerates them.
- Every write backs up to `%LOCALAPPDATA%\bookmark-skill-backups\<browser>\<profile>\<timestamp>\` and
  recomputes the checksum. `restore` puts the latest backup back.

## Commands
`-b` is `brave|chrome|edge`. `-p` is the profile directory (`"Profile 2"`) or display name (`Work`).

| Command | Purpose |
|---|---|
| `profiles` | All profiles: display name, url count, running, sync, encrypted copy |
| `tree -b B -p P [--depth N] [--folder ID] [--folders-only]` | Outline with ids |
| `find -b B -p P QUERY` | Search name/url, prints id and folder path |
| `export -b B -p P -o FILE` | Simplified editable tree (id, name, url, children) |
| `apply -b B -p P --ops FILE` | Apply an operations list |
| `import -b B -p P --tree FILE` | Replace the whole tree from an edited export |
| `verify -b B -p P` | After relaunch, check the browser kept the edit |
| `restore -b B -p P [--backup DIR]` | Put the latest (or given) backup back |

Write commands (`apply`, `import`, `restore`) take `--dry-run`, `--close`, `--force-kill`, `--relaunch`.

## Operations file (`apply`)
JSON list. `id`/`parent` accept a node id, a root name (`bookmark_bar`, `other`, `synced`), or `$alias`.
```json
[
  {"op": "mkdir", "parent": "bookmark_bar", "name": "Dev", "as": "dev", "index": 0},
  {"op": "add", "parent": "$dev", "name": "MDN", "url": "https://developer.mozilla.org"},
  {"op": "move", "id": "42", "parent": "$dev", "index": 1},
  {"op": "rename", "id": "42", "name": "GitHub"},
  {"op": "set_url", "id": "42", "url": "https://github.com"},
  {"op": "delete", "id": "57"},
  {"op": "sort", "id": "$dev", "folders_first": true, "recursive": true},
  {"op": "dedupe", "id": "bookmark_bar"},
  {"op": "delete_empty_folders"}
]
```
`index` is optional (default: end). `dedupe` keeps the first occurrence of each url (trailing slash ignored);
omit `id` to dedupe across all roots.

## Workflow
1. `profiles`, pick the profile. If the user named it loosely, match on display name.
2. `tree` (or `export` for large reorganizations) to read the current structure and ids.
3. Write the ops file or edited tree in the session scratchpad, not in a repo.
4. `--dry-run` first. Read the summary.
   - Renames, moves, sorts, new folders: proceed without asking.
   - `removed` is non-empty (delete, dedupe, or nodes dropped from an imported tree): show the user the
     removed list and get a yes before writing.
   - Browser is running: ask before passing `--close`, unless the user already said to close it.
   - `sync: true`: tell the user sync is on for that profile; sync may re-add deleted items. Unverified how
     each browser reconciles offline file edits.
5. Run for real with `--close --relaunch` as approved.
6. Wait a few seconds, then `verify`. If the plain file does not match, report it and offer `restore`.

## Limits
- If a profile has only encrypted files and no plain `Bookmarks`, it cannot be edited; the script says so.
- Account-only bookmark stores (`AccountBookmarks`, `EncryptedAccountBookmarks`) are not edited.
- `--force-kill` can lose the last few seconds of browser state; use only if graceful close fails
  (usually a background process; closing it from the tray is the alternative).
