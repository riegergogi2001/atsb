/* Copyright (c) 2026 S32 AoIP port contributors
 * Copyright (c) 2026 Norman Alié, Rieger Gergő and the OpenStagebox contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * The registers of the FPGA as the GD32 reaches them, over SPI (s32_hal.c, rtl/s32_spi.v, rtl/s32_regs.v). Names, numbers and meanings are those of the SD16, whose hal.h is included
 * below: here a register is its byte offset, read with hal_read() and written with hal_write(). What is another one on the S32 stands at the end.
 *
 * Not in this gateware, and never asked for here: R_CONSOLE, R_DBG, R_MCU_CTRL, R_MCU_CTRL_N, R_MB_CTL, R_DNA_LO, R_DNA_HI, AUD_AES_RATE. */
#ifndef S32_HAL_H
#define S32_HAL_H
#include <stdint.h>

#define REG(off) (off)
uint32_t s32_reg_read(unsigned off);
void s32_reg_write(unsigned off, uint32_t v);
/* A received frame, and the frame to send, in one transfer. */
void s32_frame_read(uint8_t *buf, unsigned len);
void s32_frame_write(const uint8_t *buf, unsigned len);

/* A read takes some 20 us. It gives the whole value of one instant: the gateware sees to it for registers that another clock changes (s32_regs.v), so there is nothing to repeat. */
#define hal_read(r)      s32_reg_read(r)
#define hal_write(r, v)  s32_reg_write(r, v)
#define hal_steady(r)    s32_reg_read(r)
#define hal_ms()         s32_millis()
/* Microseconds, for the one place where the network program counts them (rx_flow.c). */
#define hal_us()         s32_micros()
uint32_t s32_millis(void);
uint32_t s32_micros(void);
/* The received frame is copied before it is looked at. */
#define hal_frame()      ((const uint8_t *)s32_rx_frame)
#define hal_fetch(len)   s32_frame_read(s32_rx_frame, len)
#define FRAME_MAX        1514               /* longest frame of the receive queue, without the FCS */
extern uint8_t s32_rx_frame[];

#include "../../../../behringer-sd16/aoip/fw/hal.h"

/* ---- other than on the SD16 */
/* R_CLKCTL has two more bits: the resets of the converters and of the PHYs, both held after the configuration of the FPGA. Double speed is bit 2 as there. */
#define S32_CLK_WCLK  0x01u
#define S32_CLK_DBL   0x04u
#define S32_CLK_CONV  0x08u
#define S32_CLK_PHY   0x10u
/* R_LED only keeps what it is given, for the console: the LEDs hang on the GD32 (s32_led.c).
 * AUD_LEVEL: channels 0 to 31 are the inputs, 32 to 47 the outputs.
 * AUD(8) to AUD(31), read: 24 peaks of the 48, inputs first. Which 24: AUD_PEAK_SEL, this value beside bit 0. */
#define S32_PEAKS_HIGH 2u

#endif
