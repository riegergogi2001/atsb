/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Adapted from Inferno-FPGA, Copyright 2025-2026 Nick, Apache-2.0: LICENSES/Inferno-FPGA-NOTICE.txt */
/* Records that the unit repeats. See info.h. Fields: docs/protocol-notes.md. The bytes with an unknown meaning are those that
 * Inferno-FPGA (Apache-2.0, firmware/dante_info.c) copied from real units and tried with Dante Controller. */
#include "info.h"
#include "address.h"
#include "clock.h"
#include "device.h"
#include "hal.h"
#include "net.h"
#include "peaks.h"
#include "ptp1.h"
#include "rx.h"
#include "sg.h"
#include "side.h"
#include "stencil.h"
#include "txflow.h"
#include "util.h"
#include "version.h"

/* What changes in the records, in the order in which values() writes it. */
enum {
    V_MAC = 0, V_ID = 6, V_LEAD_MAC = 14, V_LEAD_ID = 20, V_IP = 28, V_ROUTER = 32, V_MASK = 36, V_SEQ = 40, V_PPB = 42, V_TRAFFIC = 46,        /* bytes a second out and in */
    V_RATE = 54, V_STATE = 58, V_SERVO = 59, V_MUTE = 60, V_PORT = 61, V_STRATUM = 62, V_PREFERRED = 63, V_ADDRESS = 64, V_CLEARED = 65, V_MAKER = 66, V_MODEL = 75, V_BUILD = 84,
    V_MODE_B = V_BUILD + sizeof FW_BUILD, V_MAC_B, V_IP_B = V_MAC_B + 6, V_ROUTER_B = V_IP_B + 4, V_MASK_B = V_ROUTER_B + 4,
    V_AWAY_A = V_MASK_B + 4, V_AWAY_B, V_PORT_B, V_SPEED_B, V_DAMAGED, V_DAMAGED_B = V_DAMAGED + 2, V_TRAFFIC_B = V_DAMAGED_B + 2, V_PEAKS = V_TRAFFIC_B + 8,
    V_ALL = V_PEAKS + TX_CHANNELS + RX_CHANNELS
};
/* What version.h says, as the values copy it: maker and model in 8 bytes each, filled up with zeros, and the text of the build. */
static const struct { char maker[9], model[9], build[sizeof FW_BUILD]; } ident = { FW_MAKER, FW_MODEL, FW_BUILD };
#define V(at, n) STENCIL_VALUE(at, n)
#define Z(n)     STENCIL_ZEROS(n)
#define SEQ      V(V_SEQ, 2), Z(2)
enum { RATE_STATE = 0x80 };
#ifndef BEAT_MS                          /* shorter in the simulation of the whole system (sim/system.mk.txt) */
#define BEAT_MS 1000                     /* between two heartbeats */
#endif

/* Records in the heartbeat: length, type, 4, length of the content, number, 0, content. The first two: */
static const uint8_t beat_start[] = {
    STENCIL_VALUES,
    8, 0, 16, 0x80, 1, 0, 4, 0, 4, SEQ, V(V_PPB, 4),                 /* deviation of our clock, parts in 10^9 */
    /* What goes through each network port: 16 bytes for each, bytes a second out and in, errors out and in. We count the audio, and of what came the damaged packets of it. */
    8, 0, 36, 0x80, 0, 0, 4, 0, 4, SEQ, 8, 0, 16, 0, 0, 0, 1, 0, 16, V(V_TRAFFIC, 8), Z(6), V(V_DAMAGED, 2), 0
};
/* What stands in the second record for port B, once we have had a second network. */
enum { TRAFFIC_LENGTH = 32 + 16, TRAFFIC_PORTS = 32 + 16 + 16 };          /* in the packet */
static const uint8_t beat_port_b[] = { STENCIL_VALUES, V(V_TRAFFIC_B, 8), Z(6), V(V_DAMAGED_B, 2), 0 };
/* The others. A step copies 32 values at most (stencil.h): with more channels the peaks take two. */
#if TX_CHANNELS + RX_CHANNELS <= 32
#define PEAKS V(V_PEAKS, TX_CHANNELS + RX_CHANNELS)
#else
#define PEAKS V(V_PEAKS, TX_CHANNELS), V(V_PEAKS + TX_CHANNELS, RX_CHANNELS)
#endif
static const uint8_t beat_rest[] = {
    STENCIL_VALUES,
    8, 0, 24 + TX_CHANNELS + RX_CHANNELS, 0x80, 2, 0, 4, 0, 12 + TX_CHANNELS + RX_CHANNELS, SEQ, 12, 0, TX_CHANNELS, 0, 0, 0, RX_CHANNELS, 0, 0, 0, 24, 0, 0, PEAKS,
    /* Of each receive flow the largest delay since the last record, in samples, and its late packets since the start: flows[]. */
    8, 0, 24 + 4 * RX_FLOWS, 0x80, 3, 0, 4, 0, 12 + 4 * RX_FLOWS, SEQ, 8, 0, RX_FLOWS, 0, 0, 0, 24, 0, 0, V(V_RATE, 4), STENCIL_VALUES, V(0, 4 * RX_FLOWS),
    STENCIL_VALUES, 8, 0, 20 + 4 * RX_FLOWS, 0x80, 4, 0, 4, 0, 8 + 4 * RX_FLOWS, SEQ, 8, 0, RX_FLOWS, 0, 0, 0, 20, 0, 0, STENCIL_VALUES, V(4 * RX_FLOWS, 4 * RX_FLOWS), 0
};

