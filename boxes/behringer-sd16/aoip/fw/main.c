/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Firmware of the SD16 on an audio network of the PTPv1 kind: start-up, the main loop, and everything that touches the hardware
 * but the converters (outputs.c). A single loop, without interrupts.
 *
 * The transmitter has one place and nobody waits for it: a turn of the network work happens only when it is free, handles one
 * received frame or one periodic job, and sends one frame at most.
 *
 * Audio runs only while the clock is locked: apply_clock() (audio_open.h) is the one place that opens it, and it closes with the lock, or when the sample
 * rate changes (change_rate()). The preamps stay locked until the OUT switch has been read (mode.c), and 48 V is off after every start.
 *
 * The switch is read once, at power-up, and chooses the defaults of address and sample rate (device.h).
 *
 * Two networks, one on each port (side.h). Here is where a frame gets its port: the receive queues are read in turns (net_turn.h), and net_send() sends to the port that `net` speaks of.
 * What the main file of another box does in the same way is in port_look.h, audio_open.h and net_turn.h. */
#include "address.h"
#include "arc.h"
#include "clock.h"
#include "device.h"
#include "hal.h"
#include "igmp.h"
#include "info.h"
#include "led.h"
#include "mdns.h"
#include "mode.h"
#include "net.h"
#include "net_arp.h"
#include "outputs.h"
#include "peaks.h"
#include "restart.h"
#include "rx.h"
#include "rxphase.h"
#include "settle.h"
#include "side.h"
#include "sg_gain.h"
#include "sg_mute.h"
#include "txflow.h"
#include "util.h"
#include "web_state.h"

#define MODE_BYTE   0x3d                 /* third byte of our address: another unit than the SoundGrid firmware of the same box */

/* ---- hardware access of the other modules */
void con_putc(char c) { R_CONSOLE = (uint8_t)c; }
void aud_write(unsigned n, uint32_t v) { AUD(n) = v; }
uint32_t aud_read(unsigned n) { return AUD(n); }
void arp_answered(uint32_t ip, const uint8_t *mac) { txflow_arp(ip, mac); rx_arp(ip, mac); }
/* Outputs 9 to 12 share the addresses of 1 to 4: AUD_PEAK_SEL chooses. */
uint32_t peaks_take(unsigned ch)
{
    if (ch < SG_NPRE + SG_NXLR) return AUD(ch < 8 ? 16 + ch : ch < 16 ? ch : ch + 8) & 0xffffff;
    AUD(AUD_PEAK_SEL) = 1;
    uint32_t v = AUD(ch) & 0xffffff;
    AUD(AUD_PEAK_SEL) = 0;
    return v;
}

#include "port_look.h"

static struct rxphase phase[NET_PORTS];  /* sampling instant of the reception, see slow_tick() */
void web_hw(uint32_t w[WEB_HW])
{
    w[HW_PRE] = R_PRE; w[HW_PLL] = R_PLL; w[HW_CONTROL] = R_COUNTERS; w[HW_CHECK] = steady(&R_RXCHECK);
    w[HW_PHASE] = R_RXPHASE | (uint32_t)phase[SIDE_A].changes << 8;
    w[HW_CELL] = outputs_seen(); w[HW_ADC] = R_ADCLINK; w[HW_PORTS] = (R_STATUS & ~4u) | (!side_used(SIDE_A) && side_used(SIDE_B)) << 2;
    w[HW_CHECK_B] = 0;
    if (w[HW_PORTS] & 2) { look_at(SIDE_B); w[HW_CHECK_B] = steady(&R_RXCHECK); look_at(SIDE_A); }
}

void sg_level(unsigned ch, unsigned level)
{
    if (ch >= SG_NPRE) outputs_level(ch - SG_NPRE, level);
    else AUD(AUD_LEVEL) = ch << 16 | level;
}

#define TX_BUILT ((uint32_t *)TX_FRAME)  /* net.buf */
static uint8_t sends;                    /* frames handed to the transmitter, wraps: net_job() sees by it whether a job has sent */
void net_send(const uint32_t *head, unsigned n, const uint32_t *rest, unsigned len)
{
    /* Every sender ends here. The longest frames: UDP 42 + PKT_MAX, echo NET_FRAME_MAX, TCP 58 + 512 of the page, DHCP 342. */
    _Static_assert(42 + PKT_MAX <= TX_FRAME_MAX && NET_FRAME_MAX <= TX_FRAME_MAX, "the longest frame fits the place of the frame to send");
    if (len > TX_FRAME_MAX) return;      /* never true today; a longer one would leave with its end wrong */
    /* Everything is built where the transmitter reads it: `head` is always that place, and only what lies elsewhere is copied, the data of
     * an echo out of the receive queue. */
    (void)head;
    for (unsigned i = n; rest != TX_BUILT + n && 4 * i < len; i++) TX_BUILT[i] = rest[i - n];
    __asm__ volatile ("" ::: "memory");  /* all of it is in the RAM before the frame leaves */
    R_TX = len | (net.port ? TX_ON_B : 0);
    sends++;
}

/* ---- preamps */
static uint8_t pre_dirty;
void sg_preamp_changed(void) { pre_dirty = 1; }
int sg_preamp_taken(void) { return !pre_dirty && !(R_MB_CTL & 1); }

/* The message goes into the mailbox of the original controller as soon as it is free. */
static void preamp_send(void)
{
    uint32_t w[15];
    if (!pre_dirty || (R_MB_CTL & 1)) return;
    sg_preamp_msg(w);
    for (unsigned i = 0; i < 15; i++) MB_WORD(i) = w[i];
    R_MB_CTL = 1;
    pre_dirty = 0;
}

