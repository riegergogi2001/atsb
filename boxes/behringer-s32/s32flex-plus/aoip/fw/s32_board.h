/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * S32 GD32F303 board functions (from hardware facts in s32flex-plus and
 * OpenAudioFPGA, no GPL code): clocks, SPI1, SysTick, GPIO safe states,
 * preamp chains, converters, output mute, LEDs, console, UID MAC. */
#ifndef S32_BOARD_H
#define S32_BOARD_H

#include <stdint.h>

/* Clocks of the processor, pins, and what must be safe before anything else: outputs muted, relays at the lowest step, 48 V off. */
void s32_board_init(void);
/* Why the processor started: 0x04 the reset pin, 0x08 power, 0x10 its own program (the bootloader), 0x20 and 0x40 a watchdog, which only the SoundGrid program uses, 0x80 low power. Several at once are
 * right. */
unsigned s32_board_reset_cause(void);
/* Leaves word for the loader (../../mcu/s32-loader) in a register that a reset does not clear: start AoIP again, whatever the button says. It is taken once. Alone in the box nobody reads
 * it. */
void s32_board_start_again_note(void);
/* Has the FPGA load itself from its flash, and opens SPI to it. 0: it did not start. */
int s32_board_fpga_load(void);
void s32_board_systick_init(void);
/* Waits without looking after anything. s32_wait_ms() (s32_clocks.h) keeps the USB console alive. */
void s32_board_delay_ms(uint32_t ms);
/* Milliseconds and microseconds since s32_board_systick_init(). */
uint32_t s32_millis(void);
uint32_t s32_micros(void);

/* The number of the chip, words 0 to 2, and our Ethernet address made of it (s32_mac.h). */
uint32_t s32_board_uid_word(unsigned i);
void s32_board_uid_mac(uint8_t mac[6]);

/* Gain step and 48 V of all inputs (s32_preamp.h), at once. */
void s32_board_preamp_write(const uint8_t settings[32]);
/* The lowest step and 48 V off, everywhere. */
void s32_board_preamp_safe(void);
/* Sets up the converters (s32_conv.h). Only with their reset released. */
void s32_board_converters_init(int dbl);

/* The levels at the 16 pins of a port, 0 to 3: A to D. Only read: no pin changes by it. A pin in analogue mode (PD3 to PD7) always reads 0. */
uint32_t s32_board_pins(unsigned port);

/* Soft mute and relay of the analogue outputs, in the order that does not click. Waits 20 ms when it changes. */
void s32_board_outputs_mute(int mute);
/* The same at once, for a crash (s32_fault.c): no wait between the two. */
void s32_board_outputs_cut(void);
/* The button MUTE ALL is pressed now, PB11 is low: s32_front.h. */
int s32_board_mute_all(void);
/* The LEDs of the ports, a bit each: s32_led_pins() (s32_led.h). */
void s32_board_leds(uint8_t mask);

/* The console on USART1 and USB. getc: -1 if nothing has come. */
void s32_console_putc(char c);
int s32_console_getc(void);

/* USB CDC diagnostic console (s32_usb.c). */
void s32_usb_init(void);
void s32_usb_poll(void);
void s32_usb_putc(uint8_t c);
int s32_usb_getc(void);

#endif
