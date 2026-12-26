/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* What the web page and other clients read, as JSON. Two objects, each cut in parts that go out in a segment of their own, because
 * writing the digits of a whole one takes too long for one turn: 2 ms at most, measured in the scenario web of tests/sim. Numbers have a fixed width, filled up with spaces, so the length is
 * known before the first part is written.
 *
 * The state, for GET /s and after a change:
 *   firmware   build of the firmware
 *   safe       1: safe mode. locked  web_locked(): not 0, gain and 48 V on are refused
 *   lv1        1: a host uses the unit, with or without a claim (sg_hosted())
 *   clock      0 no master, 1 locked, 2 synchronising, 3 we are the master.  rate  Hz.  identify  1: running
 *   damaged    audio packets damaged; gaps in the outputs; both modulo 65536, since the last clear
 *   silence    longest digital silence in an output, in steps of 16 samples (rtl/audio/cut_watch.v)
 *   reserve    time to spare of the received streams, samples, the least since the last reading (R_SPARE in hal.h); 255: none came
 *   gain       of inputs 1 to 16, dB. p48  48 V commanded, 0 while locked: the voltage is not measured. ref  of outputs 1 to 8, dBu
 *   lv1gain    what LV1 itself last sent, -4: nothing yet. lv1p48  the same for 48 V, -1: nothing yet
 *   in, out, aes   of inputs, outputs 1 to 8, digital outputs 9 to 12: peaks, dBFS (peaks_db(): 0 is a clip, -94 nothing)
 *
 * The details, for GET /d:
 *   mac, ip, mask, router   byte by byte. ip 0: none yet. lease  seconds left, 0: the address is our own choice
 *   ipset      what became of an address set on the page, choice_state()
 *   link, speed   of each port: 1 there; bits 4:2 of register 31 of its PHY: 1 and 5 are 10 Mb/s half and full duplex, 2 and 6 100 Mb/s
 *   port       the port in use, 0 A, 1 B. changes  of it since start-up, modulo 256
 *   crc        frames with a wrong check sequence, modulo 256
 *   switch     OUT switch: 0 1-8, 1 9-16, 2 17-24. preamps  R_PRE in hal.h
 *   pll        Hz. cell  smallest and largest cell of the converter frame (outputs_seen()). adc  frames misread, modulo 65536
 *   phase      receive phase; phases  changes of it since start-up
 *   rx, tx     audio packets, modulo 65536. lost  event_lost_sum() since the last clear. control  control frames received, lost
 *   worst      least reserve since the last clear
 *   aes        1: the digital outputs are on their pads
 *
 * Nothing here takes anything away from LV1: its peaks are kept (peaks.h), the losses are counted on the way to it. */
#ifndef WEB_STATE_H
#define WEB_STATE_H
#include "box.h"
#include <stdint.h>

#define WEB_STATE_PARTS    5
#define WEB_STATE_LEN      (570 + sizeof BOX_NAME - 1)   /* with the build string of identity.c, which names the box; tests/host/test_web.py compares */
#define WEB_DETAILS_PARTS  3
#define WEB_DETAILS_LEN    361

/* Writes part `part` at `d`, those of the details behind those of the state, and returns its length. */
unsigned web_state(unsigned part, uint8_t *d, uint32_t ms);
/* Writes `n` at `d` in `width` places, 7 at most, with spaces in front. */
void web_number(uint8_t *d, int n, unsigned width);
/* Why the web may not set a gain or switch 48 V on. The only place that decides it, for the requests and for the page. 0: it may;
 * 1: the gateware does not drive the preamps, in safe mode or locked until power-off; 2: a host uses the unit and would not follow. Not in the position of
 * the OUT switch with the fixed address: that is the one for setting up, where the web may do it next to a host. */
int web_locked(void);
/* Gain asked for on channel `ch`, in whole dB. */
int web_gain(unsigned ch);
/* Empties the event log, and counts losses, gaps, silence and reserve from now on, for every reader of the page. The counters of LV1 and
 * of the status record (sg_status.h) go on. */
void web_clear(void);

/* Provided by the platform: R_SPARE. */
uint32_t rx_spare(void);
/* Provided by the platform, clears nothing: the two Ethernet ports, and what else fits. Bit 0 port A has a link, 1 port B has one, 2 port B is in use,
 * else A; 3 the digital outputs are on their pads; 15:8 changes of the port in use since start-up; 23:16 frames received with a wrong check
 * sequence, on the port that was in use then; both counts wrap at 256; 26:24 and 29:27 speed of A and B; 31:30 position of the OUT switch
 * (mode_pos()). */
uint32_t port_status(void);

#endif
