# Project memory — joshuawiebe (homelab + wsp)

## Shape
- Docker Compose stack, one folder per service under `services/`: traefik, nextcloud, vaultwarden,
  adguard_home, gotify, uptime_kuma, watchtower, zoraxy.
- `bin/homelab` is the single entry point: a ~1200-line, stdlib-only Python 3.11+ CLI
  (up/down/restart/status/logs/urls/config/doctor/snapshot/install).
  `.automations/*.sh` are 3-line shims; `auto_backup/` was deleted as superseded.
- Tests: `python3 -m unittest discover -s tests` — 34 tests, no docker daemon needed.

## Facts that were expensive to learn
- `docker compose -f X config` validates YAML **without** a running daemon. Used as the
  verification harness for compose edits, and in the test suite when docker exists.
- The ACME resolver is named `dns`, shared by every service label and by traefik's flags.
  The lego provider env var is `IPV64_API_KEY` (the template used to say IPV64_TOKEN — that
  mismatch alone produced zero certificates).
- Dashboard auth uses `basicauth.usersfile=/etc/traefik/users`. Bcrypt hashes contain `$`,
  and Compose interpolates `$` inside `.env` values *and* label values, so inline
  `user:hash` cannot work reliably.
- `((VAR++))` under `set -e` exits when VAR was 0 (returns the old value). Use `VAR=$((VAR+1))`.
  This silently killed start.sh/stop.sh/config.sh after one iteration.
- `homelab up` with no explicit services skips a second 80/443 binder with a notice; only
  naming both proxies explicitly raises a conflict error.
- Nextcloud behind the proxy needs TRUSTED_PROXIES, OVERWRITEPROTOCOL, OVERWRITEHOST and
  APACHE_DISABLE_REWRITE_IP, otherwise "untrusted domain" / redirect loops.

## User hardware plan (Nov 2026)
- NUC: NVMe (OS) + 1 TB SATA SSD (`/srv/homelab`), 16 GB RAM. Wants Proxmox as a thin
  admin layer with one Docker VM, pass-through of the 1 TB disk, LVM-thin on the NVMe.
- Pi 5: microSD OS (flagged: weakest link), several SSD/HDD to be pooled. Intended restic
  target with a pull model, plus AdGuard/alerting. Offsite: Hetzner Storage Box.
- Preferences: CLI-driven tooling, minimal dependencies, no invented image tags.

## wsp repo (joshuawiebe/wsp, this checkout)
- One command only: `wsp` (no second short alias and `.automations/` were removed in
  v1.0.0). `wsp <folder>` cds after `eval "$(wsp shell-init)"`; `wsp status <folder>`
  prints the same status card; `wsp <folder> log` runs git there. `wsp cd <folder>`
  prints the path.
- Distribution is **template-only, no PyPI/npm**: the CLI ships in the repo and
  `wsp upgrade` fetches the template repo, compares VERSION and updates only
  `bin/wsp`, `install.sh`, `completions/wsp.bash`. `.wsp-upstream.json` holds hashes;
  local edits are kept, conflicts become `<file>.wsp-new`, `--force` backs up to
  `.wsp-backup/`. `wsp init` seeds the manifest; without one, `upgrade` uses the
  upstream tag `v<local version>` as the baseline. `install.sh --upgrade-timer`
  installs a weekly systemd user timer.
- v1.1.0 adds `wsp tui` (curses dashboard: j/k, enter, u/U, s, d, r, ?, q) and optional
  `rich` tables. `./install.sh --rich` pip-installs rich into
  `${XDG_DATA_HOME:-~/.local/share}/wsp/vendor`; `bin/wsp` adds that dir to `sys.path`
  and falls back to plain output. `wsp upgrade --json` emits
  `{"current","latest","update"}` for `--check`.
- v1.2.0 adds `wsp import`: lists repos via `gh repo list` or the GitHub REST API,
  skips the workspace/forks/archived/templates/hidden/duplicates, then `add_submodule`
  for each and one optional commit/push. `--owner`, `--ssh`/`--https`, filters,
  `--limit`, `--json`, `--yes`. `WSP_GITHUB_API` overrides the API base (tests use a
  local HTTP server; never hit github.com in tests). `.github/workflows/import-repos.yml`
  runs it from Actions with a `GH_PAT` secret (GITHUB_TOKEN cannot list the account).
