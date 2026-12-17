#!/usr/bin/env bash
# Compatibility entry point: publish only to this operating system's branch.
set -euo pipefail
exec bash "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")/pushgama" "$@"
