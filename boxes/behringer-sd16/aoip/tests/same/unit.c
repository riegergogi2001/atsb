/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The finished program of the unit on the computer: the processor (RV32IC with Zcb, Zcmp and Zmmul, as rtl/soc.v builds it) and the registers of
 * fw/hal.h, for compare.py, which plays the network and runs two programs side by side. Built as a library.
 *
 * Time is made of turns of the main loop, not of cycles: a run ends where the program reads R_STATUS right behind R_MS, which is the head of its
 * loop, and everything that it reads of the hardware stays the same until the caller changes it. So a program that is only faster or slower does the
 * same, and every difference is one in what it does. All that a program writes to a register, and every frame that it sends, is noted in
 * order. The cycles are counted beside that, after the states of base/sd16/rtl/cpu/rv32i.v. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { ROM = 0x9800, RAM = 0x2000, TX_AT = 0x1c00, QUEUE = 16, PORTS = 2, FRAME = 1536, NOTES = 1 << 20 };
/* Registers with a behaviour of their own, as their offset in fw/hal.h. */
enum { MS = 0x04, ST = 0x08, STATUS = 0x0c, RX = 0x10, RX_TS = 0x14, TX = 0x18, RX_CYC = 0x24, TX_TS = 0x28, TX_CYC = 0x2c, TRIM = 0x40,
       PORT = 0x4c, MB_CTL = 0x50, MCU_RUN = 0x58, PRE = 0x70, RXPHASE = 0x74, RXCHECK = 0x78, AUD = 0x80, AUD_LOOK = AUD + 4 * 5, AUD_SEC = AUD + 4 * 4, AUD_FROM_B = AUD + 4 * 6, AUD_PEAKS = AUD + 4 * 8, AUD_PEAK_SEL = AUD + 4 * 29 };

typedef struct {
    uint32_t x[32], pc;
    uint8_t rom[ROM], ram[RAM], page[ROM / 8];
    uint32_t reg[64];                    /* what a read of each register gives; compare.py sets them */
    uint32_t look[16], size[16], from_b[8], peak[28];        /* the audio block: a receive flow each, those of port B behind those of A, its samples; the senders on B; the peaks */
    uint32_t selected, high;             /* AUD_LOOK, with AUD_LOOK_DELAY; AUD_PEAK_SEL */
    struct queue { struct { uint8_t f[FRAME]; uint32_t len, ts, cyc; } q[QUEUE]; unsigned first, n; uint32_t phase, check; } port[PORTS];
    unsigned chosen;                     /* the port that the registers of the reception speak of: R_PORT */
    int busy, head;                      /* a frame is leaving; the head of the main loop has been read */
    uint32_t last;                       /* register read last */
    uint64_t cycles; int half;           /* the code behind the pc is in the processor already */
    uint8_t seen[ROM / 2];               /* codes that have been run */
    uint32_t deepest;                    /* lowest sp */
    char fault[80];
    uint8_t notes[NOTES]; unsigned notes_n;
} unit_t;

unit_t *unit_new(const uint8_t *rom, unsigned n, const uint8_t *page, unsigned page_n, unsigned junk)
{
    unit_t *u = calloc(1, sizeof *u);
    memcpy(u->rom, rom, n < ROM ? n : ROM); memcpy(u->page, page, page_n < sizeof u->page ? page_n : sizeof u->page);
    memset(u->ram, (int)junk, RAM);      /* whoever reads what nobody wrote finds something else in each of the two */
    u->deepest = ~0u;
    return u;
}
void unit_free(unit_t *u) { free(u); }
void unit_set(unit_t *u, unsigned what, uint32_t v)
{
    if (what == RXPHASE || what == RXCHECK) *(what == RXPHASE ? &u->port[0].phase : &u->port[0].check) = v;
    else if (what < 256) u->reg[what / 4] = v;
    else if (what < 0x200) u->look[what & 15] = v;
    else if (what < 0x300) u->size[what & 15] = v;
    else if (what < 0x400) u->peak[what - 0x300] = v;
    else if (what < 0x408) u->from_b[what & 7] = v;
    else u->port[1].check = v;
}
int unit_frame(unit_t *u, unsigned port, const uint8_t *f, unsigned len, uint32_t ts, uint32_t cyc)
{
    struct queue *q = &u->port[port];
    if (q->n == QUEUE || len > FRAME) return 0;
    unsigned i = (q->first + q->n++) % QUEUE;
    memcpy(q->q[i].f, f, len); q->q[i].len = len; q->q[i].ts = ts; q->q[i].cyc = cyc;
    return 1;
}
const uint8_t *unit_notes(unit_t *u) { return u->notes; }
const uint8_t *unit_seen(unit_t *u) { return u->seen; }
const char *unit_fault(unit_t *u) { return u->fault; }
uint64_t unit_cycles(unit_t *u) { return u->cycles; }
uint32_t unit_deepest(unit_t *u) { return 0x11c00 - u->deepest; }

