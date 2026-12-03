#!/usr/bin/env bash

set -euo pipefail

source "$HOME/.config/codex/gateway.env"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  echo "Usage: ${0##*/} [provider] [codex global options...]"
  exit 0
fi

provider="${1:-AgentRouter}"
if (( $# > 0 )); then
  shift
fi

if [[ ! "$provider" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "Invalid provider name: $provider" >&2
  exit 2
fi

codex \
  -c "model_provider=\"$provider\"" \
  --sandbox danger-full-access \
  --ask-for-approval on-request \
  --no-daemon \
  "$@" \
  exec --ephemeral --strict-config --skip-git-repo-check "Do not use tools. Reply exactly: hello"
#  -C "$PWD" \
