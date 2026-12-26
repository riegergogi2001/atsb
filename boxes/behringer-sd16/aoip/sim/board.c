/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Program for tb_top.v, in place of the firmware: sets the gateware up through the registers of fw/hal.h as the firmware does, then
 * answers each received frame with what the registers say about it. So the bench tests the gateware and hal.h alone, and in a few
 * milliseconds. test_top.py knows the numbers used here. A frame of RATES_LEN bytes makes it go through the sample rates instead. The first frame at port B
 * makes it use that port too; until then it writes nothing that 0.2.0 did not know. */
#include "hal.h"
#include "clock.h"
#include "device.h"

#define OFFSET 0x00300000u               /* network sample number - local counter */
#define SECOND 65u                       /* 65 x 48000 = 3,120,000 = OFFSET - 25,728 */

#define FIRST_OF_FOUR (BOX_OUTPUTS > 8 ? 8u : 1u)       /* receive flow 5 feeds four outputs from this one on: the digital ones, or 2 to 5 where they are not offered */
#define RATES_LEN 100u                   /* the frame that starts all_rates(); no question has that length */
#define PLAN 250u                        /* first change of the rate, sample counter; then one every STEP samples */
#define STEP 990u
#define OPENS 540u                       /* the audio opens that long after the change has begun, */
#define NEXT 300u                        /* and that long before a new second */

static void send(const uint32_t *w, unsigned n, uint32_t port)
{
    while (R_TX & 1) ;
    for (unsigned i = 0; i < n; i++) TX_FRAME[i] = w[i];
    R_TX = 4 * n | port;
    R_TX = 80 | (port ^ TX_ON_B);        /* and this request for the other port: a frame is under way */
    TX_FRAME[0] = 0;                     /* the frame is leaving now: the gateware must drop this write (rtl/soc.v), test_top.py looks */
}

/* Bytes 0 to 42 of the packets of transmit flow 1: numbered, but 0x02 last. */
static void flows(void)
{
    AUD(AUD_TX_FLOW) = aud_tx_flow(1, 0, 0);
    for (unsigned s = 0; s < 4; s++) AUD(AUD_TX_SLOT) = aud_tx_slot(1, s, s == 2 ? 0 : s == 3 ? BOX_INPUTS : 5 * s + 1);     /* inputs 1, 6, none, the last */
    for (unsigned i = 0; i < AUD_HEAD_LEN; i++) AUD(AUD_TX_HEAD) = aud_tx_head(1, i, i == 42 ? 2 : 0x40 + i);
    AUD(AUD_TX_FLOW) = aud_tx_flow(1, 4, 16);
    AUD(AUD_RX_FLOW) = aud_rx_flow(3, 2, 0);
    AUD(AUD_RX_FLOW) = aud_rx_flow(4, 1, IPV4(239, 255, 7, 9));
    AUD(AUD_OUTPUT) = aud_output(0, 1, 3, 1);
    AUD(AUD_OUTPUT) = aud_output(7, 1, 4, 0);
    AUD(AUD_LATENCY) = 48;
    AUD(AUD_RX_FLOW) = aud_rx_flow(5, 4, 0);
    for (unsigned i = 0; i < 4; i++) AUD(AUD_OUTPUT) = aud_output(FIRST_OF_FOUR + i, 1, 5, i);
}

/* Port B: the same receive flows, the group with 254, and transmit flow 1, whose header there is numbered from 0x80 on. */
static void port_b(void)
{
    AUD(AUD_RX_FLOW_B) = aud_rx_flow(3, 2, 0);
    AUD(AUD_RX_FLOW_B) = aud_rx_flow(4, 1, IPV4(239, 254, 7, 9)) | AUD_RX_254;
    for (unsigned i = 0; i < AUD_HEAD_LEN; i++) AUD(AUD_TX_HEAD_B) = aud_tx_head(1, i, 0x80 + i);
    AUD(AUD_TX_FLOW) = aud_tx_flow(1, 4, 16) | AUD_TX_B;
    AUD(AUD_CTL) = AUD_RECEIVE | AUD_SEND | AUD_SEND_B;
    R_PORT = PORT_B;
    R_RXPHASE = 1;
}

static void levels(unsigned gain)
{
    for (unsigned c = 16; c < 28; c++) AUD(AUD_LEVEL) = c << 16 | gain;
}

static void until(uint32_t st)
{
    while ((int32_t)(R_ST - st) < 0) ;
}

