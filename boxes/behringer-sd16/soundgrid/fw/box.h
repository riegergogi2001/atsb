/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* What differs between the boxes that this program is built for. They share the main board; the SD8 has one ADC and 8 preamps
 * (boxes/behringer-sd8/docs). The gateware is built for the same box: parameter CHAIN of rtl/top.v, 9 bits for each preamp.
 *
 * BOX_INPUTS is the last word on which preamps exist: no gain and no 48 V is taken for a channel above it, from LV1, the web page or JTAG.
 * SG_NPRE (sg.h) stays 16 for both: it is the numbering of the channels in the gateware and in the IONIC 16, whose inputs 9 to
 * 16 are silent on an SD8. */
#ifndef BOX_H
#define BOX_H

#ifdef BOX_SD8
#define BOX_INPUTS      8
#define BOX_NAME        "sd8"
#define BOX_HOST_NAME   0x382d4453       /* "SD-8", four characters as they lie in memory */
#else
#define BOX_INPUTS      16
#define BOX_NAME        "sd16"
#define BOX_HOST_NAME   0x36314453       /* "SD16" */
#endif
#define BOX_CHAIN       (9 * BOX_INPUTS) /* bits of the preamp chain */

#endif
