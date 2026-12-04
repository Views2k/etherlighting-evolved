#!/usr/bin/env bash
# Exercise the installed package in a disposable Ubuntu CI runner.
set -euo pipefail
[[ "$GITHUB_ACTIONS" == true && "$RUNNER_OS" == Linux ]]
shopt -s failglob
packages=(outputs/native/EtherlightingEvolved-*-linux-host-amd64.deb)
[[ ${#packages[@]} == 1 ]]
sudo dpkg -i "${packages[0]}"
tmp=$(mktemp -d)
out="$PWD/outputs/native-check/rack"
mkdir -p "$out"
trap 'sudo systemctl stop etherlighting-host.socket etherlighting-host.service; rm -f "$tmp/enrollment.json"; rmdir "$tmp"' EXIT
jq -n --arg user "$(id -un)" '{rack_user:$user,switch_address:"192.0.2.1",switch_fingerprint:("SHA256:"+("A"*43))}' > "$tmp/enrollment.json"
sudo /usr/bin/python3 -I /usr/lib/etherlighting-host/configure.py "$tmp/enrollment.json"
socket=/run/etherlighting-host.sock
url=http://127.0.0.1:4180
request=(curl --unix-socket "$socket" --fail --silent --show-error --max-time 45)
"${request[@]}" "$url/api/session" | jq -e '.logged_in == false'
[[ $(stat -c '%a:%u' "$socket") == "600:$(id -u)" ]]
pid=$(systemctl show -p MainPID --value etherlighting-host.service)
[[ "$pid" -gt 1 && $(ps -o uid= -p "$pid" | xargs) -ne 0 ]]
[[ $(systemctl show -p NoNewPrivileges --value etherlighting-host.service) == yes ]]
if sudo -u nobody curl --silent --unix-socket "$socket" --max-time 2 "$url/api/session"; then exit 1; fi
if curl --noproxy '*' --silent --connect-timeout 1 "$url/api/session"; then exit 1; fi
"${request[@]}" "$url/api/private-access" | jq -e '.enabled == false and .can_configure == false'
[[ $(curl --unix-socket "$socket" -s -o /dev/null -w '%{http_code}' -X POST "$url/api/private-access/refresh") == 403 ]]
"${request[@]}" -H 'Content-Type: application/json' --data '{"host":"demo"}' "$url/api/session/login" | jq -e '.logged_in and .simulated'
.venv/bin/python - <<'PY'
from websockets.sync.client import unix_connect
with unix_connect("/run/etherlighting-host.sock", uri="ws://127.0.0.1:4180/api/ws", open_timeout=10) as socket:
    assert socket.recv(timeout=10)
PY
timeout 120 xvfb-run -a env EE_SYSTEMD_CLIENT=1 /usr/lib/etherlighting-host/client/EtherlightingEvolved --url "$url" --shot "$out" --page Lighting --size 1280x400
.venv/bin/python -c 'from PIL import Image; import sys; im=Image.open(sys.argv[1]); assert im.size==(1280,400) and any(lo<hi for lo,hi in im.convert("RGB").getextrema())' "$out/shot.png"
"${request[@]}" "$url/api/session" | jq -e '.logged_in and .simulated'
