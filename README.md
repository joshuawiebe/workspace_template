# Workspace <!-- TEMPLATE_START -->Template<!-- TEMPLATE_END --> - one clone, all your repos

<!-- TEMPLATE_START -->
A GitHub template for a Git super-repo built on submodules. Every project keeps
its own history and release cycle; the workspace records the commit each one is
on. One command, `wsp`, does the rest.
<!-- TEMPLATE_END -->

```bash
wsp status                  # every submodule: branch, head, state
wsp status homelab          # status card for one project
wsp homelab                 # cd into it (after shell-init)
wsp homelab log --oneline   # any git command, run in that project
wsp update                  # fast-forward everything, commit the bumps
wsp upgrade                 # update wsp from the template repository
```

## Quick start

<!-- TEMPLATE_START -->
1. Click **Use this template** on GitHub to create your own workspace.
2. Clone it:
   ```bash
   <!-- CLONE_URL_START -->git clone --recursive <your-workspace-url><!-- CLONE_URL_END -->
   cd workspace
   ```
3. Install the CLI:
   ```bash
   ./install.sh --setup
   ```
4. Optional: make `wsp <folder>` jump into a project:
   ```bash
   eval "$(wsp shell-init)"      # add to ~/.bashrc or ~/.zshrc
   ```
5. Check everything:
   ```bash
   wsp doctor
   ```
<!-- TEMPLATE_END -->

Prefer no install step? `./bin/wsp` works in place, and every command accepts
`--root <checkout>`.

---

## The `wsp` CLI

| Command | What it does |
|---|---|
| `wsp status [name...] [--json]` | Table of submodules; a status card when exactly one name is given |
| `wsp list [--urls\|--paths\|--json]` | Names, URLs or absolute paths |
| `wsp add <url> [path]` | Add a submodule. `--branch main`, `--commit`, `--push`, `--sign`, `-m MSG`. Prompts for the URL when omitted |
| `wsp remove <name>` | Deinit, `git rm`, drop `.git/modules` cache and the folder. `--force` discards local changes |
| `wsp update [name...]` | Fast-forward each submodule, stage the pointer bumps, commit and push. `--no-pull`, `--no-push`, `--no-stash`, `--normalize-only`, `--ci` |
| `wsp sync` | `git submodule sync` + `update --init --recursive`, then check out the configured branch and pull |
| `wsp tree [--check]` | Regenerate the README file tree; `--check` exits 1 when it is stale |
| `wsp doctor [--json] [--strict]` | Preflight checks; exit 1 on a failure, `--strict` also fails on warnings |
| `wsp exec [--only NAME] -- <cmd>` | Run a command in every submodule |
| `wsp path <name>` | Print a submodule's absolute path |
| `wsp show <name> [git args...]` | Status card, or run git there (same as `wsp <name>`) |
| `wsp cd <name>` | Print a path: `cd "$(wsp cd NAME)"` |
| `wsp shell-init` | Print the `wsp <folder>` shell function for `eval` |
| `wsp convert-ssh` | Rewrite GitHub HTTPS remotes (workspace, `.gitmodules`, submodules) to SSH |
| `wsp init [--customize]` | Initialise a fresh clone and record the upgrade baseline |
| `wsp upgrade` | Update the tool from the template repository. `--check`, `--dry-run`, `--force`, `--source`, `--ref`, `--quiet` |

Global flags: `--root DIR`, `--dry-run` (print mutations, change nothing),
`-v` (print every git command), `--version`. They work before or after the
command name.

### Folder shortcuts

The first argument can be a folder name instead of a command. A unique prefix
works too:

```bash
wsp homelab                 # cd into homelab/ (needs shell-init)
wsp status homelab          # status card: branch, head, last commit, dirty files
wsp homelab log --oneline -5   # git runs in homelab/
wsp homelab status             # same as: git -C homelab status
wsp home                    # unique prefix, resolved for you
wsp cd homelab              # prints the path, for scripts
```

