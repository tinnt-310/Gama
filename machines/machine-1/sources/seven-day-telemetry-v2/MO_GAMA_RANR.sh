#!/usr/bin/env bash
set -euo pipefail
ranr_project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec python3 -B "$ranr_project_dir/scripts/gama_gui.py" "$@"
