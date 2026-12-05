# bash completion for the wsp CLI
_wsp_root() {
  if [ -n "${WSP_ROOT:-}" ]; then
    echo "$WSP_ROOT"
  else
    git rev-parse --show-toplevel 2>/dev/null || echo .
  fi
}

_wsp_modules() {
  local root
  root=$(_wsp_root)
  git config --file "$root/.gitmodules" --get-regexp '^submodule\..*\.path$' 2>/dev/null |
    awk '{print $2}'
}

_wsp() {
  local cur prev cmd
  cur=${COMP_WORDS[COMP_CWORD]}
  prev=${COMP_WORDS[COMP_CWORD-1]}
  cmd=${COMP_WORDS[0]}
  local commands="status tui list add import remove update sync tree doctor exec path show cd shell-init convert-ssh init upgrade"

  case "$prev" in
    "$cmd") COMPREPLY=($(compgen -W "$commands $(_wsp_modules) --root --verbose --dry-run" -- "$cur")); return 0 ;;
    remove|path|show|cd) COMPREPLY=($(compgen -W "$(_wsp_modules)" -- "$cur")); return 0 ;;
    --only) COMPREPLY=($(compgen -W "$(_wsp_modules)" -- "$cur")); return 0 ;;
    --root) COMPREPLY=($(compgen -d -- "$cur")); return 0 ;;
  esac

  case "${COMP_WORDS[1]}" in
    status) COMPREPLY=($(compgen -W "$(_wsp_modules) --json" -- "$cur")) ;;
    list) COMPREPLY=($(compgen -W "--json --urls --paths" -- "$cur")) ;;
    add) COMPREPLY=($(compgen -W "--branch --commit --push --sign --message" -- "$cur")) ;;
    import) COMPREPLY=($(compgen -W "--owner --source --into --ssh --https --ssh-host --include-forks --include-archived --include-templates --public-only --include --exclude --limit --json --yes --commit --push --sign --message" -- "$cur")) ;;
    remove) COMPREPLY=($(compgen -W "$(_wsp_modules) --force --commit --sign --message" -- "$cur")) ;;
    update) COMPREPLY=($(compgen -W "$(_wsp_modules) --no-pull --no-push --no-stash --normalize-only --ci --sign --message" -- "$cur")) ;;
    sync) COMPREPLY=($(compgen -W "--no-checkout --no-pull" -- "$cur")) ;;
    tree) COMPREPLY=($(compgen -W "--check --no-stage" -- "$cur")) ;;
    doctor) COMPREPLY=($(compgen -W "--json --strict" -- "$cur")) ;;
    exec) COMPREPLY=($(compgen -W "$(_wsp_modules) --only" -- "$cur")) ;;
    show) COMPREPLY=($(compgen -W "$(_wsp_modules)" -- "$cur")) ;;
    cd|path) COMPREPLY=($(compgen -W "$(_wsp_modules)" -- "$cur")) ;;
    init) COMPREPLY=($(compgen -W "--customize" -- "$cur")) ;;
    upgrade) COMPREPLY=($(compgen -W "--check --source --ref --force --dry-run --quiet" -- "$cur")) ;;
    *) COMPREPLY=($(compgen -W "$commands $(_wsp_modules)" -- "$cur")) ;;
  esac
  return 0
}

complete -F _wsp wsp