A program cannot change its parent shell's directory, so the jump needs a small
shell function:

```bash
eval "$(wsp shell-init)"     # add to ~/.bashrc or ~/.zshrc
wsp homelab                  # cd into the submodule
wsp status                   # everything else passes through
```

Without shell integration, `wsp homelab` prints the status card instead.
`./install.sh --shell-init` appends the eval line for you.

### Keeping `wsp` up to date

The CLI ships inside this repository, so updates arrive with the template:

```bash
wsp upgrade --check      # is a newer version available? exit 1 when yes
wsp upgrade              # update the managed files
wsp upgrade --dry-run    # show the plan, change nothing
wsp upgrade --force      # overwrite local edits, keeping a backup
```

How it works:

1. Fetches the template repository (default `joshuawiebe/workspace_template`;
   override with `--source`, `--ref` or `WSP_UPSTREAM`).
2. Reads `VERSION` from the fetched `bin/wsp` and compares it with the local one.
3. Updates only the managed files: `bin/wsp`, `install.sh`,
   `completions/wsp.bash`.
4. Keeps your edits. `.wsp-upstream.json` records a hash of each managed file at
   the last sync; if a file was changed locally and upstream also changed it, the
   upstream copy is written as `<file>.wsp-new` and reported. `--force` backs up
   the local file under `.wsp-backup/` and overwrites it.

`wsp init` seeds `.wsp-upstream.json` on a fresh clone, so the first upgrade can
tell an untouched file from an edited one.

To run the check automatically, install the weekly timer:

```bash
./install.sh --upgrade-timer      # systemd user timer, Mondays
```

or add a cron entry:

```cron
0 4 * * 1 /usr/local/bin/wsp upgrade --quiet
```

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

## Branches and releases

| Branch | Contents |
|---|---|
| `main` | the product only: CLI, installer, completion, docs, workflow. **No tests.** |
| `dev` | everything on `main` plus `tests/`, the test workflow and the release helper. |

Tests run only on `dev`:

```bash
python3 -m unittest discover -s tests
```

Shipping a release runs the suite, builds a product tree with the dev-only paths
removed, commits it to `main`, tags it and pushes:

```bash
python3 tests/release.py --version 1.1.0
python3 tests/release.py --version 1.1.0 --pr      # open a release PR instead
```

`tests/release.py` refuses to run on a dirty tree, from another branch, or when
the suite fails. The release commit never contains `tests/` or the test
workflow, so `main` stays clean for people who clone it.

---

## Automated nightly updates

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
* **`install.sh`** - links `wsp` into PATH, installs completion, optional shell
  hook and weekly upgrade timer
* **`completions/wsp.bash`** - bash completion for commands, submodules and flags
* **`tests/`** - dev-only suite against real temporary git repositories, no
  mocks, no network
* **`tests/release.py`** - dev-only release helper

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

### `wsp upgrade` kept my file

That is deliberate: both you and the template changed it. Compare with
`<file>.wsp-new`, then either merge by hand or re-run with `--force` (the old
file is copied to `.wsp-backup/` first).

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

## License

MIT. See [LICENSE](LICENSE).

---

## File Tree

```filetree
workspace/
├─ .github/                  # hidden github automation scripts
│  └─ workflows/             # all workflows for github automations
│     └─ nightly-update.yml  # automated nightly updates at 02:00 UTC
├─ bin/                      # the wsp CLI (one file, stdlib only)
│  └─ wsp                    # status, add, update, sync, doctor, tree, upgrade
├─ completions/              # shell completion
│  └─ wsp.bash               # bash completion
├─ .gitignore                # root ignores
├─ .gitmodules               # defines all submodules (ignore = all)
├─ LICENSE                   # MIT
├─ install.sh                # link wsp into PATH, install completion
└─ README.md                 # this file
```

---

Happy coding! Clone once, access everything.
