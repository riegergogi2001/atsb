/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The receive side of the unit as a program on Linux with real sockets, to be fed by a real sender: Inferno, in a container of its own
 * on a Docker network without a way out (run.sh). Sockets take the place of the audio block and of IGMP.
 *
 *   unit tone <samples> <channels>             test signal for the sender, 32 bit little-endian: 8 bits channel, 12 bits time, and the
 *                                              middle of the rest, because the sender adds dither
 *   unit play <address> <unit> <seconds> <channel>...   subscribes the outputs to these channels ("-": none), one after the other; then
 *                                              each output must play its channel for the time given. Result 0 if so. A stall of the
 *                                              sender on a busy machine is a gap for all outputs: shown, and no fault as long as no
 *                                              packet got lost on our side
 */
#include "arc.h"
#include "clock.h"
#include "hal.h"
#include "igmp.h"
#include "info.h"
#include "net.h"
#include "net_arp.h"
#include "rx_parts.h"
#include <arpa/inet.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

clock_now_t clk = { .locked = 1 };
struct net net = { .dev = &dev, .talks = 1 };             /* one network: port B has no address here */
static uint8_t packet[PKT_MAX];
enum { MDNS, CONTROL, MEDIA, SOCKETS = MEDIA + RX_FLOWS };       /* a multicast flow has its own socket in the place of the unicast one */
static int sock[SOCKETS];
static unsigned looked, latency, sends[4];               /* sends: questions, requests, signs of life, orders */
static struct { unsigned count, from, slots, samples; } hw_flow[RX_FLOWS];
static struct { unsigned on, flow, slot; } hw_out[RX_CHANNELS];
static struct { uint32_t next, got, gaps, wrong; } heard[RX_CHANNELS];   /* by the signal: time of the next sample */

void con_putc(char c) { putchar(c); }
void info_changed(unsigned type) { (void)type; }
void arp_ask(uint32_t sender, uint32_t target) { (void)sender; (void)target; }

static uint32_t now_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint32_t)(t.tv_sec * 1000 + t.tv_nsec / 1000000);
}

/* An mDNS answer may also come to our own address. */
static int open_socket(unsigned port, uint32_t group)
{
    int s = socket(AF_INET, SOCK_DGRAM, 0), one = 1, room = 1 << 20;
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons((uint16_t)port), .sin_addr.s_addr = port == PORT_MDNS ? 0 : group };
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    setsockopt(s, SOL_SOCKET, SO_RCVBUF, &room, sizeof room);
    if (s < 0 || bind(s, (struct sockaddr *)&a, sizeof a)) { perror("socket"); exit(2); }
    if (group) {
        struct ip_mreq m = { { group }, { net.ip } };
        struct in_addr own = { net.ip };
        if (setsockopt(s, IPPROTO_IP, IP_ADD_MEMBERSHIP, &m, sizeof m)) { perror("group"); exit(2); }
        setsockopt(s, IPPROTO_IP, IP_MULTICAST_IF, &own, sizeof own);
    }
    return s;
}

/* ---- what the modules want from the unit */
uint8_t *udp_data(void) { return packet; }
void udp_reply(const udp_in_t *in, unsigned len) { (void)in; (void)len; sends[3]++; }
void udp_send(const uint8_t *mac, uint32_t ip, unsigned port, unsigned from, unsigned len)
{
    int i = from == PORT_MDNS ? MDNS : from == PORT_RX_CONTROL ? CONTROL : MEDIA + (int)(from - PORT_RX_MEDIA);
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons((uint16_t)port), .sin_addr.s_addr = ip };
    (void)mac;
    sends[i < MEDIA ? i : 2]++;
    if (i == CONTROL) printf("request %02x%02x to port %u\n", packet[6], packet[7], port);
    if (sendto(sock[i], packet, len, 0, (struct sockaddr *)&a, sizeof a) < 0) perror("send");
}
void udp_group(uint32_t group, unsigned port, unsigned from, unsigned len) { udp_send(0, group, port, from, len); }

