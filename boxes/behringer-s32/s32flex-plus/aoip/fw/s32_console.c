/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * See s32_console.h. */
#include "s32_console.h"
#include "clock.h"
#include "hal.h"
#include "net.h"
#include "s32_board.h"
#include "s32_fault.h"
#include "side.h"
#include "util.h"
#include "web_state.h"

static void value(const char *name, uint32_t v, int digits) { con_puts(name); con_hex(v, digits); }

static void state(int mode)
{
    uint32_t links = s32_reg_read(R_STATUS), frames = s32_reg_read(R_COUNTERS);
    value("aoip link=", links & 1, 1);
    value(" locked=", clk.locked, 1);
    value(" mode=", (uint32_t)mode, 2);
    value(" ip=", net.ip, 8);
    value(" rx=", frames & 0xffff, 4);
    value(" lost=", frames >> 16, 4);
    value(" linkb=", links >> 1 & 1, 1);
    value(" b=", side_state(SIDE_B), 1);         /* enum side_state: 0 no cable, 1 looks, 2 used, 3 another time, 4 the same network as A */
    value(" ipb=", net.ips[SIDE_B], 8);
    value(" reset=", s32_board_reset_cause(), 2);
    value(" faults=", s32_faults(), 2);          /* crashes that have started it again */
    value(" muteall=", (uint32_t)web_mute_all(), 1);
    value(" ms=", s32_millis(), 8);              /* since the start: smaller than before means a restart */
    con_putc('\n');
}

static void registers(void)
{
    static const struct { const char *name; uint8_t at, digits; } rows[] = {
        { "aoip2 clkctl=", R_CLKCTL, 4 }, { " pre=", R_PRE, 4 }, { " status=", R_STATUS, 8 }, { " st=", R_ST, 8 }, { " pll=", R_PLL, 8 }, { " rate=", R_RATE, 8 },
        { " mac=", R_MAC_LO, 8 }, { ":", R_MAC_HI, 4 }, { " trim=", R_TRIM, 8 }, { " rxph=", R_RXPHASE, 4 }, { " led=", R_LED, 4 }, { " ms=", R_MS, 8 }
    };
    for (unsigned i = 0; i < sizeof rows / sizeof *rows; i++) value(rows[i].name, s32_reg_read(rows[i].at), rows[i].digits);
    con_putc('\n');
}

static void pins(void)
{
    static uint16_t last[4];
    uint16_t now[4];
    con_puts("pins");
    for (unsigned i = 0; i < 4; i++) { now[i] = (uint16_t)s32_board_pins(i); con_putc(' '); con_putc((char)('A' + i)); value("=", now[i], 4); }
    con_puts(" changed");
    for (unsigned i = 0; i < 4; i++) { con_putc(' '); con_putc((char)('A' + i)); value("=", now[i] ^ last[i], 4); last[i] = now[i]; }
    con_putc('\n');
}

void s32_console_poll(int mode)
{
    int c = s32_console_getc();
    if (c == 'd') registers();
    if (c == 's') state(mode);
    if (c == 'g') pins();
}