static void fault(unit_t *u, const char *why) { if (!u->fault[0]) strncpy(u->fault, why, sizeof u->fault - 1); }
static void note(unit_t *u, const void *p, unsigned n)
{
    if (u->notes_n + n > NOTES) { fault(u, "too much written in one turn"); return; }
    memcpy(u->notes + u->notes_n, p, n); u->notes_n += n;
}

static uint32_t reg_read(unit_t *u, uint32_t at)
{
    const struct queue *q = &u->port[u->chosen];
    if (at == STATUS && u->last == MS) u->head = 1;
    u->last = at;
    switch (at) {
    case STATUS: return u->reg[STATUS / 4] | (u->port[0].n ? 0x200 : 0) | (u->port[1].n ? 0x400 : 0);
    case RXPHASE: return q->phase;
    case RXCHECK: return q->check;
    case AUD_FROM_B: return u->from_b[u->selected & 7];
    case ST: return u->reg[ST / 4]++;                    /* the loop that waits for a ramp must end */
    case RX: return q->n ? 1u << 31 | q->q[q->first].len : 0;
    case RX_TS: return q->q[q->first].ts;
    case RX_CYC: return q->q[q->first].cyc;
    case TX: return (uint32_t)u->busy;
    case AUD_SEC: return u->selected & 16 ? 0 : u->look[u->selected];        /* delay and late packets of a flow: as if none had come */
    case AUD_LOOK: return u->selected & 16 ? 0 : u->size[u->selected];
    }
    if (at >= AUD_PEAKS) return u->peak[((at - AUD_PEAKS) / 4 + (u->high ? 24 : 0)) % 28];
    return u->reg[at / 4];
}

static void reg_write(unit_t *u, uint32_t at, uint32_t v)
{
    uint32_t n[2] = { at, v };
    note(u, n, 8);
    switch (at) {
    case ST: u->reg[0x3c / 4] = v; return;
    case RX: { struct queue *q = &u->port[u->chosen]; if (q->n) { q->n--; q->first = (q->first + 1) % QUEUE; } return; }
    case PORT: u->chosen = v & 1; return;
    case RXPHASE: u->port[u->chosen].phase = v; return;
    case TX:
        v &= 0xffff;                     /* above it: the port */
        if (v > RAM - TX_AT) fault(u, "a frame that is too long");
        else note(u, u->ram + TX_AT, v);
        if (u->busy) fault(u, "a frame sent while another one leaves");
        u->busy = 1; u->reg[TX_TS / 4] = u->reg[ST / 4]; u->reg[TX_CYC / 4] = v & 255;
        return;
    case AUD_LOOK: u->selected = v & 31; return;
    case AUD_PEAK_SEL: u->high = v & 1; return;
    case PRE: if (v == 0x50524531) u->reg[PRE / 4] = 3; return;
    case TRIM: case MB_CTL: case MCU_RUN: u->reg[at / 4] = v; return;
    }
}

