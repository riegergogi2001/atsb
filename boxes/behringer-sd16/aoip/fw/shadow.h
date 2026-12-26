/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Included before every file (Makefile, -include). The files of ../base/sd16/fw are compiled where they are; an #include there
 * finds its own neighbour first, whatever the search path. So the headers that must be ours come first here, with the same
 * guards: the neighbour is then empty. */
#if !defined SHADOW_H && !defined __ASSEMBLER__
#define SHADOW_H
/* A function whose code stands once in the program: left to itself the compiler puts it into every caller, or some, where a call is smaller. Each place was
 * measured. */
#define ONE_COPY __attribute__((noinline))
#include "events.h"
#include "sg.h"
#include "web_state.h"
#ifdef __riscv
#include "hal.h"
#endif

/* ../base/sd16/fw/page_rom.h: more program memory here, so more room for the page beside it. */
#define PAGE_ROM_H
#define PAGE_BESIDE 1216               /* words: 256 for each 8 KB of program. fw/Makefile and tests/web.mk.txt read the number here for
                                            pack_page.py, which puts the rest of the page into the program */
uint32_t page_beside(unsigned i);

#endif
