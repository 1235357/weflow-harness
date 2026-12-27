#!/usr/bin/env bash
# Test the real installer's transitions without a user manager or a real HOME.
set -euo pipefail
umask 077
root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
temp="$(mktemp -d)"
export HOME="$temp/home" fixture="$temp/manager"
unset XDG_CONFIG_HOME
src="$temp/source"
state="$HOME/.local/share/weflow-harness"
service="$HOME/.config/systemd/user/weflow-harness.service"
mkdir -p "$HOME" "$fixture" "$src/deploy" "$src/weflow"
cp "$root/deploy/weflow-harness.service" "$src/deploy/"
touch "$src/deploy/inbox.py" "$src/deploy/console.html" "$src/deploy/team.html" "$src/deploy/reconnect.html" "$src/weflow/__init__.py"

# Insert fakes in a throwaway copy, before the installer executes any commands.
cat > "$src/deploy/linux.sh" <<'MOCK'
git() {
  case "$1" in
    rev-parse) echo "$REV" ;;
    diff) [[ ! -e "$fixture/dirty" ]] ;;
    archive) shift 3; tar -cf - -- "$@" ;;
    *) return 99 ;;
  esac
}
systemctl() {
  [[ $1 == --user ]] || return 99
  shift
  case "$1" in
    show) if [[ $3 == MainPID ]]; then cat "$fixture/pid"; else echo Version=fixture; fi ;;
    cat) return 1 ;;
    is-active) [[ -f "$fixture/pid" ]] ;;
    is-enabled) [[ -f "$fixture/enabled" ]] ;;
    enable) touch "$fixture/enabled" ;;
    disable) [[ ! -f "$fixture/enabled" ]] || unlink "$fixture/enabled" ;;
    restart|start)
      version="$(cat "$base/current/deploy/host.py")" || return 1
      echo "$version" >> "$fixture/starts"
      [[ $version != broken && $version != "$(cat "$fixture/reject" 2>/dev/null || :)" ]] || return 1
      if [[ $version == wrongpid ]]; then echo 99; else echo 17; fi > "$fixture/pid"
      ;;
    stop) [[ ! -f "$fixture/pid" ]] || unlink "$fixture/pid" ;;
    reset-failed|daemon-reload) : ;;
    *) return 99 ;;
  esac
}
loginctl() { :; }
sleep() { :; }
timeout() { shift; "$@"; }
fixture_python() {
  case "$1" in
    -c) if [[ $2 == *json* ]]; then cat >/dev/null; echo 17; fi ;;
    -) cat >/dev/null; [[ "$(cat "$2")" != badinit ]] ;;
    *) [[ $2 == verify && -f "$fixture/pid" ]] || return 1; echo '{"pid":17}' ;;
  esac
}
MOCK
if [[ "$(uname -s)" == MINGW* ]]; then
  # Git Bash can test the links with MSYS=winsymlinks:nativestrict.
  cat >> "$src/deploy/linux.sh" <<'WINDOWS'
uname() { echo Linux; }
flock() { :; }
stat() { echo 700; }
WINDOWS
fi
sed 's@^py=(/usr/bin/python3 -I -S -B)@py=(fixture_python)@' "$root/deploy/linux.sh" >> "$src/deploy/linux.sh"
grep -q '^py=(fixture_python)' "$src/deploy/linux.sh"
run() { bash "$src/deploy/linux.sh" "$@"; }
reject() {
  if run "$@" >"$fixture/log" 2>&1; then echo "Unexpected installer success: $*" >&2; exit 1; fi
}
version() { export REV; REV="$(printf '%040d' "$1")"; echo "$2" > "$src/deploy/host.py"; }
check() {
  [[ "$(readlink "$state/current")" == "$1" && "$(readlink "$state/previous")" == "$2" ]]
  [[ -f "$fixture/enabled" && "$(cat "$fixture/pid")" == 17 ]]
  for f in token rag.db model.json; do [[ "$(cat "$state/$f")" == "keep-$f" ]]; done
}

reject rollback
version 1 broken
reject
[[ ! -L "$state/current" && ! -e "$service" && ! -e "$fixture/enabled" && ! -e "$fixture/pid" ]]
version 2 first
run
first="$(readlink "$state/current")"
[[ -e "$first/deploy/inbox.py" && -e "$first/deploy/console.html" && -e "$first/deploy/team.html" && -e "$first/weflow/__init__.py" ]]
[[ -e "$first/deploy/reconnect.html" ]]
cmp "$service" "$src/deploy/weflow-harness.service"
for f in token rag.db model.json; do echo "keep-$f" > "$state/$f"; done
reject rollback
run | grep 'Already running WeFlow revision'
[[ "$(readlink "$state/current")" == "$first" && "$(grep -c '^first$' "$fixture/starts")" == 1 ]]

version 3 second
run install
second="$(readlink "$state/current")"
[[ "$first" != "$second" ]]
check "$second" "$first"
version 4 badinit
reject
check "$second" "$first"
[[ "$(grep -c '^second$' "$fixture/starts")" == 1 ]]
version 5 wrongpid
reject
grep -q 'Restored and verified' "$fixture/log"
check "$second" "$first"
echo first > "$fixture/reject"
reject rollback
check "$second" "$first"
unlink "$fixture/reject"
touch "$fixture/dirty"
reject
run rollback
check "$first" "$second"
run rollback
check "$second" "$first"
echo '# local change' >> "$service"
reject rollback
check "$second" "$first"
echo 'Linux installer transitions passed.'
