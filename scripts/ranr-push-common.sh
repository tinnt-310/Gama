#!/usr/bin/env bash
# Shared non-interactive GitHub push helpers. Credentials stay in GitHub CLI.
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
export GH_PROMPT_DISABLED=1
export GCM_INTERACTIVE=never
export GIT_ASKPASS=/bin/false
export SSH_ASKPASS=/bin/false

ranr_push_mode() {
  RANR_PUSH_CHECK=false
  case "${1:-}" in
    '') ;;
    --check) RANR_PUSH_CHECK=true ;;
    *) printf 'Usage: %s [--check]\n' "${0##*/}" >&2; return 2 ;;
  esac
  if (( $# > 1 )); then
    printf 'Only --check is supported.\n' >&2
    return 2
  fi
}

ranr_branch() {
  git -C "$1" symbolic-ref --quiet --short HEAD || {
    printf 'Detached HEAD: choose a branch before pushing.\n' >&2
    return 1
  }
}

ranr_github_access() {
  local permission
  command -v gh >/dev/null || { printf 'GitHub CLI (gh) is unavailable.\n' >&2; return 1; }
  if ! permission="$(gh api "repos/$1" --jq '.permissions.push')"; then
    printf 'Saved GitHub authentication is unavailable; nothing was committed or pushed.\n' >&2
    return 1
  fi
  if [[ "$permission" != true ]]; then
    printf 'Saved GitHub account has no push permission for %s.\n' "$1" >&2
    return 1
  fi
}

ranr_push_head() {
  local checkout="$1" repository="$2" branch="$3"
  local options=()
  if [[ "$RANR_PUSH_CHECK" == true ]]; then
    options+=(--dry-run)
  fi
  # Command-scoped credential helper: no tokens in scripts, URLs or git config.
  git -C "$checkout" -c credential.helper= -c 'credential.helper=!gh auth git-credential' \
    push "${options[@]}" "https://github.com/$repository.git" "HEAD:refs/heads/$branch"
}
