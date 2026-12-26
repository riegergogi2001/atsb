/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Host bench of the web page and of the TCP and IPv4 under it, for test_web.py and the tests of ../base/sd16/tests/host, whose protocol it
 * speaks (nettest.c there): one command per line on standard input, every answer is any number of "F <frame in hexadecimal>" and then:
 *
 *   I <address> <secret, hex>           start: our Ethernet address -> "ok"
 *   R <ms> <frame in hexadecimal>       a received frame, and what the TCP sends at the next turn -> "ok"
 *   T <ms> <link> <->                   one periodic call -> "ok"
 *   Y <port>                            R, T, A and L speak of port A (0, at the start) or B (1) from now on -> "ok"
 *   S <ms> <links> <own>                a look at both ports (side.h) -> "side <state of A> <state of B>"
 *   A                                   -> "ip <our address as it lies in a frame, 0: none>"
 *   P <channel> <peak>, H <channel>     a peak in the audio block -> "ok"; read by somebody else than the page -> "peak <value>"
 *   D <-> <-> <-> <R_PRE> <damaged> <gaps> <identify until ms> <-> <->      the unit -> "ok". -: of SoundGrid, not looked at
 *   Q                                   -> "does <48 V, hex> <messages to the controller> <level of outputs 1 to 8> <gain of inputs 1 to 16,
 *                                       half dB>"
 *   C <role> <locked> <err> <delay> <trim>      the clock -> "ok"
 *   O <output> <state> <channel, hex> <unit, hex>       a subscription; "-": empty -> "ok"
 *   X <flow> <address, hex> <slots> <samples>   a transmit flow -> "ok"
 *   K <late> <spare>                    late packets, and the least time to spare, which a reading begins anew -> "ok"
 *   G <address> <mask> <router>, hex as they lie in a frame     the address fixed by a controller, all 0: by itself -> "ok", "no": refused
 *   V <position>                        the OUT switch was there at the start (device.h) -> "ok". B: a controller goes back to the defaults -> "ok"
 *   L                                   a restart asked for by a controller, now -> "ok"
 *   E <rate> <preferred> <name>         sample rate, preferred leader and name of the unit, given by a controller -> "ok"
 *   N <0 or 1>                         the button MUTE ALL is held (an S32) -> "ok"
 *   W <word> <value, hex>               a word of web_hw() (web_state.h) -> "ok"
 *   Z <seed> <frames>                   random frames -> "ok"
 *
 * Nothing goes on a network. Built with the sanitizers: a received frame lies in a block of its exact size. */
#include "address.h"
#include "clock.h"
#include "device.h"
#include "hal.h"
#include "net.h"
#include "net_arp.h"
#include "net_tcp.h"
#include "peaks.h"
#include "rx.h"
#include "sg_gain.h"
#include "side.h"
#include "txflow.h"
#include "util.h"
#include "web_state.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

clock_now_t clk;
txflow_t txflow[TX_FLOWS];
rx_out_t rx_out[RX_CHANNELS];
uint32_t rx_latency = 48;

static uint32_t buf[(42 + PKT_MAX + 4) / 4 + 1], hw_peak[SG_NPRE + SG_NOUT], hw[WEB_HW] = { 3 }, aud[32] = { [AUD_SEC_POS] = 0xff0000 };
static const char *program;
static uint32_t last_ms;                 /* of the last periodic call */
static unsigned port;                    /* A or B: command Y */
static unsigned messages, level[SG_NPRE + SG_NOUT], sent;
static int quiet;
#define GUARD 0x600dc0deu

static void need(int ok, const char *what) { if (!ok) { fprintf(stderr, "webbench: %s\n", what); abort(); } }

