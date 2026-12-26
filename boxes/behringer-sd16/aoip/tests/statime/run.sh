#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# The follower of Statime (its branch for PTPv1, unchanged) locks to our leader. Both run in one container without any network but a virtual
# cable between them; the clock that is steered is one inside of the program, the container has no right to set the one of the machine.
#   run.sh <source folder of Statime, with its submodules> <build folder>
set -e
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$2"
docker build -q -t sd16-statime -f "$here/Dockerfile.txt" "$1" > /dev/null
docker run --rm --network none --cap-add NET_ADMIN --cap-add SYS_ADMIN --security-opt apparmor=unconfined \
    -v "$here/../../..":/targets:ro -v "$(cd "$2" && pwd)":/out -w /targets/aoip sd16-statime sh tests/statime/both.sh 60
tail -1 "$2/leader.txt"
python3 "$here/check.py" "$2/follower.txt"
