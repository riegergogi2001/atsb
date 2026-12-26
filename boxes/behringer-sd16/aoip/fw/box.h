/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* What differs between the boxes that this program is built for. The SD16 and the SD8 share the main board and the program of fw/Makefile (BOX=sd16 or sd8); the SD8 has one ADC and 8 preamps
 * (boxes/behringer-sd8/docs). The digital outputs 9 to 12 are not offered there: they would leave through the ULTRANET sockets, which nobody has measured on an SD8, so the gateware
 * leaves those balls alone. That gateware is built for the same box by ise/stage.py: parameter CHAIN of rtl/top.v, and AES_PINS_OFF.
 * The S32 has another FPGA and a processor of its own beside it: boxes/behringer-s32/s32flex-plus/aoip builds the files of this folder for it, with BOX_S32, and brings what touches its hardware.
 *
 * BOX_INPUTS is the last word on which preamps exist: no gain and no 48 V is taken for a channel above it. SG_NPRE and SG_NOUT (sg.h) are the numbering of the channels in the
 * gateware, 16 and 12 for both boxes of the one board. */
#ifndef BOX_H
#define BOX_H

/* BOX_PER_...: how many values a list of the web page has, as a character from '0' on (web_state.c): for each input, each output, each analogue output; BOX_DIGITAL: digital outputs. */
#ifdef BOX_SD8
#define BOX_INPUTS       8
#define BOX_OUTPUTS      8                   /* those with an XLR */
#define BOX_ANALOGUE     8
#define BOX_NAME         "SD8"               /* the model, and the first part of the name on the network */
#define BOX_HOST_NAME    'S', 'D', '8'       /* the same, as the bytes in a request of DHCP */
#define BOX_PER_INPUT    "8"
#define BOX_PER_OUTPUT   "8"
#define BOX_PER_ANALOGUE "8"
#define BOX_DIGITAL      "0"
#elif defined BOX_S32
#define BOX_INPUTS       32
#define BOX_OUTPUTS      16                  /* all of them analogue */
#define BOX_ANALOGUE     16
#define BOX_NAME         "S32"
#define BOX_HOST_NAME    'S', '3', '2'
#define BOX_PER_INPUT    "P"                 /* 32 */
#define BOX_PER_OUTPUT   "@"                 /* 16 */
#define BOX_PER_ANALOGUE "@"
#define BOX_DIGITAL      "0"
#define BOX_MUTE_ALL                         /* a button that silences the outputs while it is held: web_mute_all() (web_state.h) */
#else
#define BOX_INPUTS       16
#define BOX_OUTPUTS      12                  /* 1 to 8 analogue, 9 to 12 digital */
#define BOX_ANALOGUE     8
#define BOX_NAME         "SD16"
#define BOX_HOST_NAME    'S', 'D', '1', '6'
#define BOX_PER_INPUT    "@"                 /* 16 */
#define BOX_PER_OUTPUT   "<"                 /* 12 */
#define BOX_PER_ANALOGUE "8"
#define BOX_DIGITAL      "4"
#endif
#define BOX_NAME_LEN     (sizeof BOX_NAME - 1)

#endif
