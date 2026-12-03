#!/usr/bin/env bash
set -euo pipefail

source "$HOME/.config/codex/gateway.env"

codex \
  --sandbox danger-full-access \
  --ask-for-approval on-request \
  --no-daemon "$@"
#  -C "$PWD" \
