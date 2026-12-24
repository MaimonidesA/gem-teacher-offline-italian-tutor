#!/usr/bin/env bash
# The portable edition keeps all app data and models in its own Docker volumes.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

action=start
update=0
open_browser=1
mode=cpu
mode_changed=0
phone_host=
phone_changed=0
phone_setup=0
computer_only=0
if [[ -f .portable-phone ]]; then
  phone_host=$(<.portable-phone)
  phone_host=${phone_host%$'\r'}
fi
if [[ -f .portable-mode ]]; then
  IFS= read -r mode < .portable-mode || true
  mode=${mode%$'\r'}
  [[ "$mode" == cpu || "$mode" == nvidia ]] || mode=cpu
fi
while (( $# )); do
  option=$1
  case "$option" in
    --update) update=1 ;;
    --gpu) mode=nvidia; mode_changed=1 ;;
    --cpu) mode=cpu; mode_changed=1 ;;
    --no-browser) open_browser=0 ;;
    --stop) action=stop ;;
    --status) action=status ;;
    --logs) action=logs ;;
    --phone) phone_setup=1 ;;
    --phone-host)
      if (( $# < 2 )); then
        printf '%s\n' "--phone-host needs this computer's private Wi-Fi IPv4 address." >&2
        exit 2
      fi
      phone_host=$2; phone_changed=1; shift ;;
    --computer-only) computer_only=1 ;;
    -h|--help)
      cat <<'HELP'
Start:  bash start_portable.sh [--gpu|--cpu] [--no-browser]
Phone:  bash start_phone.sh [--phone-host 192.168.1.20]
Local:  bash start_portable.sh --computer-only
Update: bash start_portable.sh --update
Stop:   bash stop_portable.sh
Status: bash start_portable.sh --status
Logs:   bash start_portable.sh --logs

Install Docker Engine with the Compose plugin first:
https://docs.docker.com/engine/install/
The first start downloads the app, voices and model. Keep internet connected.
Later starts reuse the downloaded files. --gpu enables NVIDIA GPU support;
Linux also needs NVIDIA Container Toolkit. --cpu returns to CPU mode.
The selected mode is remembered in this folder. Stop retains learning data.
The phone shortcut detects this computer's Wi-Fi or Ethernet address and
opens the QR code. Use it only on a trusted network. Phone mode requires
Docker Compose 2.24.4 or newer. --computer-only turns phone sharing off again.
HELP
      exit 0 ;;
    *) printf 'Unknown option: %s\nUse --help for available options.\n' "$option" >&2; exit 2 ;;
  esac
  shift
done

