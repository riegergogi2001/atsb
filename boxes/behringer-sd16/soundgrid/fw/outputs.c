/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* When the analogue outputs may be open. See outputs.h. */
#include "outputs.h"
#include "hal.h"
#include "settle.h"
#include "sg.h"
#include "util.h"

/* "Normal operation" reported to the MCU: it falls for half a second at each change of rate, which makes the original MCU
 * mute the analogue output (MUTEOFF) and set the converters up again, as after a loss of the clock. */
static uint32_t run_at;
static uint8_t run_wait;                                 /* 0 running, 1 pause, 2 the converter frame is being seated */
static uint8_t kept;                                     /* the converter frame has not been seated since the pause: it was in place before */
static uint32_t adc_bad;                                 /* misread ADC frames when it began */
#ifndef PAUSE_MS                                         /* shorter in the full-system simulation, like the next two */
#define PAUSE_MS 300
#endif

/* The level of the outputs goes to 0 with the pause, because the original MCU only mutes up to 100 ms after it is told. The ramp of
 * level.v takes 128 samples and 2 to 4 more to the converter; the clocks change 60 samples after its end, 1.4 ms at 44.1 kHz. Counted
 * in samples: a count of milliseconds would depend on where in one of them it begins. The levels asked for meanwhile wait. */
#define FADE_SAMPLES 192
static uint16_t out_level[SG_NOUT];
enum { HELD_CLOCKS = 1, HELD_STREAM = 2 };              /* why the outputs are silent; they sound when neither is true */
static uint8_t out_held;
static void outputs(unsigned held)
{
    if (held == out_held) return;
    out_held = (uint8_t)held;
    for (unsigned i = 0; i < SG_NOUT; i++) AUD(27) = (SG_NPRE + i) << 16 | (held ? 0 : out_level[i]);
}
void outputs_level(unsigned out, unsigned level)
{
    out_level[out] = (uint16_t)level;
    if (!out_held) AUD(27) = (SG_NPRE + out) << 16 | level;
}

void outputs_pause(int faded)
{
    settle_again();
    outputs(out_held | HELD_CLOCKS);                     /* at power-up too: the digital outputs have no MCU to mute them */
    if (R_MCU_RUN & 1) for (uint32_t t = R_ST; faded && R_ST - t < FADE_SAMPLES; ) ;
    if (faded) kept = 0;                                 /* the clocks change: the frame may end up anywhere */
    else if (!run_wait) { kept = 1; adc_bad = steady(&R_ADCLINK); }
    R_MCU_RUN = 0; run_at = R_MS + PAUSE_MS; run_wait = 1;
}

/* "Normal operation" again after the pause, once the converter frame sits half a sample away from the hand-overs
 * (rtl/audio/adda.v) and stays there: the PLL needs about 1 s to settle after power-up, longer than the pause, and a
 * frame seated before that drifts away. The margin is a quarter of a sample each way, more than a PLL that wanders by
 * 600 ns needs at 96 kHz (cells 99 to 158). Without a stable PLL the outputs open all the same after a while.
 * A change of the clock role alone leaves the word clock running and the frame in place. A seat would cut a frame of the ADCs, and the
 * inputs are sent on all the while: so there is none, unless the frame is or gets more than 8 cells from the seat, or an ADC
 * frame has been misread since. */
#ifndef SEAT_STILL_MS
#define SEAT_STILL_MS 200
#endif
#ifndef SEAT_MAX_MS
#define SEAT_MAX_MS 3000
#endif
static uint8_t cell_min, cell_max;                       /* place of the DAC samples since the outputs opened */
static uint8_t seats;                                    /* seats asked for since start-up, modulo 256 */
void outputs_tick(uint32_t ms, int settled)
{
    static uint32_t asked;
    uint8_t cell = (uint8_t)(steady(&R_ADDA) >> 16);
    outputs((out_held & HELD_CLOCKS) | (settled ? 0 : HELD_STREAM));
    if (!run_wait) {
        if (cell < cell_min) cell_min = cell;
        if (cell > cell_max) cell_max = cell;
        return;
    }
    if ((int32_t)(ms - run_at) < 0) return;
    int off = kept ? cell - 120u >= 16 || steady(&R_ADCLINK) != adc_bad : cell < 96 || cell >= 160;
    int first = run_wait == 1, late = ms - run_at >= SEAT_MAX_MS;
    run_wait = 2;
    /* The cell is that of 2 samples ago: not looked at right after a request. */
    if (first || (off && ms - asked >= 2 && !late)) {
        asked = ms;
        if (off || !kept) { R_ADDA = 1; seats++; kept = 0; }
        return;
    }
    if (off || ms - asked < SEAT_STILL_MS) {
        if (!late) return;
        con_puts("converter clock does not settle\n");
    }
    outputs(out_held & HELD_STREAM);
    R_MCU_RUN = 1; run_wait = 0;
    cell_min = cell_max = cell;
}

uint32_t outputs_seen(void) { return cell_min | cell_max << 8 | (uint32_t)seats << 16; }
