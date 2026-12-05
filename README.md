<div align="center">

<img src="assets/wsp-banner.png" alt="wsp — One workspace. Every project. One command." width="820">

# wsp

**One workspace. Every project. One command.**

`wsp` turns a Git super-repo full of submodules into a workspace you can clone on every machine. It shows the state of every project at a glance, fast-forwards them safely, keeps `.gitmodules` and the README tree in sync, and updates itself from this template.

[![CI](https://github.com/joshuawiebe/wsp/actions/workflows/test.yml/badge.svg?branch=dev)](https://github.com/joshuawiebe/wsp/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/joshuawiebe/wsp?color=blue)](https://github.com/joshuawiebe/wsp/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform: Linux | macOS](https://img.shields.io/badge/platform-linux%20%7C%20macOS-lightgrey)](https://github.com/joshuawiebe/wsp)
[![GitHub template](https://img.shields.io/badge/GitHub-template-2ea44f?logo=github)](https://github.com/joshuawiebe/wsp/generate)

[Quick start](#quick-start) · [TUI](#interactive-dashboard) · [Import repos](#import-your-github-repositories) · [Commands](#commands) · [Upgrade](#keeping-wsp-up-to-date) · [Multi-device](#multi-device-workflow) · [Nightly CI](#nightly-cicd)

</div>

---

## Contents

- [What is wsp?](#what-is-wsp)
- [Why this exists](#why-this-exists)
- [Features](#features)
- [Quick start](#quick-start)
- [Install, rename, remove](#install-rename-remove)
- [Interactive dashboard](#interactive-dashboard)
- [Import your GitHub repositories](#import-your-github-repositories)
- [Nested submodules](#nested-submodules)
- [Personal and work accounts](#personal-and-work-accounts)
- [Commands](#commands)
- [Folder shortcuts](#folder-shortcuts)
- [Keeping `wsp` up to date](#keeping-wsp-up-to-date)
- [Multi-device workflow](#multi-device-workflow)
- [Nightly CI/CD](#nightly-cicd)
- [Branches and releases](#branches-and-releases)
- [SSH key setup](#ssh-key-setup)
- [Troubleshooting & FAQ](#troubleshooting--faq)
- [Contributing](#contributing)
- [License](#license)
- [File tree](#file-tree)

## What is wsp?

<!-- TEMPLATE_START -->
This repository is a **GitHub template** for a workspace built on Git submodules. Create your own copy, clone it once, and every project you add lives in one place with its own history.
<!-- TEMPLATE_END -->

`wsp` is the one command that manages it. It answers "what is the state of every project?", fast-forwards them without losing local work, keeps `.gitmodules` and the README tree correct, and updates the tool itself from this template. It needs Python 3.11+ and Git; everything else is optional.

This repository is the **`wsp` tool**. When you create your own workspace from it, give that new repository a name that fits your setup — `workspace` is a good default; the command is always `wsp`.

**Tagline:** One workspace. Every project. One command.

## Why this exists

A submodule workspace is a great idea with a bad user interface. Git gives you `submodule foreach`, `submodule update --remote`, and a `.gitmodules` file; it does not give you a dashboard, safe fast-forwards, or a way to keep the README tree honest.

`wsp` is that missing layer. It is deliberately small: one Python file, standard library only, no service, no database, no account. Add optional `rich` and you get nicer tables; add the shell hook and `wsp <folder>` becomes a real `cd`.

## Features

| | |
|---|---|
| **One command** | `wsp status`, `add`, `import`, `remove`, `update`, `sync`, `tree`, `doctor`, `exec`, `path`, `cd`, `tui`, `upgrade` |
| **Import everything** | `wsp import` lists your GitHub repositories and adds the ones you choose as submodules; a workflow can run it from the browser |
| **Nested submodules** | Put projects in subdirectories such as `linux/linux_kernel`; `wsp import --into DIR` does it in bulk |
| **Personal + work** | Keep `personal/` and `work/` in one workspace; `--include` selects repositories, `--ssh-host` routes each account through its own SSH key |
| **Smart GitHub setup** | On a terminal, `wsp import` offers to install the GitHub CLI and starts the browser login when needed; it falls back to a token/API in scripts and CI |
| **Interactive dashboard** | `wsp tui` — arrow keys, project details, update, sync and doctor without leaving the terminal |
| **Safe updates** | Dirty submodules are stashed and restored; feature branches and detached HEADs are reported, never switched |
| **Quiet history** | `ignore = all` keeps pointer drift out of `git status`; `wsp status` is the dashboard |
| **Self-upgrade** | `wsp upgrade` pulls the latest tool from this template, keeps your edits, and resolves conflicts as `<file>.wsp-new` |
| **Multi-device** | Clone on every machine, `wsp sync` after a pull, optional weekly upgrade timer |
| **Zero required extras** | Python 3.11+ and Git. `gh` and `rich` are optional; `wsp import` can bootstrap `gh` for you |
| **Tests on `dev`** | 81 tests against real temporary Git repositories; `main` stays clean for users |

## Quick start

<!-- TEMPLATE_START -->
### 1. Create your workspace

Click **[Use this template](https://github.com/joshuawiebe/wsp/generate)** → **Create a new repository**.

Name the new repository `workspace` (or any name you like); the CLI is still `wsp`.
<!-- TEMPLATE_END -->

### 2. Clone it

<!-- CLONE_URL_START -->
```bash
git clone --recursive <your-workspace-url>
```
<!-- CLONE_URL_END -->

### 3. Install the CLI

```bash
cd <your-workspace-folder>
./install.sh --setup
```

`./bin/wsp` works without installing. `./install.sh --rich` adds nicer tables.

If Python 3.11+ is missing, the installer asks before installing it. `--install-python` makes that automatic; `--no-install-python` only prints instructions.

### 4. Optional: jump into projects

```bash
eval "$(wsp shell-init)"      # add to ~/.bashrc or ~/.zshrc
```

### 5. Look around

```bash
wsp doctor
wsp tui
```

Already have a checkout? Run `./bin/wsp --root <checkout> doctor`; every command accepts `--root`.

## Install, rename, remove

The bash script is only the bootstrap. It finds Python 3.11+, installs the command, and hands everything else to the Python CLI.

```bash
./install.sh --setup                    # install and customise this checkout
./install.sh --shell-init               # install `wsp` and the folder-jump hook
./install.sh --name mywsp --shell-init  # optional: install under another name
./install.sh --python /usr/bin/python3.12
./install.sh --uninstall                # remove command, completion, timer and hook
./install.sh --uninstall --purge        # also remove the vendor directory
```

- **Python missing?** The installer asks before using apt, dnf, yum, pacman, zypper, apk or Homebrew. In a non-interactive script, pass `--install-python` (or `--no-install-python` to refuse).
- **GitHub CLI?** Optional. On a terminal, `wsp import` offers to install `gh` and starts the browser login; CI should provide `GH_TOKEN` instead.
- **Rename it (optional).** `--name mywsp` writes a tiny wrapper with `WSP_PROGRAM=mywsp`; `mywsp --version`, `mywsp shell-init` and the completion all use that name. The default and recommended command is `wsp`.
- **Remove it.** `--uninstall` reads `~/.local/share/wsp/install.json`, removes the wrapper, completion, timer and shell hook, and leaves the repository alone.
- **Pin the interpreter.** When the selected Python is not the default `python3`, the wrapper points at the exact interpreter, so a 3.10 system Python cannot run the CLI by accident.
- **PATH fallback.** If `/usr/local/bin` is not writable, the command goes to `~/.local/bin` and the installer prints the PATH hint.

## Interactive dashboard

`wsp tui` is a keyboard-driven view of the whole workspace. It uses the Python standard library (`curses`), so it works with no extra packages.

```text
┌ wsp 1.5.0  ·  ~/workspace  ·  3 projects ─────────────────────────────────┐
│  NAME          BRANCH     HEAD      STATE        AHEAD/BEHIND             │
│> api           main       a1b2c3d   clean        +0/-0                    │
│  web           main       9f8e7d6   dirty        +1/-2                    │
│  docs          main       -         missing      -                        │
└ ↑↓/jk move · enter details · u update · U all · s sync · d doctor · q quit ┘
```

| Key | Action |
|---|---|
| `j` / `↓`, `k` / `↑` | Move the selection |
| `g` / `G` | First / last project |
| `Enter` | Details: branch, head, last commit, dirty files |
| `u` | Update the selected project |
| `U` | Update every project |
| `s` | Sync submodules (init + checkout) |
| `d` | Run `wsp doctor` inside a scrollable panel |
| `r` | Refresh |
| `?` | Key help |
| `q` | Quit |

When stdout is not a terminal, `wsp tui` prints the status table instead, so it is safe in scripts and CI.

## Import your GitHub repositories

`wsp import` lists repositories from your account (or `--owner org`) and adds the selected ones as submodules. It skips the workspace itself, hidden repositories, forks, archived and template repositories, duplicates and anything already present. Use `--include`/`--exclude` to select a subset, and `--ssh-host` to route a second GitHub account through its own SSH alias.

On an interactive terminal it also sets up GitHub for you:

- if `gh` is missing, it asks to install the GitHub CLI;
- if `gh` is installed but not logged in, it starts the browser login with the SSH git protocol;
- the first import after that login uses SSH URLs.

```bash
wsp import --dry-run                 # see the plan; no install or login
wsp import --yes --commit --push     # install/login if needed, then import
wsp import --owner your-org --dry-run
```

It never installs or logs in during `--dry-run`, `--json`, or a non-interactive/CI run. In those cases it uses `GH_TOKEN`/`GITHUB_TOKEN`, `--owner`, or `--source api`. `--source gh` forces the CLI path and fails with a clear message if `gh` cannot be used; `--source api` skips the CLI entirely.

With a token instead of `gh`:

```bash
export GH_TOKEN=github_pat_...
wsp import --source api --owner your-name --dry-run
```

| Flag | Effect |
|---|---|
| `--ssh` / `--https` | URL style; default follows the workspace `origin` or gh's configured protocol (the first browser login uses SSH) |
| `--ssh-host HOST` | Write clone URLs through an SSH alias such as `github-work`; implies SSH |
| `--include-forks` | Include forks (skipped by default) |
| `--include-archived` | Include archived repositories |
| `--include-templates` | Include template repositories |
| `--public-only` | Skip private repositories |
| `--include NAME` | Import only a name or `owner/name`; repeatable |
| `--exclude NAME` | Skip a name or `owner/name`; repeatable |
| `--into DIR` | Place imported repositories under `DIR`, e.g. `--into tools` creates `tools/<repo>` |
| `--limit N` | Maximum repositories to list (default 1000) |
| `--source auto\|gh\|api` | Prefer `gh`, the REST API, or try `gh` then the API |
| `--json` | Print the plan and stop; never installs or logs in |
| `--yes` | Skip the confirmation prompt; in a terminal it also accepts the gh install/login offers |
| `--commit` / `--push` | Commit the new submodules, optionally push |

The automatic setup is deliberately conservative: `--yes` only auto-installs/logs in when stdin is a real terminal. CI and cron jobs stay non-interactive and should provide a token.

### Import from GitHub Actions

The repository includes `.github/workflows/import-repos.yml`. It runs from **Actions → Import GitHub repositories**, with a dry run on by default.

1. Create a token that can read the repositories:
   - classic PAT with `repo` (add `read:org` for organisations), or
   - fine-grained PAT with **Contents: Read** and **Metadata: Read** for the selected repositories.
2. Add it as the repository secret **`GH_PAT`** (Settings → Secrets and variables → Actions).
3. Run the workflow once with `dry_run` on. Check the plan, then run it again with `dry_run` off.

`GITHUB_TOKEN` is enough to push the workspace, but it cannot list every repository in your account. The `GH_PAT` secret is what makes a full import work. The workflow configures HTTPS credentials so private submodules clone too. Keep the PAT read-only; it never needs write access to the imported repositories.

## Nested submodules

Submodules can live in subdirectories. Paths are relative to the workspace root and may contain as many folders as you need:

```bash
wsp add https://github.com/torvalds/linux.git linux/linux_kernel
wsp add git@github.com:your-org/backend.git services/api
wsp import --into tools --dry-run        # preview tools/<repo> for every import
wsp import --into tools --yes --commit   # import into a subdirectory
```

`wsp` creates the parent folders, records the full path in `.gitmodules`, renders the nested tree in the README, and keeps the submodule cache under the same nested path. `status`, `list`, `update`, `exec`, `path`, `cd` and `remove` accept either the full path or a unique short name:

```bash
wsp status linux/linux_kernel
wsp status linux_kernel
wsp update linux_kernel
wsp remove linux_kernel
```

The Linux kernel is a very large clone; the example shows the layout, not a required import. Use `--dry-run` first when a repository is large.

## Personal and work accounts

Keep the separation in the workspace layout, not in the repository URL:

```text
workspace/
├─ personal/
│  ├─ blog/
│  └─ dotfiles/
└─ work/
   ├─ backend/
   └─ frontend/
```

### One GitHub account

Use `--owner` to choose the account or organisation, `--into` to choose the folder, and `--include` to pick repositories when personal and work live under the same owner:

```bash
wsp import --owner your-name --into personal \
  --include blog --include dotfiles --yes --commit

wsp import --owner your-work-org --into work \
  --include backend --include frontend --yes --commit
```

If everything lives under one account, repeat `--include` for the personal repositories, then run a second import for the work repositories. `--exclude` is the inverse. Both flags accept a repository name or `owner/name` and may be repeated.

### Two GitHub accounts

Use a separate SSH key and host alias per account. Add this to `~/.ssh/config` on every machine:

```text
Host github-personal
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519_personal
  IdentitiesOnly yes

Host github-work
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519_work
  IdentitiesOnly yes
```

Then point `wsp import` at the alias with `--ssh --ssh-host`:

```bash
GH_TOKEN="$PERSONAL_TOKEN" wsp import --source api \
  --owner your-personal --into personal \
  --ssh --ssh-host github-personal --yes --commit

GH_TOKEN="$WORK_TOKEN" wsp import --source api \
  --owner your-work-org --into work \
  --ssh --ssh-host github-work --yes --commit
```

`--ssh-host github-personal` writes `git@github-personal:owner/repo.git` into `.gitmodules`. Clones then use the matching key without switching the active `gh` account. `wsp sync`, `wsp update`, `wsp add` and plain `git submodule update` all respect those aliases. Test each alias first:

```bash
ssh -T git@github-personal
ssh -T git@github-work
```

For interactive use, `gh auth login` and `gh auth switch --user <account>` also work, but SSH aliases are deterministic for cron, CI and multiple devices. A token is only needed for listing repositories; cloning private submodules still uses the SSH key.

The folder split is organisational, not a security boundary: GitHub permissions and each account's repositories remain the source of truth. Never commit tokens; `.gitmodules` should contain host aliases and repository paths only.

## Commands

| Command | What it does |
|---|---|
| `wsp status [name...] [--json]` | Table of submodules; a status card when exactly one name is given |
| `wsp tui` | Interactive dashboard |
| `wsp list [--urls\|--paths\|--json]` | Names, URLs or absolute paths |
| `wsp add <url> [path]` | Add a submodule. `path` may be nested, e.g. `linux/linux_kernel`. `--branch main`, `--commit`, `--push`, `--sign`, `-m MSG`. Prompts for the URL when omitted |
| `wsp import` | Add repositories from a GitHub account or org. Offers to install/log in to `gh` on a terminal. `--owner`, `--source`, `--into DIR`, `--ssh`/`--https`, `--ssh-host HOST`, `--include-forks`, `--include-archived`, `--include-templates`, `--public-only`, `--include`, `--exclude`, `--limit`, `--json`, `--yes`, `--commit`, `--push`, `--sign`, `-m MSG` |
| `wsp remove <name>` | Deinit, `git rm`, drop the cache and the folder. `--force` discards local changes |
| `wsp update [name...]` | Fast-forward each submodule, stage the pointer bumps, commit and push. `--no-pull`, `--no-push`, `--no-stash`, `--normalize-only`, `--ci` |
| `wsp sync` | `git submodule sync` + `update --init --recursive`, then check out the configured branch and pull |
| `wsp tree [--check]` | Regenerate the README file tree; `--check` exits 1 when stale |
| `wsp doctor [--json] [--strict]` | Preflight checks; exit 1 on a failure, `--strict` also fails on warnings |
| `wsp exec [--only NAME] -- <cmd>` | Run a command in every submodule |
| `wsp path <name>` | Print a submodule's absolute path |
| `wsp show <name> [git args...]` | Status card, or run Git there (same as `wsp <name>`) |
| `wsp cd <name>` | Print a path: `cd "$(wsp cd <name>)"` |
| `wsp shell-init [--name NAME]` | Print the `<name> <folder>` shell function for `eval` |
| `wsp convert-ssh` | Rewrite GitHub HTTPS remotes (workspace, `.gitmodules`, submodules) to SSH |
| `wsp init [--customize]` | Initialise a fresh clone and record the upgrade baseline |
| `wsp upgrade` | Update the tool from the template repository. `--check`, `--json`, `--dry-run`, `--force`, `--source`, `--ref`, `--quiet` |

Global flags: `--root DIR`, `--dry-run` (print mutations, change nothing), `-v` (print every Git command), `--version`. They work before or after the command name.

## Folder shortcuts

Set a variable so the examples read naturally; replace it with any folder or unique prefix in your workspace.

```bash
submodule=my-project

wsp status "$submodule"          # status card: branch, head, last commit, dirty files
wsp "$submodule"                 # cd into it (needs shell-init)
wsp "$submodule" log --oneline -5   # any Git command, run in that folder
wsp "$submodule" status             # git status there
wsp cd "$submodule"              # prints the path, for scripts
```

A program cannot change its parent shell's directory, so the jump needs a small function:

```bash
eval "$(wsp shell-init)"     # add to ~/.bashrc or ~/.zshrc
wsp "$submodule"             # cd
wsp status                   # everything else passes through
```

Without shell integration, `wsp "$submodule"` prints the status card. `./install.sh --shell-init` appends the eval line for you.

## Keeping `wsp` up to date

The CLI ships inside this repository, so updates arrive with the template:

```bash
wsp upgrade --check      # is a newer version available? exit 1 when yes
wsp upgrade              # update the managed files
wsp upgrade --json       # machine-readable check: {"current": ..., "latest": ..., "update": true}
wsp upgrade --dry-run    # show the plan, change nothing
wsp upgrade --force      # overwrite local edits, keeping a backup
```

How it works:

1. Fetches the template repository (default `joshuawiebe/wsp`; override with `--source`, `--ref` or `WSP_UPSTREAM`).
2. Reads `VERSION` from the fetched `bin/wsp` and compares it with the local one.
3. Updates only the managed files: `bin/wsp`, `install.sh`, `completions/wsp.bash`.
4. Keeps your edits. `.wsp-upstream.json` records a hash of each managed file at the last sync; if a file was changed locally and upstream also changed it, the upstream copy is written as `<file>.wsp-new` and reported. `--force` backs up the local file under `.wsp-backup/` and overwrites it.

`wsp init` seeds `.wsp-upstream.json` on a fresh clone, so the first upgrade can tell an untouched file from an edited one.

### Automatic upgrades

```bash
./install.sh --upgrade-timer      # weekly systemd user timer
```

On a system without a systemd user session, the installer prints a cron line:

```cron
0 4 * * 1 /usr/local/bin/wsp upgrade --quiet
```

The timer runs `wsp upgrade --quiet`; errors and conflicts still go to stderr, so the journal or cron mail keeps them.

### Nicer output

`rich` is optional. Install it into a user-local vendor directory; the CLI picks it up automatically:

```bash
./install.sh --rich
```

Without it, every command still works with plain ANSI output.

## Multi-device workflow

The workspace is the source of truth, and every device gets its own clone.

```bash
# on a new machine
git clone --recursive <your-workspace-url>
cd <your-workspace-folder>
./install.sh --setup
eval "$(wsp shell-init)"
```

Daily flow on any device:

```bash
git pull                 # pointer bumps from other devices or nightly CI
wsp sync                 # check out the new commits in every submodule
wsp status               # see what changed
wsp tui                  # or browse and update interactively
```

- **Pointer bumps** happen in the super-repo. `wsp update` pulls first, stashes dirty submodules, fast-forwards, restores, then commits and pushes the new pointers.
- **Feature branches** are never switched under you. `wsp update` reports them and moves on.
- **Nightly CI** commits pointer bumps on `main`; each device gets them with a normal `git pull` followed by `wsp sync`.
- **Upgrades** are per clone. Run `wsp upgrade` (or install the timer) on each device; the vendor `rich` install lives outside the repo and survives.
- **SSH keys** are per device. Add each public key to GitHub and use SSH URLs (`wsp convert-ssh`).

## Nightly CI/CD

`.github/workflows/nightly-update.yml` runs at **02:00 UTC**:

- Checks out the workspace and every submodule with `SSH_PRIVATE_KEY`
- Runs `./bin/wsp update --ci`: fast-forwards, commits the pointer bumps, pushes
- Writes `wsp status` to the workflow summary

Setup:

1. Push the workspace to GitHub.
2. Settings → Secrets and variables → Actions → add `SSH_PRIVATE_KEY` (a key with access to every submodule).
3. Run the workflow once from the Actions tab to confirm.

The workflow is safe for multiple devices: it only moves submodule pointers, and a device that pulls afterwards gets the same commits. If you also push pointer bumps from a device, the next nightly run fast-forwards on top.

## Branches and releases

| Branch | Contents |
|---|---|
| `main` | the product only: CLI, installer, completion, docs, workflow. **No tests.** |
| `dev` | everything on `main` plus `tests/`, the test workflow and the release helper. |

Tests run only on `dev`:

```bash
git switch dev
python3 -m unittest discover -s tests
```

Shipping a release runs the suite, builds a product tree with the dev-only paths removed, commits it to `main`, tags it and pushes:

```bash
python3 tests/release.py --version 1.5.0
python3 tests/release.py --version 1.5.0 --pr      # open a release PR instead
```

`tests/release.py` refuses a dirty tree, the wrong branch or failing tests. The release commit never contains `tests/` or the test workflow, so `main` stays clean for people who clone it.

## SSH key setup

All automation expects SSH URLs (`git@github.com:...`).

```bash
ssh-keygen -t ed25519 -C "your-email@example.com"
cat ~/.ssh/id_ed25519.pub
```

Add the public key at GitHub → **Settings → SSH and GPG keys → New SSH key**, then verify:

```bash
ssh -T git@github.com
# Hi username! You've successfully authenticated...
```

Convert existing HTTPS remotes in the workspace, `.gitmodules` and every submodule:

```bash
wsp convert-ssh
```

| Protocol | URL format |
|---|---|
| SSH | `git@github.com:username/repo.git` |
| HTTPS | `https://github.com/username/repo.git` |

## Troubleshooting & FAQ

### `wsp <folder>` prints a card instead of changing directory

A process cannot `cd` its parent shell. Add the shell hook:

```bash
eval "$(wsp shell-init)"
```

Then `wsp <folder>` jumps, while `wsp status`, `wsp update` and the rest pass through.

### `wsp upgrade` kept my file

That is deliberate: both you and the template changed it. Compare with `<file>.wsp-new`, then merge by hand or re-run with `--force` (the old file is copied to `.wsp-backup/` first).

### `wsp doctor` says a pinned commit is missing

The workspace records a commit that no longer exists upstream (a force-push or a deleted branch). Fix the submodule by hand:

```bash
git -C "$submodule" fetch origin main
git -C "$submodule" reset --hard origin/main
wsp update --no-pull
```

### Lost uncommitted changes after `wsp update`?

```bash
git -C "$submodule" stash list
git -C "$submodule" stash pop
```

Stashes are named `wsp-update-backup-<submodule>`.

### The nightly workflow fails

- Is `SSH_PRIVATE_KEY` set in repository secrets?
- Does the key have access to every submodule?
- Are the URLs SSH (`git@github.com:...`)? Run `wsp convert-ssh`.
- If the key is not a signing key, remove `commit.gpgsign` from the workflow.

### Does `wsp import` install `gh` for me?

Yes, but only when you run it in an interactive terminal and it needs the GitHub CLI. It asks before installing `gh`, and starts the browser login if the CLI is installed but not authenticated. `--yes` accepts those prompts; `--dry-run`, `--json`, CI and cron never install or log in. Use `GH_TOKEN` or `--source api` in automation.

### Is there a package (pip, npm, Homebrew)?

No. The template is the distribution: one clone gives you the CLI, the workflow and the docs. That keeps the workspace self-contained and the upgrade path in one place. `gh` and `rich` are the only optional extras.

### Does it work on Windows?

Use WSL or Git Bash. The curses dashboard needs a real terminal; on Windows it falls back to the status table.

## Contributing

Work on `dev`:

```bash
git switch dev
python3 -m unittest discover -s tests
```

The suite uses real temporary Git repositories, no mocks and no network. When a change is ready, run `python3 tests/release.py --version X.Y.Z` to ship it to `main`.

## License

MIT. See [LICENSE](LICENSE).

## File Tree

```filetree
workspace/
├─ .github/                  # hidden github automation scripts
│  └─ workflows/             # all workflows for github automations
│     ├─ nightly-update.yml  # automated nightly updates at 02:00 UTC
│     └─ import-repos.yml    # import account repositories from the Actions tab
├─ assets/                   # README banner and brand assets
│  ├─ wsp-banner.png         # dark banner used at the top of this README
│  └─ wsp-banner.svg         # scalable source for the banner
├─ bin/                      # the wsp CLI (one file, stdlib only)
│  └─ wsp                    # status, add, import, update, sync, doctor, tree, upgrade
├─ completions/              # shell completion
│  └─ wsp.bash               # bash completion
├─ .gitignore                # root ignores
├─ .gitmodules               # defines all submodules (ignore = all)
├─ LICENSE                   # MIT
├─ install.sh                # bootstrap: install, rename, uninstall
└─ README.md                 # this file
```
