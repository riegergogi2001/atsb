#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Inside of the container of run.sh: our leader and the follower, each in a network of its own, with one cable between them.
set -e
gcc -std=c11 -D_GNU_SOURCE -O1 -Wall -Ifw -Ibase/sd16/fw -include fw/shadow.h -o /tmp/leader tests/statime/leader.c fw/clock.c fw/lead.c fw/follow.c \
    fw/ptp1.c fw/device.c fw/rate.c fw/msg.c fw/stencil.c fw/side.c
ip netns add other
ip link add eth0 address 02:53:3d:00:00:01 type veth peer name eth0 address 00:11:22:33:44:55 netns other
ip addr add 203.0.113.1/24 dev eth0; ip link set eth0 up
ip netns exec other ip addr add 203.0.113.2/24 dev eth0; ip netns exec other ip link set eth0 up
cd /src
ip netns exec other target/release/statime -c /targets/aoip/tests/statime/follower.toml > /out/follower.txt 2>&1 &
/tmp/leader "$1" > /out/leader.txt
kill $!
