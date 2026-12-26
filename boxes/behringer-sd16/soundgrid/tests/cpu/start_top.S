/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The start of fw/start.S, then nothing up to the last 2 KB of the program memory: everything else lies there. */
#include "start.S"
    .section .init
    .org 0x6800
