# AGENTS.md

This repository is **`wsp`**, the GitHub template that ships the `wsp` CLI. Keep it
template-only: no PyPI, npm, or generated build output.

## Branches

- `main` — template releases only. Users create their workspaces from this branch.
- `dev` — template plus tests, workflows and release tooling. Develop here.
- Ship with a `dev → main` pull request. Never commit directly to `main`.

## Checks before committing

```bash
python3 -m py_compile bin/wsp
bash -n install.sh
python3 -m unittest discover -s tests
./bin/wsp doctor
```

The tests use real temporary Git repositories and need no Docker daemon or network.

## Conventions

- `bin/wsp` is stdlib-only Python 3.11+. Optional `rich` is vendored under
  `${XDG_DATA_HOME:-~/.local/share}/wsp/vendor`; never add it as a hard dependency.
- Keep `.gitmodules` canonical (`path`, `url`, `branch`, `ignore = all`) and sorted.
- Submodule paths may be nested (`linux/linux_kernel`); keep the README tree
  recursive and let `wsp import --into DIR` place imports in a subdirectory.
- Keep the README file tree current with `./bin/wsp tree`; `--check` must pass.
- Installer state lives in `~/.local/share/wsp/install-<name>.json`.
- `wsp import` prefers `gh`, then falls back to the GitHub REST API. In an
  interactive terminal it offers to install `gh` and starts `gh auth login`
  (`--web`, SSH protocol); `--dry-run`, `--json`, `--source api` and
  non-interactive runs never install or log in. Tests use fake `gh`/package
  manager scripts and set `WSP_GITHUB_API` to a local HTTP server; never call the
  real API in tests.
- GitHub Actions import uses the `GH_PAT` secret for account-wide listing and
  `GITHUB_TOKEN` for pushing the workspace.

## Memory

Project memory is committed under `.openhands/memory/`. Read `MEMORY.md` first;
daily notes are in the same directory. Do not commit the rest of `.openhands/`.
