#!/usr/bin/env bash
# Install a reviewed Git revision, or reactivate the previous verified release.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."
base="$HOME/.local/share/weflow-harness"
name=weflow-harness.service
unit="$HOME/.config/systemd/user/$name"
py=(/usr/bin/python3 -I -S -B)
die() { printf '%s\n' "$*" >&2; exit 1; }
action=${1:-install}
[[ $# -le 1 && ( $action == install || $action == rollback ) ]] || die "Usage: bash deploy/linux.sh [install|rollback]"
[[ "$(uname -s)" == Linux && $EUID != 0 ]] || die "Use an ordinary Linux account over SSH."
[[ "$HOME" == /* && "$HOME" != *" "* ]] || die "Use a standard absolute home path."
[[ "${XDG_CONFIG_HOME:-$HOME/.config}" == "$HOME/.config" ]] || die "Use the default systemd user config path."
systemctl --user show -p Version >/dev/null || die "Log in directly as this user with a systemd user session."
[[ ! -L "$base" && ! -L "$base/releases" ]] || die "Use local directories for the state and releases."
mkdir -p "$base"
[[ -O "$base" && "$(stat -c %a "$base")" == 700 ]] || die "Use an owner-only state directory (0700)."
exec 9<"$base"
flock -n 9 || die "Another installer is active."
if [[ -e "$unit" || -L "$unit" ]]; then
  [[ ! -L "$unit" ]] && cmp -s deploy/weflow-harness.service "$unit" || die "Existing unit differs. Review before installing."
elif systemctl --user cat "$name" >/dev/null 2>&1; then
  die "A different service already owns $name."
fi

release_path() {
  local pointer="$base/$1" path
  [[ -e "$pointer" || -L "$pointer" ]] || return 0
  path="$(readlink "$pointer")" || die "Unexpected $1 path."
  [[ "${path%/*}" == "$base/releases" && "${path##*/}" =~ ^[a-f0-9]{40,64}\.[a-zA-Z0-9]{8}$ &&
     -d "$path" && ! -L "$path" && -O "$path" && -f "$path/deploy/host.py" ]] ||
    die "Invalid $1 release. Inspect the installed files before proceeding."
  printf '%s' "$path"
}
switch_to() {
  local link="$base/.$1.$$"
  ln -sT -- "$2" "$link" && mv -Tf -- "$link" "$base/$1"
}
verify_running() {
  local host="$1/deploy/host.py" result pid actual
  result="$(timeout 10 "${py[@]}" "$host" verify 2>/dev/null)" || return 1
  pid="$(printf '%s' "$result" | "${py[@]}" -c 'import json,sys; print(int(json.load(sys.stdin)["pid"]))')" || return 1
  actual="$(systemctl --user show -p MainPID --value "$name")" || return 1
  [[ "$pid" =~ ^[1-9][0-9]*$ && "$pid" == "$actual" ]] || return 1
  printf '%s\n' "$result"
}
wait_ready() {
  local attempt
  for attempt in {1..12}; do
    if verify_running "$1"; then return 0; fi
    sleep 1
  done
  return 1
}

current="$(release_path current)"
previous="$(release_path previous)"
enabled=0
running=0
systemctl --user is-enabled --quiet "$name" 2>/dev/null && enabled=1
systemctl --user is-active --quiet "$name" && running=1
if (( running )) && [[ -z "$current" ]]; then die "The active unit has no managed release."; fi
if [[ $action == rollback ]]; then
  [[ -n "$current" && -n "$previous" && "$current" != "$previous" ]] ||
    die "No previous verified release. A successful upgrade is required first."
  target="$previous"
  revision="${target##*/}"
  revision="${revision%%.*}"
else
  revision="$(git rev-parse --verify HEAD)"
  git diff --quiet "$revision" -- deploy weflow || die "Commit or review local runtime edits before installing."
  if [[ "$current" == "$base/releases/$revision."* ]]; then
    target="$current"
    if (( running && enabled )) && verify_running "$current"; then
      printf 'Already running WeFlow revision %s\n' "$revision"
      loginctl show-user "$(id -un)" -p Linger || true
      exit 0
    fi
  else
    mkdir -p "$base/releases"
    target="$(mktemp -d "$base/releases/$revision.XXXXXXXX")"
    git archive "$revision" -- deploy/host.py deploy/inbox.py deploy/console.html deploy/team.html deploy/reconnect.html weflow | tar -xf - -C "$target"
  fi
fi
if (( ! running )); then
  "${py[@]}" -c 'import socket; s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1",8790))' || die "Port 8790 is busy. Leave the existing service alone."
fi
# Probe the selected release without running its initializer against the owner's database.
"${py[@]}" - "$target/deploy/host.py" <<'PY'
import os, subprocess, sys, tempfile
with tempfile.TemporaryDirectory() as home:
    subprocess.run([sys.executable, "-I", "-S", "-B", sys.argv[1], "init"],
                   cwd=home, env=dict(os.environ, HOME=home), check=True)
PY

new_unit=0
switched=0
restore() {
  trap - EXIT HUP INT TERM
  set +e
  echo "Installation failed. Restoring prior service state." >&2
  if (( switched )); then
    systemctl --user stop "$name"
    if [[ -n "$current" ]]; then
      switch_to current "$current" || die "Cannot restore the release link. Leave the service stopped."
    else
      unlink "$base/current"
    fi
  fi
  if (( ! enabled )); then systemctl --user disable "$name"; fi
  if (( new_unit )); then
    unlink "$unit"
    systemctl --user daemon-reload
  elif (( running && switched )); then
    systemctl --user reset-failed "$name" 2>/dev/null || true
    if systemctl --user start "$name" && wait_ready "$current"; then
      echo "Restored and verified the original service." >&2
    else
      echo "Original release selected but health unconfirmed. Check journalctl --user -u $name." >&2
    fi
  fi
  exit 1
}

trap restore EXIT
trap 'exit 1' HUP INT TERM
if [[ ! -e "$unit" ]]; then
  mkdir -p "$(dirname "$unit")"
  install -m 600 deploy/weflow-harness.service "$unit"
  new_unit=1
fi
systemctl --user daemon-reload
if (( ! enabled )); then systemctl --user enable "$name"; fi
switched=1
switch_to current "$target"
systemctl --user restart "$name"
result="$(wait_ready "$target")" || die "Check journalctl --user -u $name"
# Never promote a failed revision, or forget the fallback on a same-version restart.
if [[ -n "$current" && "$current" != "$target" ]]; then switch_to previous "$current"; fi
trap - EXIT HUP INT TERM
printf 'WeFlow revision %s\n%s\n' "$revision" "$result"
loginctl show-user "$(id -un)" -p Linger || true
