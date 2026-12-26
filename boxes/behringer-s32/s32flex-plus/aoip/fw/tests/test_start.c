/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * The whole program on the computer (s32_main.c and all that it needs but s32_board.c, s32_hal.c and s32_usb.c), with a board that notes what is done to it and when. What must never
 * change: 48 V off, outputs muted until a stream has settled under a locked clock and while MUTE ALL is held, and the order in which converters and PHYs are released, at the start and when the rate changes.
 *
 * Time passes with each register read or written, 20 us as on the box. usage: test_start [-v] */
#include "clock.h"
#include "device.h"
#include "hal.h"
#include "net.h"
#include "s32_board.h"
#include "s32_fault.h"
#include "s32_preamp.h"
#include "sg.h"
#include "web_state.h"
#include <assert.h>
#include <setjmp.h>
#include <stdio.h>
#include <string.h>

int s32_main(void);                      /* main() of s32_main.c (Makefile) */

static uint64_t us;
static uint32_t reg[64], end_ms, link = 1;
static jmp_buf over;
static int verbose, muted = 1;
static unsigned frames;

/* ---- what is noted */
enum what { INIT, PREAMPS, MUTE, OPEN, CONVERTERS, CLKCTL, RATE, UNLOCK, MAC, AUDIO, KINDS };
static struct { enum what what; uint32_t ms, v; } notes[4000];
static unsigned n_notes;
static void note(enum what what, uint32_t v)
{
    static const char *const names[KINDS] = { "init", "preamps", "mute", "open", "converters", "clkctl", "rate", "unlock", "mac", "audio" };
    assert(n_notes < 4000);
    notes[n_notes].what = what; notes[n_notes].ms = (uint32_t)(us / 1000); notes[n_notes++].v = v;
    if (verbose) printf("%8.3f %-10s %x\n", (double)us / 1000, names[what], v);
}
/* The first note of a kind with value `v` from note `at` on. */
static unsigned find(unsigned at, enum what what, uint32_t v)
{
    while (at < n_notes && !(notes[at].what == what && notes[at].v == v)) at++;
    assert(at < n_notes);
    return at;
}

/* No clock moves while something could be heard: the soft mute is on and the relay open, and the digital level of all outputs is 0 (outputs_pause()). */
static uint16_t level[48];
static int silence(void)
{
    for (unsigned ch = 32; ch < 48; ch++) if (level[ch]) return 0;
    return muted;
}

