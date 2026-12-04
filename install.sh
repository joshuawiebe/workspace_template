#!/usr/bin/env bash
# Install, rename or uninstall the wsp CLI.
#
# The script only bootstraps: after this, wsp is a Python 3.11+ program.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="wsp"
NAME_SET=0
PREFIX="/usr/local/bin"
PREFIX_SET=0
PYTHON=""
PYTHON_SET=0
WITH_SETUP=0
WITH_SHELL_INIT=0
WITH_UPGRADE_TIMER=0
WITH_RICH=0
ASSUME_YES=0
INSTALL_PYTHON=0
NO_INSTALL_PYTHON=0
UNINSTALL=0
PURGE=0
STATE_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/wsp"
STATE_FILE="$STATE_DIR/install.json"
PYTHON_BIN=""
STATE_NAME=""
STATE_PREFIX=""

note() { printf 'note: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<EOF
Usage: ./install.sh [options]

  --name NAME      install the command under NAME (default: wsp)
  --alias NAME     synonym for --name
  --prefix DIR     where to put the command (default: /usr/local/bin,
                   falling back to ~/.local/bin when that is not writable)
  --python PATH    use this Python 3.11+ interpreter
  --install-python install Python 3.11+ automatically when it is missing
  --no-install-python
                   never install Python; print instructions instead
  --rich           install rich into the wsp vendor directory for nicer tables
  --setup          also run "$NAME init --customize" in this checkout
  --shell-init     add the folder-jump hook to ~/.bashrc and ~/.zshrc
  --upgrade-timer  install a weekly systemd user timer that runs "$NAME upgrade"
  --uninstall      remove the command, completion, timer and shell hook
  --purge          with --uninstall, also remove ~/.local/share/wsp
  -y, --yes        assume yes for prompts (useful in scripts)
  -h, --help       show this help

Examples:
  ./install.sh --setup
  ./install.sh --name ws --shell-init
  ./install.sh --rich
  ./install.sh --uninstall
  ./install.sh --uninstall --purge
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --name|--alias) NAME="${2:?$1 needs a value}"; NAME_SET=1; shift 2 ;;
    --prefix) PREFIX="${2:?--prefix needs a value}"; PREFIX_SET=1; shift 2 ;;
    --python) PYTHON="${2:?--python needs a value}"; PYTHON_SET=1; shift 2 ;;
    --install-python) INSTALL_PYTHON=1; shift ;;
    --no-install-python) NO_INSTALL_PYTHON=1; shift ;;
    --rich) WITH_RICH=1; shift ;;
    --setup) WITH_SETUP=1; shift ;;
    --shell-init) WITH_SHELL_INIT=1; shift ;;
    --upgrade-timer) WITH_UPGRADE_TIMER=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --purge) PURGE=1; shift ;;
    -y|--yes) ASSUME_YES=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

case "$NAME" in
  ""|.*|[0-9-]*|*[!A-Za-z0-9._-]*) die "invalid command name: $NAME" ;;
esac

