#!/usr/bin/env bash
# Install the wsp CLI: symlink into PATH, bash completion, optional shell hook and timer.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="/usr/local/bin"
WITH_SETUP=0
WITH_SHELL_INIT=0
WITH_UPGRADE_TIMER=0

usage() {
  cat <<'EOF'
Usage: ./install.sh [options]

  --prefix DIR     where to put the `wsp` symlink (default: /usr/local/bin)
  --setup          also run `wsp init --customize` in this checkout
  --shell-init     add `eval "$(wsp shell-init)"` to ~/.bashrc and ~/.zshrc
  --upgrade-timer  install a weekly systemd user timer that runs `wsp upgrade`
  -h, --help       show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix) PREFIX="${2:?--prefix needs a value}"; shift 2 ;;
    --setup) WITH_SETUP=1; shift ;;
    --shell-init) WITH_SHELL_INIT=1; shift ;;
    --upgrade-timer) WITH_UPGRADE_TIMER=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 1 ;;
  esac
done

python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || {
  echo "error: python 3.11 or newer is required (found $(python3 -V 2>&1))" >&2
  exit 1
}

chmod +x "$ROOT/bin/wsp"
mkdir -p "$PREFIX"
ln -sfn "$ROOT/bin/wsp" "$PREFIX/wsp"
echo "linked $PREFIX/wsp -> $ROOT/bin/wsp"

install_completion() {
  local target_dir="$1"
  [[ -d "$target_dir" ]] || return 1
  install -m 644 "$ROOT/completions/wsp.bash" "$target_dir/wsp" 2>/dev/null || return 1
  echo "installed completion $target_dir/wsp"
}

if [[ -f "$ROOT/completions/wsp.bash" ]]; then
  if ! install_completion /etc/bash_completion.d; then
    user_dir="${XDG_DATA_HOME:-$HOME/.local/share}/bash-completion/completions"
    mkdir -p "$user_dir"
    install_completion "$user_dir" || echo "completion skipped"
  fi
fi

if [[ "$WITH_SHELL_INIT" -eq 1 ]]; then
  for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
    [[ -f "$rc" ]] || continue
    if grep -q 'eval "$(wsp shell-init)"' "$rc" 2>/dev/null; then
      echo "shell integration already present in $rc"
    else
      printf '\n# wsp: `wsp <folder>` jumps into that submodule\neval "$(wsp shell-init)"\n' >>"$rc"
      echo "added shell integration to $rc"
    fi
  done
fi

if [[ "$WITH_UPGRADE_TIMER" -eq 1 ]]; then
  if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    unit_dir="$HOME/.config/systemd/user"
    mkdir -p "$unit_dir"
    cat >"$unit_dir/wsp-upgrade.service" <<UNIT
[Unit]
Description=Upgrade wsp from the template repository

[Service]
Type=oneshot
ExecStart=$PREFIX/wsp upgrade --quiet
UNIT
    cat >"$unit_dir/wsp-upgrade.timer" <<UNIT
[Unit]
Description=Weekly wsp upgrade

[Timer]
OnCalendar=weekly
Persistent=true

[Install]
WantedBy=timers.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable --now wsp-upgrade.timer
    echo "installed weekly wsp upgrade timer"
  else
    echo "systemd user session not available; add this to cron instead:"
    echo "  0 4 * * 1 $PREFIX/wsp upgrade --quiet"
  fi
fi

if [[ "$WITH_SETUP" -eq 1 ]]; then
  "$PREFIX/wsp" --root "$ROOT" init --customize
fi

cat <<EOF

Next steps:
  wsp status          # submodules, branches, dirty state
  wsp add <url>       # add a project as a submodule
  wsp update          # fast-forward everything and commit the bumps
  wsp doctor          # preflight checks
  wsp upgrade         # update wsp from the template repository

Shortcuts:
  wsp <folder>        # cd into a submodule (after shell-init)
  wsp status <folder> # status card for one submodule
  wsp <folder> log    # any git command, run in that folder
  cd "\$(wsp cd <folder>)"

Enable the folder jump:
  eval "\$(wsp shell-init)"        # add to ~/.bashrc or ~/.zshrc
  ./install.sh --shell-init        # or let this script append it

Keep wsp current automatically:
  ./install.sh --upgrade-timer     # weekly systemd user timer

Tests live on the dev branch: python3 -m unittest discover -s tests
EOF
