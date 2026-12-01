# Workspace <!-- TEMPLATE_START -->Template<!-- TEMPLATE_END --> - Clone one, access everything!

<!-- TEMPLATE_START -->
A GitHub template for creating a centralized Git super-repo that consolidates your projects using Git submodules. Each project is maintained as an independent submodule, preserving its own history and versioning while enabling a one-clone, multi-device workflow.
<!-- TEMPLATE_END -->

Everything is driven by one command: **`wsp`**. It is a single-file Python CLI
(standard library only, 3.11+) that replaces the old pile of shell scripts.

```bash
wsp status      # branch, head, dirty and ahead/behind for every submodule
wsp add URL     # add a project (ignore=all, .gitmodules sorted, README updated)
wsp update      # fast-forward everything, commit the pointer bumps
wsp doctor      # preflight checks; exit 1 when something is broken

wsp homelab             # status card, or jump once shell-init is loaded
wsp homelab log -5      # any git command, run inside that folder
ws homelab              # jump into it (after: eval "$(wsp shell-init)")
```

`ws` is installed as a short alias.

---

## Getting Started

<!-- TEMPLATE_START -->
### Use This Template

1. Click **"Use this template"** on GitHub to create your own workspace
2. Clone your new repository:
   ```bash
   <!-- CLONE_URL_START -->git clone --recursive <your-workspace-url><!-- CLONE_URL_END -->
   cd workspace
   ```
3. Install the CLI and initialise the checkout:
   ```bash
   ./install.sh --setup --shell-init
   ```

`install.sh` links `wsp` (and `ws`) into `/usr/local/bin`, installs bash
completion, and `--setup` runs `wsp init --customize`, which fills in the clone
URL, the SSH key e-mail and, outside a template repo, removes this template
section. Run inside the template repository itself it leaves the README untouched,
so the placeholders stay intact for the next user. `--shell-init` adds the
`ws <folder>` jump shortcut to your shell rc.
<!-- TEMPLATE_END -->

Prefer no install step? `./bin/wsp` works in place, and every command accepts
`--root <checkout>`.

---

## The `wsp` CLI

| Command | What it does |
|---|---|
| `wsp status [name...] [--json]` | Table of submodules: branch, head, state (`clean`, `dirty`, `behind`, `drift`, `branch:feature`, `uninitialized`), ahead/behind, path |
| `wsp list [--urls\|--paths\|--json]` | Names, URLs or absolute paths |
| `wsp show <name> [git args...]` | Status card for one submodule, or run git there (same as `wsp <name>`) |
| `wsp cd <name>` | Print a path: `cd "$(wsp cd NAME)"` |
| `wsp shell-init` | Print the `wsp`/`ws` folder-jump shell functions for `eval` |
| `wsp add <url> [path]` | Add a submodule. `--branch main`, `--commit`, `--push`, `--sign`, `-m MSG`. Prompts for the URL when omitted |
| `wsp remove <name>` | Deinit, `git rm`, drop `.git/modules` cache and the folder. `--force` discards local changes |
| `wsp update [name...]` | Fast-forward each submodule, stage the pointer bumps, commit and push. `--no-pull`, `--no-push`, `--no-stash`, `--normalize-only`, `--ci` |
| `wsp sync` | `git submodule sync` + `update --init --recursive`, then check out the configured branch and pull (`--no-checkout`, `--no-pull`) |
| `wsp doctor [--json] [--strict]` | Preflight checks; exit 1 on a failure, `--strict` also fails on warnings |
| `wsp tree [--check]` | Regenerate the README file tree; `--check` exits 1 when it is stale |
| `wsp exec [--only NAME] -- <cmd>` | Run a command in every submodule |
| `wsp path <name>` | Print a submodule's absolute path (handy for `cd "$(wsp path x)"`) |
| `wsp convert-ssh` | Rewrite GitHub HTTPS remotes (workspace, `.gitmodules`, submodules) to SSH |
| `wsp init [--customize]` | Initialise a fresh clone and optionally fill README placeholders |