- v1.2.0 makes `install.sh` a real bootstrap: it asks before installing Python 3.11+
  (apt/dnf/yum/pacman/zypper/apk/brew), supports `--install-python` /
  `--no-install-python`, `--python PATH`, `--name`/`--alias`, `--uninstall`,
  `--purge`. Installed command is a wrapper with `WSP_PROGRAM=<name>`; `bin/wsp`
  reads it so `ws --version` and `ws shell-init` use the alias. State:
  `~/.local/share/wsp/install-<name>.json` plus `install.json` (last install).
- Branches: `main` is the product only (no tests), `dev` has the product + `tests/` +
  `.github/workflows/test.yml` + `tests/release.py` + `AGENTS.md` + `.openhands/memory/`.
  Release:
  `python3 tests/release.py --version X.Y.Z` runs the suite, builds the dev tree minus
  `tests`, the test workflow, `AGENTS.md` and `.openhands` with a temp index, commits to
  main, tags, pushes and creates the GitHub Release (gh, then API with GITHUB_TOKEN).
- v1.3.0 adds automatic `gh` bootstrap to `wsp import`: missing `gh` asks to
  install through the detected package manager; an installed but unauthenticated
  `gh` starts `gh auth login --hostname github.com --web --git-protocol ssh`.
  `--yes` accepts those offers only on a real TTY; `--dry-run`, `--json`,
  `--source api` and non-interactive runs never install/log in. `--source gh`
  forces the CLI path; `gh config get git_protocol` selects SSH when configured;
  the first browser login also selects SSH. `doctor` reports the optional CLI.
- Tests: `python3 -m unittest discover -s tests` — 70 tests, real temp git repos,
  fake `gh`/package-manager scripts and a local REST server; no real network.
  Global flags (`--root`, `--dry-run`, `-v`) are also accepted after
  the subcommand via a shared argparse parent.
- Gotchas learned: this clone is single-branch (`remote.origin.fetch` only maps main),
  so `git fetch origin dev` does **not** create `origin/dev`; fetch
  `+refs/heads/dev:refs/remotes/origin/dev`. `git commit-tree` takes no leading `git`.
  The `gh` CLI may be installed but not logged in; the git credential helper can
  still exchange a token for pushes and `gh release create` via `GH_TOKEN`.
  GitHub credentials can expire mid-session (API 401, git push "Invalid username or token");
  re-auth before releasing. A read-only token still lets `git ls-remote` succeed,
  so test a push before assuming auth is good.
- Local-path submodules are refused unless `protocol.file.allow=always`; tests set it
  through `GIT_CONFIG_COUNT`/`GIT_CONFIG_KEY_0`/`GIT_CONFIG_VALUE_0`.
- `shell-init` is dispatched before `find_root`, so it works outside a workspace.
- v1.5.1 is published: local/remote `main` is release commit `d326c3f3`, tag
  `v1.5.1` is pushed, and the GitHub Release is live at
  https://github.com/joshuawiebe/wsp/releases/tag/v1.5.1. The repo is renamed;
  `origin` points at https://github.com/joshuawiebe/wsp.git.
- The README header order is title, slogan, description, badges, nav links, then
  the branded banner at `width="820"` with side spacing. The slogan is real text,
  not only part of the image. `assets/wsp-banner.png` is the
  rendered image, `assets/wsp-banner.svg` is the scalable source, and `assets/`
  is part of `FIXED_DIRS` so `wsp tree` keeps the README file tree honest.
- `wsp import --include NAME` filters by name or owner/name; repeatable. Use it
  to split one account into `personal/` and `work/` folders. `wsp import
  --ssh-host HOST` rewrites clone URLs through an SSH alias and implies SSH,
  which gives two GitHub accounts deterministic identities.
- `normalize_url` and `origin_repo` accept SSH host aliases; `normalize_subdir`
  accepts a trailing slash; `wsp remove` removes empty parent directories.
- GitHub's contributor API lists only Joshua Wiebe. The web contributor sidebar
  briefly showed a cached second contributor after the history rewrite; treat the
  API and `git log --all` as authoritative.
- Nested submodules work end to end: `wsp add URL linux/linux_kernel`,
  `wsp import --into tools`, recursive README tree, nested status/list/update/
  remove/cache paths, and relative-path validation. 81 tests pass.
- Commit history was rewritten to remove all co-author trailers; every commit is
  authored and committed by Joshua Wiebe. New commits must not add co-authors.
