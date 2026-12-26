# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
# Builds "ATSB VSC.app" with the Swift compiler alone, for Apple and Intel processors, macOS 14 and later. No Xcode project.
#   make                                       build/ATSB VSC.app, signed ad hoc
#   make SIGN="Developer ID Application: ..."  signed for distribution, with the hardened runtime
#   make test                                  unit tests and the self-check of the fake service
#   make run CONTROL=/path/to/socket           start it, against a fake service if CONTROL is given
SIGN ?= -
JOBS ?= 4
PYTHON ?= python3
CONTROL ?=
APP = build/ATSB VSC.app
SWIFT = swift build --scratch-path build -c release -j $(JOBS)
# The hardened runtime and a time stamp only with a real identity: ad hoc needs neither, and a time stamp needs the network.
HARDENED = $(if $(filter-out -,$(SIGN)),--options runtime --timestamp)

app:
	$(SWIFT) --triple arm64-apple-macosx14.0
	$(SWIFT) --triple x86_64-apple-macosx14.0
	rm -rf "$(APP)"
	mkdir -p "$(APP)/Contents/MacOS"
	lipo -create build/arm64-apple-macosx/release/ATSBVSC build/x86_64-apple-macosx/release/ATSBVSC -output "$(APP)/Contents/MacOS/ATSB VSC"
	strip -S "$(APP)/Contents/MacOS/ATSB VSC"      # its debug entries name the folder of whoever built it
	mkdir -p "$(APP)/Contents/Resources"
	swift icon/draw.swift build/icon.iconset
	iconutil -c icns build/icon.iconset -o "$(APP)/Contents/Resources/icon.icns"
	plutil -convert xml1 src/Info.json -o "$(APP)/Contents/Info.plist"
	codesign --force --sign "$(SIGN)" $(HARDENED) "$(APP)"
	@echo "$(APP)"

test:
	swift build --scratch-path build -j $(JOBS) --build-tests
	swift test --scratch-path build --skip-build
	$(PYTHON) tests/fake_service.py --check

run: app
	open "$(APP)" $(if $(CONTROL),--args --control "$(CONTROL)")

clean:
	rm -rf build

.PHONY: app test run clean
