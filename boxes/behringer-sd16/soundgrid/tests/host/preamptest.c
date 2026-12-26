/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* Prints the auxiliary message of type 1 at start-up, then once the gains asked for have been reached. */
#include <stdio.h>
#include "sg.h"
#include "sg_gain.h"
#include "sg_status.h"
void con_putc(char c) { (void)c; }
void sg_set_rate(uint32_t r) { (void)r; }
void sg_clock_trim(int32_t t) { (void)t; }
void sg_send_at(const uint8_t *f, unsigned len, unsigned word) { (void)f; (void)len; (void)word; }
void sg_audio_reg(unsigned n, uint32_t v) { (void)n; (void)v; }
uint32_t sg_now(void) { return 0; }   /* 0: the firmware falls back to t2 + 1, as fake_d */
uint32_t sg_meter(unsigned ch) { (void)ch; return 0; }
void sg_preamp_changed(void) { }
unsigned sg_chain_len(void) { return 144; }
int sg_preamp_taken(void) { return 1; }
void sg_level(unsigned ch, unsigned level) { (void)ch; (void)level; }
uint32_t sg_rx_losses(unsigned slot) { (void)slot; return 0; }
void sg_hw_status(uint32_t w[SG_STATUS_HW]) { (void)w; }
static void dump(void) { uint32_t w[15]; sg_preamp_msg(w); for (int i = 0; i < 15; i++) printf("%08x%c", w[i], i == 14 ? '\n' : ' '); }
int main(void)
{
    dump();
    sg_preamp_set(0, 19, 1); sg_preamp_set(3, 7, 0); sg_preamp_set(7, 0, 1); sg_preamp_set(9, 5, 0); sg_preamp_set(15, 2, 1); sg_preamp_set(16, 19, 1);
    for (uint32_t ms = 1; ms < 1000; ms++) sg_gain_tick(ms);
    dump();
    return 0;
}
