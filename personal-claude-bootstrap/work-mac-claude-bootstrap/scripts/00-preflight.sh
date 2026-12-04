#!/bin/sh
# Step 0: report what is installed. Changes nothing. Plain sh, so it runs before python3 is known to exist.

echo '[step] preflight'
if [ "$(uname -s)" != 'Darwin' ]; then echo '  warn: These scripts target macOS. Stop and tell the user.'; fi
echo "  macOS: $(sw_vers -productVersion 2>/dev/null)   arch: $(uname -m)   shell: $SHELL"

clt=no
if xcode-select -p >/dev/null 2>&1; then clt=yes; fi
echo "  Xcode Command Line Tools: $clt   (provide git and python3; install with: xcode-select --install)"
echo ''

row() {
    tool=$1; needed=$2; how=$3
    path=$(command -v "$tool" 2>/dev/null)
    state=found
    if [ -z "$path" ]; then state=MISSING; fi
    # /usr/bin/git and /usr/bin/python3 are stubs that open an install dialog until the Command Line Tools exist.
    case "$path" in /usr/bin/git|/usr/bin/python3) if [ "$clt" = no ]; then state=MISSING; fi ;; esac
    ver=''
    if [ "$state" = found ] && [ "$4" = version ]; then ver=$("$tool" --version 2>&1 | head -n 1); fi
    printf '%-8s %-8s %-30s %-34s %s\n' "$tool" "$state" "$needed" "$how" "$ver"
}

row claude  'everything'                '(already installed, you are running it)' version
row git     'statusline, guards, vault' 'xcode-select --install'                  version
row python3 'every step script, hooks'  'xcode-select --install'                  version
row node    'statusline (npx)'          'brew install node'                       version
row brew    '--install-missing'         'https://brew.sh or company portal'
row code    'step 8 (VS Code font)'     'brew install --cask visual-studio-code'

obsidian=MISSING
if [ -d '/Applications/Obsidian.app' ] || [ -d "$HOME/Applications/Obsidian.app" ]; then obsidian=found; fi
printf '%-8s %-8s %-30s %s\n' 'Obsidian' "$obsidian" 'step 7 (vault)' 'brew install --cask obsidian'

echo ''
echo 'Step 7 needs Python 3.10 or newer (brew install python@3.13); the Command Line Tools ship 3.9.'
echo 'Missing tools are installed by the step that needs them when you pass --install-missing.'
echo 'On a managed Mac, Homebrew may be restricted: use the company software portal instead.'