state_read() {
  local file="${1:-$STATE_FILE}"
  [[ -f "$file" ]] || return 1
  if command -v python3 >/dev/null 2>&1; then
    STATE_NAME=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("name", ""))' "$file" 2>/dev/null || true)
    STATE_PREFIX=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("prefix", ""))' "$file" 2>/dev/null || true)
  else
    STATE_NAME=$(sed -n 's/.*"name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$file" | head -n 1)
    STATE_PREFIX=$(sed -n 's/.*"prefix"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$file" | head -n 1)
  fi
  [[ -n "$STATE_NAME" || -n "$STATE_PREFIX" ]]
}

if [[ "$PURGE" -eq 1 ]]; then
  UNINSTALL=1
fi

if [[ "$UNINSTALL" -eq 1 ]]; then
  state_file="$STATE_DIR/install-$NAME.json"
  [[ -f "$state_file" ]] || state_file="$STATE_FILE"
  if state_read "$state_file"; then
    [[ "$NAME_SET" -eq 0 && -n "$STATE_NAME" ]] && NAME="$STATE_NAME"
    [[ "$PREFIX_SET" -eq 0 && -n "$STATE_PREFIX" ]] && PREFIX="$STATE_PREFIX"
  fi
  target="$PREFIX/$NAME"
  removed=0

  if [[ -e "$target" || -L "$target" ]]; then
    rm -f "$target"
    echo "removed $target"
    removed=1
  fi

  for dir in /etc/bash_completion.d "${XDG_DATA_HOME:-$HOME/.local/share}/bash-completion/completions"; do
    if [[ -f "$dir/$NAME" ]]; then
      if rm -f "$dir/$NAME" 2>/dev/null; then
        echo "removed completion $dir/$NAME"
      else
        note "could not remove $dir/$NAME (try sudo)"
      fi
      removed=1
    fi
  done

  unit_dir="$HOME/.config/systemd/user"
  if [[ -f "$unit_dir/$NAME-upgrade.timer" || -f "$unit_dir/$NAME-upgrade.service" ]]; then
    if command -v systemctl >/dev/null 2>&1; then
      systemctl --user disable --now "$NAME-upgrade.timer" >/dev/null 2>&1 || true
      systemctl --user daemon-reload >/dev/null 2>&1 || true
    fi
    rm -f "$unit_dir/$NAME-upgrade.timer" "$unit_dir/$NAME-upgrade.service"
    echo "removed $NAME upgrade timer"
    removed=1
  fi

  line="eval \"\$($NAME shell-init --name $NAME)\""
  short_line="eval \"\$($NAME shell-init)\""
  comment="# wsp: \`$NAME <folder>\` jumps into that submodule"
  for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
    [[ -f "$rc" ]] || continue
    if grep -qF "$line" "$rc" 2>/dev/null || grep -qF "$short_line" "$rc" 2>/dev/null || grep -qF "$comment" "$rc" 2>/dev/null; then
      grep -vF "$line" "$rc" | grep -vF "$short_line" | grep -vF "$comment" > "$rc.wsp-tmp" || true
      mv "$rc.wsp-tmp" "$rc"
      echo "removed shell integration from $rc"
      removed=1
    fi
  done

  if [[ "$PURGE" -eq 1 ]]; then
    rm -rf "$STATE_DIR"
    echo "removed $STATE_DIR"
  else
    rm -f "$STATE_DIR/install-$NAME.json" "$STATE_FILE"
  fi

  if [[ "$removed" -eq 0 ]]; then
    note "nothing found for $NAME"
  fi
  echo "uninstalled $NAME (the repository was left untouched)"
  exit 0
fi

find_python() {
  local candidates=() candidate path
  if [[ -n "$PYTHON" ]]; then
    candidates=("$PYTHON")
  else
    candidates=(python3.14 python3.13 python3.12 python3.11 python3)
  fi
  for candidate in "${candidates[@]}"; do
    path=$(command -v "$candidate" 2>/dev/null || true)
    [[ -n "$path" ]] || continue
    if "$path" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
      PYTHON_BIN="$path"
      return 0
    fi
  done
  return 1
}

python_hint() {
  cat >&2 <<'EOF'
Python 3.11+ is required. Install it with one of:
  Ubuntu/Debian: sudo apt-get install -y python3 python3-venv python3-pip
  Fedora/RHEL:   sudo dnf install -y python3 python3-pip
  Arch:          sudo pacman -S --needed python
  openSUSE:      sudo zypper install -y python3
  Alpine:        sudo apk add --no-cache python3 py3-pip
  macOS:         brew install python@3.11
  Any OS:        uv python install 3.11
EOF
}

run_privileged() {
  if [[ "$EUID" -eq 0 ]]; then
    "$@"
  elif command -v sudo >/dev/null 2>&1; then
    sudo "$@"
  else
    die "root or sudo is required to install Python"
  fi
}

install_python() {
  if [[ "$(uname -s)" == "Darwin" ]]; then
    command -v brew >/dev/null 2>&1 || die "Homebrew not found; install it from https://brew.sh, then run: brew install python@3.11"
    brew install python@3.11 || brew install python
  elif command -v apt-get >/dev/null 2>&1; then
    run_privileged apt-get update || true
    run_privileged apt-get install -y python3 python3-venv python3-pip || true
    run_privileged apt-get install -y python3.11 python3.11-venv || true
  elif command -v dnf >/dev/null 2>&1; then
    run_privileged dnf install -y python3.11 || run_privileged dnf install -y python3 || true
  elif command -v yum >/dev/null 2>&1; then
    run_privileged yum install -y python3.11 || run_privileged yum install -y python3 || true
  elif command -v pacman >/dev/null 2>&1; then
    run_privileged pacman -S --needed --noconfirm python
  elif command -v zypper >/dev/null 2>&1; then
    run_privileged zypper --non-interactive install python3
  elif command -v apk >/dev/null 2>&1; then
    run_privileged apk add --no-cache python3 py3-pip
  else
    die "no supported package manager found"
  fi
  hash -r
  find_python
}

if ! find_python; then
  if [[ "$PYTHON_SET" -eq 1 ]]; then
    die "--python $PYTHON is not Python 3.11 or newer"
  fi
  if [[ "$NO_INSTALL_PYTHON" -eq 1 ]]; then
    python_hint
    exit 1
  fi
  if [[ "$INSTALL_PYTHON" -eq 1 || "$ASSUME_YES" -eq 1 ]]; then
    install_python || { python_hint; die "could not install Python 3.11+"; }
  elif [[ -t 0 ]]; then
    printf 'Python 3.11+ is required but not found.\nInstall it now? [y/N] '
    read -r answer || true
    case "$answer" in
      y|Y|yes|YES) install_python || { python_hint; die "could not install Python 3.11+"; } ;;
      *) python_hint; exit 1 ;;
    esac
  else
    python_hint
    die "Python 3.11+ not found; re-run with --install-python"
  fi