/* The records, one after the other: the request that asks for each (0: none) and its own number in 16 bits each, then the steps of its content, which end
 * with 0. The first ones are repeated. */
static const uint8_t records[] = {
    /* The board. Versions of the network part, as real units have them: they say what we speak, not which firmware this is. Then the model, abilities:
     * can blink (1), restart (2), has a rate to choose (8), can go back to its defaults (0x40), has a maker (0x1000), can have a fixed address (0x4000); leads and follows PTPv1; name of the model; 0x1f: what the heartbeat has. */
    STENCIL_16(0x61), STENCIL_16(0x60), STENCIL_VALUES,
    12, 4, 1, 0, 6, 4, 1, 0, 3, 0, 0, 0, 0, V(V_MODEL, 8), 4, 0, 0, 0x50, 0x4b, Z(11), 1, 2, Z(3), 2, 1, 1, Z(6), 1, 1, Z(8),
    V(V_MODEL, 8), Z(61), Z(61), 2, 0, 0x1f, Z(12), 0,
    /* The product, all of it from version.h: maker, model and our Ethernet address as the serial number, 8 bytes each; version of software
     * and of firmware; maker and model once more in 128 bytes each; version of the product, and the same as a text, with the build. */
    STENCIL_16(0xc1), STENCIL_16(0xc0), STENCIL_VALUES,
    V(V_MAKER, 8), V(V_MODEL, 8), V(V_ID, 8), 8, FW_VERSION_BYTES, FW_VERSION_BYTES, Z(12),
    V(V_MAKER, 8), Z(60), Z(60), V(V_MODEL, 8), Z(60), Z(60), 4, FW_VERSION_BYTES, V(V_BUILD, sizeof FW_BUILD - 1), Z(33 - sizeof FW_BUILD), 0,
    /* One interface, 100 Mb/s: the gateware speaks at no other speed, so no record leaves at another one. Address found by itself (1) or fixed (3). In the zeros at the end
     * would be an address that waits for a restart: ours is in force at once. No name server: nothing here asks one. */
    STENCIL_16(0x13), STENCIL_16(0x11), STENCIL_VALUES,
    9, 0, 1, 0, 0, 0, 0, 0, 100, 0, V(V_ADDRESS, 1), V(V_MAC, 6), V(V_IP, 4), V(V_MASK, 4), Z(4), V(V_ROUTER, 4), 4, 0, 24, 0, 48, Z(28), 0,
    /* State of the clock, PTPv1: is it right, control loop, stratum of the leader, deviation, we, leader twice, state of our port, outputs muted, and
     * the same units once more in the longer form. */
    /* 0x0214: without 0x0020, which says that we only follow, or nobody could prefer us. */
    STENCIL_16(0x21), STENCIL_16(0x20), STENCIL_VALUES,
    1, 0, V(V_STATE, 1), 1, 0, V(V_SERVO, 1), Z(2), V(V_PREFERRED, 1), V(V_STRATUM, 1), V(V_PPB, 4),
    V(V_MAC, 6), Z(2), V(V_LEAD_MAC, 6), Z(2), V(V_LEAD_MAC, 6), Z(2),
    5, 0, 1, 0, 0x34, 0, V(V_PORT, 1), 4, 0, 0, 0x02, 0x14, Z(9), 1, 2, Z(17), V(V_MUTE, 1),
    46, 0, 0, 0, 0x60, 0x0c, 0, 0, 0, 0, 0x0c, 0, 0x78, 0, 0x20, 0, 1, 0, 0, 0, 0x68, 0x10, 0, 0, 0, 0, 1, 1, 2, 1, 0, 0, 0, 0, 4,
    0, 9, 0, 7, 0, 1, 0, 7, 0, 0x98, 0, 4,
    V(V_ID, 8), V(V_LEAD_ID, 8), V(V_LEAD_ID, 8), 4, 0, 1, 0, 0, 0,
    /* What can be chosen. The rate: number of rates, the one in use, the one wanted, which is the same, and that it can be changed; send() puts the
     * rates behind it. One format. The pull-ups are the same in every real unit, also in those without any. */
    STENCIL_16(0x81), STENCIL_16(RATE_STATE), STENCIL_VALUES,
    4, 0, 24, 0, RATES, V(V_RATE, 4), V(V_RATE, 4), 4, 0, 2, 0, 0, 0,
    STENCIL_16(0x83), STENCIL_16(0x82),
    8, 0, 24, 0, 1, 0, 0, 0, 24, Z(4), 8, 0, 2, 0, 0, 0, 0, 0, 24, 0,
    STENCIL_16(0x85), STENCIL_16(0x84),
    4, 0, 48, 0, 5, Z(8), 8, 0, 2, 0, 0, 0, 0, 0, 1, Z(27), 13, 1, 0, 0, 0, 2, 0, 0, 0, 3, 0, 0, 0, 4, 0,
    /* A lock: none. */
    STENCIL_16(0x1008), STENCIL_16(0x1009), Z(16), 0,
    /* Something about our outputs has changed: 2 bytes with a bit per output, 1 to 8 in the first. The others that something has changed say no more
     * than their type. */
    0, 0, STENCIL_16(0x0102), 4, 0, 2, 0xff, (1 << (RX_CHANNELS - 8)) - 1, 0,
    0, 0, STENCIL_16(0x0103), 0,
    0, 0, STENCIL_16(0x0104), 0,
    0, 0, STENCIL_16(0x0106), 0,
    0, 0, STENCIL_16(0x0120), 0,
    /* Back to the defaults: both ways are possible, with and without the address; the one that was gone. */
    STENCIL_16(0x77), STENCIL_16(0x78), STENCIL_VALUES, 7, 0, 0, 0, 3, 0, 0, 0, V(V_CLEARED, 1), 0
};
enum { REPEATED = 8, IDENTIFY = 0x63 };
/* In place of record 0x11 once we have had a second network: two interfaces, then 16 bits that say that both carry the same (2 set, 1 in force), and the zeros of what waits for
 * a restart. The address of B is found by itself, 0, that of a server, 1, or fixed, 3. Its speed is 0 while it has no cable. */
