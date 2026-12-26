/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* The program of the soft processor: presents the SD16 on a SoundGrid network, with the audio and the preamps, under the identity of an
 * IONIC 16.
 *
 *  - identity: IONIC 16; the OUT switch chooses at start-up between normal and safe mode (fw/mode.c), and at any time between an
 *    IP address from the network and a fixed one, for setting up;
 *    Nothing is sent and the preamps stay locked until the mode is known; MAC address taken from the Device DNA;
 *  - Ethernet: port A, or B when the gateware has changed over (rtl/eth/port_select.v). Nothing here takes part in that choice;
 *    the clock, the streams and the preamps go on as they are;
 *  - LEDs of ports A and B: patterns worked out every 50 ms (fw/led.c), written into R_LED;
 *  - Ethernet reception: another sampling phase when nothing is heard with the first one (fw/rxphase.c);
 *  - audio: the hardware block (rtl/audio/audio.v) is reprogrammed at each change of the running configuration, of
 *    the rate or of the clock role (fw/audio.c);
 *  - preamps: gain steps and 48 V received from the host are sent to the original MCU as an auxiliary message of
 *    type 1 in the mailbox emulated by the gateware; the rest of the gain is a digital trim (fw/sg_gain.c);
 *  - JTAG registers (tools/diagnostics/sd8_poke.py): JREG(1) commands a preamp without a host
 *    {sequence[31:24], channel[19:16], value[7:0] (bit 7 = 48 V, 6:0 = step)}, JREG(2) bits 15:0 =
 *    test signal on the inputs sent to the network.
 *
 * make fw IDENTITY=D: test image as a DiGiGrid D, fixed address, without the switch.
 * An IPv4 address and a web page beside SoundGrid (fw/net.h, fw/web.h), unless built with make fw NET=0. The gateware must
 * be built with the same value of NET (rtl/top.v), which lets these frames through.
 *
 * A single loop, without interrupts: empty the receive queue, give each frame to the control plane, do its periodic
 * work, keep the state words read over JTAG up to date.
 */
#include "box.h"
#include "audio.h"
#include "hal.h"
#include "identity.h"
#include "led.h"
#include "mode.h"
#include "outputs.h"
#ifdef NET
#include "event_watch.h"
#include "events.h"
#include "net.h"
#include "net_choice.h"
#include "peaks.h"
#include "web_state.h"
#endif
#include "rxphase.h"
#include "settle.h"
#include "sg.h"
#include "sg_gain.h"
#include "sg_mute.h"
#include "sg_status.h"
#include "util.h"

static sg_t dev;
static int mode;                                         /* enum mode */
static uint32_t rxbuf[(FRAME_MAX + 3) / 4 + 1];
_Static_assert(SG_MAXCFG == FRAME_MAX - 14 - 22, "see FRAME_MAX in hal.h");

void con_putc(char c) { R_CONSOLE = (uint8_t)c; }

/* The audio PLL multiplies the word clock by 512. At 88.2 and 96 kHz it gets the sample rate itself and the converters
 * go to double speed; in MODE_SAFE there is no audio at these rates, the PLL gets half the rate and the converters stay at
 * 44.1 or 48 kHz. */
void sg_set_rate(uint32_t rate)
{
    outputs_pause(1);                                    /* first: the DAC is only written while muted (dac_speed.v) */
    R_ST = rate;
    /* 1: word clock to the PLL; 2: divided by 2; 4: converters in double speed (hal.h). */
    R_CLKCTL = rate <= 50000 ? 1 : mode == MODE_NORMAL ? 1 | 4 : 1 | 2;
    /* What the AES3 channel status says: the rate of the PLL. */
    AUD(28) = (rate > 50000 && mode == MODE_NORMAL) << 1 | (rate != 44100 && rate != 88200);
}
void sg_clock_trim(int32_t trim) { R_TRIM = (uint32_t)trim; }

