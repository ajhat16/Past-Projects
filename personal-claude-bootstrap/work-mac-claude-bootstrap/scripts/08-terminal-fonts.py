#!/usr/bin/env python3
"""Step 8: Fira Code, and the font in Terminal, VS Code and IntelliJ."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import common as c  # noqa: E402

ap = c.parser(__doc__)
for flag in ("--skip-font", "--skip-terminal", "--skip-vscode", "--skip-intellij"):
    ap.add_argument(flag, action="store_true")
# Overrides, used by tests so nothing real is touched.
ap.add_argument("--font-dir")
ap.add_argument("--vscode-settings")
ap.add_argument("--jetbrains-root")
args = c.start(ap)

FIRA_VERSION = "6.2"
FIRA_URL = "https://github.com/tonsky/FiraCode/releases/download/{0}/Fira_Code_v{0}.zip".format(FIRA_VERSION)
FIRA_SHA256 = "0949915ba8eb24d89fd93d10a7ff623f42830d7c5ffc3ecbf960e4ecad3e3e79"   # checked when this bundle was built
SUPPORT = os.path.expanduser("~/Library/Application Support")

# ---- 1. Fira Code ------------------------------------------------------------------------------
if not args.skip_font:
    c.step("Fira Code " + FIRA_VERSION)
    font_dir = args.font_dir or os.path.expanduser("~/Library/Fonts")
    places = [font_dir] if args.font_dir else [font_dir, "/Library/Fonts"]
    if any(n.startswith("FiraCode") for d in places if os.path.isdir(d) for n in os.listdir(d)):
        c.ok("Fira Code already installed")
    elif c.DRY:
        c.plan("download {}, check its SHA-256, install per-user into {}".format(FIRA_URL, font_dir))
    else:
        tmp = tempfile.mkdtemp(prefix="firacode-")
        try:
            archive = os.path.join(tmp, "firacode.zip")
            # curl, not urllib: it trusts the system keychain, which holds a company proxy's root certificate.
            if c.run(["curl", "-fsSL", "-o", archive, FIRA_URL]) != 0:
                sys.exit("could not download " + FIRA_URL)
            with open(archive, "rb") as f:
                digest = hashlib.sha256(f.read()).hexdigest()
            if digest != FIRA_SHA256:
                sys.exit("Fira Code zip hash mismatch: " + digest)
            c.ensure_dir(font_dir)
            with zipfile.ZipFile(archive) as z:
                for name in z.namelist():
                    if name.startswith("ttf/") and name.endswith(".ttf"):
                        with z.open(name) as src, open(os.path.join(font_dir, os.path.basename(name)), "wb") as dst:
                            shutil.copyfileobj(src, dst)
            c.ok("installed Fira Code to " + font_dir)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

# ---- 2. Terminal.app: font of the default profile ----------------------------------------------
if not args.skip_terminal:
    c.step("Terminal")
    setting = 'tell application "Terminal" to {} font name of default settings'
    if c.DRY:
        c.plan('osascript: set the font of the default Terminal profile to "FiraCode-Regular"')
    elif not shutil.which("osascript"):
        c.warn("osascript not found; this step needs macOS")
    elif c.output(["osascript", "-e", setting.format("get")]).strip() == "FiraCode-Regular":
        c.note("  unchanged: Terminal default profile")
    else:
        # The first run asks whether this terminal may control Terminal (Automation).
        done = subprocess.run(["osascript", "-e", setting.format("set") + ' to "FiraCode-Regular"'], capture_output=True)
        if done.returncode == 0:
            c.ok("Terminal default profile uses Fira Code")
        else:
            c.warn("could not set the Terminal font. Set it in Terminal > Settings > Profiles > Font.")
    if os.path.exists(os.path.expanduser("~/Library/Preferences/com.googlecode.iterm2.plist")):
        c.note("  iTerm2 found: set the font by hand in Settings > Profiles > Text > Font.")


# ---- 3. VS Code: edit the text so comments and trailing commas survive -------------------------
def set_jsonc_key(text, key, literal):
    pattern = '("' + re.escape(key) + r'"\s*:\s*)(true|false|null|"[^"]*"|-?\d+(\.\d+)?)'
    if re.search(pattern, text):
        return re.sub(pattern, lambda m: m.group(1) + literal, text, count=1)
    fresh = '{\n    "' + key + '": ' + literal + '\n}\n'
    brace = text.find("{")
    if brace < 0 or re.match(r"^\s*\{\s*\}\s*$", text):
        return fresh
    return text[:brace + 1] + '\n    "' + key + '": ' + literal + "," + text[brace + 1:]


if not args.skip_vscode:
    c.step("VS Code font")
    path = args.vscode_settings or os.path.join(SUPPORT, "Code", "User", "settings.json")
    if not args.vscode_settings and not os.path.isdir(os.path.join(SUPPORT, "Code")):
        c.warn("No VS Code settings folder yet. Start VS Code once, then re-run this step.")
    else:
        text = c.read_text(path) if os.path.isfile(path) else "{}"
        if not text.strip():
            text = "{}"
        new = set_jsonc_key(text, "editor.fontFamily", "\"'Fira Code', Menlo, Monaco, 'Courier New', monospace\"")
        new = set_jsonc_key(new, "editor.fontLigatures", "true")
        if new == text:
            c.note("  unchanged: " + path)
        else:
            c.backup_file(path)
            c.write_text(path, new)
            if not c.DRY:
                c.ok("wrote " + path)


# ---- 4. IntelliJ: editor-font.xml in each installed IDE config folder --------------------------
def set_xml_option(component, name, value):
    node = component.find("option[@name='{}']".format(name))
    if node is None:
        node = ET.SubElement(component, "option", {"name": name})
    node.set("value", value)


if not args.skip_intellij:
    c.step("IntelliJ font")
    root = args.jetbrains_root or os.path.join(SUPPORT, "JetBrains")
    if not args.jetbrains_root and subprocess.run(["pgrep", "-x", "idea"], capture_output=True).returncode == 0:
        c.warn("IntelliJ is running. Quit it, then re-run this step with --skip-font --skip-terminal --skip-vscode.")
    else:
        names = sorted(os.listdir(root)) if os.path.isdir(root) else []
        dirs = [os.path.join(root, n) for n in names if re.match(r"^(IntelliJIdea|IdeaIC)\d", n)]
        if not dirs:
            c.warn("No IntelliJ config folder yet. Start IntelliJ once, quit it, then re-run this step.")
        for d in dirs:
            path = os.path.join(d, "options", "editor-font.xml")
            if os.path.isfile(path):
                tree = ET.parse(path, ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
                app = tree.getroot()
                comp = app.find(".//component[@name='DefaultFont']")
                before = ET.tostring(app)
                if comp is None:
                    comp = ET.SubElement(app, "component", {"name": "DefaultFont"})
                set_xml_option(comp, "FONT_FAMILY", "Fira Code")
                set_xml_option(comp, "USE_LIGATURES", "true")
                if ET.tostring(app) == before:
                    c.note("  unchanged: " + path)
                    continue
                c.backup_file(path)
                if c.DRY:
                    c.plan("update " + path)
                else:
                    ET.indent(tree, space="  ")
                    tree.write(path, encoding="utf-8", xml_declaration=False)
                    c.ok("updated " + path)
            else:
                c.write_text(path, '<application>\n  <component name="DefaultFont">\n    <option name="VERSION" value="1" />\n'
                                   '    <option name="FONT_FAMILY" value="Fira Code" />\n'
                                   '    <option name="USE_LIGATURES" value="true" />\n  </component>\n</application>\n')
                if not c.DRY:
                    c.ok("created " + path)

c.note("")
c.note("Verify: open a new Terminal window. It uses Fira Code.")
c.note("Open a file in VS Code and in IntelliJ and check that ligatures show (try ->, =>, !=).")
c.note("Unverified: the Terminal font command, and whether the IntelliJ terminal follows the editor font.")
c.note("Check Terminal > Settings > Profiles and IntelliJ Settings > Editor > Font if either is wrong.")
