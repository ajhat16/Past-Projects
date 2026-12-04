#!/usr/bin/env python3
"""Read, edit and write Chromium-family bookmarks (Chrome, Edge, Brave) per profile on macOS.

The browser must be closed when the file is written, or it overwrites the edit on exit.
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import uuid

SUPPORT = os.path.expanduser("~/Library/Application Support")
APP_DIRS = ["/Applications", os.path.expanduser("~/Applications")]
# data: profile folder under Application Support. app: the bundle name, which is also the main process name.
BROWSERS = {
    "chrome": {"data": "Google/Chrome", "app": "Google Chrome"},
    "edge": {"data": "Microsoft Edge", "app": "Microsoft Edge"},
    "brave": {"data": "BraveSoftware/Brave-Browser", "app": "Brave Browser"},
}
ROOTS = ("bookmark_bar", "other", "synced", "workspaces_v2")  # workspaces_v2: Edge only
# Encrypted copies of the local store. Moved aside on write so the browser loads the plain file
# and regenerates them. Account stores (AccountBookmarks, EncryptedAccountBookmarks) are not touched.
# Seen on Windows builds; handled here too in case a macOS build writes them.
ENCRYPTED = ("EncryptedBookmarks2", "EncryptedBookmarks2.bak", "EncryptedBookmarks", "EncryptedBookmarks.bak")
BACKUP_ROOT = os.path.join(SUPPORT, "bookmark-skill-backups")


def die(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


# ---------- locations ----------

def data_dir(b):
    return os.path.join(SUPPORT, BROWSERS[b]["data"])


def profile_names(b):
    try:
        with open(os.path.join(data_dir(b), "Local State"), encoding="utf-8") as f:
            ls = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: v.get("name", "") for k, v in ls.get("profile", {}).get("info_cache", {}).items()}


def resolve_profile(b, prof):
    d = data_dir(b)
    if not os.path.isdir(d):
        die(f"{b} is not installed (no {d})")
    if os.path.isdir(os.path.join(d, prof)):
        return prof
    names = profile_names(b)
    hits = [k for k, v in names.items() if v.lower() == prof.lower()]
    if len(hits) == 1:
        return hits[0]
    die(f"profile '{prof}' not found or ambiguous in {b}. Known: {names}")


def bm_path(b, prof):
    return os.path.join(data_dir(b), prof, "Bookmarks")


# ---------- process control ----------

def is_running(b):
    # -x matches the main process only, not the "<app> Helper" processes.
    return subprocess.run(["pgrep", "-x", BROWSERS[b]["app"]], capture_output=True).returncode == 0


def wait_exit(b, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if not is_running(b):
            return True
        time.sleep(0.5)
    return not is_running(b)


def close_browser(b, force):
    app = BROWSERS[b]["app"]
    # The same quit as Cmd+Q. The first time, macOS asks whether the terminal may control the browser.
    try:
        subprocess.run(["osascript", "-e", f'tell application "{app}" to quit'], capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        pass
    if not wait_exit(b, 20):
        if not force:
            die(f"{app} still running after a graceful quit (an open dialog, or the Automation prompt was "
                f"not approved). Quit it from the Dock, or rerun with --force-kill.")
        subprocess.run(["pkill", "-9", "-x", app], capture_output=True)
        if not wait_exit(b, 10):
            die(f"could not stop {app}")
    time.sleep(1.5)  # let the profile lock release


def ensure_closed(b, args):
    if is_running(b):
        if not args.close:
            die(f"{b} is running. Its open profiles would overwrite the edit on exit. "
                f"Rerun with --close (quits {b}; tabs restore on next launch).")
        close_browser(b, args.force_kill)


def find_app(b):
    for base in APP_DIRS:
        p = os.path.join(base, BROWSERS[b]["app"] + ".app")
        if os.path.isdir(p):
            return p
    return None


def relaunch(b, prof):
    app = find_app(b)
    if not app:
        print(f"WARN: {b} app not found; launch it manually.")
        return
    subprocess.run(["open", "-a", app, "--args", f"--profile-directory={prof}"], capture_output=True)
    print(f"relaunched {b} --profile-directory=\"{prof}\"")


# ---------- model ----------

def load(path):
    if not os.path.isfile(path):
        die(f"no plain Bookmarks file at {path}. If only Encrypted* files exist, this browser "
            f"version stores bookmarks encrypted only and this skill cannot edit them.")
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def checksum(roots):
    # Mirrors Chromium BookmarkCodec: md5 over id (utf8), title (utf16le), type, url, depth-first.
    md5 = hashlib.md5()

    def walk(n):
        md5.update(n["id"].encode("utf-8"))
        md5.update(n.get("name", "").encode("utf-16-le"))
        if n["type"] == "url":
            md5.update(b"url")
            md5.update(n["url"].encode("utf-8"))
        else:
            md5.update(b"folder")
            for c in n.get("children", []):
                walk(c)

    for r in ROOTS:
        if r in roots:
            walk(roots[r])
    return md5.hexdigest()


def walk_all(roots):
    for r in ROOTS:
        if r not in roots:
            continue
        stack = [(roots[r], None)]
        while stack:
            n, p = stack.pop()
            yield n, p
            for c in reversed(n.get("children", [])):
                stack.append((c, n))


def index(roots):
    idx, parent = {}, {}
    for n, p in walk_all(roots):
        idx[n["id"]] = n
        parent[n["id"]] = p
    return idx, parent


def url_nodes(roots):
    return [n for n, _ in walk_all(roots) if n["type"] == "url"]


def now_ts():
    # Chromium time: microseconds since 1601-01-01 UTC
    return str(int((time.time() + 11644473600) * 1_000_000))


class IdGen:
    def __init__(self, idx):
        self.next = max(int(i) for i in idx)

    def node(self, name, url=None):
        self.next += 1
        n = {"date_added": now_ts(), "date_last_used": "0", "guid": str(uuid.uuid4()),
             "id": str(self.next), "name": name, "type": "url" if url else "folder"}
        if url:
            n["url"] = url
        else:
            n["children"] = []
            n["date_modified"] = now_ts()
        return n


def path_of(n, parent):
    parts = []
    p = parent.get(n["id"])
    while p is not None:
        parts.append(p.get("name", ""))
        p = parent.get(p["id"])
    return "/".join(reversed(parts))


# ---------- operations ----------

def apply_ops(data, ops):
    roots = data["roots"]
    idx, parent = index(roots)
    gen = IdGen(idx)
    alias = {}
    root_ids = {roots[r]["id"] for r in ROOTS if r in roots}
    log = []

    def ref(x):
        x = str(x)
        if x in ROOTS:
            return roots[x]
        if x.startswith("$"):
            if x[1:] not in alias:
                raise ValueError(f"unknown alias {x}")
            x = alias[x[1:]]
        if x not in idx:
            raise ValueError(f"unknown id {x}")
        return idx[x]

    def folder(x):
        n = ref(x)
        if n["type"] != "folder":
            raise ValueError(f"{x} is not a folder")
        return n

    def not_root(n):
        if n["id"] in root_ids:
            raise ValueError(f"cannot change root folder {n['name']}")

    def detach(n):
        p = parent[n["id"]]
        p["children"] = [c for c in p["children"] if c is not n]

    def insert(n, p, i):
        ch = p["children"]
        ch.insert(len(ch) if i is None else int(i), n)
        parent[n["id"]] = p

    def forget(n):
        for c in n.get("children", []):
            forget(c)
        idx.pop(n["id"], None)
        parent.pop(n["id"], None)

    def sort_folder(f, folders_first, recursive):
        key = lambda c: ((0 if c["type"] == "folder" else 1) if folders_first else 0, c.get("name", "").lower())
        f["children"].sort(key=key)
        if recursive:
            for c in f["children"]:
                if c["type"] == "folder":
                    sort_folder(c, folders_first, True)

    for i, op in enumerate(ops):
        k = op.get("op")
        try:
            if k == "rename":
                n = ref(op["id"]); not_root(n)
                log.append(f"rename [{n['id']}] '{n['name']}' -> '{op['name']}'")
                n["name"] = op["name"]
            elif k == "set_url":
                n = ref(op["id"])
                if n["type"] != "url":
                    raise ValueError("set_url on a folder")
                log.append(f"set_url [{n['id']}] {n['url']} -> {op['url']}")
                n["url"] = op["url"]
            elif k == "move":
                n = ref(op["id"]); not_root(n); p = folder(op["parent"])
                a = p
                while a is not None:
                    if a is n:
                        raise ValueError("cannot move a folder into itself")
                    a = parent.get(a["id"])
                detach(n); insert(n, p, op.get("index"))
                log.append(f"move [{n['id']}] '{n['name']}' -> '{p['name']}'")
            elif k == "delete":
                n = ref(op["id"]); not_root(n)
                gone = url_nodes({"bookmark_bar": n})
                detach(n); forget(n)
                log.append(f"delete [{n['id']}] '{n['name']}' ({len(gone)} url(s))")
            elif k in ("mkdir", "add"):
                p = folder(op["parent"])
                n = gen.node(op["name"], op.get("url") if k == "add" else None)
                if k == "add" and not op.get("url"):
                    raise ValueError("add needs url")
                idx[n["id"]] = n
                insert(n, p, op.get("index"))
                if op.get("as"):
                    alias[op["as"]] = n["id"]
                log.append(f"{k} [{n['id']}] '{n['name']}' in '{p['name']}'")
            elif k == "sort":
                f = folder(op.get("id", "bookmark_bar"))
                sort_folder(f, op.get("folders_first", True), op.get("recursive", False))
                log.append(f"sort '{f['name']}' recursive={op.get('recursive', False)}")
            elif k == "dedupe":
                scope = {"bookmark_bar": folder(op["id"])} if op.get("id") else roots
                seen = set()
                for n in [u for u in url_nodes(scope)]:
                    key = n["url"].rstrip("/")
                    if key in seen:
                        detach(n); forget(n)
                        log.append(f"dedupe delete [{n['id']}] '{n['name']}' {n['url']}")
                    else:
                        seen.add(key)
            elif k == "delete_empty_folders":
                scope = folder(op.get("id")) if op.get("id") else None
                changed = True
                while changed:
                    changed = False
                    for n, p in list(walk_all({"bookmark_bar": scope} if scope else roots)):
                        if n["type"] == "folder" and not n["children"] and n["id"] not in root_ids \
                                and (scope is None or n is not scope):
                            detach(n); forget(n); changed = True
                            log.append(f"delete empty folder [{n['id']}] '{n['name']}'")
            else:
                raise ValueError(f"unknown op '{k}'")
        except (KeyError, ValueError) as e:
            die(f"op #{i} {op}: {e}")
    return log


# ---------- simplified tree export / import ----------

def to_simple(n):
    if n["type"] == "url":
        return {"id": n["id"], "name": n["name"], "url": n["url"]}
    return {"id": n["id"], "name": n["name"], "children": [to_simple(c) for c in n.get("children", [])]}


def export_simple(data):
    r = data["roots"]
    return {"roots": {k: [to_simple(c) for c in r[k]["children"]] for k in ROOTS if k in r}}


def import_simple(data, simple):
    roots = data["roots"]
    idx, _ = index(roots)
    gen = IdGen(idx)
    root_ids = {roots[r]["id"] for r in ROOTS if r in roots}
    seen = set()

    def build(s):
        if "name" not in s:
            raise ValueError(f"node without name: {s}")
        is_url = "url" in s
        sid = str(s.get("id", ""))
        if sid in root_ids:
            raise ValueError(f"root id {sid} used inside the tree")
        if sid and sid in seen:
            raise ValueError(f"id {sid} appears twice")
        if sid and sid in idx:
            seen.add(sid)
            orig = idx[sid]
            if (orig["type"] == "url") != is_url:
                raise ValueError(f"id {sid} changed between url and folder")
            n = {k: v for k, v in orig.items() if k != "children"}
            n["name"] = s["name"]
            if is_url:
                n["url"] = s["url"]
        else:
            n = gen.node(s["name"], s.get("url"))
        if not is_url:
            n["children"] = [build(c) for c in s.get("children", [])]
        return n

    for r in ROOTS:
        if r in roots:
            if r not in simple.get("roots", {}):
                die(f"tree file is missing root '{r}' (use [] for empty)")
            try:
                roots[r]["children"] = [build(c) for c in simple["roots"][r]]
            except ValueError as e:
                die(str(e))


# ---------- write path ----------

def summary(before, after):
    b = {n["id"]: n for n in url_nodes(before)}
    a = {n["id"]: n for n in url_nodes(after)}
    removed = [{"id": i, "name": n["name"], "url": n["url"]} for i, n in b.items() if i not in a]
    added = [i for i in a if i not in b]
    renamed = [i for i in a if i in b and a[i]["name"] != b[i]["name"]]
    return {"urls_before": len(b), "urls_after": len(a), "added": len(added),
            "renamed_urls": len(renamed), "removed": removed}


def commit(b, prof, data, args):
    path = bm_path(b, prof)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bdir = os.path.join(BACKUP_ROOT, b, prof, stamp)
    os.makedirs(bdir, exist_ok=True)
    for name in ("Bookmarks", "Bookmarks.bak"):
        src = os.path.join(os.path.dirname(path), name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(bdir, name))
    moved = []
    for name in ENCRYPTED:
        src = os.path.join(os.path.dirname(path), name)
        if os.path.isfile(src):
            shutil.move(src, os.path.join(bdir, name))
            moved.append(name)
    data["checksum"] = checksum(data["roots"])
    tmp = path + ".skilltmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=3, ensure_ascii=False)
    os.replace(tmp, path)
    shutil.copy2(path, os.path.join(bdir, "Bookmarks.new"))
    print(f"written: {path}")
    print(f"backup:  {bdir}")
    if moved:
        print(f"moved aside (browser regenerates them): {', '.join(moved)}")
    if args.relaunch:
        relaunch(b, prof)


def run_write(b, prof, args, transform):
    if not args.dry_run:
        ensure_closed(b, args)
    data = load(bm_path(b, prof))
    before = json.loads(json.dumps(data["roots"]))
    log = transform(data)
    for line in log or []:
        print(line)
    s = summary(before, data["roots"])
    print(json.dumps(s, indent=2, ensure_ascii=False))
    if "sync_metadata" in data:
        print("WARN: this profile has sync metadata. Sync may re-add removed items or merge "
              "differently than expected; check the result after relaunch.")
    if args.dry_run:
        print("dry run: nothing written")
        return
    commit(b, prof, data, args)


# ---------- commands ----------

def cmd_profiles(args):
    rows = []
    for b in BROWSERS:
        d = data_dir(b)
        if not os.path.isdir(d):
            continue
        names = profile_names(b)
        running = is_running(b)
        for prof in sorted(os.listdir(d)):
            pd = os.path.join(d, prof)
            if not os.path.isfile(os.path.join(pd, "Bookmarks")):
                continue
            row = {"browser": b, "profile": prof, "name": names.get(prof, ""), "running": running}
            try:
                data = load(os.path.join(pd, "Bookmarks"))
                row["urls"] = len(url_nodes(data["roots"]))
                row["checksum_ok"] = data.get("checksum") == checksum(data["roots"])
                row["sync"] = "sync_metadata" in data
            except (OSError, ValueError, KeyError) as e:
                row["error"] = str(e)
            row["encrypted_copy"] = any(os.path.isfile(os.path.join(pd, e)) for e in ENCRYPTED)
            row["account_store"] = any(os.path.isfile(os.path.join(pd, e))
                                       for e in ("AccountBookmarks", "EncryptedAccountBookmarks"))
            rows.append(row)
    print(json.dumps(rows, indent=2, ensure_ascii=False))


def cmd_tree(args):
    b, prof = args.browser, resolve_profile(args.browser, args.profile)
    data = load(bm_path(b, prof))
    idx, _ = index(data["roots"])
    starts = [idx[args.folder]] if args.folder else [data["roots"][r] for r in ROOTS if r in data["roots"]]

    def walk(n, d):
        pad = "  " * d
        if n["type"] == "url":
            print(f"{pad}[{n['id']}] {n['name']}  <{n['url']}>")
        else:
            print(f"{pad}[{n['id']}] {n['name']}/ ({len(n.get('children', []))})")
            if args.depth is None or d < args.depth:
                for c in n.get("children", []):
                    if c["type"] == "folder" or not args.folders_only:
                        walk(c, d + 1)

    for s in starts:
        walk(s, 0)


def cmd_find(args):
    b, prof = args.browser, resolve_profile(args.browser, args.profile)
    data = load(bm_path(b, prof))
    _, parent = index(data["roots"])
    q = args.query.lower()
    for n, _ in walk_all(data["roots"]):
        if q in n.get("name", "").lower() or q in n.get("url", "").lower():
            print(f"[{n['id']}] {path_of(n, parent)}/{n['name']}  {n.get('url', '(folder)')}")


def cmd_export(args):
    b, prof = args.browser, resolve_profile(args.browser, args.profile)
    data = load(bm_path(b, prof))
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(export_simple(data), f, indent=1, ensure_ascii=False)
    print(f"exported {len(url_nodes(data['roots']))} urls to {args.out}")


def cmd_apply(args):
    b, prof = args.browser, resolve_profile(args.browser, args.profile)
    with open(args.ops, encoding="utf-8") as f:
        ops = json.load(f)
    run_write(b, prof, args, lambda data: apply_ops(data, ops))


def cmd_import(args):
    b, prof = args.browser, resolve_profile(args.browser, args.profile)
    with open(args.tree, encoding="utf-8") as f:
        simple = json.load(f)
    run_write(b, prof, args, lambda data: import_simple(data, simple))


def latest_backup(b, prof):
    d = os.path.join(BACKUP_ROOT, b, prof)
    if not os.path.isdir(d) or not os.listdir(d):
        die(f"no backups in {d}")
    return os.path.join(d, sorted(os.listdir(d))[-1])


def signature(roots):
    _, parent = index(roots)
    return sorted((path_of(n, parent), n.get("name", ""), n.get("url", "")) for n, _ in walk_all(roots))


def cmd_verify(args):
    b, prof = args.browser, resolve_profile(args.browser, args.profile)
    bdir = latest_backup(b, prof)
    expected = load(os.path.join(bdir, "Bookmarks.new"))
    pd = os.path.dirname(bm_path(b, prof))
    if not os.path.isfile(bm_path(b, prof)):
        print("plain Bookmarks file is gone (browser may store encrypted-only); cannot compare")
    else:
        cur = load(bm_path(b, prof))
        same = signature(cur["roots"]) == signature(expected["roots"])
        print(f"plain file matches written edit: {same}")
    written = os.path.getmtime(os.path.join(bdir, "Bookmarks.new"))
    for e in ENCRYPTED[:1]:
        p = os.path.join(pd, e)
        if os.path.isfile(p):
            print(f"{e} regenerated after write: {os.path.getmtime(p) > written}")
        else:
            print(f"{e} not present yet (normal if the browser has not run since the write)")


def cmd_restore(args):
    b, prof = args.browser, resolve_profile(args.browser, args.profile)
    bdir = args.backup or latest_backup(b, prof)
    ensure_closed(b, args)
    pd = os.path.dirname(bm_path(b, prof))
    aside = os.path.join(bdir, "post-edit")
    os.makedirs(aside, exist_ok=True)
    for name in ENCRYPTED:
        p = os.path.join(pd, name)
        if os.path.isfile(p):
            shutil.move(p, os.path.join(aside, name))
    for name in ("Bookmarks", "Bookmarks.bak") + ENCRYPTED:
        src = os.path.join(bdir, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(pd, name))
    print(f"restored {pd} from {bdir}")
    if args.relaunch:
        relaunch(b, prof)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def prof_args(p):
        p.add_argument("-b", "--browser", required=True, choices=list(BROWSERS))
        p.add_argument("-p", "--profile", required=True, help="profile directory or display name")

    def write_args(p):
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--close", action="store_true", help="close the browser if running")
        p.add_argument("--force-kill", action="store_true", help="force-kill if graceful close fails")
        p.add_argument("--relaunch", action="store_true", help="start the profile after writing")

    sub.add_parser("profiles").set_defaults(fn=cmd_profiles)
    p = sub.add_parser("tree"); prof_args(p)
    p.add_argument("--depth", type=int); p.add_argument("--folder"); p.add_argument("--folders-only", action="store_true")
    p.set_defaults(fn=cmd_tree)
    p = sub.add_parser("find"); prof_args(p); p.add_argument("query"); p.set_defaults(fn=cmd_find)
    p = sub.add_parser("export"); prof_args(p); p.add_argument("-o", "--out", required=True); p.set_defaults(fn=cmd_export)
    p = sub.add_parser("apply"); prof_args(p); write_args(p); p.add_argument("--ops", required=True); p.set_defaults(fn=cmd_apply)
    p = sub.add_parser("import"); prof_args(p); write_args(p); p.add_argument("--tree", required=True); p.set_defaults(fn=cmd_import)
    p = sub.add_parser("verify"); prof_args(p); p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("restore"); prof_args(p); p.add_argument("--backup")
    p.add_argument("--close", action="store_true"); p.add_argument("--force-kill", action="store_true")
    p.add_argument("--relaunch", action="store_true"); p.set_defaults(fn=cmd_restore)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
