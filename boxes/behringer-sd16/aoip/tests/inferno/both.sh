#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Inside of the container of run.sh: the sender and our side, each in a network of its own, with one cable between them. The sender plays a test
# signal on 8 channels (unit.c), and is started again in between.
set -e
gcc -std=c11 -D_GNU_SOURCE -O1 -Wall -Ifw -Ibase/sd16/fw -Itests -include fw/shadow.h -o /tmp/unit tests/inferno/unit.c fw/rx.c fw/rx_arc.c \
    fw/rx_find.c fw/rx_flow.c fw/arc.c fw/arc_set.c fw/names.c fw/mdns.c fw/stencil.c fw/txflow.c fw/side.c fw/device.c fw/rate.c fw/msg.c fw/dns.c base/sd16/fw/util.c
gcc -w -o /tmp/clock_server /inferno/test/dockerized_trx/fake_usrvclock_server/fake_usrvclock_server.c
ip netns add other
ip link add eth0 type veth peer name eth0 netns other
ip addr add 169.254.8.9/16 dev eth0; ip link set eth0 up
ip netns exec other ip addr add 169.254.8.2/16 dev eth0; ip netns exec other ip link set eth0 up; ip netns exec other ip link set lo up
export INFERNO_NAME=partner INFERNO_BIND_IP=169.254.8.2 INFERNO_TX_CHANNELS=8 INFERNO_CLOCK_PATH=/tmp/clock USRVCLOCK_SOCKET=/tmp/clock RUST_LOG=warn
/tmp/clock_server &
/tmp/unit tone 4800000 8 > /tmp/tone                     # 100 s
sender() { ip netns exec other aplay -q -D inferno -t raw -f S32_LE -c 8 -r 48000 /tmp/tone 2>> /tmp/sender.log & }
result=0
sender
sleep 5
echo "--- two flows, of which the first grows while it plays; one channel at two outputs; none at one"
/tmp/unit play 169.254.8.9 partner 10 "TX 1" "TX 5" - "TX 3" "TX 1" "TX 8" "TX 2" "TX 7" || result=1
echo "--- the sender starts again 1 s after the subscription"
(sleep 1; killall aplay; sleep 1; rm -f /tmp/usrvclock-client*; sender) &
/tmp/unit play 169.254.8.9 partner 10 "TX 4" "TX 6" || result=1
echo "--- the sender says"; grep -v "before clock is valid" /tmp/sender.log || true
[ $result = 0 ] || tail -20 /tmp/sender.log
exit $result