static uint32_t load(unit_t *u, uint32_t a, unsigned bytes)
{
    const uint8_t *p = 0;
    uint32_t v = 0;
    if (a & (bytes - 1)) { fault(u, "a load that is not aligned"); return 0; }
    if (a + bytes <= ROM) p = u->rom + a;
    else if (a - 0x10000 < RAM) p = u->ram + (a - 0x10000);
    else if (a - 0x80010000u < FRAME) p = u->port[u->chosen].q[u->port[u->chosen].first].f + (a - 0x80010000u);
    else if (a - 0x80040000u < ROM) { a = (a - 0x80040000u) / 4; return (uint32_t)(u->page[a / 2] >> (a & 1 ? 4 : 0) & 15) << 28; }
    else if (a >= 0xfffff800u && a < 0xfffff900u && bytes == 4) return reg_read(u, a & 255);
    else { fault(u, "a load from nowhere"); return 0; }
    for (unsigned i = bytes; i--; ) v = v << 8 | p[i];
    return v;
}

static void store(unit_t *u, uint32_t a, unsigned bytes, uint32_t v)
{
    if (a & (bytes - 1)) { fault(u, "a store that is not aligned"); return; }
    if (a - 0x10000 < RAM) {
        if (a - 0x10000 >= TX_AT && u->busy) { fault(u, "a write into the frame that leaves"); return; }
        for (unsigned i = 0; i < bytes; i++, v >>= 8) u->ram[a - 0x10000 + i] = (uint8_t)v;
    } else if (a >= 0xfffff800u && a < 0xfffff900u && bytes == 4) reg_write(u, a & 255, v);
    else if (a - 0x80030000u < 64 && bytes == 4) { uint32_t n[2] = { a, v }; note(u, n, 8); }
    else fault(u, "a store to nowhere");
}

static uint32_t bits(uint32_t v, unsigned hi, unsigned lo) { return v >> lo & ((2u << (hi - lo)) - 1); }
static int32_t sx(uint32_t v, unsigned n) { return (int32_t)(v << (32 - n)) >> (32 - n); }

static void alu(unit_t *u, unsigned rd, unsigned f, int alt, uint32_t a, uint32_t b)
{
    uint32_t v;
    switch (f) {
    case 0: v = alt ? a - b : a + b; break;
    case 1: v = a << (b & 31); break;
    case 2: v = (int32_t)a < (int32_t)b; break;
    case 3: v = a < b; break;
    case 4: v = a ^ b; break;
    case 5: v = alt ? (uint32_t)((int32_t)a >> (b & 31)) : a >> (b & 31); break;
    case 6: v = a | b; break;
    default: v = a & b; break;
    }
    u->x[rd] = v;
}
static void get(unit_t *u, unsigned rd, uint32_t a, unsigned f)
{
    uint32_t v = load(u, a, 1u << (f & 3));
    u->x[rd] = f == 0 ? (uint32_t)sx(v, 8) : f == 1 ? (uint32_t)sx(v, 16) : v;
    u->cycles += 2;
}
static void put(unit_t *u, uint32_t a, unsigned f, uint32_t v) { store(u, a, 1u << f, v); u->cycles += 2; }

/* The register list of a push or pop: ra, s0, s1, s2 and on, by its place. */
static unsigned listed(unsigned i) { return i == 0 ? 1 : i < 3 ? 7 + i : 15 + i; }

