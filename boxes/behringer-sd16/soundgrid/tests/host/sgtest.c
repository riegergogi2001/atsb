/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* Host bench of the control plane: reads commands on standard input, writes what sg.c sends.
 *
 *   sgtest [D|IONIC [MAC address in hexadecimal]]       (IONIC and 02:53:44:38:00:01 by default)
 *
 *   H <st> <ms> <frame in hexadecimal>   a received frame
 *   T <st> <ms>                          a periodic call
 *   I <st> <ms>                          line "I 1" while the LEDs show the identification, else "I 0"
 *
 * For each command: one line "F <hex>" per frame sent, "R <rate>" at each change of rate, then a line ".". The
 * firmware console goes to standard error if SGTEST_CONSOLE is set. SGTEST_METERS: reference peaks (those of
 * the simulated SD8 in the LV1 driver tests of OpenStagebox) instead of zero; SGTEST_DNA: Device DNA in hexadecimal;
 * SGTEST_CLEARS: "C <n>" after a command that read n counters which a read clears;
 * SGTEST_FADE: microseconds that a change of rate takes, during which the counter goes on at the former rate (fw/outputs.c);
 * SGTEST_MUTE: the gains take their real time, ms of the command, with the silence around a switch of the 48 V (fw/sg_mute.c)
 * if it is 1, without if it is 0. "K <st> <ms> <0 or 1>": from now on the original controller reads its messages, or not. It
 * reads a message 40 ms after it was written; the mailbox holds one, as that of main.c;
 * SGTEST_MODE: operating mode, 2 or 3 (sg.h); 2 by default, the one with the four rates.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "box.h"
#include "sg.h"
#include "sg_gain.h"
#include "sg_mute.h"
#include "sg_status.h"
#include "identity.h"

static int show_console;
static sg_t dev;

void con_putc(char c) { if (show_console) fputc(c, stderr); }
void sg_clock_trim(int32_t trim) { (void)trim; }
void sg_audio_reg(unsigned n, uint32_t v) { (void)n; (void)v; }
static uint32_t now_st_host;
uint32_t sg_now(void) { return now_st_host; }   /* arrival time: the firmware returns t2 + 1, as fake_d */
void sg_set_rate(uint32_t rate)
{
    static uint32_t was = 48000;
    if (getenv("SGTEST_FADE")) now_st_host += (uint32_t)((uint64_t)atoi(getenv("SGTEST_FADE")) * was / 1000000);
    was = rate;
    printf("R %u\n", rate);
}
static int ref_meters;
static int reads = 1, full, dirty, mailbox;             /* the original controller reads; its mailbox is full; a message is due; SGTEST_MUTE */
static unsigned clears;                                 /* reads that clear a counter, in this command */
uint32_t sg_meter(unsigned ch) { clears++; return ref_meters ? (uint32_t)(8388608.0 * pow(10.0, (-6.0 * (ch + 1)) / 20.0)) : 0; }
/* SGTEST_PREAMPS: one byte per channel, as sent to the original controller, at each change. */
void sg_preamp_changed(void)
{
    uint32_t w[15];
    dirty = 1;
    if (!getenv("SGTEST_PREAMPS")) return;
    if (!mailbox) sg_preamp_msg(w);                      /* else only when the mailbox is empty */
    putchar('P');
    for (unsigned i = 0; i < 16; i++) printf(" %02x", mailbox ? sg_gain_relay(i) | (sg_phantom() >> i & 1) << 7 : w[2 + i / 4] >> 8 * (i % 4) & 0xff);
    putchar('\n');
}
static unsigned long long dna;
unsigned sg_chain_len(void) { return BOX_CHAIN; }
/* A gain change is over before the next command: time passes for sg_gain_tick alone (main). SGTEST_PREAMPS: every
 * digital level written, "L <channel> <level>". */
