/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* fw/clock.c and lead.c as a program on a real network stack, for the test with the follower of somebody else (run.sh). It runs only
 * inside the container of that test. The sample counter is the clock of the machine; the time stamps are those of the kernel or of the
 * moment of sending, so some 10 us are to be expected instead of the 0.1 us of the gateware.
 *
 * Arguments: seconds to run. Prints one line a second. */
#include "clock.h"
#include "device.h"
#include "net.h"
#include "ptp1.h"
#include <arpa/inet.h>
#include <net/if.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>

struct net net = { .dev = &dev, .talks = 1 };
static uint8_t packet[PTP1_LEN_MAX];
static int sock[2];                      /* ports 319 and 320 */
static uint64_t departed;
static unsigned sent[5], heard[5];

/* Local position (clock.h): samples of 48 kHz since the machine started, and the fraction. */
static uint64_t position(const struct timespec *t)
{
    return (((uint64_t)t->tv_sec * 48000 << 16) + (uint64_t)((double)t->tv_nsec * 48000 * 65536 / 1e9)) & 0xffffffffffffull;
}
static uint64_t here(void) { struct timespec t; clock_gettime(CLOCK_REALTIME, &t); return position(&t); }

uint8_t *udp_data(void) { return packet; }
void udp_group(uint32_t group, unsigned port, unsigned from, unsigned len)
{
    struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons((uint16_t)port), .sin_addr.s_addr = group };
    (void)from;
    uint64_t before = here();
    if (sendto(sock[port - 319], packet, len, 0, (struct sockaddr *)&to, sizeof to) != (ssize_t)len) perror("send");
    departed = before + (here() - before) / 2;
    sent[packet[32] + 1]++;
}

static int open_port(unsigned port)
{
    int s = socket(AF_INET, SOCK_DGRAM, 0), on = 1, off = 0;
    struct sockaddr_in at = { .sin_family = AF_INET, .sin_port = htons((uint16_t)port) };
    struct ip_mreqn group = { { inet_addr("224.0.1.129") }, { INADDR_ANY }, (int)if_nametoindex("eth0") };
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &on, sizeof on);
    setsockopt(s, SOL_SOCKET, SO_TIMESTAMPNS, &on, sizeof on);
    setsockopt(s, IPPROTO_IP, IP_MULTICAST_LOOP, &off, sizeof off);
    if (bind(s, (struct sockaddr *)&at, sizeof at) || 
        setsockopt(s, IPPROTO_IP, IP_MULTICAST_IF, &group, sizeof group) || setsockopt(s, IPPROTO_IP, IP_ADD_MEMBERSHIP, &group, sizeof group)) { perror("port"); exit(1); }
    return s;
}

int main(int argc, char **argv)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 0, 0, 1 };
    long end = argc > 1 ? atol(argv[1]) * 1000 : 60000, shown = 0;
    memcpy(dev.mac, mac, 6);
    sock[0] = open_port(319); sock[1] = open_port(320);
    clock_reset();
    clock_net(0, 1, 0);                  /* port A alone */
    struct timespec start, t;
    clock_gettime(CLOCK_MONOTONIC, &start);
    for (int leaving = 0;;) {
        clock_gettime(CLOCK_MONOTONIC, &t);
        long ms = (t.tv_sec - start.tv_sec) * 1000 + (t.tv_nsec - start.tv_nsec) / 1000000;
        if (ms >= end) break;
        if (leaving) { clock_departed(departed, (uint32_t)ms); leaving = 0; }
        struct pollfd p[2] = { { sock[0], POLLIN, 0 }, { sock[1], POLLIN, 0 } };
        poll(p, 2, 1);
        for (int i = 0; i < 2; i++) if (p[i].revents & POLLIN) {
            uint8_t d[600]; union { struct cmsghdr h; char room[256]; } control;
            struct iovec v = { d, sizeof d };
            struct msghdr m = { .msg_iov = &v, .msg_iovlen = 1, .msg_control = &control, .msg_controllen = sizeof control };
            ssize_t n = recvmsg(sock[i], &m, 0);
            struct cmsghdr *c = CMSG_FIRSTHDR(&m);
            struct timespec at;
            if (n < 40 || !c || c->cmsg_type != SCM_TIMESTAMPNS) continue;
            memcpy(&at, CMSG_DATA(c), sizeof at);
            udp_in_t in = { .at = (uint16_t)(319 + i), .data = d, .len = (unsigned)n, .pos = position(&at) };
            if (d[32] < 4) heard[d[32] + 1]++;
            clock_packet(&in, (uint32_t)ms);
        }
        leaving = clock_tick((uint32_t)ms, (uint32_t)(here() >> 16)) == 2;
        if (ms / 1000 > shown) {
            shown = ms / 1000;
            printf("%ld s: role %d, second %u, sent %u Sync %u Follow_Up %u Delay_Resp, heard %u Sync %u Delay_Req\n", shown, clk.role, clk.sec,
                   sent[PTP1_SYNC], sent[PTP1_FOLLOW_UP], sent[PTP1_DELAY_RESP], heard[PTP1_SYNC], heard[PTP1_DELAY_REQ]);
            fflush(stdout);
        }
    }
    return 0;
}
