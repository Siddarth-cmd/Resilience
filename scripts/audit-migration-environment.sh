#!/usr/bin/env bash
set -u
failed=0
check() {
  printf '\n$ %s\n' "$*"
  "$@" || { printf 'FAILED (%s)\n' "$?"; failed=1; }
}
. /etc/os-release
printf '%s\n' "$PRETTY_NAME"
check test "$ID" = ubuntu
check uname -srm
check id
check test "$(id -u)" -ne 0
check free -h
check df -h / "$PWD"
check test "$(cat /proc/1/comm)" = systemd
check systemctl list-units --type=service --state=running --no-pager --no-legend
check stat -fc %T /sys/fs/cgroup
check cat /sys/fs/cgroup/cgroup.controllers
check unshare --user --map-root-user true
check curl -fsSI --max-time 15 https://archive.ubuntu.com/ubuntu/
check test -r README.md
check test -w docs/evidence/migration/phase-02
check test -w "$HOME"
for name in hg podman nomad buildbot buildbot-worker grype prometheus grafana python3 node; do
  command -v "$name" || printf '%s absent from PATH\n' "$name"
done
exit "$failed"