/* ---- clock and audio */
#include "audio_open.h"

/* ---- sample rate */
/* The rate of the sample clock, then what follows from it. Only while the outputs are muted and the audio is closed. */
static void set_rate(const rate_t *r)
{
    R_ST = r->hz;
    R_CLKCTL = r->dbl ? 1 | 4 : 1;
    AUD(AUD_AES_RATE) = (uint32_t)(r - rates);
}

/* The order is that of docs/interfaces.md, section 6. The digital outputs have no other mute than their level, so that is down before
 * anything of the clocks moves. Gain, 48 V and the messages to the preamps are not touched. Sound comes back by itself: apply_clock(), the
 * pause of outputs.c, then settle.c. */
static void change_rate(uint32_t ms)
{
    const rate_t *to = dev.next_rate;
    dev.next_rate = 0;
    if (to == dev.rate) return;
    outputs_pause(1);                    /* first: its ramp ends in time, that of the switch would not (docs/interfaces.md) */
    AUD(AUD_CTL) = 0;
    uint32_t st = R_ST;
    set_rate(to);
    clock_rate(to, st, ms);              /* sets dev.rate */
    if (to->dbl && dev.latency_ns > LATENCY_MOST_DBL) dev.latency_ns = LATENCY_MOST_DBL;
    restart_all();
    info_changed(0x80); info_changed(0x20); info_changed(0x0102); info_changed(0x0106);      /* the last: the rate is one of the properties of 0x1100 too */
}

/* ---- network */
#include "net_turn.h"

/* ---- start-up and slow work */
static int mode;                         /* enum mode, but never MODE_SAFE: that is of the sd16 target, which locks the preamps on 17-24 */

static void enter_mode(int m, unsigned position)
{
    uint8_t mac[6];
    mode = !mode_network(m) ? m : R_DNA_HI >> 31 ? MODE_NORMAL : MODE_ERR_DNA;
    if (mode != MODE_NORMAL) return;
    /* Gains and 48 V: locked since the configuration of the FPGA, released here and nowhere else. */
    R_PRE = PRE_KEY;
    mode_mac(mac, MODE_BYTE, R_DNA_LO, R_DNA_HI);
    R_MAC_LO = get32(mac); R_MAC_HI = get16(mac + 4);
    device_init(mac, position);
    address_default();
    if (dev.rate->dbl) { outputs_pause(1); set_rate(dev.rate); }         /* nobody has heard of us yet, and the audio has never been open */
    net_init(&dev, TX_BUILT, R_DNA_LO);
    con_puts(dev.name); con_putc('\n');
}

static void slow_tick(uint32_t ms, uint32_t links)
{
    static uint32_t next;
    if ((int32_t)(ms - next) < 0) return;
    next = ms + 50;
    for (unsigned side = 0; side < NET_PORTS; side++) {
        if (side && !(links & 2)) { phase[side].on = 0; break; }
        look_at(side);
        unsigned now = R_RXPHASE, other = rxphase_step(&phase[side], side, links >> side & 1, steady(&R_RXCHECK), now, ms);
        if (other != now) R_RXPHASE = other;
    }
    look_at(SIDE_A);
    led_in_t in = { mode, links & 3, dev.identify_until && (int32_t)(dev.identify_until - ms) > 0, clk.locked, side_state(SIDE_A), side_state(SIDE_B) };
    R_LED = led_reg(&in, ms);
    R_DBG(0) = 0x44410000u | (ms >> 8 & 0xffff);
    R_DBG(1) = (uint32_t)mode | (links & 3) << 4 | (uint32_t)clk.role << 8 | (uint32_t)clk.locked << 12;
    R_DBG(2) = (uint32_t)clk.err;
    R_DBG(3) = net.ip;
}

int main(void)
{
    struct selector switch_ = { 0, 0, 0 };
    outputs_pause(1);                    /* after a restart of the processor alone the rate may be another one */
    AUD(AUD_CTL) = 0;
    set_rate(&rates[RATE_48]);
    pre_dirty = 1;                       /* gain and 48 V off, whatever the original controller still has */
    for (unsigned ch = 0; ch < SG_NPRE + SG_NOUT; ch++) sg_level(ch, SG_LEVEL_0DB);
    for (;;) {
        uint32_t ms = R_MS, links = R_STATUS;
        if ((links >> 19 & 3) == 1) links &= ~2u;        /* B at 10 Mbit/s, which the gateware does not speak: as if there was no cable, or others would count on it */
        if (mode == MODE_WAIT) {
            int m = mode_step(&switch_, R_MCU_CTRL_N & 0xffff, R_MCU_CTRL, ms);
            if (m != MODE_WAIT) enter_mode(m, switch_.pos > OUT_17_24 ? OUT_1_8 : switch_.pos);     /* 3 does not exist */
        }
        if (mode_network(mode)) {
            net_turn(ms, address_link(1, ms) ? links & 3 : 0);
            apply_clock();
        } else if (R_RX >> 31) R_RX = 0;                 /* B takes nothing before it has been looked at */
        /* The turn of the network can have taken 10 ms. What follows looks at the hardware as it is now, so it gets the time of now: with the
         * one from before, the next look, a moment later, saw 10 ms between two counts of the packets, and settle.c took that for a hole. */
        ms = R_MS;
        outputs_tick(ms, heard(ms));
        sg_mute_tick(ms);
        sg_gain_tick(ms);
        preamp_send();
        slow_tick(ms, links);
    }
}