static uint32_t short_code(unit_t *u, uint32_t c, uint32_t pc)
{
    unsigned f = bits(c, 15, 13), rd = bits(c, 11, 7), r2 = bits(c, 6, 2), a = 8 + bits(c, 9, 7), b = 8 + bits(c, 4, 2);
    int32_t imm = sx(bits(c, 12, 12) << 5 | r2, 6);
    uint32_t next = pc + 2, *x = u->x;
    if (!c) { fault(u, "an unknown code"); return next; }
    switch ((c & 3) << 3 | f) {
    case 000: x[b] = x[2] + (bits(c, 10, 7) << 6 | bits(c, 12, 11) << 4 | bits(c, 5, 5) << 3 | bits(c, 6, 6) << 2); break;
    case 002: get(u, b, x[a] + (bits(c, 5, 5) << 6 | bits(c, 12, 10) << 3 | bits(c, 6, 6) << 2), 2); break;
    case 006: put(u, x[a] + (bits(c, 5, 5) << 6 | bits(c, 12, 10) << 3 | bits(c, 6, 6) << 2), 2, x[b]); break;
    case 004: {
        unsigned byte = bits(c, 5, 5) << 1 | bits(c, 6, 6), half = bits(c, 5, 5) << 1;
        switch (bits(c, 12, 10)) {
        case 0: get(u, b, x[a] + byte, 4); break;
        case 1: get(u, b, x[a] + half, bits(c, 6, 6) ? 1 : 5); break;
        case 2: put(u, x[a] + byte, 0, x[b]); break;
        case 3: put(u, x[a] + half, 1, x[b]); break;
        default: fault(u, "an unknown code");
        }
        break; }
    case 010: x[rd] += (uint32_t)imm; break;
    case 011: x[1] = pc + 2; /* fall through */
    case 015: next = pc + (uint32_t)sx(bits(c, 12, 12) << 11 | bits(c, 8, 8) << 10 | bits(c, 10, 9) << 8 | bits(c, 6, 6) << 7 | bits(c, 7, 7) << 6 | bits(c, 2, 2) << 5 |
                             bits(c, 11, 11) << 4 | bits(c, 5, 3) << 1, 12); break;
    case 012: x[rd] = (uint32_t)imm; break;
    case 013: if (rd == 2) x[2] += (uint32_t)sx(bits(c, 12, 12) << 9 | bits(c, 4, 3) << 7 | bits(c, 5, 5) << 6 | bits(c, 2, 2) << 5 | bits(c, 6, 6) << 4, 10);
              else x[rd] = (uint32_t)imm << 12;
              break;
    case 014: switch (bits(c, 11, 10)) {
        case 0: x[a] >>= r2; break;
        case 1: x[a] = (uint32_t)((int32_t)x[a] >> r2); break;
        case 2: x[a] &= (uint32_t)imm; break;
        default: switch (bits(c, 12, 12) << 2 | bits(c, 6, 5)) {
            case 0: x[a] -= x[b]; break;
            case 1: x[a] ^= x[b]; break;
            case 2: x[a] |= x[b]; break;
            case 3: x[a] &= x[b]; break;
            case 6: x[a] *= x[b]; u->cycles += 34; break;
            case 7: if (b == 8) x[a] &= 255; else if (b == 13) x[a] = ~x[a]; else fault(u, "an unknown code"); break;
            default: fault(u, "an unknown code");
        } } break;
    case 016: case 017:
        if (!x[a] == (f == 6)) next = pc + (uint32_t)sx(bits(c, 12, 12) << 8 | bits(c, 6, 5) << 6 | bits(c, 2, 2) << 5 | bits(c, 11, 10) << 3 | bits(c, 4, 3) << 1, 9);
        break;
    case 020: x[rd] <<= r2; break;
    case 022: get(u, rd, x[2] + (bits(c, 3, 2) << 6 | bits(c, 12, 12) << 5 | bits(c, 6, 4) << 2), 2); break;
    case 026: put(u, x[2] + (bits(c, 8, 7) << 6 | bits(c, 12, 9) << 2), 2, x[r2]); break;
    case 024:
        if (!rd) { fault(u, "an unknown code"); break; }
        if (r2) x[rd] = bits(c, 12, 12) ? x[rd] + x[r2] : x[r2];
        else { next = x[rd]; if (bits(c, 12, 12)) x[1] = pc + 2; }
        break;
    case 025: {                                          /* Zcmp */
        unsigned list = bits(c, 7, 4), n = list == 15 ? 13 : list - 3, kind = bits(c, 12, 8);
        uint32_t adj = ((list == 15 ? 4 : list >> 2) + bits(c, 3, 2)) * 16;
        u->cycles++;
        if (bits(c, 12, 10) == 3 && c & 32) {
            unsigned s1 = bits(c, 9, 7), s2 = bits(c, 4, 2);
            s1 += s1 < 2 ? 8 : 16; s2 += s2 < 2 ? 8 : 16;
            if (c & 64) { x[10] = x[s1]; x[11] = x[s2]; } else { x[s1] = x[10]; x[s2] = x[11]; }
            break;
        }
        if (list < 4) { fault(u, "an unknown code"); break; }
        u->cycles++;
        if (kind == 24) { for (unsigned i = 0; i < n; i++) put(u, x[2] - 4 * (n - i), 2, x[listed(i)]); x[2] -= adj; break; }
        if (kind != 26 && kind != 28 && kind != 30) { fault(u, "an unknown code"); break; }
        for (unsigned i = 0; i < n; i++) get(u, listed(i), x[2] + adj - 4 * (n - i), 2);
        x[2] += adj;
        if (kind == 28) x[10] = 0;
        if (kind != 26) next = x[1];
        break; }
    default: fault(u, "an unknown code");
    }
    return next;
}

