/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* When the audio runs, and when it may be heard: apply_clock() is the one place that opens the audio block, and it closes with the lock of the clock. */
/* Included by the main file of a box, once, at the place where its functions stand: they are static, because as a file of its own this makes the program of the SD16 larger, which has some
 * 300 bytes left, and another one than that which ran on a box. */
#ifndef AUDIO_OPEN_H
#define AUDIO_OPEN_H

static void apply_clock(void)
{
    static uint8_t runs, steps, b;       /* b: B gets its copy of everything. It comes and goes without a mark on A */
    hal_write(R_TRIM, (uint32_t)clk.trim);
    if (runs && (!clk.locked || clk.steps != steps)) { hal_write(AUD(AUD_CTL), 0); settle_again(); runs = 0; }
    if (runs && b != side_b_used) { b = side_b_used; hal_write(AUD(AUD_CTL), AUD_RECEIVE | AUD_SEND | (b ? AUD_SEND_B : 0)); }
    if (runs || !clk.locked) return;
    steps = clk.steps;
    hal_write(AUD(AUD_OFF), clk.off);
    hal_write(AUD(AUD_SEC_POS), clk.sec_pos);
    hal_write(AUD(AUD_SEC), clk.sec);
    b = side_b_used;
    hal_write(AUD(AUD_CTL), AUD_RECEIVE | AUD_SEND | (b ? AUD_SEND_B : 0));
    runs = 1;
}

/* What has come may be heard: settle.c of the sd16 target judges it from the counts of the audio block, which stand still while the
 * audio is closed. So the outputs open 3 s after the first flow runs without a fault under a locked clock, and again after every
 * change of the clock or 0.5 s without any packet; a flow that is added while another one plays does not wait. The packets of both networks count, the damaged ones of A
 * alone: a bad cable in B must not keep the outputs shut. */
static int heard(uint32_t ms)
{
    uint32_t packets = hal_read(AUD(AUD_CTL)) >> 16;
    if (side_b_used) packets += hal_read(AUD(AUD_COUNT_B));
    struct settle_in in = { (uint16_t)packets, (uint16_t)hal_read(AUD(AUD_OFF)), (uint16_t)hal_read(AUD(AUD_LATENCY)), clk.locked };
    return settle_step(&in, ms);
}

#endif
