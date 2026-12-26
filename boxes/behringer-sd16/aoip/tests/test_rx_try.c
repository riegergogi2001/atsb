/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* From network A alone to both (docs/redundancy.md, section 6): the second flow that is asked for beside the one that plays, whatever its sender makes of it. What plays has no hole in any
 * of these scenes, and no flow is left behind. The senders and the audio block are those of rx_world.c. */
#include "msg.h"
#include "net.h"
#include "platform.h"
#include "rx_parts.h"
#include "rx_world.h"
#include "side.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

/* Lets time pass in which every output that plays gets its packets, and none of another channel. */
static void unbroken(uint32_t ms) { world.gap = 0; world_run(ms); assert(world.gap <= 3 && !world.wrong); }

static int plays(unsigned out, const unit_t *u, unsigned channel)
{
    const unit_t *who = 0;
    return rx_out[out].state == RX_RUN && world_plays(out, &who) == channel && who == u;
}

/* Output 1 plays from A alone, because B had no cable when it was patched. Then B has one. */
static unit_t *from_a_alone(unsigned seed)
{
    world_reset(seed);
    unit_t *a = world_unit_two(0, "Mixer", 1);
    world_patch(0, "01", "Mixer"); world_run(1500);
    assert(plays(0, a, 1) && !a->asked_two);
    world_cable(SIDE_B, 1);
    return a;
}

/* Until the sender has given the flow for the next try, 100 s at most. */
static void until_try(unit_t *a)
{
    unsigned two = a->asked_two;
    for (unsigned ms = 0; a->asked_two == two; ms++) { assert(ms < 100000); unbroken(1); }
    unbroken(5);
}

/* One copy of the second flow is there before the other. It is waited for, and nothing is asked for twice. */
static void one_copy_first(void)
{
    for (unsigned side = 0; side < NET_PORTS; side++) for (uint32_t late = 100; late <= 2700; late += 200) {
        unit_t *a = from_a_alone(1 + late % 7);
        a->late_on[side] = late; world_looks_behind = 0;
        until_try(a); unbroken(late + 600);
        assert(world_looks_behind == 2);                 /* right behind a packet of the old flow, and the time in which that is copied (rx_flow.c, take_over()) */
        assert(plays(0, a, 1) && rx_ways(0) == 3 && a->asked_two == 1);
        unbroken(3000);
        assert(world_flows(a) == 1 && a->stopped == 1);
    }
}

/* Every output of the box plays one of the four channels of the flow from A alone. All of them go over, and none misses a packet: with a slow bus some behind each packet (AT_ONCE in rx_flow.c). */
static void many_outputs(void)
{
    char channel[3];
    world_reset(5);
    unit_t *a = world_unit_two(0, "Mixer", 1);
    for (unsigned o = 0; o < RX_CHANNELS; o++) { channel_name(1 + o % 4, channel); world_patch(o, channel, "Mixer"); }
    world_run(1500);
    world_cable(SIDE_B, 1);
    until_try(a); unbroken(600);
    for (unsigned o = 0; o < RX_CHANNELS; o++) assert(plays(o, a, 1 + o % 4) && rx_ways(o) == 3);
    unbroken(3000);
    assert(world_flows(a) == 1);
}

/* A flow that has played from A alone for 24.8 days when the cable of B comes. The world has no time for that, so the date of its next step is set back. */
static void after_weeks(void)
{
    world_reset(3);
    unit_t *a = world_unit_two(0, "Mixer", 1);
    world_patch(0, "01", "Mixer"); world_run(1500);
    rx_flow[rx_out[0].flow].again = world.ms - 0x7fffff00u;
    unbroken(1000); world_cable(SIDE_B, 1); unbroken(3000);
    assert(plays(0, a, 1) && rx_ways(0) == 3 && world_flows(a) == 1);
}