Global flags: `--root DIR`, `--dry-run` (print mutations, change nothing),
`-v` (print every git command), `--version`.

### Folder shortcuts

The first argument can be a folder name instead of a command. A unique prefix
works too:

```bash
wsp homelab                 # status card: branch, head, last commit, dirty files
wsp homelab log --oneline -5   # git runs in homelab/
wsp homelab status             # same as: git -C homelab status
wsp home                    # unique prefix, resolved for you
```

Commands win over folders, so a submodule named `status` is still reachable as
`wsp show status`.

A program cannot change its parent shell's directory, so the jump needs a tiny
shell function. With it loaded, `wsp <folder>` and `ws <folder>` behave the same:

```bash
eval "$(wsp shell-init)"     # add to ~/.bashrc or ~/.zshrc
wsp homelab                  # cd into the submodule
ws homelab                   # same thing, shorter
ws status                    # everything else passes through to wsp
```

Without shell integration, `wsp homelab` prints the status card instead.
`./install.sh --shell-init` appends the eval line for you.

### What `wsp update` does, exactly

1. Sorts and normalises `.gitmodules`, then regenerates the README tree.
2. Pulls the workspace with `--ff-only` (warns instead of failing when offline).
3. For each submodule: fetches the configured branch and fast-forwards **only**
   when that branch is checked out. Dirty work is stashed and restored. A
   feature branch or detached HEAD is reported and left untouched.
4. Stages the new pointers, commits (`chore: bump a, b to latest upstream`) and
   pushes unless `--no-push`. `--ci` disables stashing and is what the nightly
   workflow uses.

`--dry-run` prints the same plan without touching the working tree.

---

## SSH Key Setup

All automation expects SSH URLs (`git@github.com:...`).

### Generate a key (if you don't have one)
```bash
ssh-keygen -t ed25519 -C "your-email@example.com"
```

### Add it to GitHub
1. `cat ~/.ssh/id_ed25519.pub`
2. GitHub → Settings → SSH and GPG keys → New SSH key → paste → save

### Verify
```bash
ssh -T git@github.com
# Hi username! You've successfully authenticated...
```

### Convert existing HTTPS remotes
```bash
wsp convert-ssh
```

| Protocol | URL format |
|----------|-----------|
| SSH | `git@github.com:username/repo.git` |
| HTTPS | `https://github.com/username/repo.git` |

The CLI works with either; `convert-ssh` is for people who want key-based auth
everywhere.

---

## File Tree

```filetree
workspace/
├─ .automations/             # thin shims - the logic lives in bin/wsp
│  ├─ add-submodule.sh       # wsp add
│  ├─ bootstrap.sh           # wsp sync
│  ├─ convert-to-ssh.sh      # wsp convert-ssh
│  ├─ remove-submodule.sh    # wsp remove
│  └─ update.sh              # wsp update
├─ .github/                  # hidden github automation scripts
│  └─ workflows/             # all workflows for github automations
│     └─ nightly-update.yml  # automated nightly updates at 02:00 UTC
├─ bin/                      # the wsp CLI (one file, stdlib only)
│  └─ wsp                    # status, add, update, sync, doctor, tree
├─ completions/              # shell completion
│  └─ wsp.bash               # bash completion
├─ tests/                    # CLI test suite (real git, no mocks)
│  └─ test_wsp.py            # python3 -m unittest discover -s tests
├─ .gitignore                # root ignores
├─ .gitmodules               # defines all submodules (ignore = all)
├─ install.sh                # link wsp into PATH
└─ README.md                 # this file
```

---

## Why This Structure?

* **Single-clone onboarding** - clone once, get everything
* **Independent versioning** - submodules keep their own history and releases
* **Zero noise** - `ignore = all` silences pointer drift until you update
* **Multi-device consistency** - same codebase on any machine or CI agent
* **Modular experimentation** - add and remove projects without polluting the
  super-repo history
* **Developer-safe updates** - local changes are stashed and restored, never lost
* **Automated maintenance** - GitHub Actions keeps everything in sync

---

## Daily Workflow