void con_putc(char c) { (void)c; }
void arp_answered(uint32_t ip, const uint8_t *mac) { (void)ip; (void)mac; }
unsigned rx_ways(unsigned out) { return rx_out[out].state == RX_RUN ? 1 + out % 3 : 0; }
uint8_t *udp_data(void) { return (uint8_t *)buf + 42; }  /* of udp.c, which is not here: for the packet builder that makes the headers */
void sg_preamp_changed(void) { messages++; }
int sg_preamp_taken(void) { return 1; }
void sg_level(unsigned ch, unsigned to) { level[ch] = to; }
uint32_t peaks_take(unsigned ch) { uint32_t v = hw_peak[ch]; hw_peak[ch] = 0; return v; }
uint32_t aud_read(unsigned n)
{
    uint32_t v = aud[n];
    if (n == AUD_SEC_POS) aud[n] |= 0xff0000;            /* the least time to spare begins anew */
    return v;
}
void web_hw(uint32_t w[WEB_HW]) { memcpy(w, hw, sizeof hw); }
#ifdef BOX_MUTE_ALL
static int mute_all;
int web_mute_all(void) { return mute_all; }
#endif
uint32_t page_beside(unsigned i)
{
    static uint32_t page[PAGE_BESIDE];
    static int read;
    if (!read) {                         /* made with the header, next to this program */
        char name[1000];
        snprintf(name, sizeof name, "%.*sweb_page.bin", (int)(strrchr(program, '/') + 1 - program), program);
        FILE *f = fopen(name, "rb");
        need(f && fread(page, 1, sizeof page, f) > 0, "no web_page.bin");
        read = 1; fclose(f);
    }
    need(i < PAGE_BESIDE, "page read past its end");
    return page[i];
}

void net_send(const uint32_t *head, unsigned n, const uint32_t *rest, unsigned len)
{
    uint8_t f[NET_FRAME_MAX];
    need(len >= 42 && len <= sizeof f, "length of a frame sent");
    need(++sent == 1, "two frames sent in one call");
    unsigned a = 4 * n < len ? 4 * n : len;
    memcpy(f, head, a); memcpy(f + a, rest, len - a);
    if (quiet) return;
    printf("F ");
    for (unsigned i = 0; i < len; i++) printf("%02x", f[i]);
    putchar('\n');
}

static void receive(const uint8_t *f, unsigned len, uint32_t ms)
{
    uint8_t *exact = malloc(len ? len : 1);
    unsigned last = sizeof buf / 4 - 1;
    memcpy(exact, f, len);
    memset(buf, 0xa5, sizeof buf); buf[last] = GUARD;
    sent = 0;
    address_heard(exact, len);
    net_frame(exact, len, ms);
    need(buf[last] == GUARD, "packet buffer overrun");
    free(exact);
}

static void hex_text(char *d, const char *h)
{
    unsigned n = 0, b;
    while (n < NAME_MAX_LEN - 1 && sscanf(h + 2 * n, "%2x", &b) == 1) d[n++] = (char)b;
    d[n] = 0;
}