/* The number of receive flows that a controller is told of. */
static unsigned listed(void)
{
    const uint8_t req[16] = { 0x28, 0x09, 0, 16, 0, 1, 0x32, 0, 0, 0, 0, 1, 0, 1, 0, 0 };
    const uint8_t *a; unsigned n;
    assert(world_arc(req, 16, &a, &n) == MSG_OK);
    return a[11];
}

/* The second flow comes over A alone, brings nothing, is refused, or gets no answer. It ends by itself, is asked for with two targets only, and a minute after its end again. */
static void not_both(void)
{
    for (unsigned what = 0; what < 4; what++) {
        unit_t *a = from_a_alone(4 + what);
        if (what == 0) a->only_side = 1;
        if (what == 1) a->no_audio_two = 1;
        if (what == 2) a->refuse_two = 0x0315;
        if (what == 3) a->silent_two = 1;
        until_try(a);
        unsigned asked = a->asked, two = a->asked_two; uint32_t since = world.ms;
        for (unsigned s = 0; s < 10; s++) { unbroken(1000); assert(listed() == 1); }     /* no controller sees a flow that may never get an output */
        assert(plays(0, a, 1) && rx_ways(0) == 1 && world_flows(a) == 1 && a->asked - asked == a->asked_two - two);
        two = a->asked_two;
        until_try(a);
        assert(a->asked_two == two + 1 && world.ms - since > (what == 2 ? 59000u : 62000u) && world.ms - since < 69000);
    }
}

/* While the second flow waits for its copy on B: the output is taken off; it gets another channel of the same sender, whose new flow may lie in the place of the old one; or another output is
 * patched to the same sender. The second flow never takes an output that is not its own, no output joins it, and it is not left behind. */
static void patched_meanwhile(void)
{
    for (unsigned what = 0; what < 3; what++) for (uint32_t wait = 0; wait <= 400; wait += 100) {
        unit_t *a = from_a_alone(8 + what);
        a->late_on[SIDE_B] = 2000;
        until_try(a);
        unsigned beside = rx_out[0].flow == 0;           /* the place of the second flow: the next free one */
        assert(rx_flow[beside].instead);
        if (what < 2) world_patch(0, 0, 0);
        world_run(wait);
        a->late_on[SIDE_B] = 2000;
        if (what) world_patch(what - 1, what == 1 ? "07" : "02", "Mixer");
        for (unsigned ms = 0; ms < 1000; ms++) { world_run(1); assert(what != 2 || rx_out[1].state != RX_ASK || rx_out[1].flow != beside); }
        world_run(20000);
        assert(!world.wrong && world_flows(a) == what && !(rx_flow[beside].state && rx_flow[beside].instead));
        if (what == 1) assert(plays(0, a, 7) && rx_ways(0) == 3);
        if (what == 2) assert(plays(0, a, 1) && plays(1, a, 2) && rx_ways(0) == 3 && rx_ways(1) == 3);
    }
}

/* Eight flows from A alone, one for each output, so there is no place for a second one: all play on. With one output less all of them get both networks, one after the other. */
static void all_taken(void)
{
    char name[3] = "00";
    world_reset(12);
    unit_t *a = world_unit_two(0, "Mixer", 1);
    a->nchan = 1;
    for (unsigned i = 0; i < RX_FLOWS; i++) { name[1] = (char)('1' + i); world_patch(i, name, "Mixer"); }
    world_run(4000); world_cable(SIDE_B, 1); unbroken(200000);
    assert(world_flows(a) == RX_FLOWS && !a->asked_two);
    world_patch(0, 0, 0); unbroken(600000);
    for (unsigned i = 1; i < RX_FLOWS; i++) assert(plays(i, a, 1 + i) && rx_ways(i) == 3);
    assert(world_flows(a) == RX_FLOWS - 1);
}

int main(void)
{
    one_copy_first(); many_outputs(); after_weeks(); not_both(); patched_meanwhile(); all_taken();
    puts("rx, second flow: takes over without a hole when both copies are there, and leaves what plays alone when not");
    return 0;
}
