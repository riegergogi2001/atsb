/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* Prints the writes of audio registers made by sg_audio_program for the set_config body read on standard input
 * (argument 1: rate; 2: role 0 master, 1 locked slave, 2 master after having been a slave, 3 slave not locked yet;
 * 3: operating mode, SG_NORMAL by default). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sg.h"
#include "sg_status.h"
void con_putc(char c) { (void)c; }
void sg_set_rate(uint32_t r) { (void)r; }
void sg_clock_trim(int32_t t) { (void)t; }
void sg_send_at(const uint8_t *f, unsigned len, unsigned word) { (void)f; (void)len; (void)word; }
uint32_t sg_now(void) { return 0; }   /* 0: the firmware falls back to t2 + 1, as fake_d */
uint32_t sg_meter(unsigned ch) { (void)ch; return 0; }
void sg_preamp_changed(void) { }
unsigned sg_chain_len(void) { return 144; }
int sg_preamp_taken(void) { return 1; }
void sg_level(unsigned ch, unsigned level) { (void)ch; (void)level; }
uint32_t sg_rx_losses(unsigned slot) { (void)slot; return 0; }
void sg_hw_status(uint32_t w[SG_STATUS_HW]) { (void)w; }
void sg_audio_reg(unsigned n, uint32_t v) { printf("%u %08x\n", n, v); }
int main(int argc, char **argv)
{
    static sg_t s;
    s.id = &sg_id_ionic;
    s.mode = argc > 3 ? (uint8_t)atoi(argv[3]) : SG_NORMAL;
    s.cfg_len = (uint16_t)fread(s.cfg, 1, sizeof s.cfg, stdin);
    s.token = s.running = s.cfg[4] | s.cfg[5] << 8 | s.cfg[6] << 16 | (uint32_t)s.cfg[7] << 24;
    s.rate = argc > 1 ? (uint32_t)atoi(argv[1]) : 48000;
    int role = argc > 2 ? atoi(argv[2]) : 0;       /* 0 master, 1 locked slave, 2 master after slave,
                                                       3 slave not locked yet */
    if (role == 3) { s.has_master = 1; s.has_mref = 1; s.moff = 0x12345; }
    else if (role == 1) { s.has_master = 1; s.has_mref = 1; s.synced = 1; s.moff = 0x12345; }
    else if (role == 2) { s.has_master = 1; s.is_master = 1; s.synced = 1; s.has_mref = 1; s.moff = 0x777; }
    else { s.has_master = 1; s.is_master = 1; s.synced = 1; }
    memcpy(s.mac, "\x02\x53\x44\x38\x00\x01", 6);
    unsigned r = sg_audio_program(&s, s.running, 0);
    printf("R %u %u\n", r >> 8, r & 0xff);
    return 0;
}
