#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${HOME}/.local/bin"
RUNNER_PATH="${REPO_DIR}/runner/llamer.py"

mkdir -p "${TARGET_DIR}"
chmod +x "${RUNNER_PATH}"
ln -sf "${RUNNER_PATH}" "${TARGET_DIR}/llamer"

echo "Installed symlink: ${TARGET_DIR}/llamer -> ${RUNNER_PATH}"
if [[ ":${PATH}:" != *":${TARGET_DIR}:"* ]]; then
  echo "Warning: ${TARGET_DIR} is not in your PATH. Add this to your shell config:"
  echo "  export PATH=\"\${HOME}/.local/bin:\${PATH}\""
fi