void audio_hw(unsigned n, uint32_t v) { AUD(n) = v; }
void sg_level(unsigned ch, unsigned level)
{
    if (ch >= SG_NPRE) outputs_level(ch - SG_NPRE, level);
    else AUD(27) = ch << 16 | level;
}
uint32_t audio_ms(void) { return R_MS; }
uint32_t sg_now(void) { return R_ST; }
/* Outputs 9 to 12 share the addresses of 1 to 4, register 29 chooses. */
static uint32_t meter(unsigned ch)
{
    if (ch < SG_NPRE + SG_NXLR) return AUD(ch < 8 ? 16 + ch : ch < 16 ? ch : ch + 8) & 0xffffff;
    AUD(29) = 1;
    uint32_t v = AUD(ch) & 0xffffff;
    AUD(29) = 0;
    return v;
}
#ifdef NET                                               /* the web page reads them too */
uint32_t peaks_take(unsigned ch) { return meter(ch); }
uint32_t sg_meter(unsigned ch) { return peaks_host(ch); }
uint32_t rx_spare(void) { return R_SPARE; }
static uint8_t port_changes;                             /* counted by main() */
uint32_t port_status(void)
{
    uint32_t r = R_STATUS;
    return (r & (LINK_A | LINK_B | LINK_ON_B)) | (r >> 7 & 8) | (uint32_t)port_changes << 8 | (steady(&R_RXCHECK) & 0xff0000) |
           (r & 0x3f0000) << 8 | mode_pos(R_MCU_CTRL) << 30;
}
#else
uint32_t sg_meter(unsigned ch) { return meter(ch); }
#endif
static uint8_t pre_dirty;                                /* set by main(): initial state sent at start-up */
void sg_preamp_changed(void) { pre_dirty = 1; }
int sg_preamp_taken(void) { return !pre_dirty && !(R_MB_CTL & 1); }
uint32_t sg_rx_losses(unsigned slot)
{
    uint32_t v = AUD(4 + slot);                          /* cleared by this read: noted on the way to LV1 */
#ifdef NET
    if (sg_clock_state(&dev) == 1) event_lost(slot, v & 0xffff, R_MS);
#endif
    return v;
}
unsigned sg_chain_len(void) { return R_CHAIN; }

/* Message of type 1 put into the mailbox of the MCU as soon as it is free (the MCU reads it about every 40 ms, with
 * a link on the port in use). */
static void preamp_send(void)
{
    uint32_t w[15];
    if (!pre_dirty || (R_MB_CTL & 1)) return;
    sg_preamp_msg(w);
    for (unsigned i = 0; i < 15; i++) MB_WORD(i) = w[i];
    R_MB_CTL = 1;
    pre_dirty = 0;
    con_puts("preamps:");
    for (unsigned i = 2; i < 6; i++) { con_putc(' '); con_hex(w[i], 8); }
    con_putc('\n');
}

/* Preamp command over JTAG (test without a controller). The register outlives a restart of the processor: main() takes
 * the number it finds there as already done, so that an old command, 48 V maybe, is not applied again. */
static uint8_t jtag_seq;
static void jtag_preamp(void)
{
    uint32_t j = JREG(1);
    if (j >> 24 == jtag_seq) return;
    jtag_seq = (uint8_t)(j >> 24);
    sg_preamp_set(j >> 16 & 15, j & 0x7f, j >> 7 & 1);
}

/* Notes on the console the rate recovered by the PLL when it changes (measured over 1 s). */
static void watch_pll(void)
{
    static uint32_t seq, hz;
    uint32_t m = R_PLL, h = m & 0x3ffff;
    if (m >> 26 == seq) return;
    seq = m >> 26;
    if (h > hz + 2 || h + 2 < hz) { con_val("PLL: ", h, 5); con_puts(" Hz\n"); }
    hz = h;
}

void sg_send_at(const uint8_t *f, unsigned len, unsigned stamp)
{
    while (R_TX & 1) ;                                   /* one frame at a time; the transmitter pads to 60 bytes */
    for (unsigned i = 0; i < len; i += 4)
        TX_FRAME[i >> 2] = word(f + i);
    R_TX = len | (stamp ? 1u << 31 | stamp << 16 : 0);   /* bit 31: time stamp of the word `stamp` at departure */
}