/* ---- the board */
uint32_t s32_millis(void) { us++; if (us / 1000 >= end_ms) longjmp(over, 1); return (uint32_t)(us / 1000); }
uint32_t s32_micros(void) { return (uint32_t)us++; }
void s32_usb_poll(void) { us += 10; }
void s32_usb_init(void) { }
void s32_board_systick_init(void) { }
void s32_board_init(void) { note(INIT, 0); }
int s32_board_fpga_load(void) { us += 500000; return 1; }
void s32_board_delay_ms(uint32_t ms) { us += 1000 * ms; }
uint32_t s32_board_uid_word(unsigned i) { return 0x1234567u * (i + 1); }
void s32_board_uid_mac(uint8_t mac[6]) { memcpy(mac, "\x02\x53\x11\x22\x33\x44", 6); }
void s32_board_leds(uint8_t mask) { (void)mask; }
unsigned s32_board_reset_cause(void) { return 8; }
unsigned s32_faults(void) { return 0; }
static int crashed;
int s32_fault_pause(void) { return crashed; }
/* MUTE ALL: a knock of 5 ms, then held for 5 s with a hand that is not still at both ends. */
enum { KNOCK = 47000, PRESS = 50000, RELEASE = 55000 };
int s32_board_mute_all(void)
{
    uint32_t t = (uint32_t)(us / 1000);
    if ((t >= PRESS && t < PRESS + 8) || (t >= RELEASE && t < RELEASE + 8)) return (int)(t & 1);
    return (t >= KNOCK && t < KNOCK + 5) || (t >= PRESS && t < RELEASE);
}
uint32_t s32_board_pins(unsigned port) { return port; }
void s32_console_putc(char c) { if (verbose) putchar(c); }
/* Asked once a turn of the main loop: what comes from outside comes here. */
static int silent;
int s32_console_getc(void)
{
    static unsigned step;
    uint32_t ms = (uint32_t)(us / 1000);
    if (step == 0 && ms >= 40000) { step++; dev.next_rate = &rates[RATE_96]; }          /* a controller */
    if (step == 1 && ms >= 51000) {                                                     /* the web page and a controller, while the button is held: nothing opens */
        step++; assert(web_mute_all() && muted);
        for (unsigned ch = 32; ch < 48; ch++) { sg_out_full(ch - 32, 1); sg_level(ch, SG_LEVEL_0DB); }
        dev.next_rate = &rates[RATE_48];
    }
    if (step == 2 && ms >= 53000) { step++; dev.next_rate = &rates[RATE_96]; }
    if (ms >= PRESS + 60 && ms < RELEASE) { assert(web_mute_all() && muted); for (unsigned ch = 32; ch < 48; ch++) assert(!level[ch]); }
    if (step == 3 && ms >= 60000) { step++; assert(!web_mute_all()); sg_phantom_set(4, 1); }                     /* the web page, confirmed */
    if (step == 4 && ms >= 65000) { step++; sg_phantom_set(4, 0); }
    if (step == 5 && ms >= 70000) { step++; silent = 1; }                                /* the sender has gone */
    return -1;
}
void s32_board_converters_init(int dbl)
{
    assert(reg[R_CLKCTL / 4] & S32_CLK_CONV);            /* in reset they hear nothing */
    assert(silence() && !(reg[R_CLKCTL / 4] & S32_CLK_DBL) == !dbl);
    note(CONVERTERS, (uint32_t)dbl);
}
void s32_board_outputs_mute(int mute)
{
    if (mute == muted) return;
    muted = mute; us += 20000;
    note(mute ? MUTE : OPEN, 0);
}
static uint8_t settings[32];
void s32_board_preamp_write(const uint8_t s[32])
{
    uint32_t p48 = 0;
    memcpy(settings, s, 32);
    for (unsigned i = 0; i < 32; i++) if (s[i] & S32_PREAMP_PHANTOM) p48 |= 1u << i;
    note(PREAMPS, p48);
}

/* ---- the FPGA, as far as the program looks at it */
uint32_t s32_reg_read(unsigned off)
{
    us += 20;
    uint32_t hz = reg[R_ST / 4] ? reg[R_ST / 4] : 48000;
    switch (off) {
    case R_STATUS: return link | 6u << 16;
    case R_RX: case R_TX: return 0;
    case R_ST: return (uint32_t)(us * hz / 1000000);
    case R_RATE: return hz;
    case R_PRE: return reg[R_PRE / 4] == PRE_KEY ? 3 : 0;
    case R_ADDA: return 128u << 16;
    case AUD(AUD_CTL): return (reg[AUD(AUD_CTL) / 4] & AUD_RECEIVE) && !silent ? (uint32_t)(us / 333) << 16 : 0;     /* somebody sends all the time */
    case R_MCU_RUN: case R_CLKCTL: case R_MAC_LO: case R_MAC_HI: case R_LED: return reg[off / 4];
    }
    return 0;
}
void s32_reg_write(unsigned off, uint32_t v)
{
    us += 20;
    if (off == R_CLKCTL) {
        assert(!(v & S32_CLK_PHY) || reg[R_MAC_LO / 4]);                 /* no PHY before the gateware knows our address */
        assert(silence() || v == reg[off / 4]);
        note(CLKCTL, v);
    }
    if (off == R_ST) { assert(silence() || v == reg[off / 4]); note(RATE, v); }
    if (off == AUD(AUD_LEVEL)) { assert(v >> 16 < 48); level[v >> 16] = (uint16_t)v; }
    if (off == R_PRE) note(UNLOCK, v);
    if (off == R_MAC_LO) note(MAC, v);
    if (off == AUD(AUD_CTL)) note(AUDIO, v);
    if (off < 256) reg[off / 4] = v;
}
void s32_frame_read(uint8_t *buf, unsigned len) { (void)buf; (void)len; assert(!"no frame is there"); }
void s32_frame_write(const uint8_t *buf, unsigned len) { assert(len >= 42 && len <= 1024 && !memcmp(buf + 6, "\x02\x53\x11\x22\x33\x44", 6)); frames++; }

