/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Which port the registers of the reception speak of (R_PORT, hal.h). */
/* Included by the main file of a box, once, at the place where its functions stand: they are static, because as a file of its own this makes the program of the SD16 larger, which has some
 * 300 bytes left, and another one than that which ran on a box. */
#ifndef PORT_LOOK_H
#define PORT_LOOK_H

/* What the registers of the reception speak of: port A, but between a call for B and the next one for A. With no cable in B nothing is ever written here. */
static uint8_t port_reg;
static void look_at(unsigned side)
{
    uint8_t want = (uint8_t)(side | (side_b_used ? PORT_MDNS_B : 0));
    if (want != port_reg) hal_write(R_PORT, port_reg = want);
}

#endif
