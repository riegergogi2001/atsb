#!/bin/bash
# Builds dist/ATSB-Flasher.app and its .zip from the staged resources (scripts/prepare_resources.py).
#   PYTHON=python3.12 scripts/build_macos.sh
# For a release, both from the keychain of the build Mac:
#   ATSB_SIGN_IDENTITY="Developer ID Application: ..."   signs with the hardened runtime
#   ATSB_NOTARY_PROFILE=<notarytool profile>             has Apple notarize it and staples the ticket
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -n "${ATSB_NOTARY_PROFILE:-}" ] && [ -z "${ATSB_SIGN_IDENTITY:-}" ]; then
  echo "ERROR: ATSB_NOTARY_PROFILE needs ATSB_SIGN_IDENTITY" >&2; exit 1
fi
rm -rf build dist
export ATSB_RESOURCES="${ATSB_RESOURCES:-$PWD/../build/staging/flasher/resources}"
[ -x .venv-build/bin/python ] || "${PYTHON:-python3}" -m venv .venv-build
py=.venv-build/bin/python
$py -m pip install --disable-pip-version-check -q -r scripts/requirements-build.txt
$py scripts/prepare_resources.py --check
$py -m pytest -q --numprocesses auto           # half a minute; in one row the build of 0.11.0 took 35
$py -m PyInstaller --noconfirm --log-level WARN ATSB-Flasher.spec
rm -rf dist/ATSB-Flasher
pack() { (cd dist && rm -f ATSB-Flasher-macos.zip && ditto -c -k --keepParent ATSB-Flasher.app ATSB-Flasher-macos.zip); }
pack
[ -z "${ATSB_SIGN_IDENTITY:-}" ] || codesign --verify --deep --strict dist/ATSB-Flasher.app
if [ -n "${ATSB_NOTARY_PROFILE:-}" ]; then
  xcrun notarytool submit dist/ATSB-Flasher-macos.zip --keychain-profile "$ATSB_NOTARY_PROFILE" \
    --keychain "$HOME/Library/Keychains/login.keychain-db" --wait
  xcrun stapler staple dist/ATSB-Flasher.app      # fails if Apple did not accept it
  spctl --assess --type execute dist/ATSB-Flasher.app
  pack                                            # again, now with the ticket inside
fi
$py scripts/verify_release.py dist/ATSB-Flasher.app
echo "BUILD OK"