static int network(void) { return mode_network(mode); }

#ifdef NET
void net_send(const uint32_t *head, unsigned n, const uint32_t *rest, unsigned len)
{
    volatile uint32_t *to = TX_FRAME, *const end = to + (len + 3) / 4;
    while (n--) *to++ = *head++;                         /* no frame is shorter than its head */
    while (to < end) *to++ = *rest++;
    R_TX = len;                                          /* the transmitter is free: see net_turn() */
}

/* 192.168.10.100 with the OUT switch on 9-16, the position for setting up; the web may set gain and 48 V there next to LV1 (web_locked()). */
#define SETUP_IP 0x640aa8c0u

/* The waiting frame is IPv4 or ARP (first byte of the EtherType 8). */
static int net_waiting(void) { return (RX_FRAME[ETH_TYPE / 4] & 0xff) == 8; }

/* One turn for the web page and what it needs. `len`: length of the waiting frame if it is one of theirs, else 0.
 * Nothing while a frame of ours still leaves: the next turn is soon enough, and nobody waits for the transmitter. Nothing
 * either in the last 10 ms before the date of a configuration of the audio: audio_follow() needs the last 8 (audio.c), and
 * a turn here takes 2 at most. The frame is dropped then and comes again. The date is compared as unsigned: one that has
 * passed, or that a master puts far away, does not count as near. */
static void net_turn(unsigned len, uint32_t ms, uint32_t links)
{
    uint32_t token, at;
    int busy = R_TX & 1;
    if (!sg_switch_pending(&dev, &token, &at) || at - R_ST > dev.rate / 100) {
        if (busy) return;
        /* Read where it lies: the queue shows the same frame until R_RX is written. */
        if (len) net_frame((const uint8_t *)(uintptr_t)RX_FRAME, len, ms);
        else net_tick(ms, links & LINK_USED, links & LINK_ON_B);
        __asm__ volatile ("" ::: "memory");
    }
    if (len) R_RX = 0;
}
#endif
static uint32_t slow_next, mode_ms;                       /* next slow_tick() (ms); time the mode was known */

/* Mode frozen: identity, address, presence on the network. */
static void enter_mode(int m)
{
    const struct sg_identity *id = 0;
    _Alignas(4) uint8_t mac[6];
#ifdef IDENTITY_D
    static const uint8_t dmac[6] = ID_D_MAC;
    id = &sg_id_d; memcpy(mac, dmac, 6);
    m = MODE_NORMAL;                                       /* "network"; the identity is that of the D */
#else
    if (mode_network(m)) {
        id = &sg_id_ionic;
        if (!(R_DNA_HI >> 31)) m = MODE_ERR_DNA;
        /* An address for each mode: LV1 keeps what a device can do under its address, and a session made with all rates must
         * not meet a stagebox with other capabilities under the same one. */
        else mode_mac(mac, id->mac_mode + (m == MODE_NORMAL), R_DNA_LO, R_DNA_HI);
    }
#endif
    mode = m;
    slow_next = mode_ms = R_MS;                                     /* pattern worked out again at once */
    con_puts("mode: "); con_puts(mode_name(m));
    con_val(", 0x0E = ", R_MCU_CTRL, 8); con_val(" (", R_MCU_CTRL_N & 0xffff, 4); con_puts(" writes)\n");
    con_val("DNA ", R_DNA_HI, 8); con_putc(' '); con_hex(R_DNA_LO, 8); con_putc('\n');
    if (!network()) return;
    /* Gains and 48 V: locked since the configuration of the FPGA, released here and nowhere else. */
    if (m != MODE_SAFE) R_PRE = PRE_KEY;
    R_MAC_LO = halves(mac);
    R_MAC_HI = half(mac + 4);
    sg_init(&dev, mac, id, m == MODE_SAFE ? SG_SAFE : SG_NORMAL);
#ifdef NET
    net_init(&dev, rxbuf, R_DNA_LO);
#endif
    con_puts("identity "); con_puts(id->name); con_puts(", address "); con_mac(mac); con_putc('\n');
}

