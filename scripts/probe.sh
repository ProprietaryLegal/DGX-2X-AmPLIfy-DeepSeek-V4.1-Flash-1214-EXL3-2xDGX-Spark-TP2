#!/usr/bin/env bash
# What check.sh asks of one Spark. Runs here, and on the second Spark over ssh. It changes nothing. Every line it prints is one
# thing that is missing; the last line is always "asked everything", so silence is never taken for a yes.
# Usage: probe.sh platform <name>
#        probe.sh all <name> <first|second> <image> <container> <bytes for Docker> [<bytes> <path>]...
set -euo pipefail
what=$1 name=$2
miss() { printf '%s: %s\n' "$name" "$*"; }
finish() { echo "asked everything"; exit 0; }
have() { command -v "$1" >/dev/null 2>&1; }
gib() { awk -v b="$1" 'BEGIN { printf "%.0f", b / 1073741824 }'; }

# ---------------------------------------------------------------- is it a Spark at all
if [[ $(uname -m) != aarch64 ]]; then
  miss "it is $(uname -m), not a DGX Spark (aarch64, GB10 chip): this build runs on two DGX Sparks and nothing else."
  finish
fi
if ! have nvidia-smi; then
  miss "the NVIDIA driver is missing (no nvidia-smi): bring DGX OS up to date and reboot."
  finish
fi
if ! gpu=$(nvidia-smi --query-gpu=name,driver_version --format=csv,noheader 2>&1); then
  miss "the NVIDIA driver does not answer (nvidia-smi: ${gpu%%$'\n'*}): reboot, or bring DGX OS up to date."
  finish
fi
if [[ $gpu != *GB10* ]]; then
  miss "its GPU is ${gpu%%,*}, not the GB10 of a DGX Spark: this build has kernels for the GB10 only."
  finish
fi
[[ $what == all ]] || finish
role=$3 image=$4 container=$5 docker_bytes=$6
shift 6

# ---------------------------------------------------------------- driver, programs, Docker
driver=${gpu##*, }
[[ ${driver%%.*} =~ ^(5[89][0-9]|[6-9][0-9]{2}|[1-9][0-9]{3,})$ ]] ||
  miss "its NVIDIA driver is $driver, and the CUDA 13 programs of this build need 580 or newer: bring DGX OS up to date."
programs=(docker:docker-ce rsync:rsync python3:python3 ip:iproute2 ping:iputils-ping gzip:gzip)
[[ $role == second ]] || programs+=(git:git curl:curl ssh:openssh-client scp:openssh-client flock:util-linux)
for p in "${programs[@]}"; do
  have "${p%%:*}" || miss "${p%%:*} is missing: sudo apt install ${p#*:}"
done
if [[ $role == first ]] && have python3 && ! python3 -c 'import ensurepip, sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
  miss "Python 3.10 or newer with venv is missing: sudo apt install python3-venv"
fi
docker_root=""
if have docker; then
  if docker_root=$(docker info --format '{{.DockerRootDir}}' 2>/dev/null) && [[ -n $docker_root ]]; then
    have nvidia-ctk || miss "Docker cannot reach the GPU (no nvidia-ctk): sudo apt install nvidia-container-toolkit, then sudo nvidia-ctk runtime configure --runtime=docker and sudo systemctl restart docker"
    [[ $role == second ]] || docker buildx version >/dev/null 2>&1 || miss "Docker cannot build this image (no buildx): sudo apt install docker-buildx-plugin"
  else
    docker_root=""
    miss "Docker does not answer the user $(id -un): sudo usermod -aG docker $(id -un), then log out and in again (if Docker is off: sudo systemctl enable --now docker)."
  fi
fi
[[ -d /dev/infiniband ]] || miss "the network card's RDMA devices are missing (no /dev/infiniband): bring DGX OS up to date and reboot."

# ---------------------------------------------------------------- memory: what the recipe's start asks for, unless the server already runs
running=""
[[ -z $docker_root ]] || running=$(docker ps --format '{{.Names}}' | grep -xF -- "$container" || true)
if [[ -z $running ]]; then
  free_gib=$(awk '/^MemAvailable:/ { printf "%d", $2 / 1048576 }' /proc/meminfo)
  (( free_gib >= 110 )) || miss "only $free_gib GiB of its memory are free, and a start needs 110: stop the other programs that use memory (another model server, a desktop session)."
fi

# ---------------------------------------------------------------- drive space: what is not there yet, added up for each file system
declare -A need=() room=()
add() { # <bytes still to be written> <path>
  local at=$2 mount avail
  (( $1 > 0 )) || return 0
  while [[ ! -d $at ]]; do at=$(dirname "$at"); done
  read -r avail mount < <(df -B1 --output=avail,target -- "$at" | tail -n 1)
  need[$mount]=$(( ${need[$mount]:-0} + $1 ))
  room[$mount]=$avail
}
if [[ -n $docker_root ]] && ! docker image inspect "$image" >/dev/null 2>&1; then
  # Docker's folder can be closed to users: its parent is on the same drive unless it is a mount of its own
  add "$docker_bytes" "$docker_root"
fi
while (( $# )); do
  got=0
  [[ ! -e $2 ]] || got=$(du -sLB1 -- "$2" | cut -f1)
  add $(( $1 - got )) "$2"
  shift 2
done
folders="MODEL_DIR, HF_CACHE, CACHE_ROOT"
[[ $role == first ]] || folders="WORKER_MODEL_DIR, WORKER_ENGRAM_DIR, WORKER_PREPARED_DIR"
for m in "${!need[@]}"; do
  (( need[$m] <= room[$m] )) || miss "$(gib "${need[$m]}") GiB are still to be written on the drive at $m, and only $(gib "${room[$m]}") GiB are free there: free $(gib $(( need[$m] - room[$m] ))) GiB or more, or move the folders in recipe/scripts/local.sh ($folders)."
done
finish
