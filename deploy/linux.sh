#!/usr/bin/env bash
# Run as the account that will own the documents, with an active user manager.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."
base="$HOME/.local/share/weflow-harness"
name=weflow-harness.service
unit="$HOME/.config/systemd/user/$name"
py=(/usr/bin/python3 -I -S -B)
die() { printf '%s\n' "$*" >&2; exit 1; }
[[ "$(uname -s)" == Linux && $EUID != 0 ]] || die "Use an ordinary Linux account over SSH."
[[ "$HOME" == /* && "$HOME" != *" "* ]] || die "Use a standard absolute home path."
[[ -z "$XDG_CONFIG_HOME" || "$XDG_CONFIG_HOME" == "$HOME/.config" ]] || die "Use the default systemd user config path."
systemctl --user show -p Version >/dev/null || die "Log in directly as this user with a systemd user session."
if [[ -e "$unit" || -L "$unit" ]]; then
  [[ ! -L "$unit" ]] && cmp -s deploy/weflow-harness.service "$unit" || die "Existing unit differs. Review before installing."
elif systemctl --user cat "$name" >/dev/null 2>&1; then
  die "A different service already owns $name."
fi
if [[ -e "$base/current" && ! -L "$base/current" ]]; then die "Unexpected release path."; fi
revision="$(git rev-parse --verify HEAD)"
git diff --quiet HEAD -- deploy weflow || die "Commit or review local runtime edits before installing."
git ls-files --error-unmatch deploy/host.py deploy/weflow-harness.service >/dev/null
previous="$(readlink "$base/current" || true)"
enabled=0
running=0
systemctl --user is-enabled --quiet "$name" 2>/dev/null && enabled=1
systemctl --user is-active --quiet "$name" && running=1
if (( running && enabled )) && [[ "$previous" == "$base/releases/$revision."* ]] &&
   "${py[@]}" deploy/host.py verify 2>/dev/null; then
  printf 'Already running WeFlow revision %s\n' "$revision"
  loginctl show-user "$(id -un)" -p Linger || true
  exit 0
fi
if [[ $running == 0 ]]; then
  "${py[@]}" -c 'import socket; s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1",8790))' || die "Port 8790 is busy. Leave the existing service alone."
fi
"${py[@]}" deploy/host.py init
mkdir -p "$base/releases" "$(dirname "$unit")"
work="$(mktemp -d "$base/releases/$revision.XXXXXXXX")"
git archive HEAD -- deploy/host.py weflow | tar -xf - -C "$work"
switch_to() {
  ln -s -- "$1" "$base/.current.$$"
  mv -Tf -- "$base/.current.$$" "$base/current"
}
rollback() {
  trap - EXIT
  echo "Installation failed. Restoring prior service state." >&2
  systemctl --user stop "$name" || true
  if [[ -n "$previous" ]]; then switch_to "$previous"; else unlink "$base/current"; fi
  if (( ! enabled )); then systemctl --user disable "$name" || true; fi
  if (( running )); then systemctl --user start "$name" || true; fi
  exit 1
}
if [[ ! -e "$unit" ]]; then install -m 600 deploy/weflow-harness.service "$unit"; fi
systemctl --user daemon-reload
switch_to "$work"
trap rollback EXIT
systemctl --user enable "$name"
systemctl --user restart "$name"
for attempt in {1..12}; do
  if result=$("${py[@]}" "$base/current/deploy/host.py" verify 2>/dev/null); then
    pid=$(printf '%s' "$result" | "${py[@]}" -c 'import json,sys; print(json.load(sys.stdin)["pid"])')
    if [[ "$pid" == "$(systemctl --user show -p MainPID --value "$name")" ]]; then
      trap - EXIT
      printf 'WeFlow revision %s\n%s\n' "$revision" "$result"
      loginctl show-user "$(id -un)" -p Linger || true
      exit 0
    fi
  fi
  sleep 1
done
die "Check journalctl --user -u weflow-harness.service"
