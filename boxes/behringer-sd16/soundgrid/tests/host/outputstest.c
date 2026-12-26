/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Host test of fw/outputs.c: no output, digital ones included, gets a level before the converter frame sits right, at power-up as
 * well as after a change of the clocks, even if a stream has settled by then. The registers of hal.h are variables here. */
#include <stdio.h>
#include <stdlib.h>
#include "sg.h"

#define HAL_H
#define steady(r) (*(r))
static uint32_t ms, run, adda, st, level[SG_NPRE + SG_NOUT];
static uint32_t adc = 7, drift; /* misread frames of the ADCs; the frame moves on by itself, 1 cell in 50 ms */
static uint32_t aud;                                     /* write of an output level: noted by the next step */
#define R_MS (++st, ms)
#define R_ST (++st)                                      /* time passes while the fade is waited for */
#define R_MCU_RUN run
#define R_ADDA adda
#define R_ADCLINK adc
#define AUD(n) *note(n)
static uint32_t *note(unsigned n)
{
    level[aud >> 16] = aud & 0xffff;
    return n == 27 ? &aud : 0;
}
void con_puts(const char *s) { (void)s; }
#include "../../fw/outputs.c"

static void need(int ok, const char *what) { if (!ok) { printf("WRONG at %u ms: %s\n", ms, what); exit(1); } }
static uint32_t cell;                                    /* place of the DAC samples in the converter frame */
static unsigned loud(void)
{
    unsigned n = 0;
    note(0);
    for (unsigned i = 0; i < SG_NOUT; i++) n += level[SG_NPRE + i] != 0;
    return n;
}

static unsigned asked;                                   /* seats asked for */
/* The pause and the seating, with a settled stream all along: silent up to "normal operation", then every level. */
static void until_open(const char *what)
{
    asked = 0;
    uint32_t from = ms;
    need(!run && !loud(), what);
    do {
        ms++; if (drift && !asked && !(ms % 50)) cell++;
        adda = cell << 16;
        outputs_tick(ms, 1);
        if (adda == 1) { asked++; cell = 128; }          /* the frame is seated by the write */
        need(run ? loud() == SG_NOUT : !loud(), what);
    } while (!run && ms - from < 10000);
    need(ms - from >= PAUSE_MS + SEAT_STILL_MS && ms - from < PAUSE_MS + SEAT_STILL_MS + (drift ? 200 : 10), "time until the outputs open");
}

int main(void)
{
    cell = 200;
    outputs_pause(1);                                    /* as main() does at its start */
    for (unsigned i = 0; i < SG_NOUT; i++) outputs_level(i, SG_LEVEL_0DB);
    until_open("sound before the converter frame is seated, at power-up");
    outputs_tick(++ms, 0);
    need(!loud(), "sound without a settled stream");
    outputs_tick(++ms, 1);
    need(loud() == SG_NOUT, "silent with a settled stream");
    uint32_t t = st;
    outputs_pause(1);
    need(st - t >= FADE_SAMPLES, "clocks changed before the end of the fade");
    until_open("sound before the converter frame is seated, after a change of the clocks");
    need(asked == 1, "one seat after a change of the clocks, wherever the frame was");
    /* A change of the clock role alone: the inputs are heard meanwhile, and each seat costs them a sample. */
    outputs_pause(0);
    until_open("sound before the pause is over, after a change of the clock role");
    need(asked == 0, "no seat when the frame sits right already");
    cell = 140;
    outputs_pause(0);
    until_open("sound before the pause is over, with the frame a little away");
    need(asked == 1, "a frame that has moved is seated");
    outputs_pause(0);
    adc += 1; cell = 128;
    until_open("a frame of the ADCs misread during the pause");
    need(asked == 1, "misread frames: seated, wherever it sits");
    outputs_pause(0);
    drift = 1;
    until_open("the frame leaves its place within the 200 ms");
    drift = 0;
    need(asked == 1, "a frame that wanders off is seated");
    outputs_pause(1); outputs_pause(0);                  /* the role within the pause of a change of rate */
    until_open("two changes, one after the other");
    need(asked == 1, "the change of rate is not forgotten");
    puts("OK");
    return 0;
}
