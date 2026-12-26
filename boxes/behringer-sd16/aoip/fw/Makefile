# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Program of the RV32IC soft core. Every .c file of this folder is part of it, and the files of the sd16 target listed in REUSED,
# compiled where they are (shadow.h says how our headers take the place of theirs). CROSS: compiler prefix.
#
# Link-time optimisation instead of the single compilation unit of the sd16 target: several people write here, and names of static
# functions need not differ between files. It costs about 1 % (28,008 instead of 27,750 bytes for the sd16 program).
CROSS ?= $(firstword $(foreach p,riscv64-elf- riscv32-unknown-elf- riscv64-unknown-elf-,$(if $(shell command -v $(p)gcc 2>/dev/null),$(p))))
ifeq ($(CROSS),)
$(error no RISC-V compiler found: install riscv64-elf-gcc or pass CROSS=<prefix>)
endif
# BOX: sd16 (default) or sd8, see box.h. A folder for each, and another page.
BOX ?= sd16
ifeq ($(filter $(BOX),sd16 sd8),)
$(error BOX is sd16 or sd8)
endif
B ?= ../build/fw$(if $(filter sd8,$(BOX)),-sd8)
BOX_FLAGS := $(if $(filter sd8,$(BOX)),-DBOX_SD8)
SD16 := ../base/sd16/fw
REUSED ?= util.c crc32.c mode.c rxphase.c outputs.c settle.c peaks.c sg_gain.c sg_mute.c \
          net.c net_arp.c net_dhcp.c net_linklocal.c net_tcp.c web.c web_api.c web_number.c page_rom.c
SRC ?= $(wildcard *.c) $(addprefix $(SD16)/,$(REUSED))
START ?= $(SD16)/start.S
FWDEFS ?=
BIN2HEX := ../../../../tools/firmware/bin2hex.py
# The program memory of the gateware (rtl/cpu/prog_rom.v): four of 8 KB, one of 4 KB and one of 2 KB. Beside them lie PAGE_BESIDE words of
# the page (shadow.h); what of the page finds no room there goes into the program.
ROM_BYTES := 38912
PAGE_BESIDE := $(shell awk '/^.define PAGE_BESIDE/ { print $$3 }' shadow.h)
# Without the KB of the frame to send (link.ld).
RAM_BYTES := 7168
# Kept for the stack. check_stack.py works out from the finished program how deep it can get on any way through it (it prints the number, docs/state.md has that of the version), and the build
# fails if that is more than this; the rest is room for what is still to be written. Nothing in the unit would notice an overflow.
STACK_BYTES := 1280
# The arithmetic of the compiler with compressed instructions, as in the sd16 target. It is built with atomic instructions too; none of
# its routines that we use has one, or the check of the instructions below says so.
LIBGCC := $(if $(filter rv32iac/ilp32,$(shell $(CROSS)gcc -march=rv32iac -mabi=ilp32 -print-multi-directory)),$(shell $(CROSS)gcc -march=rv32iac -mabi=ilp32 -print-libgcc-file-name),-lgcc)

# The instructions that the processor has beyond RV32IC are those that rtl/soc.v builds it with: the compiler gets them from there, and the
# check below refuses a program with any other one. Registers are saved with the push and pop of Zcmp, so no -msave-restore.
CHECK := python3 check_instructions.py
MARCH := $(shell $(CHECK) march ../rtl/soc.v)
ifeq ($(MARCH),)
$(error the processor of ../rtl/soc.v could not be read)
endif

CFLAGS := -I. -I$(SD16) -I$(B) -include shadow.h $(BOX_FLAGS) -DFW_STAMPED -march=$(MARCH) -mabi=ilp32 -mstrict-align -Os -flto -ffreestanding -fno-builtin -ffunction-sections \
          -fdata-sections -fno-jump-tables -fno-inline-small-functions -fno-move-loop-invariants -fno-tree-loop-im -fno-reorder-blocks -fno-caller-saves -mbranch-cost=4 \
          -msmall-data-limit=256 -fno-tree-forwprop -fira-region=all -fno-ipa-modref -mno-shorten-memrefs \
          --param=gcse-unrestricted-cost=0 --param=logical-op-non-short-circuit=0 --param=max-inline-insns-size=1 --param=ipa-cp-value-list-size=1 \
          -Wall -Wextra -Werror -std=c11 -g