int main(int argc, char **argv)
{
    (void)argc; program = argv[0];
    static char line[8192], s1[200], s2[200];
    static uint8_t f[4000];
    setvbuf(stdout, 0, _IOLBF, 0);
    while (alarm(0), fgets(line, sizeof line, stdin)) {
        if (net.dev) net_use(SIDE_A);
        unsigned a, b, c, d, n = 0;
        int v[9];
        alarm(line[0] == 'Z' ? 120 : 5);  /* a call that does not return: the unit would hang */
        if (line[0] == 'I' && sscanf(line + 1, "%12s %x", s1, &a) == 2) {
            uint8_t m[6];
            for (unsigned i = 0; i < 6; i++) { sscanf(s1 + 2 * i, "%2x", &b); m[i] = (uint8_t)b; }
            device_init(m, OUT_1_8);
            net_init(&dev, buf, a);
        } else if (line[0] == 'R') {
            char *p = line + 1;
            uint32_t ms = (uint32_t)strtoul(p, &p, 10);
            while (*p == ' ') p++;
            while (n < sizeof f && sscanf(p, "%2x", &b) == 1) { f[n++] = (uint8_t)b; p += 2; }
            net_use(port);
            receive(f, n, ms);
            sent = 0;
            net_use(SIDE_A);
            tcp_tick(ms);
        } else if (line[0] == 'T' && sscanf(line + 1, "%u %u %u", &a, &b, &c) == 3) {
            sent = 0; last_ms = a;
            net_use(port);
            if (port) net_tick(a, address_link((int)b, a)); else address_tick(a, address_link((int)b, a));
        } else if (line[0] == 'Y' && sscanf(line + 1, "%u", &a) == 1 && a < NET_PORTS) port = a;
        else if (line[0] == 'S' && sscanf(line + 1, "%u %u %u", &a, &b, &c) == 3) { side_step(b, c, a); printf("side %u %u\n", side_state(SIDE_A), side_state(SIDE_B)); continue; }
        else if (line[0] == 'G' && sscanf(line + 1, "%x %x %x", &a, &b, &c) == 3) {
            if (!a) address_free(SIDE_A); else if (!address_fix(SIDE_A, a, b, c)) { puts("no"); continue; }
        } else if (line[0] == 'V' && sscanf(line + 1, "%u", &a) == 1) {
            uint8_t m[6];
            memcpy(m, dev.mac, 6);
            device_init(m, a);
            address_default();
        }
        else if (line[0] == 'B') address_default();
        else if (line[0] == 'L') address_restart(last_ms);
        else if (line[0] == 'E' && sscanf(line + 1, "%u %u %31s", &a, &b, s1) == 3) {
            dev.rate = rate_find(a); dev.preferred = (uint8_t)b; strcpy(dev.name, s1);
            need(dev.rate != 0, "no such rate");
        }
        else if (line[0] == 'A') { printf("ip %08x\n", net.ips[port]); continue; }
        else if (line[0] == 'P' && sscanf(line + 1, "%u %u", &a, &b) == 2) { if (b > hw_peak[a]) hw_peak[a] = b; }
        else if (line[0] == 'H' && sscanf(line + 1, "%u", &a) == 1) { printf("peak %u\n", peaks_host(a)); continue; }
        else if (line[0] == 'D' && sscanf(line + 1, "%d %d %d %d %d %d %d", v, v + 1, v + 2, v + 3, v + 4, v + 5, v + 6) == 7) {
            hw[HW_PRE] = (unsigned)v[3]; aud[AUD_OFF] = (unsigned)v[4]; aud[AUD_LATENCY] = (unsigned)v[5]; dev.identify_until = (unsigned)v[6];
        } else if (line[0] == 'C' && sscanf(line + 1, "%d %d %d %d %d", v, v + 1, v + 2, v + 3, v + 4) == 5) {
            clk.role = (uint8_t)v[0]; clk.locked = (uint8_t)v[1]; clk.err = v[2]; clk.delay = v[3]; clk.trim = v[4];
            memcpy(clk.leader, "\x00\x1d\xc1\xa1\x72\x3c\x00\x01", 8);
        } else if (line[0] == 'O' && sscanf(line + 1, "%u %u %199s %199s", &a, &b, s1, s2) == 4) {
            rx_out[a].state = (uint8_t)b; hex_text(rx_out[a].channel, s1); hex_text(rx_out[a].unit, s2);
        } else if (line[0] == 'X' && sscanf(line + 1, "%u %x %u %u", &a, &b, &c, &d) == 4) {
            txflow[a].ip = b; txflow[a].slots = (uint8_t)c; txflow[a].samples = (uint8_t)d; txflow[a].plays = (uint8_t)(1 + a % 3);
        } else if (line[0] == 'K' && sscanf(line + 1, "%u %u", &a, &b) == 2) { aud[AUD_SEC_POS] = b << 16 | a; aud[AUD_CTL] = 0x12345678; }
#ifdef BOX_MUTE_ALL
        else if (line[0] == 'N' && sscanf(line + 1, "%u", &a) == 1) mute_all = (int)a;
#endif
        else if (line[0] == 'W' && sscanf(line + 1, "%u %x", &a, &b) == 2 && a < WEB_HW) hw[a] = b;
        else if (line[0] == 'Q') {
            printf("does %x %u", sg_phantom(), messages);
            for (unsigned i = SG_NPRE; i < SG_NPRE + 8; i++) printf(" %u", level[i]);
            for (unsigned i = 0; i < SG_NPRE; i++) printf(" %u", sg_gain_asked(i));
            putchar('\n');
            continue;
        } else if (line[0] == 'Z' && sscanf(line + 1, "%u %u", &a, &b) == 2) {
            srand(a); quiet = 1;
            for (unsigned k = 0; k < b; k++) {
                n = (unsigned)rand() % 600;
                for (unsigned i = 0; i < n; i++) f[i] = (uint8_t)(rand() % (rand() % 2 ? 256 : 3));
                if (n > 34) { memcpy(f, dev.mac, 6); f[6] = 2; put16(f + 12, 0x0008); f[14] = 0x45; put16(f + 16, swap16(n - 14)); put32(f + 30, net.ip);
                    put16(f + 20, 0); f[23] = rand() % 2 ? 6 : 17; put16(f + 24, 0); put16(f + 24, ~net_sum(f + 14, 20, 0)); }
                receive(f, n, k); sent = 0; address_tick(k, address_link(1, k));
            }
            quiet = 0;
        } else return 2;
        puts("ok");
    }
    return 0;
}
