/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* fw/preamp.c with the gain and the silence around 48 V of the sd16 target (sg_gain.c, sg_mute.c): the message that the original controller
 * gets, read as it reads it, and the digital level of an input while its 48 V changes. */
#include "sg.h"
#include "sg_gain.h"
#include "sg_mute.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

/* The numbers of the box, said a second time: a wrong one in fw/box.h must not go unseen. */
#ifdef BOX_SD8
enum { INPUTS = 8 };
#elif defined BOX_S32
enum { INPUTS = 32 };
#else
enum { INPUTS = 16 };
#endif
_Static_assert(BOX_INPUTS == INPUTS && TX_CHANNELS == INPUTS && RX_CHANNELS == (INPUTS == 8 ? 8 : INPUTS == 32 ? 16 : 12), "fw/box.h");
enum { LAST = INPUTS - 1, SAFE = INPUTS == 32 ? 16 : INPUTS, OUT_8 = (INPUTS == 32 ? 32 : 16) + 7 };      /* SAFE: from here on the lowest step at the start; OUT_8: the channel of output 8 */

static unsigned level[40], changed;
static int taken = 1;                                    /* the controller has read the last message */
void con_putc(char c) { (void)c; }
void sg_level(unsigned ch, unsigned to) { level[ch] = to; }
void sg_preamp_changed(void) { changed++; }
int sg_preamp_taken(void) { return taken; }

/* One byte per input, or fails: type 1, length 15, the check word, no 'A' or 'G' in front, nothing behind the last one. */
static void message(uint8_t v[INPUTS])
{
    uint32_t w[15];
    sg_preamp_msg(w);
    uint32_t c = (w[1] ^ w[1] >> 16) & 0xffff;
    for (int i = 2; i < 15; i++) c = (c - (w[i] ^ w[i] >> 16)) & 0xffff;
    assert((w[0] & 0xffff) == 0x0f01 && w[0] >> 16 == (~c & 0xffff) && w[1] == 0x57534720);
    for (int i = 0; i < 52; i++) {
        uint8_t b = (uint8_t)(w[2 + i / 4] >> 8 * (i % 4));
        if (i < INPUTS) v[i] = b; else assert(!b);
    }
}

int main(void)
{
    uint8_t v[INPUTS];
    uint32_t ms = 0xfffffe00u;                           /* wraps on the way */
    memset(level, 0xff, sizeof level);
    message(v);
    for (int i = 0; i < INPUTS; i++) assert(v[i] == (i < SAFE));  /* 0 dB, or the lowest step, 48 V off after a start */
    for (int i = 0; i < INPUTS; i++) assert(sg_gain_asked((unsigned)i) == (i < SAFE ? 6u : 0u));
    assert(!sg_phantom() && !changed && !sg_out_low());

    sg_gain_want(0, 2 * (42 + 3)); sg_gain_want(LAST, 0);
    for (int i = 0; i < 400; i++) { sg_mute_tick(ms); sg_gain_tick(ms++); }
    message(v);
    assert(v[0] == 17 && v[LAST] == 0 && v[6] == 1);       /* 40 dB of relays and 2 of trim; -2.5 dB */
    assert(level[0] == 10313 && level[LAST] == 7734);

    unsigned before = changed;
    sg_phantom_set(0, 1);
    assert(changed == before + 1 && sg_phantom() == 1);
    message(v);
    assert(v[0] == (0x80 | 17) && v[1] == 1);
    taken = 0;                                           /* read late: silent until then, and the second counts from there */
    for (int i = 0; i < 5000; i++) { sg_mute_tick(ms); sg_gain_tick(ms++); assert(level[0] == 0 && level[1] != 0); }
    taken = 1;
    for (int i = 0; i < 1000; i++) { sg_mute_tick(ms); sg_gain_tick(ms++); assert(level[0] == 0 && level[1] != 0); }
    sg_mute_tick(ms); assert(level[0] == 10313);
    sg_phantom_set(LAST, 1); sg_phantom_set(0, 0);
    message(v);
    assert(v[0] == 17 && v[LAST] == 0x80 && sg_phantom() == 1u << LAST);
    sg_mute_tick(++ms); assert(!level[0] && !level[LAST]);

    /* An input that the box does not have: nothing is asked for, and message() finds zeros there. */
    for (unsigned ch = INPUTS; ch < 16; ch++) {
        before = changed;
        sg_phantom_set(ch, 1); sg_gain_want(ch, 60);
        assert(changed == before && sg_phantom() == 1u << LAST);
        for (int i = 0; i < 400; i++) sg_gain_tick(ms++);
        message(v);
        assert(changed == before);
    }

    sg_out_full(7, 0); assert(level[OUT_8] == 4096 && sg_out_low() == 0x80);
    sg_out_full(7, 1); assert(level[OUT_8] == 8192 && !sg_out_low());
    puts("preamp: message, 48 V and output levels right, inputs silent for 1 s around 48 V");
    return 0;
}