int main(int argc, char **argv)
{
    enum { WCLK = S32_CLK_WCLK, CONV = S32_CLK_CONV, PHY = S32_CLK_PHY, DBL = S32_CLK_DBL };
    (void)argv; verbose = argc > 1;
    end_ms = 75000;
    if (!setjmp(over)) s32_main();
    assert(notes[0].what == INIT);
    /* 48 V has been on for input 5 alone, when it was asked for, and inputs 17 to 32 are at the lowest step, the others at the next one, 0 dB. */
    for (unsigned i = 0; i < n_notes; i++) assert(notes[i].what != PREAMPS || !notes[i].v || (notes[i].v == 1u << 4 && notes[i].ms >= 60000 && notes[i].ms < 65000));
    assert(notes[find(find(0, PREAMPS, 1u << 4), PREAMPS, 0)].ms < 65010);
    for (unsigned i = 0; i < 32; i++) assert(settings[i] == (i < 16));
    /* The start: address, converters out of reset, 250 ms later their set-up, then the PHYs. */
    unsigned at = find(0, UNLOCK, PRE_KEY);
    at = find(at, MAC, 0x22115302u);
    unsigned conv = find(at, CLKCTL, WCLK | CONV), set = find(conv, CONVERTERS, 0), phy = find(set, CLKCTL, WCLK | CONV | PHY);
    assert(find(0, CLKCTL, WCLK | CONV) == conv && notes[conv].ms >= 750 && notes[set].ms - notes[conv].ms >= 249);
    for (unsigned i = 0; i < phy; i++) assert(notes[i].what != CLKCTL || !(notes[i].v & PHY));
    /* The outputs open once, 3 s after the audio does. */
    unsigned audio = find(0, AUDIO, AUD_RECEIVE | AUD_SEND), open = find(0, OPEN, 0);
    assert(open > audio && notes[open].ms - notes[audio].ms >= 3000 && notes[open].ms - notes[audio].ms < 3600);
    /* Another rate: faded, soft mute and relay, audio closed, converters in reset while the clocks change and 500 ms more, set up 250 ms after that, and the PHYs stay. */
    unsigned mute = find(open, MUTE, 0), closed = find(mute, AUDIO, 0), reset = find(closed, CLKCTL, WCLK | PHY), rate = find(reset, RATE, 96000);
    unsigned fast = find(rate, CLKCTL, WCLK | PHY | DBL), out = find(fast, CLKCTL, WCLK | PHY | DBL | CONV), again = find(out, CONVERTERS, 1);
    assert(notes[closed].ms - notes[mute].ms < 50 && notes[mute].ms >= 40000 && notes[rate].ms - notes[reset].ms >= 19 && notes[out].ms - notes[fast].ms >= 470 && notes[again].ms - notes[out].ms >= 250);
    unsigned reopen = find(again, OPEN, 0);
    /* MUTE ALL: a knock does nothing; held, the outputs close at once; after the release they open once, 3 s later. */
    unsigned pressed = find(reopen, MUTE, 0), released = find(pressed, OPEN, 0);
    assert(notes[reopen].ms < KNOCK && notes[pressed].ms >= PRESS && notes[pressed].ms < PRESS + 60);
    assert(notes[released].ms >= RELEASE + 3000 && notes[released].ms < RELEASE + 3800);
    assert(notes[reopen].ms - notes[again].ms >= 1000 && dev.rate->hz == 96000);
    /* Nobody sends any more: muted within a second. */
    assert(notes[find(released, MUTE, 0)].ms - 70000 < 1000 && muted);
    assert(clk.locked && net.ip && frames > 100);
    unsigned pressed_ms = notes[pressed].ms, released_ms = notes[released].ms, open_ms = notes[open].ms, conv_ms = notes[set].ms - notes[conv].ms;
    /* After a crash the start waits 3 s with everything safe before it goes on. (The variables of the program are used: only the beginning is looked at.) */
    us = 0; n_notes = 0; end_ms = 3400; crashed = 1; muted = 1;
    if (!setjmp(over)) s32_main();
    assert(n_notes == 1 && notes[0].what == INIT);
    printf("start: MUTE ALL closes the outputs %u ms after the press, they open %.1f s after the release\n", pressed_ms - PRESS, (released_ms - RELEASE) / 1000.0);
    printf("start: outputs open after %.1f s, 48 V off, converters set up %u ms after their reset, PHYs last\n", open_ms / 1000.0, conv_ms);
    return 0;
}