void igmp_want(unsigned place, uint32_t group)
{
    int *s = &sock[MEDIA + place - 1];
    if (place >= IGMP_PLACES) return;    /* a group on port B */
    close(*s);
    *s = group ? open_socket(PORT_MEDIA_GROUP, group) : open_socket(PORT_RX_MEDIA + place - 1, 0);
}

void aud_write(unsigned n, uint32_t v)
{
    if (n == AUD_LOOK) looked = v;
    if (n == AUD_LATENCY) latency = v;
    if (n == AUD_RX_FLOW) hw_flow[v >> 24].slots = v >> 16 & 15;
    if (n == AUD_OUTPUT) {
        unsigned out = v >> 8;
        hw_out[out].on = v >> 7 & 1; hw_out[out].flow = v >> 4 & 7; hw_out[out].slot = v & 7;
    }
}
uint32_t aud_read(unsigned n) { return n == AUD_SEC ? hw_flow[looked].from << 16 | (hw_flow[looked].count & 0xffff) : 0; }

/* ---- the audio */
static void audio(unsigned f, const uint8_t *d, unsigned len, unsigned port)
{
    unsigned slots = hw_flow[f].slots;
    if (!slots || len < 9 || d[0] != 2 || (len - 9) % (3 * slots)) return;
    hw_flow[f].count++; hw_flow[f].from = port; hw_flow[f].samples = (len - 9) / 3 / slots;
    for (unsigned o = 0; o < RX_CHANNELS; o++) {
        if (!hw_out[o].on || hw_out[o].flow != f) continue;
        for (unsigned i = 0; i < hw_flow[f].samples; i++) {
            const uint8_t *s = d + 9 + 3 * (i * slots + hw_out[o].slot);
            uint32_t time = rd16(s + 1) >> 4;
            if (s[0] != strtoul(rx_out[o].channel + strcspn(rx_out[o].channel, "0123456789"), 0, 10)) { heard[o].wrong++; continue; }
            if (heard[o].got && time != heard[o].next) heard[o].gaps++;
            heard[o].got++; heard[o].next = (time + 1) & 0xfff;
        }
    }
}

static void run(uint32_t ms)
{
    static uint8_t in_data[2048];
    for (uint32_t end = now_ms() + ms; (int32_t)(end - now_ms()) > 0; ) {
        struct pollfd p[SOCKETS];
        for (unsigned i = 0; i < SOCKETS; i++) p[i] = (struct pollfd){ sock[i], POLLIN, 0 };
        poll(p, SOCKETS, 1);
        for (unsigned i = 0; i < SOCKETS; i++) while (p[i].revents & POLLIN) {
            struct sockaddr_in a;
            socklen_t size = sizeof a;
            ssize_t n = recvfrom(p[i].fd, in_data, sizeof in_data, MSG_DONTWAIT, (struct sockaddr *)&a, &size);
            if (n < 0) break;
            static const uint8_t mac[6] = { 2 };
            udp_in_t in = { mac, a.sin_addr.s_addr, net.ip, ntohs(a.sin_port), i == MDNS ? PORT_MDNS : PORT_RX_CONTROL, in_data, (unsigned)n, 0 };
            if (i >= MEDIA) audio(i - MEDIA, in_data, (unsigned)n, in.port);
            else if (i == CONTROL) { printf("answer %02x%02x, %zd bytes, result %04x\n", in_data[6], in_data[7], n, rd16(in_data + 8)); rx_reply(&in, now_ms()); }
            else if (n > 2 && in_data[2] & 0x80) rx_mdns(&in, now_ms());
        }
        rx_tick(now_ms());
        for (unsigned o = 0; o < RX_CHANNELS; o++) {     /* the changes of state, as they happen */
            static unsigned last[RX_CHANNELS];
            unsigned state = rx_out[o].state << 8 | rx_out[o].why;
            if (state != last[o]) printf("output %u: state %u, why %02x\n", o + 1, rx_out[o].state, rx_out[o].why);
            last[o] = state;
        }
    }
}

