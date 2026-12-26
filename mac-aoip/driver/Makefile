# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
#
# Builds the Core Audio driver of ATSB VSC and tests it outside Core Audio. Nothing here
# installs anything: that is the package in ../package, opened by the owner.
#
#   make            build/ATSB VSC.driver, arm64 and x86_64, signed ad hoc
#   make SIGN="Developer ID Application: NAME (TEAM)"    signed for release: hardened runtime, timestamp
#   make service    build/libatsb_service.a, what the service links (service_side.h)
#   make test       the test host against three test builds and the release build, under a minute
#   make clean

NAME := ATSB VSC
SIGN ?= -
CC := clang
WARN := -std=c11 -Wall -Wextra -Werror
CFLAGS := $(WARN) -O2 -fvisibility=hidden -mmacosx-version-min=12.0
ARCHS := -arch arm64 -arch x86_64
DRIVER := plugin.c properties.c io.c connection.c
FRAMEWORKS := -framework CoreAudio -framework CoreFoundation
HOST := tests/host.c tests/walk.c tests/service.c tests/cycle.c tests/io.c tests/live.c service_side.c
HEADERS := shared.h driver.h service_side.h tests/host.h tests/tsan.txt

ifeq ($(SIGN),-)
CODESIGN := codesign --force --sign -
else
CODESIGN := codesign --force --options runtime --timestamp --sign "$(SIGN)"
endif

# $(call bundle,folder,flags): the driver bundle in a folder
define bundle
mkdir -p "$(1)/$(NAME).driver/Contents/MacOS"
cp Info.plist "$(1)/$(NAME).driver/Contents/Info.plist"
$(CC) $(2) -bundle $(DRIVER) $(FRAMEWORKS) -o "$(1)/$(NAME).driver/Contents/MacOS/$(NAME)"
endef

# $(call variant,name,flags): a test build of the driver with the test hook, and the host for it
define variant
$(call bundle,build/test/$(1),$(WARN) -g -DATSB_TEST -fvisibility=hidden $(2))
$(CC) $(WARN) -g -DATSB_TEST $(2) $(HOST) $(FRAMEWORKS) -o build/test/$(1)/host
endef

.PHONY: driver service test test-release test-asan test-tsan test-fast clean
driver: $(DRIVER) $(HEADERS) Info.plist
	$(call bundle,build,$(CFLAGS) $(ARCHS))
	$(CODESIGN) "build/$(NAME).driver"

service: service_side.c $(HEADERS)
	mkdir -p build
	$(CC) $(CFLAGS) $(ARCHS) -c service_side.c -o build/service_side.o
	libtool -static -o build/libatsb_service.a build/service_side.o

# The four parts share nothing, so `make -j4 test` runs them side by side.
test: test-release test-asan test-tsan test-fast

test-release: driver
	@! nm -gU "build/$(NAME).driver/Contents/MacOS/$(NAME)" | grep -v ' _atsb_driver_create$$' | grep . \
		|| { echo "the release build exports more than its factory"; exit 1; }
	$(call variant,plain,-O2)
	build/test/plain/host "build/$(NAME).driver" --release

test-asan: $(DRIVER) $(HEADERS)
	$(call variant,asan,-O1 -fsanitize=address$(,)undefined -fno-sanitize-recover=undefined)
	build/test/asan/host "build/test/asan/$(NAME).driver"

test-tsan: $(DRIVER) $(HEADERS)
	$(call variant,tsan,-O1 -fsanitize=thread)
	TSAN_OPTIONS="suppressions=tests/tsan.txt halt_on_error=1" build/test/tsan/host "build/test/tsan/$(NAME).driver"

test-fast: $(DRIVER) $(HEADERS)
	$(call variant,fast,-O2)
	build/test/fast/host "build/test/fast/$(NAME).driver"

clean:
	rm -rf build

, := ,
