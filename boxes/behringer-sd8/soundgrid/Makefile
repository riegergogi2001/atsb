# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# SoundGrid firmware of the SD8. Its sources are those of the SD16, built for 8 inputs (fw/box.h there); web.txt is the only one here.
# `make firmware BOX=behringer-sd8 FIRMWARE=soundgrid` at the repository root makes the image.
SOURCES := ../../behringer-sd16/soundgrid

fw:
	$(MAKE) -C $(SOURCES)/fw BOX=sd8

# The tests of the SD16 cover what both share, and have those of the SD8 among them.
test:
	$(MAKE) -C $(SOURCES) test BOX=sd16

clean:
	rm -rf $(SOURCES)/build/fw-sd8

.PHONY: fw test clean
