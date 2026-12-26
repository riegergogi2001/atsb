/* Copyright (c) 2026 S32 AoIP port contributors
 * Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Included before every file (Makefile, -include), in place of the one of the SD16 (boxes/behringer-sd16/aoip/fw/shadow.h, which says why): the headers that must be ours come first,
 * with the same guards, so a neighbour that a shared file finds by itself is empty then. */
#if !defined SHADOW_H && !defined __ASSEMBLER__
#define SHADOW_H
#define ONE_COPY                         /* saves room on the SD16, which this processor does not lack */
#include "hal.h"
#include "events.h"
#include "sg.h"
#include "web_state.h"

/* The whole web page lies in the program: nothing beside it. */
#define PAGE_ROM_H
#define PAGE_BESIDE 0
uint32_t page_beside(unsigned i);

#endif