# -msmall-data-limit: variables up to that size are the small ones that link.ld gathers around gp. 256 was the best of 8 to 1024.
# -fno-tree-forwprop: measured, not understood: the program is some 600 bytes smaller without that pass, and the largest discovery packet takes
# 6 % longer to build (make test-cost). -fira-region=all and -fno-ipa-modref give 164 bytes together; -mno-shorten-memrefs and the four --param 300, chosen by
# trying each option of GCC 16.2 alone, then on top of the best. Measure again when the compiler changes or much code comes.
# Never -fbuiltin, though it promises 48 bytes more: the compiler then takes the loop of strlen() in util.c for a call of strlen(), an endless loop.
# -u: the compiler itself calls these two for large copies, after the link-time optimisation has already dropped them.
LDFLAGS := -nostdlib -static -Wl,-u,memcpy,-u,memset -L$(B) -Wl,-T,link.ld -Wl,--defsym=STACK_BYTES=$(STACK_BYTES) -Wl,--gc-sections -Wl,--no-warn-rwx-segments -Wl,-Map,$(B)/fw.map

all: $(B)/fw.hex

# The web page, compressed: the one of every firmware of the SD16, with our parts. PAGE_BESIDE words of it lie beside the program,
# what is left of it goes into the header and so into the program.
PAGE := ../base/web
SD8_PAGE := ../../../behringer-sd8/aoip/web.txt
$(B)/web_page.h: $(PAGE)/pack_page.py ../../web/deflate.py web/aoip.txt $(PAGE)/page.txt $(PAGE)/style.txt $(PAGE)/script.txt $(SD8_PAGE) shadow.h Makefile $(B)/built_with.txt
	@mkdir -p $(B)
	python3 $< $(if $(BOX_FLAGS),--box SD8 --also $(SD8_PAGE)) web/aoip.txt $@ $(B)/web_page.bin $(PAGE_BESIDE)

# Which sources this is, for version.h. Looked at every time, written only when it changes.
$(B)/build.h: stamp.sh FORCE
	@sh stamp.sh $@
# What this folder was built with: the box, by which ise/stage.py makes the gateware, and the definitions. Others build again.
$(B)/built_with.txt: FORCE
	@mkdir -p $(B)
	@echo '$(BOX) $(FWDEFS)' | cmp -s - $@ || echo '$(BOX) $(FWDEFS)' > $@
FORCE:

# Linked twice: half of the calls get short, 2 bytes instead of 4, when the functions lie in the right order, and who calls whom is known only when
# the compiler is done with the whole program (order_functions.py).
LINK = $(CROSS)gcc $(CFLAGS) $(FWDEFS) $(LDFLAGS) $(START) $(SRC) $(LIBGCC)
$(B)/fw.elf: $(SRC) $(START) $(wildcard *.h $(SD16)/*.h) link.ld Makefile check_stack.py check_instructions.py order_functions.py ../rtl/soc.v $(B)/web_page.h $(B)/build.h $(B)/built_with.txt
	@mkdir -p $(B)
	@: > $(B)/order.ld
	$(LINK) -Wl,--defsym=UNORDERED=1 -o $(B)/unordered.elf
	python3 order_functions.py $(CROSS) $(B)/unordered.elf _code_end $(B)/order.ld
	@$(LINK) -o $@
	@$(CHECK) check ../rtl/soc.v $(CROSS) $@ _code_end
	@python3 check_stack.py $(CROSS) $@ _code_end $(STACK_BYTES)
	@$(CROSS)size $@ | awk 'NR == 2 { printf "program %d of $(ROM_BYTES) bytes, %d free; data %d, %d bytes of RAM free above the $(STACK_BYTES) of the stack\n", \
	  $$1, $(ROM_BYTES) - $$1, $$3, $(RAM_BYTES) - $(STACK_BYTES) - $$3; if ($$1 > $(ROM_BYTES)) { print "the program does not fit its memory"; exit 1 } }'

# The six memories, the page beside them.
$(B)/fw.hex: $(B)/fw.elf $(BIN2HEX)
	$(CROSS)objcopy -O binary $< $(B)/fw.bin
	python3 $(BIN2HEX) --beside $(B)/web_page.bin $(B)/fw.bin $(foreach f,fw.hex fw1.hex fw2.hex fw3.hex,$(B)/$(f) 2048) $(B)/fw4.hex 1024 $(B)/fw5.hex 512

# For the tests that need the other tools of the compiler.
cross:
	@echo $(CROSS)

# Bytes of each file alone, without the savings of the link: to compare versions of one file. FILES="arc.c msg.c"
FILES ?= $(wildcard *.c)
size: $(B)/web_page.h $(B)/build.h
	@mkdir -p $(B)/one
	@for f in $(FILES); do $(CROSS)gcc $(filter-out -flto,$(CFLAGS)) $(FWDEFS) -c $$f -o $(B)/one/$$(basename $$f .c).o || exit 1; done
	@$(CROSS)size -t $(addprefix $(B)/one/,$(notdir $(FILES:.c=.o)))

.DELETE_ON_ERROR:
.PHONY: all size cross FORCE
