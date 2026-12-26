# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
#
# The installer package of ATSB VSC: driver, service with its launch daemon, window, a script that removes all of it, and the
# licence texts. Nothing here installs anything: that is the Installer of macOS, started by the owner of a Mac.
#   make            build/ATSB-VSC.pkg and build/ATSB-VSC.json (version, size, SHA-256), for Apple and Intel processors
#   make SIGN="Developer ID Application: ..." INSTALLER="Developer ID Installer: ..."    signed; without them ad hoc, and no signature on the package
#   make check      looks into the package that was built
SIGN ?= -
INSTALLER ?=
PYTHON ?= python3
ID = com.riegergeri.atsb.vsc.package
VERSION := $(shell plutil -extract CFBundleShortVersionString raw ../driver/Info.plist)
ROOT = build/root
SUPPORT = $(ROOT)/Library/Application Support/ATSB AoIP
HARDENED = $(if $(filter-out -,$(SIGN)),--options runtime --timestamp)

package: parts
	rm -rf $(ROOT) build/licences && mkdir -p "$(SUPPORT)" $(ROOT)/Library/Audio/Plug-Ins/HAL $(ROOT)/Library/PrivilegedHelperTools $(ROOT)/Library/LaunchDaemons $(ROOT)/Applications
	ditto "../driver/build/ATSB VSC.driver" "$(ROOT)/Library/Audio/Plug-Ins/HAL/ATSB VSC.driver"
	ditto "../window/build/ATSB VSC.app" "$(ROOT)/Applications/ATSB VSC.app"
	lipo -create ../target/aarch64-apple-darwin/release/atsb-aoip ../target/x86_64-apple-darwin/release/atsb-aoip -output $(ROOT)/Library/PrivilegedHelperTools/atsb-aoip
	strip -S $(ROOT)/Library/PrivilegedHelperTools/atsb-aoip
	codesign --force --sign "$(SIGN)" $(HARDENED) --identifier com.riegergeri.atsb.aoip $(ROOT)/Library/PrivilegedHelperTools/atsb-aoip
	cp ../driver/com.riegergeri.atsb.aoip.plist $(ROOT)/Library/LaunchDaemons/
	install -m 755 remove.sh "$(SUPPORT)/Remove ATSB VSC.command"
	$(PYTHON) licences.py "$(SUPPORT)/Licences"
	chmod -R u=rwX,go=rX $(ROOT)
	xattr -cr $(ROOT)
	rm -rf build/scripts build/resources && mkdir -p build/scripts build/resources
	install -m 755 preinstall.sh build/scripts/preinstall
	install -m 755 postinstall.sh build/scripts/postinstall
	cp welcome.txt build/resources/
	pkgbuild --root $(ROOT) --component-plist components.plist --scripts build/scripts --identifier $(ID) --version $(VERSION) --ownership recommended build/parts.pkg
	sed 's/@VERSION@/$(VERSION)/g' distribution.txt > build/distribution.xml
	productbuild --distribution build/distribution.xml --package-path build --resources build/resources $(if $(INSTALLER),--sign "$(INSTALLER)") build/ATSB-VSC.pkg
	$(PYTHON) check.py build/ATSB-VSC.pkg $(VERSION) --write build/ATSB-VSC.json

# The versions of the parts are one: whoever changes it changes it in all.
parts:
	test "$(VERSION)" = "$$(plutil -extract CFBundleShortVersionString raw ../window/src/Info.json)"
	grep -q '^version = "$(VERSION)"' ../Cargo.toml
	$(MAKE) -C ../driver SIGN="$(SIGN)"
	$(MAKE) -C ../window SIGN="$(SIGN)"
	cd .. && RUSTFLAGS="--remap-path-prefix $(HOME)=. --remap-path-prefix $(abspath ..)=." cargo build --release --target aarch64-apple-darwin --target x86_64-apple-darwin --bin atsb-aoip

check:
	$(PYTHON) check.py build/ATSB-VSC.pkg $(VERSION)

clean:
	rm -rf build

.PHONY: package parts check clean
