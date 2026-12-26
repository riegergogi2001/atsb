# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# AoIP firmware of the SD8. Its sources are those of the SD16, built for 8 inputs and 8 outputs (fw/box.h there); web.txt is the only one here.
SOURCES := ../../behringer-sd16/aoip

fw:
	$(MAKE) -C $(SOURCES) fw BOX=sd8

test:
	$(MAKE) -C $(SOURCES) test BOX=sd8

# The folder that ISE 14.7 needs: build/sd8/gateware/stage/ise of the sources.
stage:
	$(MAKE) -C $(SOURCES) test-stage BOX=sd8

clean:
	rm -rf $(SOURCES)/build/sd8

.PHONY: fw test stage clean