static struct rxphase rxph;

/* Every 50 ms: another sampling phase when nothing is heard (rxphase.c), in every mode, and the LED patterns: what they
 * depend on is read here, led.c makes the state of the ports of it. */
static void slow_tick(uint32_t ms, uint32_t links)
{
    static uint8_t pat[2];
    if ((int32_t)(ms - slow_next) < 0) return;
    slow_next = ms + 50;

    uint32_t check = steady(&R_RXCHECK);
    unsigned phase = R_RXPHASE, other = rxphase_step(&rxph, links & LINK_ON_B, links & LINK_USED, check, phase, ms);
    if (other != phase) {
        R_RXPHASE = other | (links & LINK_ON_B);         /* for the port that was looked at, which may have changed since */
        con_val("nothing received: sampling phase ", other, 1); con_putc('\n');
    }

    struct led_in in;
    struct led_src r = { .mode = mode, .links = links, .lost = R_COUNTERS >> 16, .audio_errors = AUD(1) + AUD(2),
                         .tdm = R_ADDA & 0xffff, .good = check & 0xffff, .pre = R_PRE };
    led_state(&in, &dev, &r, ms);
#ifdef NET
    struct ev_seen seen = { links, (uint16_t)AUD(1), (uint16_t)AUD(2), (uint16_t)r.lost, AUD(3) };
    if (network()) event_watch(&dev, &seen, ms);
#endif
    uint32_t shown = ms - mode_ms;
    R_LED = network() && shown < 4 * MODE_FLASH_MS ? led_mode(dev.mode, shown) : led_reg(&in, ms);
    for (int p = 0; p < 2; p++) {
        int k = led_pattern(&in, p);
        if (k == pat[p]) continue;
        pat[p] = (uint8_t)k;
        con_puts(p ? "LED B: " : "LED A: "); con_puts(led_name(k)); con_putc('\n');
    }
}

/* State word, over JTAG and in the status record: bit 0 link A, 1 link B, 2 port B in use, 4 claimed by a controller, 6:5 receive phase, 9:8
 * clock state, 12 clock master, 13 the last configuration runs, 16:14 mode, 31:17 unknown requests. */
static uint32_t state_word(void)
{
    return (R_STATUS & (LINK_A | LINK_B | LINK_ON_B)) | R_RXPHASE << 5 | dev.has_owner << 4 | (uint32_t)sg_clock_state(&dev) << 8 | dev.is_master << 12 |
           (dev.running == dev.token && dev.token) << 13 | (uint32_t)(mode & 7) << 14 | dev.n_unknown << 17;
}

void sg_hw_status(uint32_t w[SG_STATUS_HW])
{
    w[HW_STATE] = state_word();
    w[HW_PLL] = R_PLL;
    w[HW_ETHERNET] = R_COUNTERS;
    w[HW_RX_CHECK] = steady(&R_RXCHECK);
    w[HW_PHASE] = R_RXPHASE | rxph.changes << 8;
    w[HW_FRAMES] = steady(&R_ADDA);
    w[HW_CELL] = outputs_seen();
    w[HW_ADC] = R_ADCLINK;
    w[HW_PRE] = R_PRE;
    for (unsigned i = 0; i < 3; i++) w[HW_PACKETS + i] = AUD(i);  /* AUD(4) and up are cleared by a read */
    w[HW_MS] = R_MS;
    w[HW_DIGITAL] = R_STATUS >> 10 & 7;
}

static APART void status_words(void)
{
    /* word 0: signature and heartbeat; 1: state; 2: counters; 3: configuration token */
    R_DBG(0) = 0x53470000u | (R_MS >> 8 & 0xffff);
    R_DBG(1) = state_word();
    R_DBG(2) = dev.n_rx << 16 | (dev.n_tx & 0xffff);
    R_DBG(3) = dev.token;
}

