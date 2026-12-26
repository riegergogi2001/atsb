#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Our receive side against the sender Inferno, unchanged. Both run in one container without any network but a virtual cable between them.
#   run.sh <source folder of Inferno, with its submodules>
set -e
here=$(cd "$(dirname "$0")" && pwd) inferno=$(cd "$1" && pwd)
docker build -q -t sd16-inferno-plugin -f "$inferno/Dockerfile.alpine-alsa" "$inferno" > /dev/null
docker build -q -t sd16-inferno -f "$here/Dockerfile.txt" "$here" > /dev/null
docker run --rm --network none --cap-add NET_ADMIN --cap-add SYS_ADMIN --security-opt apparmor=unconfined --shm-size 200m \
    --ulimit memlock=200000000 -v "$here/../../..":/targets:ro -v "$inferno":/inferno:ro -w /targets/aoip sd16-inferno sh tests/inferno/both.sh