static const uint8_t interfaces[] = { STENCIL_VALUES,
    9, 0, 2, 0, 0, 0, 0, 0, 100, 0, V(V_ADDRESS, 1), V(V_MAC, 6), V(V_IP, 4), V(V_MASK, 4), Z(4), V(V_ROUTER, 4), Z(3), V(V_SPEED_B, 1), Z(1), V(V_MODE_B, 1), V(V_MAC_B, 6), V(V_IP_B, 4), V(V_MASK_B, 4), Z(4),
    V(V_ROUTER_B, 4), 6, 0, 24, 0, 76, 0, 3, Z(50), 0 };

/* The same for 0x20, the clock: a port of it on each network, both with the one address of our clock, number 1 and 2, interface 2 and 3 (0x98 in the record of one
 * is 0xac here, and so on). Of each what it does, and whether it has no link. The offsets count from byte 24 of the packet. */
static const uint8_t clock_ports[] = { STENCIL_VALUES,
    1, 0, V(V_STATE, 1), 1, 0, V(V_SERVO, 1), Z(2), V(V_PREFERRED, 1), V(V_STRATUM, 1), V(V_PPB, 4),
    V(V_MAC, 6), Z(2), V(V_LEAD_MAC, 6), Z(2), V(V_LEAD_MAC, 6), Z(2),
    5, 0, 2, 0, 0x38, 0, V(V_PORT, 1), Z(3), V(V_PORT_B, 1), 4, 0, 0, 0x02, 0x14, Z(9), 1, 2, Z(17), V(V_MUTE, 1),
    23, 0, 0, 0, 0x64, 0x0c, 0, 0, 0, 0, 0x0c, 0, 0x8c, 0, 0x20, 0, 2, 0, 0, 0, 0x6c, 0x10, 0, 0,
    V(V_AWAY_A, 1), 11, 0, 1, 1, 2, 1, 0, 0, 0, 0, 4, 0, V(V_PORT, 1), 3, 0, 7, 0, V(V_AWAY_B, 1), 11, 0, 2, 1, 2, 1, 0, 0, 0, 0, 4, 0, V(V_PORT_B, 1),
    10, 0, 7, 0, 2, 0, 7, 0, 0xac, 0, 4, V(V_ID, 8), V(V_LEAD_ID, 8), V(V_LEAD_ID, 8), 8, 0, 1, 0, 2, 0, 1, 0, 3, 0 };

