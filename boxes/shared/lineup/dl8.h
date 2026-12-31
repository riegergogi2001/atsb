/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The Midas DL8: the main board of the SD8 revision B, or nearly, with stereo converters at the outputs. It exists with the Lattice FPGA only.
 * What each line means: docs/lineup.md. One value a line, no expressions: box.mk.txt and lineup.py read this file too. */
#define BOX_FOLDER         "midas-dl8"
#define BOX_NAME           "DL8"                           /* the model, and the first part of the name on the network */
#define BOX_SHORT_NAME     "dl8"
#define BOX_HOST_NAME      'D', 'L', '8'                   /* BOX_NAME, as the bytes in a request of DHCP (AoIP) */
#define BOX_HOST_FOUR      'D', 'L', '-', '8'              /* the same in four characters (SoundGrid) */
#define BOX_INPUTS         8                               /* each with a preamp */
#define BOX_OUTPUTS        8
#define BOX_ANALOGUE       8                               /* outputs with an XLR */
#define BOX_DIGITAL        0                               /* outputs behind them, as AES3 pairs */
#define BOX_PREAMPS        "chain"
#define BOX_CHAIN          72                              /* not known, as on the SD8: a word of another length is never latched, and gain and 48 V stay off then */
#define BOX_STEREO_LINES   4
#define BOX_STEREO_ORDER   "75643120"                      /* outputs from 0, line by line from the last one on, the right half before the left: J1 has 1 and 3, G1 2 and 4, H1 5 and 7, F1 6 and 8. Simulated from the original image, not measured: which output a slot has is assumed (../audio/stereo_out.v) */
#define BOX_BUS_VERSION    "80020002"                      /* register 0x10, by which the controller knows the gateware. An SD8 or SD16 has 80020000 */
#define BOX_PORT           "DL8 port: Rieger Gerg&#337;"   /* last line of the web page */
#define BOX_PAGE_AOIP      "behringer-sd8/aoip/web.txt"    /* the same channels as an SD8 */
#define BOX_PAGE_SOUNDGRID "behringer-sd8/soundgrid/web.txt"
