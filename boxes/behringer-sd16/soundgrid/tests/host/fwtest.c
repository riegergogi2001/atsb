/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* Host bench of the pure parts of the firmware: start-up (fw/mode.c), MAC address taken from the Device DNA, LED
 * patterns and what they follow from (fw/led.c). One command per line on standard input:
 *
 *   R                                                  forget the switch -> "ok"
 *   S <writes of 0x0E> <0x0E, hex> <ms>                one step of the start-up -> "mode <n>"
 *   F <mode> <ms>                                      LEDs at start-up -> "flash <R_LED>"
 *   M <mode byte> <DNA in hexadecimal>                 -> "mac <12 digits>"
 *   L <error> <identify> <port in use> <its link> <attached> <in_network> <in_error> <hears nothing> <link of the other> <ms>
 *                                                      -> "led <R_LED> <pattern A> <pattern B>"
 *
 * The state of the ports from a real control plane (fw/sg.c) and the registers that main.c reads:
 *
 *   N <operating mode, sg.h>                           a new control plane, address 02:53:3a:00:00:01 -> "ok"
 *   H <st> <ms> <frame in hexadecimal>                 a received frame, for the collisions too -> "ok"
 *   T <st> <ms>                                        its periodic call -> "ok"
 *   W <ms> <mode, mode.h> <R_STATUS> <lost> <audio errors> <converter frames> <right frames> <R_PRE>
 *                                                      one update of the LEDs -> "led ..." as above
 *
 *   P <ms> <port> <link> <R_RXCHECK, hex> <phase, or -1: the last one returned>
 *                                                      one step of the receive phase (fw/rxphase.c) -> "phase <n> <changes>"
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "led.h"
#include "mode.h"
#include "rxphase.h"
#include "sg.h"
#include "sg_status.h"

/* What the firmware needs from the platform: only the time and the LEDs matter here. */
void con_putc(char c) { (void)c; }
void sg_set_rate(uint32_t rate) { (void)rate; }
void sg_clock_trim(int32_t trim) { (void)trim; }
void sg_audio_reg(unsigned n, uint32_t v) { (void)n; (void)v; }
uint32_t sg_now(void) { return 0; }
uint32_t sg_meter(unsigned ch) { (void)ch; return 0; }
void sg_preamp_changed(void) { }
int sg_preamp_taken(void) { return 1; }
unsigned sg_chain_len(void) { return 144; }
void sg_level(unsigned ch, unsigned level) { (void)ch; (void)level; }
uint32_t sg_rx_losses(unsigned slot) { (void)slot; return 0; }
void sg_hw_status(uint32_t w[SG_STATUS_HW]) { (void)w; }
void sg_send_at(const uint8_t *f, unsigned len, unsigned word) { (void)f; (void)len; (void)word; }

int main(void)
{
    static char line[4096];
    static sg_t dev;
    static const uint8_t own[6] = { 0x02, 0x53, 0x3a, 0x00, 0x00, 0x01 };
    struct selector sel = { 0, 0, 0 };
    while (fgets(line, sizeof line, stdin)) {
        if (line[0] == 'S') {
            unsigned n, r, ms;
            if (sscanf(line + 1, "%u %x %u", &n, &r, &ms) != 3) return 2;
            printf("mode %d\n", mode_step(&sel, n, r, ms));
        } else if (line[0] == 'R') {
            memset(&sel, 0, sizeof sel); puts("ok");
        } else if (line[0] == 'F') {
            unsigned n, ms;
            if (sscanf(line + 1, "%u %u", &n, &ms) != 2) return 2;
            printf("flash %u\n", led_mode(n, ms));
        } else if (line[0] == 'M') {
            unsigned mb; unsigned long long dna; uint8_t mac[6];
            if (sscanf(line + 1, "%x %llx", &mb, &dna) != 2) return 2;
            mode_mac(mac, mb, (uint32_t)dna, (uint32_t)(dna >> 32));
            printf("mac %02x%02x%02x%02x%02x%02x\n", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
        } else if (line[0] == 'L') {
            unsigned v[9], ms; struct led_in in;
            if (sscanf(line + 1, "%u %u %u %u %u %u %u %u %u %u", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5],
                       &v[6], &v[7], &v[8], &ms) != 10) return 2;
            in.error = (uint8_t)v[0]; in.identify = (uint8_t)v[1];
            in.used = (uint8_t)v[2]; in.other_link = (uint8_t)v[8];
            in.port = (struct led_port){ (uint8_t)v[3], (uint8_t)v[4], (uint8_t)v[5], (uint8_t)v[6], (uint8_t)v[7] };
            printf("led %u %d %d\n", led_reg(&in, ms), led_pattern(&in, 0), led_pattern(&in, 1));
        } else if (line[0] == 'N') {
            sg_init(&dev, own, &sg_id_ionic, (unsigned)atoi(line + 1)); puts("ok");
        } else if (line[0] == 'H' || line[0] == 'T') {
            unsigned st, ms, byte; int pos = 0; size_t n = 0; static uint8_t f[2048];
            if (sscanf(line + 1, "%u %u %n", &st, &ms, &pos) < 2) return 2;
            for (const char *h = line + 1 + pos; n < sizeof f && sscanf(h, "%2x", &byte) == 1; h += 2) f[n++] = (uint8_t)byte;
            if (line[0] == 'T') sg_tick(&dev, st, ms);
            else { led_collision(f, (unsigned)n, own, ms); sg_handle(&dev, f, (unsigned)n, st, ms); }
            puts("ok");
        } else if (line[0] == 'W') {
            unsigned ms; struct led_in in; struct led_src r;
            if (sscanf(line + 1, "%u %d %u %u %u %u %u %u", &ms, &r.mode, &r.links, &r.lost, &r.audio_errors, &r.tdm, &r.good, &r.pre) != 8) return 2;
            led_state(&in, &dev, &r, ms);
            printf("led %u %d %d\n", led_reg(&in, ms), led_pattern(&in, 0), led_pattern(&in, 1));
        } else if (line[0] == 'P') {
            static struct rxphase rp; static unsigned phase;
            unsigned ms, port, link, check; int from;
            if (sscanf(line + 1, "%u %u %u %x %d", &ms, &port, &link, &check, &from) != 5) return 2;
            phase = rxphase_step(&rp, port, (int)link, check, from < 0 ? phase : (unsigned)from, ms);
            printf("phase %u %u\n", phase, rp.changes);
        } else return 2;
    }
    return 0;
}