fi

if [[ "$PREFIX_SET" -eq 0 && ( ! -d "$PREFIX" || ! -w "$PREFIX" ) ]]; then
  PREFIX="${XDG_BIN_HOME:-$HOME/.local/bin}"
  echo "note: /usr/local/bin is not writable; using $PREFIX"
fi
mkdir -p "$PREFIX"

if [[ "$WITH_RICH" -eq 1 ]]; then
  vendor="${XDG_DATA_HOME:-$HOME/.local/share}/wsp/vendor"
  mkdir -p "$vendor"
  if ! "$PYTHON_BIN" -m pip --version >/dev/null 2>&1; then
    "$PYTHON_BIN" -m ensurepip --upgrade >/dev/null 2>&1 || true
  fi
  if "$PYTHON_BIN" -m pip install --quiet --upgrade --disable-pip-version-check --target "$vendor" rich; then
    echo "installed rich into $vendor"
  else
    note "rich install failed; wsp falls back to plain output"
  fi
fi

chmod +x "$ROOT/bin/wsp"
target="$PREFIX/$NAME"
if [[ -d "$target" ]]; then
  die "$target is a directory; choose another --name or --prefix"
fi
if [[ -e "$target" && ! -L "$target" ]]; then
  if [[ "$ASSUME_YES" -eq 1 ]]; then
    backup="$target.bak.$(date +%s)"
    cp -a "$target" "$backup"
    note "backed up $target -> $backup"
  elif [[ -t 0 ]]; then
    printf '%s exists; overwrite? [y/N] ' "$target"
    read -r answer || true
    case "$answer" in
      y|Y|yes|YES) backup="$target.bak.$(date +%s)"; cp -a "$target" "$backup"; note "backed up $target -> $backup" ;;
      *) die "not overwriting $target" ;;
    esac
  else
    die "$target exists; pass --yes to overwrite"
  fi
fi

[[ -L "$target" ]] && rm -f "$target"
cat > "$target" <<EOF
#!/bin/sh
export WSP_PROGRAM="$NAME"
exec "$PYTHON_BIN" "$ROOT/bin/wsp" "\$@"
EOF
chmod +x "$target"
echo "installed $target (using $PYTHON_BIN)"

case ":$PATH:" in
  *":$PREFIX:"*) ;;
  *) note "$PREFIX is not on PATH; add it to your shell profile" ;;
esac

install_completion() {
  local target_dir="$1"
  [[ -d "$target_dir" && -w "$target_dir" ]] || return 1
  local completion="$target_dir/$NAME"
  sed "s/^complete -F _wsp .*/complete -F _wsp $NAME/" "$ROOT/completions/wsp.bash" > "$completion" 2>/dev/null || return 1
  chmod 644 "$completion"
  echo "installed completion $completion"
}