int sg_preamp_taken(void) { return !mailbox || (!dirty && !full); }
void sg_level(unsigned ch, unsigned level) { if (getenv("SGTEST_PREAMPS")) printf("L %u %u\n", ch, level); }
/* SGTEST_LOSSES: losses of the 4 received streams, one hexadecimal word each, given once (cleared when read). */
static uint32_t losses[4];
uint32_t sg_rx_losses(unsigned slot) { uint32_t v = losses[slot]; clears++; losses[slot] = 0; return v; }
/* The words of the platform in the status record: 0x5a000000, 0x5a000001... */
void sg_hw_status(uint32_t w[SG_STATUS_HW]) { for (unsigned i = 0; i < SG_STATUS_HW; i++) w[i] = 0x5a000000u + i; }
/* The time stamp is the business of the hardware. */
void sg_send_at(const uint8_t *f, unsigned len, unsigned word)
{
    (void)word;
    putchar('F'); putchar(' ');
    for (unsigned i = 0; i < len; i++) printf("%02x", f[i]);
    putchar('\n');
}

int main(int argc, char **argv)
{
    uint8_t mac[6] = { 0x02, 0x53, 0x44, 0x38, 0x00, 0x01 };
    const struct sg_identity *id = &sg_id_ionic;
    static char line[8192];
    static uint8_t frame[2048];
    show_console = getenv("SGTEST_CONSOLE") != NULL;
    ref_meters = getenv("SGTEST_METERS") != NULL;
    if (getenv("SGTEST_DNA")) dna = strtoull(getenv("SGTEST_DNA"), 0, 16);
    if (argc > 1) id = !strcmp(argv[1], "D") ? &sg_id_d : &sg_id_ionic;
    if (argc > 1 && !strcmp(argv[1], "D")) memcpy(mac, "\x00\x1c\xd1\xfd\x00\x01", 6);
    if (argc > 2) for (int i = 0; i < 6; i++) { unsigned b; sscanf(argv[2] + 2 * i, "%2x", &b); mac[i] = (uint8_t)b; }
    sg_init(&dev, mac, id, getenv("SGTEST_MODE") ? (unsigned)atoi(getenv("SGTEST_MODE")) : SG_NORMAL);
    if (getenv("SGTEST_LOSSES")) sscanf(getenv("SGTEST_LOSSES"), "%x %x %x %x", &losses[0], &losses[1], &losses[2], &losses[3]);
    mailbox = getenv("SGTEST_MUTE") != 0;
    while (fgets(line, sizeof line, stdin)) {
        static uint32_t gain_ms, written;
        unsigned st, ms; int pos = 0;
        if (sscanf(line + 1, "%u %u %n", &st, &ms, &pos) < 2) return 2;
        if (reads && ms - written >= 40) full = 0;
        if (line[0] == 'H') {
            const char *h = line + 1 + pos; unsigned n = 0, byte;
            while (n < sizeof frame && sscanf(h, "%2x", &byte) == 1) { frame[n++] = (uint8_t)byte; h += 2; }
            now_st_host = st;
            sg_handle(&dev, frame, n, st, ms);
        } else if (line[0] == 'T') {
            now_st_host = st;
            sg_tick(&dev, st, ms);
        } else if (line[0] == 'I') printf("I %d\n", sg_identifying(&dev, ms));
        else if (line[0] == 'K') reads = atoi(line + 1 + pos);
        else return 2;
        const char *mute = getenv("SGTEST_MUTE");
        if (mute && *mute == '1') sg_mute_tick(ms);
        if (mute) sg_gain_tick(ms);
        else for (int i = 0; i < 250; i++) sg_gain_tick(++gain_ms);
        if (mailbox && dirty && !full) { uint32_t w[15]; sg_preamp_msg(w); dirty = 0; full = 1; written = ms; }
        if (clears && getenv("SGTEST_CLEARS")) printf("C %u\n", clears);
        clears = 0;
        puts(".");
    }
    return 0;
}
