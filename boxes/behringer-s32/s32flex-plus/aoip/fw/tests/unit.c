/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0. */
/* The finished program of the S32 on the computer, for the tests of the SD16 that play a whole network around one (boxes/behringer-sd16/aoip/tests/test_two_ports.py): the same functions as
 * tests/same/unit.c there, which has the processor of the SD16. Here the program is compiled for the computer, all of it but s32_board.c, s32_hal.c and s32_usb.c, and runs in a thread of its
 * own that stops at the head of its main loop, where it reads R_STATUS right behind the milliseconds.
 *
 * Time: a turn lasts as long as its transfers over SPI at 4.5 MHz, with the gaps that s32_board.c makes, and its waits: unit_cycles() says how long, 16 for each microsecond, and the
 * network goes on by that. Its registers stand still meanwhile. One unit for each copy of the library: the program has one set of variables. */
#include "hal.h"
#include "mode.h"
#include "s32_board.h"
#include "s32_fault.h"
#include "s32_preamp.h"
#include <pthread.h>
#include <stdlib.h>
#include <string.h>

int s32_main(void);                      /* main() of s32_main.c (Makefile) */

enum { QUEUE = 16, PORTS = 2, FRAME = 1536, NOTES = 1 << 20, MAILBOX = 0x30000 };
enum { BYTE_NS = 2000, SPI_GAP_NS = 6000 };      /* a byte of 8 clocks and the program between two; the pauses around the chip select */

typedef struct unit {
    uint32_t reg[64];                    /* what a read of each register gives; the test sets them */
    uint32_t look[16], size[16], from_b[8], selected;
    struct queue { struct { uint8_t f[FRAME]; uint32_t len, ts, cyc; } q[QUEUE]; unsigned first, n; uint32_t phase, check; } port[PORTS];
    unsigned chosen;
    int busy, was_ms;
    uint64_t ns;                         /* that this turn has taken */
    uint32_t ms;                         /* the last answer: never goes back */
    uint8_t tx[FRAME];
    char fault[80];
    uint8_t notes[NOTES]; unsigned notes_n;
} unit_t;
static unit_t *u;

/* ---- the program and the test in turns */
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static int runs;                         /* the program does, else the test */
static void hand_over(int to)
{
    pthread_mutex_lock(&lock);
    runs = to;
    pthread_cond_broadcast(&changed);
    while (runs == to) pthread_cond_wait(&changed, &lock);
    pthread_mutex_unlock(&lock);
}
static void *program(void *p)
{
    (void)p;
    pthread_mutex_lock(&lock);
    while (!runs) pthread_cond_wait(&changed, &lock);
    pthread_mutex_unlock(&lock);
    s32_main();
    return 0;
}

static void fault(const char *why) { if (!u->fault[0]) strncpy(u->fault, why, sizeof u->fault - 1); }
static void note(const void *p, unsigned n)
{
    if (u->notes_n + n > NOTES) { fault("too much written in one turn"); return; }
    memcpy(u->notes + u->notes_n, p, n); u->notes_n += n;
}

/* ---- the board */
static uint32_t now_ms(void) { uint32_t t = u->reg[R_MS / 4] + (uint32_t)(u->ns / 1000000); if ((int32_t)(t - u->ms) > 0) u->ms = t; return u->ms; }
uint32_t s32_millis(void) { u->was_ms = 1; u->ns += 100; return now_ms(); }
uint32_t s32_micros(void) { u->ns += 500; return u->reg[R_MS / 4] * 1000u + (uint32_t)(u->ns / 1000); }
void s32_usb_init(void) { }
void s32_usb_poll(void) { u->ns += 50000; }
void s32_board_init(void) { }
void s32_board_systick_init(void) { }
int s32_board_fpga_load(void) { return 1; }
void s32_board_delay_ms(uint32_t ms) { u->ns += (uint64_t)ms * 1000000; }
uint32_t s32_board_uid_word(unsigned i) { return u->reg[R_DNA_LO / 4] + i; }
void s32_board_uid_mac(uint8_t mac[6]) { mode_mac(mac, 0x3d, u->reg[R_DNA_LO / 4], u->reg[R_DNA_HI / 4]); }     /* the one that the test knows from the SD16 */
void s32_board_leds(uint8_t mask) { (void)mask; }
unsigned s32_faults(void) { return 0; }
int s32_fault_pause(void) { return 0; }
int s32_board_mute_all(void) { return 0; }
unsigned s32_board_reset_cause(void) { return 8; }
uint32_t s32_board_pins(unsigned port) { (void)port; return 0; }
void s32_console_putc(char c) { (void)c; }
int s32_console_getc(void) { return -1; }
void s32_board_converters_init(int dbl) { (void)dbl; }
void s32_board_outputs_mute(int mute) { static int muted = 1; if (mute != muted) { muted = mute; s32_board_delay_ms(20); } }
/* Noted as the mailbox of the SD16 gets it: words 2 and on, a byte for each input, bits 6:0 the step, bit 7 48 V. */
void s32_board_preamp_write(const uint8_t s[32])
{
    u->ns += 36 * 8 * 600;
    for (uint32_t i = 0; i < 8; i++) {
        uint32_t n[2] = { 0x80000000u + MAILBOX + 4 * (2 + i), s[4 * i] | (uint32_t)s[4 * i + 1] << 8 | (uint32_t)s[4 * i + 2] << 16 | (uint32_t)s[4 * i + 3] << 24 };
        note(n, 8);
    }
}