/* Datagrams that came and were not fetched in time. */
static unsigned dropped(void)
{
    char line[2][400] = { "", "" };
    unsigned value[6] = { 0 };
    FILE *f = fopen("/proc/net/snmp", "r");
    while (f && fgets(line[0], sizeof line[0], f) && fgets(line[1], sizeof line[1], f) && strncmp(line[0], "Udp:", 4)) { }
    if (f) fclose(f);
    if (sscanf(line[1], "Udp: %u %u %u %u %u", value, value + 1, value + 2, value + 3, value + 4) != 5) { puts("no counters"); exit(2); }
    return value[4];
}

static int play(char **arg, int n)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 0xa0, 0x0b, 0xff };
    int bad = 0;
    unsigned seconds = (unsigned)atoi(arg[2]);
    device_init(mac, OUT_1_8);
    net.ip = net.ips[0] = inet_addr(arg[0]);
    sock[MDNS] = open_socket(PORT_MDNS, GROUP_MDNS);
    sock[CONTROL] = open_socket(PORT_RX_CONTROL, 0);
    for (unsigned f = 0; f < RX_FLOWS; f++) sock[MEDIA + f] = open_socket(PORT_RX_MEDIA + f, 0);
    rx_reset();
    for (int o = 0; o < n - 3; o++) if (strcmp(arg[3 + o], "-")) {
        uint8_t r[128] = { 0x28, 0x09, 0, 0, 0, 7, 0x30, 0x10, 0, 0, 2, 1, 0, (uint8_t)(o + 1), 0, 52, 0, (uint8_t)(53 + strlen(arg[3 + o])) };
        strcpy((char *)r + 52, arg[3 + o]); strcpy((char *)r + r[17], arg[1]);
        r[3] = (uint8_t)(r[17] + strlen(arg[1]) + 1);
        udp_in_t in = { mac, 0, 0, 0, PORT_ARC, r, r[3], 0 };
        arc_request(&in, now_ms());
        run(700);                                        /* so that later ones join a flow that runs */
    }
    run(5000);
    memset(heard, 0, sizeof heard);
    unsigned lost = dropped();
    run(1000 * seconds);
    lost = dropped() - lost;
    for (int o = 0; o < n - 3; o++) if (strcmp(arg[3 + o], "-")) {
        int good = rx_out[o].state == RX_RUN && !heard[o].wrong && !lost && heard[o].got > 45000 * seconds;
        printf("output %d <- %s@%s: %s, flow %u slot %u, %u samples a packet, %u samples, %u gaps, %u wrong\n", o + 1, arg[3 + o], arg[1],
               good ? "right" : "WRONG", rx_out[o].flow, rx_out[o].slot, hw_flow[rx_out[o].flow].samples, heard[o].got, heard[o].gaps, heard[o].wrong);
        bad |= !good;
    }
    printf("%u packets lost here; latency %u samples; sent %u questions, %u requests, %u signs of life\n", lost, latency, sends[0], sends[1], sends[2]);
    for (unsigned o = 0; o < RX_CHANNELS; o++) rx_set(o, "", "", now_ms());
    run(3000);
    for (unsigned f = 0; f < RX_FLOWS; f++) if (rx_flow[f].state) { printf("flow %u did not end\n", f); bad = 1; }
    return bad;
}

int main(int argc, char **argv)
{
    setvbuf(stdout, 0, _IOLBF, 0);
    if (argc == 4 && !strcmp(argv[1], "tone")) {
        for (uint32_t t = 0, n = (uint32_t)atol(argv[2]); t < n; t++)
            for (uint32_t c = 1; c <= (uint32_t)atoi(argv[3]); c++) { uint32_t v = c << 24 | (t & 0xfff) << 12 | 0x800; fwrite(&v, 4, 1, stdout); }
        return 0;
    }
    if (argc >= 6 && !strcmp(argv[1], "play")) return play(argv + 2, argc - 2);
    fprintf(stderr, "see the head of %s\n", __FILE__);
    return 2;
}
