#!/usr/bin/env bash
# Start the teacher with Docker. What it downloads and what you learn stay in Docker volumes of their own.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

usage() {
  cat <<'HELP'
bash start_portable.sh            start the teacher and open it in the browser
bash start_phone.sh               start it and let the phones on your home Wi-Fi in
bash start_portable.sh --update   start it after downloading a newer version
bash stop_portable.sh             stop it and free its memory; nothing you learned is lost

  --gpu, --cpu           use an NVIDIA graphics card (needs the NVIDIA Container Toolkit), or not any more
  --phone-host ADDRESS   the address of this computer on the Wi-Fi, if it cannot be found
  --computer-only        keep phones out again
  --no-browser           do not open the browser
  --status, --logs       what is running, and what it says

It needs Docker Engine with its Compose plugin: https://docs.docker.com/engine/install/
The first start downloads several GB. Later ones work without internet.
HELP
}

fail() {
  printf '%s\n' "$@" >&2
  exit 1
}

private() {     # an address on a home network
  local part='(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
  [[ $1 =~ ^(10\.$part|172\.(1[6-9]|2[0-9]|3[01])|192\.168)\.$part\.$part$ ]]
}

own_address() {     # Wi-Fi first, then cable; nothing is sent to find it
  local kind device address
  local -a found
  for kind in wl e; do
    found=()
    while read -r _ device _ address _; do
      [[ $device == "$kind"* ]] && private "${address%/*}" && found+=("${address%/*}")
    done < <(ip -o -4 address show up scope global | grep -v secondary)
    (( ${#found[@]} == 0 )) || break
  done
  (( ${#found[@]} == 1 )) || fail 'The address of this computer on the home network could not be found.' \
    'Give it yourself, for example: bash start_phone.sh --phone-host 192.168.1.20'
  printf '%s\n' "${found[0]}"
}

remember() {    # a choice for the next start, or its end
  if [[ $2 ]]; then printf '%s\n' "$2" > "$1"; else rm -f -- "$1"; fi
}

action=start update='' browser=1 page=''
mode=$(cat .portable-mode 2>/dev/null || true)
host=$(cat .portable-phone 2>/dev/null || true)
while (( $# )); do
  case $1 in
    --update) update=1 ;;
    --gpu) mode=nvidia ;;
    --cpu) mode='' ;;
    --no-browser) browser='' ;;
    --stop | --status | --logs) action=${1#--} ;;
    --phone) page=/phone.html; [[ " $* " == *' --phone-host '* ]] || host=$(own_address) ;;
    --phone-host) host=${2-}; private "$host" || fail "--phone-host needs an address such as 192.168.1.20."; shift ;;
    --computer-only) host='' ;;
    -h | --help) usage; exit ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

command -v docker >/dev/null || fail 'Docker is not installed: https://docs.docker.com/engine/install/'
version=$(docker compose version --short 2>/dev/null) || fail 'The Compose plugin of Docker is missing: https://docs.docker.com/compose/install/linux/'
cpus=$(docker info --format '{{.NCPU}}' 2>/dev/null) || fail 'Docker is not running, or your account may not use it yet:' \
  'https://docs.docker.com/engine/install/linux-postinstall/'
[[ -z $host || $(printf '%s\n' 2.24.4 "${version#v}" | sort -V | head -n 1) == 2.24.4 ]] ||
  fail "Phones need Docker Compose 2.24.4 or newer, and this is $version. Update it, or use --computer-only."

# Half of the processor for the model, so that the computer stays usable. Limits in a file named .env go first.
export PARLIAMO_PHONE_HOST=$host
export PARLIAMO_DEFAULT_MODEL_CPUS=$(( cpus < 2 ? 1 : cpus > 16 ? 8 : cpus / 2 ))
export PARLIAMO_DEFAULT_APP_CPUS=$(( cpus < 2 ? 1 : 2 ))
compose=(docker compose --project-name gemma-teacher-portable --file compose.yaml)
[[ $mode != nvidia ]] || compose+=(--file compose.gpu.yaml)
[[ -z $host ]] || compose+=(--file compose.phone.yaml)
setup=("${compose[@]}" --profile setup run --rm --no-deps setup)
trap 'printf "\nDocker could not finish. Read the message above, then try again.\nMore: bash start_portable.sh --logs\n" >&2' ERR

case $action in
  stop) "${compose[@]}" stop; echo 'The teacher is stopped. Everything you learned is saved.'; exit ;;
  status) exec "${compose[@]}" ps ;;
  logs) exec "${compose[@]}" logs --tail 80 --follow app ollama ;;
esac
remember .portable-mode "$mode"
remember .portable-phone "$host"

if [[ $update ]] || ! docker image inspect parliamo-portable:local >/dev/null 2>&1; then
  echo 'Preparing the program…'
  "${compose[@]}" build app
fi
"${compose[@]}" up --detach --wait --wait-timeout 180 ollama
if [[ $update ]] || ! "${setup[@]}" check; then
  echo 'Downloading the teacher and its voices. The first time this is several GB: keep this window open.'
  "${setup[@]}" setup
fi
"${compose[@]}" up --detach --no-build --pull never --no-deps --wait --wait-timeout 180 app

port=$("${compose[@]}" port app 8765)
port=${port##*:}
printf '\nReady: http://127.0.0.1:%s\nTo stop: bash stop_portable.sh\n' "$port"
[[ -z $host ]] || printf 'On a phone in the same Wi-Fi: http://%s:%s/phone.html\n' "$host" "$port"
[[ -z $browser ]] || xdg-open "http://127.0.0.1:$port$page" >/dev/null 2>&1 || true