static uint32_t long_code(unit_t *u, uint32_t i, uint32_t pc)
{
    unsigned rd = bits(i, 11, 7), f = bits(i, 14, 12);
    uint32_t *x = u->x, a = x[bits(i, 19, 15)], b = x[bits(i, 24, 20)], next = pc + 4;
    int32_t imm = (int32_t)i >> 20;
    switch (i & 127) {
    case 0x37: x[rd] = i & ~0xfffu; break;
    case 0x17: x[rd] = pc + (i & ~0xfffu); break;
    case 0x6f: x[rd] = next; next = pc + (uint32_t)sx(bits(i, 31, 31) << 20 | bits(i, 19, 12) << 12 | bits(i, 20, 20) << 11 | bits(i, 30, 21) << 1, 21); break;
    case 0x67: x[rd] = next; next = (a + (uint32_t)imm) & ~1u; break;
    case 0x63: {
        int take = (f & 6) == 0 ? a == b : (f & 6) == 4 ? (int32_t)a < (int32_t)b : a < b;
        if (take != (int)(f & 1)) next = pc + (uint32_t)sx(bits(i, 31, 31) << 12 | bits(i, 7, 7) << 11 | bits(i, 30, 25) << 5 | bits(i, 11, 8) << 1, 13);
        break; }
    case 0x03: get(u, rd, a + (uint32_t)imm, f); break;
    case 0x23: put(u, a + (uint32_t)sx(bits(i, 31, 25) << 5 | rd, 12), f, b); break;
    case 0x13: alu(u, rd, f, f == 5 && i >> 30 & 1, a, (uint32_t)imm); break;
    case 0x33:
        if (i >> 25 != 1) { alu(u, rd, f, i >> 30 & 1, a, b); break; }
        u->cycles += 34;
        x[rd] = f == 0 ? a * b : (uint32_t)((f == 3 ? (uint64_t)a * b : f == 1 ? (uint64_t)((int64_t)(int32_t)a * (int32_t)b) : (uint64_t)((int64_t)(int32_t)a * b)) >> 32);
        if (f > 3) fault(u, "a division");
        break;
    default: fault(u, "an unknown code");
    }
    return next;
}

/* Runs to the head of the main loop, `most` instructions at most. Returns how much has been noted. `is_out`: the frame that was leaving is out. */
unsigned unit_turn(unit_t *u, unsigned most, int is_out)
{
    u->notes_n = 0; u->cycles = 0; u->head = 0;
    if (is_out) u->busy = 0;
    while (!u->fault[0] && !u->head) {
        uint32_t pc = u->pc, c;
        if (pc + 4 > ROM || pc & 1) { fault(u, "the program has left its memory"); break; }
        c = u->rom[pc] | (uint32_t)u->rom[pc + 1] << 8 | (uint32_t)u->rom[pc + 2] << 16 | (uint32_t)u->rom[pc + 3] << 24;
        if (!most--) { fault(u, "a turn without an end"); break; }
        u->seen[pc / 2] = 1;
        int is_long = (c & 3) == 3, have = (pc & 2) && u->half;
        u->cycles += have ? (is_long ? 4 : 2) : (pc & 2) ? (is_long ? 7 : 5) : 4;
        u->half = 1;
        u->pc = is_long ? long_code(u, c, pc) : short_code(u, c & 0xffff, pc);
        if (u->pc != pc + (is_long ? 4 : 2)) u->half = 0;
        u->x[0] = 0;
        if (u->x[2] - 0x10000 < RAM && u->x[2] < u->deepest) u->deepest = u->x[2];
    }
    return u->notes_n;
}