private_ipv4() {
  [[ "$1" =~ ^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})$ ]] || return 1
  local -a octets=("${BASH_REMATCH[@]:1}")
  local octet
  for octet in "${octets[@]}"; do
    [[ "$octet" == 0 || "$octet" != 0* ]] || return 1
    (( 10#$octet <= 255 )) || return 1
  done
  (( octets[0] == 10 || octets[0] == 172 && octets[1] >= 16 && octets[1] <= 31 || octets[0] == 192 && octets[1] == 168 ))
}
detect_phone_address() {
  # Read local address assignments. No internet probe or VPN routing needed.
  local device family address rest
  local -a wifi=() wired=()
  while read -r _ device family address rest; do
    address=${address%/*}
    [[ "$family" == inet && " $rest " != *' secondary '* ]] || continue
    private_ipv4 "$address" || continue
    case "$device" in
      wl*) wifi+=("$address") ;;
      en*|eth[0-9]*) wired+=("$address") ;;
    esac
  done < <(ip -o -4 addr show up scope global 2>/dev/null)
  if (( ${#wifi[@]} == 1 )); then
    printf '%s\n' "${wifi[0]}"
  elif (( ${#wifi[@]} == 0 && ${#wired[@]} == 1 )); then
    printf '%s\n' "${wired[0]}"
  else
    printf '%s\n' 'Could not identify one private Wi-Fi or Ethernet address.' \
      'Connect to your home Wi-Fi or specify your computer’s address, e.g. bash start_phone.sh --phone-host 192.168.1.20' >&2
    return 2
  fi
}
if (( (phone_changed || phone_setup) && computer_only )); then
  printf '%s\n' 'Choose either phone sharing or --computer-only.' >&2
  exit 2
fi
if (( phone_setup && !phone_changed )); then
  phone_host=$(detect_phone_address)
  phone_changed=1
fi
if (( computer_only )); then
  phone_host=
elif (( phone_changed )) || [[ -n "$phone_host" ]]; then
  if ! private_ipv4 "$phone_host"; then
    printf '%s\n' 'Phone sharing needs a private IPv4 address: 10.x.x.x, 172.16-31.x.x or 192.168.x.x.' \
      "Use this computer's Wi-Fi address, or --computer-only to disable phone sharing." >&2
    exit 2
  fi
fi

if ! command -v docker >/dev/null 2>&1; then
  printf '%s\n' 'Docker is not installed. Install Docker Engine and its Compose plugin:' \
    'https://docs.docker.com/engine/install/' \
    'Then run this launcher again. Your existing app is unchanged.' >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  printf '%s\n' 'Docker Compose is missing. Install the Compose plugin:' \
    'https://docs.docker.com/compose/install/linux/' >&2
  exit 1
fi
if ! docker_os=$(docker info --format '{{.OSType}}' 2>/dev/null); then
  printf '%s\n' 'Docker is not running or this account cannot access it.' \
    'Start Docker, then run this launcher again. Linux permissions help:' \
    'https://docs.docker.com/engine/install/linux-postinstall/' >&2
  exit 1
fi
if [[ "$docker_os" != linux ]]; then
  printf '%s\n' 'This app needs Linux containers. Switch Docker to Linux containers and retry.' >&2
  exit 1
fi
if [[ -n "$phone_host" ]]; then
  printf 'Sharing the teacher with devices on your trusted home network (%s).\n' "$phone_host"
  compose_version=$(docker compose version --short 2>/dev/null) || compose_version=
  phone_compose_ok=0
  if [[ "$compose_version" =~ ^v?([0-9]{1,4})\.([0-9]{1,4})\.([0-9]{1,4})([-+].*)?$ ]]; then
    major=$((10#${BASH_REMATCH[1]})); minor=$((10#${BASH_REMATCH[2]})); patch=$((10#${BASH_REMATCH[3]}))
    if (( major > 2 || major == 2 && (minor > 24 || minor == 24 && patch >= 4) )); then
      phone_compose_ok=1
    fi
  fi
  if (( ! phone_compose_ok )); then
    printf '%s\n' 'Phone sharing requires Docker Compose 2.24.4 or newer. Update Docker Compose, or use --computer-only.' >&2
    exit 1
  fi
  export PARLIAMO_PHONE_HOST="$phone_host"
else
  unset PARLIAMO_PHONE_HOST
fi

# Size defaults against the Docker VM, which may have fewer CPUs than its host.
# Only fallback variables are exported; explicit .env limits stay authoritative.
docker_cpus=$(docker info --format '{{.NCPU}}' 2>/dev/null) || docker_cpus=1
[[ "$docker_cpus" =~ ^[1-9][0-9]{0,4}$ ]] || docker_cpus=1
model_cpus=$((docker_cpus / 2))
(( model_cpus >= 1 )) || model_cpus=1
(( model_cpus <= 4 )) || model_cpus=4
app_cpus=2
(( docker_cpus >= 2 )) || app_cpus=1
export PARLIAMO_DEFAULT_MODEL_CPUS="$model_cpus" PARLIAMO_DEFAULT_APP_CPUS="$app_cpus"

compose=(docker compose --project-name gemma-teacher-portable --file compose.yaml)
if [[ "$mode" == nvidia ]]; then
  compose+=(--file compose.gpu.yaml)
fi
if [[ -n "$phone_host" ]]; then
  compose+=(--file compose.phone.yaml)
fi
trap 'result=$?; printf "\nDocker could not complete this action. Read the error above, then retry.\nDetails: bash start_portable.sh --logs\nTo release the portable teacher memory: bash stop_portable.sh\n" >&2; exit "$result"' ERR
if (( phone_changed )); then
  printf '%s\n' "$phone_host" > .portable-phone.tmp
  mv -- .portable-phone.tmp .portable-phone
elif (( computer_only )); then
  rm -f -- .portable-phone
fi
case "$action" in
  stop)
    "${compose[@]}" stop
    printf '%s\n' 'Portable teacher stopped. Your lessons, voices and model are saved.'
    exit 0 ;;
  status) exec "${compose[@]}" ps ;;
  logs) exec "${compose[@]}" logs --tail 80 --follow app ollama ;;
esac

if (( mode_changed )); then
  printf '%s\n' "$mode" > .portable-mode.tmp
  mv -- .portable-mode.tmp .portable-mode
fi
printf 'Starting the portable teacher (%s).\n' "$mode"
printf '%s\n' 'First setup can take several minutes and download several GB. Keep this window open.'
if (( update )) || ! docker image inspect parliamo-portable:local >/dev/null 2>&1; then
  printf '%s\n' 'Building the app and its speech tools...'
  "${compose[@]}" build app
fi
"${compose[@]}" up --detach --wait --wait-timeout 180 ollama
if ! "${compose[@]}" --profile setup run --rm --no-deps setup check; then
  printf '%s\n' 'Preparing the teacher, voices and six HPMOR books in both Italian and English...'
  "${compose[@]}" --profile setup run --rm --no-deps setup setup
elif (( update )); then
  "${compose[@]}" --profile setup run --rm --no-deps setup reading
fi
"${compose[@]}" up --detach --no-build --pull never --no-deps --wait --wait-timeout 180 app

# Ask Compose for the actual published port, including a custom .env port.
published=$("${compose[@]}" port app 8765)
port=${published##*:}
if [[ ! "$port" =~ ^[0-9]+$ ]]; then
  printf '%s\n' 'The app started, but its browser address could not be determined.' >&2
  exit 1
fi
url="http://127.0.0.1:$port"
if (( phone_setup )); then url+='/?phone=1'; fi
printf '\nReady: %s\nStop when finished: bash stop_portable.sh\n' "$url"
if [[ -n "$phone_host" ]]; then
  if (( phone_setup )); then
    printf 'Phone app on the same Wi-Fi: http://%s:%s/reader/install/\n' "$phone_host" "$port"
  fi
  printf 'Phone setup on the same Wi-Fi: http://%s:%s/phone.html\n' "$phone_host" "$port"
fi
if (( open_browser )) && command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$url" >/dev/null 2>&1 || true
fi