static struct repeats {                  /* on each network */
    uint32_t next_beat, next_record, asked;      /* dates; records asked for, a bit each */
    uint16_t number[2];                  /* of the last packet: record, heartbeat */
    uint8_t turn;                        /* record to repeat next */
} repeats[NET_PORTS];
static uint8_t flows[2 * 4 * RX_FLOWS];  /* delays, then late packets, 32 bits each as they go into the heartbeat */
static uint8_t rx_seen;                  /* rx_changes when last reported */
static address_t of_b;                   /* what went with the address of B when it was last used: a cable that is pulled changes no record */

/* Writes the values of now to `d`, V_ALL bytes; the peaks only for the heartbeat, a read of them by others would take them away. */
static void values(uint8_t *d, int beat, uint32_t ms)
{
    /* In the order of the V_ above. */
    static const uint8_t now[] = {
        STENCIL_BYTES(6), STENCIL_BYTES(8), STENCIL_BYTES(6), STENCIL_BYTES(3), 2, 0xff, 0xfe, STENCIL_BYTES(3), STENCIL_BYTES(4), STENCIL_BYTES(4), STENCIL_BYTES(4),
        STENCIL_NUMBER(2), STENCIL_NUMBER(4), STENCIL_NUMBER(4), STENCIL_NUMBER(4), STENCIL_NUMBER(4), STENCIL_NUMBER(2), STENCIL_NUMBER(1), STENCIL_NUMBER(1), STENCIL_NUMBER(1),
        STENCIL_NUMBER(1), STENCIL_NUMBER(1), STENCIL_NUMBER(1), 0
    };
    static const uint8_t second[] = { STENCIL_NUMBER(1), STENCIL_BYTES(6), STENCIL_BYTES(4), STENCIL_BYTES(4), STENCIL_BYTES(4), STENCIL_NUMBER(1), STENCIL_NUMBER(1), STENCIL_NUMBER(1), STENCIL_NUMBER(1),
                                      STENCIL_NUMBER(2), STENCIL_NUMBER(2), STENCIL_NUMBER(4), STENCIL_NUMBER(4), 0 };
    enum { NO_LINK = 2, DISABLED = 3 };
    msg_t *const m = &msg;
    address_t a;
    unsigned here = net.port;
    uint32_t damaged = aud_read(AUD_OFF);
    if (side_used(SIDE_B)) { net_use(SIDE_B); address_now(&of_b); }
    net_use(SIDE_A);
    address_now(&a);
    m->p = d; m->n = 0;
    stencil_put(now, dev.mac, dev.id, clk.leader, clk.leader, clk.leader + 3, &net.ip, &a.router, &a.mask,
                ++repeats[here].number[beat], rate_diff(4 * clk.trim), txflow_bytes(SIDE_A), rx_bytes(SIDE_A), dev.rate->hz,
                clk.locked ? 0x0303 : clk.role == CLOCK_SEARCH ? 0x0201 : 0x0202, !clk.locked, clock_state(SIDE_A), clk.role == CLOCK_LEADER ? PTP1_STRATUM : 0xff,
                dev.preferred, a.by >= ADDRESS_FIXED ? 3 : 1, info_cleared);
    msg_bytes(m, &ident, sizeof ident);
    net_use(SIDE_B);
    stencil_put(second, of_b.by == ADDRESS_FIXED ? 3 : of_b.by, net.mac, &side_told, &of_b.router, &of_b.mask, side_used(SIDE_A) ? 0 : NO_LINK, side_used(SIDE_B) ? 0 : NO_LINK, side_used(SIDE_B) ? clock_state(SIDE_B) : DISABLED,
                side_used(SIDE_B) ? 100 : 0, damaged, damaged >> 16, txflow_bytes(SIDE_B), rx_bytes(SIDE_B));
    net_use(here);
    for (unsigned ch = 0; beat && ch < TX_CHANNELS + RX_CHANNELS; ch++) {
        unsigned db = peaks_db(ch < TX_CHANNELS ? ch : ch - TX_CHANNELS + SG_NPRE, ms);     /* outputs: from SG_NPRE on, whatever inputs there are */
        msg_put(m, db == PEAKS_NONE ? 253 : 2 * db, 1);  /* half dB below full scale; 0: a clip */
    }
}