/* 96, 44.1, 88.2 and 48 kHz one after the other, each change in the order of docs/interfaces.md, "A change of the sample rate". */
static void all_rates(void)
{
    static const struct { uint32_t rate, off, sec_pos; uint8_t clkctl, aes; } plan[] = {
#define ROW(i, hz, clk, code) { hz, (SECOND + 1) * hz - (PLAN + (i) * STEP + OPENS + NEXT), SECOND * hz, clk, code }
        ROW(0, 96000u, 5, 3), ROW(1, 44100u, 1, 0), ROW(2, 88200u, 5, 2), ROW(3, 48000u, 1, 1) };
    R_MCU_RUN = 1;
    for (unsigned i = 0; i < sizeof plan / sizeof *plan; i++) {
        uint32_t begins = PLAN + i * STEP;
        until(begins);
        levels(0);                       /* while the flows play: at 0 after 128 samples. The fade of a closed switch takes up to 215 */
        until(R_ST + 192);
        AUD(AUD_CTL) = 0;
        R_MCU_RUN = 0;
        R_ST = plan[i].rate;
        R_CLKCTL = plan[i].clkctl;
        AUD(AUD_AES_RATE) = plan[i].aes;
        AUD(AUD_OFF) = plan[i].off;
        AUD(AUD_SEC_POS) = plan[i].sec_pos;
        AUD(AUD_SEC) = SECOND;
        until(begins + 440);             /* the PLL has followed */
        R_ADDA = 1;
        until(begins + 450);
        R_MCU_RUN = 1;                   /* now the DAC gets its speed */
        until(begins + OPENS);
        levels(8192);
        AUD(AUD_CTL) = AUD_RECEIVE | AUD_SEND;
    }
    for (;;) ;
}

int main(void)
{
    uint32_t w[24];
    unsigned known = 0;                  /* port B has been set up */
    R_CLKCTL = 1;
    R_MAC_LO = 0x123d5302u; R_MAC_HI = 0x5634u;
    for (unsigned c = 0; c < 28; c++) AUD(AUD_LEVEL) = c << 16 | 8192;
    flows();
    AUD(AUD_OFF) = OFFSET;
    AUD(AUD_SEC_POS) = SECOND * SAMPLE_RATE;
    AUD(AUD_SEC) = SECOND;
    AUD(AUD_CTL) = AUD_RECEIVE | AUD_SEND;
    R_PRE = PRE_KEY;
    R_MB_CTL = 1;                        /* a message for the controller, as the firmware has one at each start */
    for (;;) {
        uint32_t port = R_STATUS & ST_RX_B ? TX_ON_B : 0;
        if (!port && !(R_STATUS & ST_RX_A)) continue;
        if (port && !known) { port_b(); known = 1; }
        R_PORT = port ? PORT_B | PORT_MDNS_B : 0;
        if (!(R_RX >> 31)) continue;
        if ((R_RX & 0x7ff) == RATES_LEN) all_rates();
        uint64_t rx = hal_pos(R_RX_TS, R_RX_CYC, 50332) - POS_RX_LATE, tx = hal_pos(R_TX_TS, R_TX_CYC, 50332) + POS_TX_EARLY;
        for (unsigned i = 0; i < 4; i++) w[i] = 0x01010101u * (0xE0 + i);
        w[4] = (uint32_t)rx; w[5] = (uint32_t)(rx >> 32);
        w[6] = (uint32_t)tx; w[7] = (uint32_t)(tx >> 32);      /* of the answer before this one */
        w[8] = RX_FRAME[(R_RX & 0x7ff) / 4 - 1];               /* its last whole word */
        w[9] = R_RX;
        w[10] = AUD(AUD_CTL);
        AUD(AUD_LOOK) = 3;
        w[11] = AUD(AUD_SEC);
        w[12] = R_PRE;
        w[13] = PAGE_NIBBLES[8199] >> 28 | PAGE_NIBBLES[9223] >> 24;       /* fifth and sixth part of the program memory */
        w[14] = (uint32_t)(uintptr_t)main;
        w[15] = R_RATE + REG(0x4C) + REG(0x6C) + *(volatile uint32_t *)0x80030040u;
        w[16] = AUD(AUD_SEC_POS);
        w[17] = R_COUNTERS;
        w[18] = steady(&R_RXCHECK) & 0xffffff;
        w[19] = AUD(AUD_COUNT_B);
        w[20] = AUD(AUD_FROM_B);
        R_RX = 0;
        send(w, port ? 21 : 17, port);
    }
}