if [[ -f "$ROOT/completions/wsp.bash" ]]; then
  if ! install_completion /etc/bash_completion.d; then
    user_dir="${XDG_DATA_HOME:-$HOME/.local/share}/bash-completion/completions"
    mkdir -p "$user_dir"
    install_completion "$user_dir" || note "completion skipped"
  fi
fi

if [[ "$WITH_SHELL_INIT" -eq 1 ]]; then
  line="eval \"\$($NAME shell-init --name $NAME)\""
  comment="# wsp: \`$NAME <folder>\` jumps into that submodule"
  for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
    [[ -f "$rc" ]] || continue
    if grep -qF "$line" "$rc" 2>/dev/null; then
      echo "shell integration already present in $rc"
    else
      printf '\n%s\n%s\n' "$comment" "$line" >>"$rc"
      echo "added shell integration to $rc"
    fi
  done
fi

if [[ "$WITH_UPGRADE_TIMER" -eq 1 ]]; then
  if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    unit_dir="$HOME/.config/systemd/user"
    mkdir -p "$unit_dir"
    cat >"$unit_dir/$NAME-upgrade.service" <<UNIT
[Unit]
Description=Upgrade $NAME from the template repository

[Service]
Type=oneshot
ExecStart=$PREFIX/$NAME upgrade --quiet
UNIT
    cat >"$unit_dir/$NAME-upgrade.timer" <<UNIT
[Unit]
Description=Weekly $NAME upgrade

[Timer]
OnCalendar=weekly
Persistent=true

[Install]
WantedBy=timers.target
UNIT
    systemctl --user daemon-reload || true
    systemctl --user enable --now "$NAME-upgrade.timer" || note "could not enable $NAME-upgrade.timer"
    echo "installed weekly $NAME upgrade timer"
  else
    echo "systemd user session not available; add this to cron instead:"
    echo "  0 4 * * 1 $PREFIX/$NAME upgrade --quiet"
  fi
fi

mkdir -p "$STATE_DIR"
"$PYTHON_BIN" - "$STATE_DIR/install-$NAME.json" "$NAME" "$PREFIX" "$PYTHON_BIN" "$ROOT" <<'PY'
import json
import sys

path, name, prefix, python, root = sys.argv[1:6]
with open(path, "w") as handle:
    json.dump(
        {"name": name, "prefix": prefix, "python": python, "root": root},
        handle,
        indent=2,
        sort_keys=True,
    )
    handle.write("\n")
PY
cp "$STATE_DIR/install-$NAME.json" "$STATE_FILE"

if [[ "$WITH_SETUP" -eq 1 ]]; then
  "$PREFIX/$NAME" --root "$ROOT" init --customize
fi

cat <<EOF

Next steps:
  $NAME status          # submodules, branches, dirty state
  $NAME tui             # interactive dashboard (arrow keys)
  $NAME add <url>       # add a project as a submodule
  $NAME import          # import all GitHub repositories from an account
  $NAME update          # fast-forward everything and commit the bumps
  $NAME doctor          # preflight checks
  $NAME upgrade         # update $NAME from the template repository

Shortcuts:
  $NAME <folder>        # cd into a submodule (after shell-init)
  $NAME status <folder> # status card for one submodule
  $NAME <folder> log    # any git command, run in that folder
  cd "\$($NAME cd <folder>)"

Nicer tables (optional):
  ./install.sh --rich              # installs rich into ~/.local/share/wsp/vendor

Enable the folder jump:
  eval "\$($NAME shell-init)"      # add to ~/.bashrc or ~/.zshrc
  ./install.sh --shell-init        # or let this script append it

Rename or remove:
  ./install.sh --name ws           # install a second command name
  ./install.sh --uninstall         # remove this command and its hooks
  ./install.sh --uninstall --purge # also remove the vendor directory

Keep $NAME current automatically:
  ./install.sh --upgrade-timer     # weekly systemd user timer

Tests live on the dev branch: python3 -m unittest discover -s tests
EOF