/* Takes the delays and late packets from the gateware, which begins them anew. The one reader for the heartbeats of both networks, each of which leaves every BEAT_MS: the second one repeats what
 * the first one said. */
static void flows_take(uint32_t ms)
{
    static uint32_t next;
    if ((int32_t)(ms - next) < 0) return;
    next = ms + BEAT_MS * 9 / 10;
    for (unsigned f = 0; f < RX_FLOWS; f++) {
        aud_write(AUD_LOOK, f | AUD_LOOK_DELAY);
        uint32_t v = aud_read(AUD_SEC);
        uint8_t *d = flows + 4 * f;
        d[3] = (uint8_t)(v >> 16);
        d += 4 * RX_FLOWS;
        v = rd32(d) + (v & 0xffff);
        for (unsigned i = 4; i--; v >>= 8) d[i] = (uint8_t)v;
    }
}

/* Sends one packet: header, then `content`. */
static void send(uint32_t group, unsigned port, unsigned start, uint32_t type, const uint8_t *content, uint32_t ms)
{
    /* Kind, length, number, process 0, who, the name of the protocol in the packets of every maker, type. */
    static const uint8_t head[] = { STENCIL_NUMBER(2), STENCIL_ZEROS(2), STENCIL_BYTES(2), STENCIL_ZEROS(2), STENCIL_BYTES(8), 8, 'A', 'u', 'd', 'i', 'n', 'a', 't', 'e',
                                    STENCIL_NUMBER(4), STENCIL_NUMBER(4), 0 };
    uint8_t v[V_ALL];
    msg_t *const m = &msg;
    values(v, port == PORT_HEARTBEAT, ms);
    msg_start(m);
    stencil_put(head, start, v + V_SEQ, dev.id, type, port == PORT_HEARTBEAT ? 0x10000000 : 0);
    stencil_put(content, v);
    if (port == PORT_HEARTBEAT) {
        if (side_told) { stencil_put(beat_port_b, v); msg_at16(m, TRAFFIC_LENGTH, 52); msg_at16(m, TRAFFIC_PORTS, 2); }
        stencil_put(beat_rest, v, flows, v, flows);
    }
    if ((uint8_t)type == RATE_STATE) for (unsigned i = 0; i < RATES; i++) msg_put(m, rates[i].hz, 4);
    msg_at16(m, 2, m->n);
    udp_group(group, port, PORT_INFO, m->n);
}

/* The records whose 16 bits at `at` are `v`, 0 what asks for it, 2 its number, as bits. */
static uint32_t which(unsigned at, unsigned v)
{
    const uint8_t *row = records;
    uint32_t found = 0;
    for (uint32_t bit = 1; row < records + sizeof records; bit <<= 1, row = stencil_end(row + 4)) if (rd16(row + at) == v) found |= bit;
    return found;
}

int info_request(const udp_in_t *in, uint32_t ms)
{
    unsigned len = in->len < 32 || rd16(in->data) != 0xffff ? 0 : rd16(in->data + 2), type;
    if (len < 32 || len > in->len || !(type = rd16(in->data + 26))) return 0;
    if (type == IDENTIFY) sg_identify(&dev, ms);
    info_order(type, in->data, len, ms);
    repeats[net.port].asked |= which(0, type);
    return 0;
}

void info_changed(unsigned type)
{
    uint32_t bits = which(2, type);
    repeats[SIDE_A].asked |= bits; repeats[SIDE_B].asked |= bits;
}

int info_tick(uint32_t ms)
{
    struct repeats *const r = &repeats[net.port];
    if ((int32_t)(ms - r->next_beat) >= 0) {
        r->next_beat = ms + BEAT_MS;
        flows_take(ms);
        send(GROUP_HEARTBEAT, PORT_HEARTBEAT, 0xfffe, 0x00080001, beat_start, ms);
        return 1;
    }
    if (rx_seen != rx_changes) { rx_seen = rx_changes; info_changed(0x0102); }
    unsigned i = 0;
    if (r->asked) while (!(r->asked >> i & 1)) i++;
    else if ((int32_t)(ms - r->next_record) >= 0) {
        r->next_record = ms + 250;
        i = r->turn = (uint8_t)(r->turn + 1) % REPEATED;
    } else return 0;
    r->asked &= ~(1u << i);
    const uint8_t *row = records;
    while (i--) row = stencil_end(row + 4);
    unsigned type = rd16(row + 2);
    send(GROUP_INFO, PORT_INFO_GROUP, 0xffff, 0x072a0000 | type, !side_told ? row + 4 : type == 0x11 ? interfaces : type == 0x20 ? clock_ports : row + 4, ms);
    return 1;
}