/* ---- the registers, over SPI */
uint32_t s32_reg_read(unsigned at)
{
    const struct queue *q = &u->port[u->chosen];
    u->ns += 7 * BYTE_NS + SPI_GAP_NS;
    if (at == R_STATUS && u->was_ms) hand_over(0);
    u->was_ms = 0;
    q = &u->port[u->chosen];
    switch (at) {
    case R_STATUS: return u->reg[at / 4] | (u->port[0].n ? ST_RX_A : 0) | (u->port[1].n ? ST_RX_B : 0);
    case R_RXPHASE: return q->phase;
    case R_RXCHECK: return q->check;
    case R_ST: return u->reg[at / 4]++;                  /* the loop that waits for a ramp must end */
    case R_RX: return q->n ? 1u << 31 | q->q[q->first].len : 0;
    case R_RX_TS: return q->q[q->first].ts;
    case R_RX_CYC: return q->q[q->first].cyc;
    case R_TX: return (uint32_t)u->busy;
    case AUD(AUD_FROM_B): return u->from_b[u->selected & 7];
    case AUD(AUD_SEC): return u->selected & AUD_LOOK_DELAY ? 0 : u->look[u->selected];
    case AUD(AUD_LOOK): return u->selected & AUD_LOOK_DELAY ? 0 : u->size[u->selected];
    }
    if (at >= AUD(8)) return 0;                          /* no peaks */
    return u->reg[at / 4];
}
void s32_reg_write(unsigned at, uint32_t v)
{
    uint32_t n[2] = { at, v };
    u->ns += 6 * BYTE_NS + SPI_GAP_NS; u->was_ms = 0;
    note(n, 8);
    switch (at) {
    case R_ST: u->reg[R_RATE / 4] = v; return;
    case R_RX: { struct queue *q = &u->port[u->chosen]; if (q->n) { q->n--; q->first = (q->first + 1) % QUEUE; } return; }
    case R_PORT: u->chosen = v & 1; return;
    case R_RXPHASE: u->port[u->chosen].phase = v; return;
    case R_TX:
        v &= 0xffff;                     /* above it: the port */
        if (v > FRAME) { fault("a frame that is too long"); return; }
        note(u->tx, v);
        if (u->busy) fault("a frame sent while another one leaves");
        u->busy = 1; u->reg[R_TX_TS / 4] = u->reg[R_ST / 4]; u->reg[R_TX_CYC / 4] = v & 255;
        return;
    case AUD(AUD_LOOK): u->selected = v & 31; return;
    case R_PRE: if (v == PRE_KEY) u->reg[at / 4] = 3; return;
    case R_TRIM: case R_MCU_RUN: case R_CLKCTL: case R_MAC_LO: case R_MAC_HI: case R_LED: u->reg[at / 4] = v; return;
    }
}
void s32_frame_read(uint8_t *buf, unsigned len)
{
    struct queue *q = &u->port[u->chosen];
    u->ns += (4 + len) * BYTE_NS + SPI_GAP_NS; u->was_ms = 0;
    if (!q->n || len != q->q[q->first].len) { fault("a read of a frame that is not there"); return; }
    memcpy(buf, q->q[q->first].f, len);
}
void s32_frame_write(const uint8_t *buf, unsigned len)
{
    u->ns += (2 + len) * BYTE_NS + SPI_GAP_NS; u->was_ms = 0;
    if (u->busy) { fault("a write into the frame that leaves"); return; }
    if (len > FRAME) { fault("a frame that is too long"); return; }
    memcpy(u->tx, buf, len);
}

/* ---- what the test calls: tests/same/unit.c */
unit_t *unit_new(const uint8_t *rom, unsigned n, const uint8_t *page, unsigned page_n, unsigned junk)
{
    static pthread_t thread;
    (void)rom; (void)n; (void)page; (void)page_n; (void)junk;
    if (u) return 0;                     /* the variables of the program are used */
    u = calloc(1, sizeof *u);
    pthread_create(&thread, 0, program, 0);
    return u;
}
void unit_free(unit_t *unit) { (void)unit; }
void unit_set(unit_t *unit, unsigned what, uint32_t v)
{
    if (what == R_RXPHASE || what == R_RXCHECK) *(what == R_RXPHASE ? &unit->port[0].phase : &unit->port[0].check) = v;
    else if (what < 256) unit->reg[what / 4] = v;
    else if (what < 0x200) unit->look[what & 15] = v;
    else if (what < 0x300) unit->size[what & 15] = v;
    else if (what >= 0x400 && what < 0x408) unit->from_b[what & 7] = v;
    else if (what >= 0x408) unit->port[1].check = v;
}
int unit_frame(unit_t *unit, unsigned port, const uint8_t *f, unsigned len, uint32_t ts, uint32_t cyc)
{
    struct queue *q = &unit->port[port];
    if (q->n == QUEUE || len > FRAME) return 0;
    unsigned i = (q->first + q->n++) % QUEUE;
    memcpy(q->q[i].f, f, len); q->q[i].len = len; q->q[i].ts = ts; q->q[i].cyc = cyc;
    return 1;
}
const uint8_t *unit_notes(unit_t *unit) { return unit->notes; }
const uint8_t *unit_seen(unit_t *unit) { return unit->notes; }         /* which code has run is not known here */
const char *unit_fault(unit_t *unit) { return unit->fault; }
uint64_t unit_cycles(unit_t *unit) { return unit->ns * 16 / 1000; }
uint32_t unit_deepest(unit_t *unit) { (void)unit; return 0; }
unsigned unit_turn(unit_t *unit, unsigned most, int is_out)
{
    (void)most;
    unit->notes_n = 0; unit->ns = 0;
    if (is_out) unit->busy = 0;
    hand_over(1);
    return unit->notes_n;
}
