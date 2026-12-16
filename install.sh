#!/usr/bin/env bash
# Install the `llamer` command as a symlink to runner/llamer.py.
#
#   ./install.sh              install
#   ./install.sh --uninstall  remove the symlink and the PATH line added by this script
#
# Where the link goes:
#   1. ~/.local/bin, if it is already on PATH;
#   2. otherwise a user-writable directory that is already on PATH
#      (/opt/homebrew/bin, /usr/local/bin), so the command works right away;
#   3. otherwise ~/.local/bin, plus one PATH line in your shell startup file,
#      so every new terminal finds it.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNNER_PATH="${REPO_DIR}/runner/llamer.py"
LOCAL_BIN="${HOME}/.local/bin"
MARKER="# llamer: add ~/.local/bin to PATH"

on_path() { [[ ":${PATH}:" == *":$1:"* ]]; }

# Startup files to edit for the user's login shell.
rc_files() {
  case "$(basename "${SHELL:-}")" in
    zsh)  echo "${ZDOTDIR:-$HOME}/.zshrc" ;;
    bash)
      echo "${HOME}/.bashrc"
      # macOS Terminal starts bash as a login shell, which reads .bash_profile, not .bashrc.
      if [[ "$(uname)" == "Darwin" ]]; then echo "${HOME}/.bash_profile"; fi
      ;;
    fish) echo "${XDG_CONFIG_HOME:-$HOME/.config}/fish/conf.d/llamer.fish" ;;
    *)    echo "${HOME}/.profile" ;;
  esac
}

path_line() {
  case "$1" in
    *.fish) echo "fish_add_path -g \"\$HOME/.local/bin\"" ;;
    *)      echo "export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
  esac
}

uninstall() {
  for dir in "${LOCAL_BIN}" /opt/homebrew/bin /usr/local/bin; do
    link="${dir}/llamer"
    if [[ -L "${link}" && "$(readlink "${link}")" == "${RUNNER_PATH}" ]]; then
      rm -f "${link}" && echo "Removed ${link}"
    fi
  done
  for rc in $(rc_files); do
    [[ -f "${rc}" ]] || continue
    if grep -qF "${MARKER}" "${rc}"; then
      # Delete the marker line and the line after it.
      tmp="$(mktemp)"
      awk -v m="${MARKER}" '$0 == m { skip = 2 } skip > 0 { skip--; next } { print }' "${rc}" > "${tmp}"
      cat "${tmp}" > "${rc}" && rm -f "${tmp}"
      echo "Removed PATH line from ${rc}"
    fi
  done
}

if [[ "${1:-}" == "--uninstall" ]]; then
  uninstall
  exit 0
fi

command -v python3 >/dev/null 2>&1 || { echo "Error: python3 not found (need Python 3.10+)." >&2; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
  || { echo "Error: Python 3.10+ required, found $(python3 -V 2>&1)." >&2; exit 1; }

chmod +x "${RUNNER_PATH}"

target_dir=""
if on_path "${LOCAL_BIN}"; then
  target_dir="${LOCAL_BIN}"
else
  for dir in /opt/homebrew/bin /usr/local/bin; do
    if on_path "${dir}" && [[ -d "${dir}" && -w "${dir}" ]]; then
      target_dir="${dir}"
      break
    fi
  done
fi

edited_rc=""
if [[ -z "${target_dir}" ]]; then
  target_dir="${LOCAL_BIN}"
  for rc in $(rc_files); do
    mkdir -p "$(dirname "${rc}")"
    touch "${rc}"
    if ! grep -qF "${MARKER}" "${rc}"; then
      printf '\n%s\n%s\n' "${MARKER}" "$(path_line "${rc}")" >> "${rc}"
      edited_rc="${edited_rc} ${rc}"
    fi
  done
fi

mkdir -p "${target_dir}"
ln -sf "${RUNNER_PATH}" "${target_dir}/llamer"
echo "Linked ${target_dir}/llamer -> ${RUNNER_PATH}"

if [[ -n "${edited_rc}" ]]; then
  echo "Added ~/.local/bin to PATH in:${edited_rc}"
  echo "New terminals will find 'llamer'. In this terminal run: exec \"\$SHELL\" -l"
elif ! on_path "${target_dir}"; then
  echo "New terminals will find 'llamer'. In this terminal run: exec \"\$SHELL\" -l"
else
  echo "Ready: run 'llamer --help'."
fi

case "${REPO_DIR}" in
  *"Mobile Documents"*|*"/Dropbox/"*|*"/OneDrive"*|*"/Google Drive/"*)
    echo "Note: this repo is in a cloud-synced folder. Sync can create conflicting copies of files in .git"
    echo "      and can evict files from disk. A plain folder such as ~/Projects is safer for git repos."
    ;;
esac
