#!/usr/bin/env bash
# Deprecated shim: the logic now lives in the `wsp` CLI (bin/wsp).
set -euo pipefail
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/bin/wsp" convert-ssh "$@"