```bash
wsp status            # where am I?
wsp doctor            # is anything broken?
wsp update            # pull everything and commit the bumps
```

`wsp update` is the single entry point. It also normalises `.gitmodules` and
regenerates the README tree on every run. Useful flags:

```bash
wsp update --dry-run          # preview, change nothing
wsp update --no-push          # commit locally only
wsp update --no-pull          # skip the workspace pull
wsp update --normalize-only   # .gitmodules + README only
wsp update proj-a proj-b      # only these submodules
```

Local development is safe: a dirty submodule is stashed as
`wsp-update-backup-<name>`, updated, then restored. A submodule on a feature
branch is reported and skipped rather than being switched under you.

### Adding a project

```bash
wsp add git@github.com:you/project.git
wsp add git@github.com:you/project.git project --branch main --commit
```

The CLI adds the submodule, sets `ignore = all`, sorts `.gitmodules`,
regenerates the README tree and stages everything. `--commit` commits,
`--push` commits and pushes.

### Removing a project

```bash
wsp remove project            # refuses if the working tree is dirty
wsp remove project --force    # discard local changes
wsp remove project --commit
```

### Running something everywhere

```bash
wsp exec -- git status --short
wsp exec --only nextcloud -- git log --oneline -3
cd "$(wsp path nextcloud)"
```

### Normalising `.gitmodules`

```bash
wsp update --normalize-only
```

Entries are rebuilt with ASCII/C-locale ordering, tabs, and the required
`path`, `url`, `branch` and `ignore` fields. Unknown keys are preserved.

---

## Automated Nightly Updates

GitHub Actions runs at **02:00 UTC**:

* `.github/workflows/nightly-update.yml` calls `./bin/wsp update --ci`
* Submodules are fast-forwarded, pointer bumps committed and pushed
* `wsp status` is written to the workflow summary

Setup:
1. Push the workspace to GitHub
2. Settings → Secrets and variables → Actions → add `SSH_PRIVATE_KEY`
3. Run it manually once from the Actions tab if you like

---

## Architecture

* **`bin/wsp`** - the whole CLI: one file, Python 3.11+, no dependencies
* **`.automations/*.sh`** - three-line shims (`wsp add`, `wsp sync`, ...) so old
  habits and external scripts keep working
* **`tests/test_wsp.py`** - 37 tests against real temporary git repositories,
  no mocks, no network
* **`completions/wsp.bash`** - bash completion for commands, submodules and flags

Run the tests with:

```bash
python3 -m unittest discover -s tests
```

---

## Troubleshooting & Useful Commands

### Useful git commands

```bash
git submodule status --recursive
git submodule foreach '<command>'
git submodule update --remote <folder>
git config --file .gitmodules --list
```

### `wsp doctor` says a pinned commit is missing

The workspace records a commit that no longer exists upstream (a force-push or
a deleted branch). Fix the submodule by hand:

```bash
git -C <submodule> fetch origin main
git -C <submodule> reset --hard origin/main
wsp update --no-pull
```

### Lost uncommitted changes after `wsp update`?

```bash
git -C <submodule> stash list
git -C <submodule> stash pop
```

Stashes are named `wsp-update-backup-<submodule>`.

### Merge conflicts in the workspace

```bash
git pull --rebase origin main
# resolve, then
wsp status
```

### GitHub Actions failing?

* Is `SSH_PRIVATE_KEY` set in repository secrets?
* Does the key have access to every submodule?
* Are the URLs SSH (`git@github.com:...`)? Run `wsp convert-ssh`.

---

## Optional Configuration

```bash
# Suppress submodule status in git status
git config status.submoduleSummary false

# Ignore submodule diffs
git config diff.ignoreSubmodules all
```

---

## Philosophy

* **Atomic onboarding** - one clone, infinite projects
* **Clean histories** - no noise from pointer drift
* **Low friction** - one command instead of seven scripts
* **Developer-first** - automation that respects your work
* **Learning sandbox** - a central hub for experiments and demos
* **Automated maintenance** - CI handles the routine, the CLI stays predictable

---

Happy coding! Clone once, access everything.