int main(void)
{
    uint32_t links = 0, err_ms = 0;
    unsigned sel = 0;
    struct selector switch_ = { 0, 0, 0 };

    sg_set_rate(48000);                                  /* local clock from the start, even in error */
    pre_dirty = 1;
    jtag_seq = (uint8_t)(JREG(1) >> 24);
    /* The audio block starts at 0 dB, but keeps its levels if only the processor starts again. */
    for (unsigned ch = 0; ch < SG_NPRE + SG_NOUT; ch++) sg_level(ch, SG_LEVEL_0DB);
    con_puts(BOX_NAME "-soundgrid V2, waiting for the MCU\n");
#ifdef IDENTITY_D
    enter_mode(MODE_NORMAL);
#endif

    for (;;) {
        uint32_t ms = R_MS;
        uint32_t rx = R_RX;
#ifdef NET
        int ip = network() && rx & 0x80000000u && net_waiting();
        if (network()) net_turn(ip ? rx & 0x7ff : 0, ms, R_STATUS);
        if (ip) rx = 0;
        ms = R_MS;                                       /* what follows must not date its work before that turn */
#endif
        if (rx & 0x80000000u) {
            unsigned len = rx & 0x7ff;
            uint32_t ts = R_RX_TS;
            if (len <= FRAME_MAX && network()) {
                for (unsigned i = 0; i < (len + 3) / 4; i++) rxbuf[i] = RX_FRAME[i];
                R_RX = 0;                                /* frees the place in the queue */
                led_collision((const uint8_t *)rxbuf, len, dev.mac, ms);
                sg_handle(&dev, (const uint8_t *)rxbuf, len, ts, ms);
            } else {
                R_RX = 0;                                /* not on the network: nothing is read */
            }
        }
        /* Asked on while the unit runs: when the switch is turned, the new position is in force after a second too. The mode stays as it is
         * until the next power-up; only the IP address and the rights of the web follow. */
        int m = mode_step(&switch_, R_MCU_CTRL_N & 0xffff, R_MCU_CTRL, ms);
        if (mode == MODE_WAIT && m != MODE_WAIT) { enter_mode(m); sel = switch_.pos; err_ms = ms; }
        if (network() && mode_network(m)) {              /* the count of writes wraps: 0 is no error then */
            if (switch_.pos != sel) {
                sel = switch_.pos;
                con_val("OUT switch moved (position ", sel, 1); con_puts(")\n");
            }
#ifdef NET
            choice_switch(sel == 1 ? SETUP_IP : 0);
#endif
        }
        if (network()) {
            sg_tick(&dev, R_ST, ms);
            /* The streams are cut by then, and the outputs fade as in any gap: nothing to wait for. */
            if (audio_follow(&dev, JREG(2) & 0xffff)) outputs_pause(0);
        } else if (mode != MODE_WAIT && ms - err_ms >= 1000) {
            err_ms = ms;
            con_puts(mode_name(mode)); con_putc('\n');
        }

        uint32_t l = R_STATUS & (LINK_A | LINK_B | LINK_ON_B | LINK_USED);
        if (l != links) {
#ifdef NET
            if ((l ^ links) & LINK_ON_B) port_changes++;
#endif
            links = l;
            con_puts("links: A "); con_puts(l & LINK_A ? "yes" : "no"); con_puts(", B "); con_puts(l & LINK_B ? "yes" : "no");
            con_puts(l & LINK_ON_B ? ", port B\n" : ", port A\n");
        }
        watch_pll();
        struct settle_in heard = { (uint16_t)(AUD(0) >> 16), (uint16_t)AUD(1), (uint16_t)AUD(2), sg_clock_state(&dev) == 1 };
        /* Not `ms`: before a switch audio_follow() takes 8 ms, which the next turn would see as a pause of the stream. */
        outputs_tick(ms, settle_step(&heard, R_MS));
        jtag_preamp();
        sg_mute_tick(ms);
        sg_gain_tick(ms);
        preamp_send();
        slow_tick(ms, links);
        status_words();
    }
}
