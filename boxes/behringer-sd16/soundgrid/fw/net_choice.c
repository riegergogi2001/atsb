/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The address that somebody has chosen. See net_choice.h. */
#include "net_choice.h"
#include "net.h"
#include "net_arp.h"
#include "net_linklocal.h"

#define TRIES     3                      /* questions whether another device has it, as in net_linklocal.c */
#define RETURN_S  60

static uint32_t c_switch;                /* what the switch says */
static uint32_t c_want, c_before;        /* the address chosen, and the one to go back to */
static uint8_t c_state, c_left;          /* questions left, then seconds until the return, 0: none */
static uint8_t c_bits, c_want_bits, c_before_bits;      /* 0: the 24 of the switch */

int choice_state(void) { return c_state; }
int choice_setup(void) { return c_switch != 0; }

uint32_t choice_mask(void)
{
    uint32_t m = ~(0xffffffffu >> (c_bits ? c_bits : 24));
    return swap16(m) << 16 | swap16(m >> 16);
}

void choice_switch(uint32_t ip)
{
    if (ip == c_switch) return;
    c_switch = ip; c_state = CHOICE_NONE; c_bits = 0;
    net_fix(ip);
}

void choice_set(uint32_t ip, unsigned bits)
{
    c_want = ip; c_want_bits = (uint8_t)bits; c_left = TRIES; c_state = CHOICE_TRY;
}

int choice_second(void)
{
    if (c_state == CHOICE_TRY) {
        if (c_want && c_left) { c_left--; arp_ask(0, c_want); return 1; }
        c_before = net.fixed; c_before_bits = c_bits;
        c_bits = c_want_bits; c_state = CHOICE_SET; c_left = c_want ? RETURN_S : 0;
        net_fix(c_want);
        if (c_want) linklocal_tried();
    } else if (c_state == CHOICE_SET && c_left && !--c_left) {
        c_bits = c_before_bits; c_state = CHOICE_BACK;
        net_fix(c_before);
    }
    return 0;
}

int choice_conflict(uint32_t sender, uint32_t asked)
{
    if (c_state != CHOICE_TRY || !c_want || (sender != c_want && (sender || asked != c_want))) return 0;
    c_state = CHOICE_TAKEN;
    return 1;
}

void choice_opened(void) { if (c_state == CHOICE_SET) c_left = 0; }
