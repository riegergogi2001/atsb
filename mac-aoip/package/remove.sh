#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
#
# Takes ATSB VSC away from this Mac again: driver, service, window, settings, and what the Installer has noted about it.
# Installed as "Remove ATSB VSC.command" in /Library/Application Support/ATSB AoIP, to be opened in the Finder. Core Audio
# is restarted at the end: ALL SOUND OF THE MAC STOPS FOR A MOMENT.
set -eu

# All in one function: the shell reads it whole before it runs, and this file is among those that go.
remove() {
    JOB=system/com.riegergeri.atsb.aoip
    DRIVER="/Library/Audio/Plug-Ins/HAL/ATSB VSC.driver"
    if [ "$(id -u)" -ne 0 ]; then
        echo "This removes ATSB VSC: driver, service, window and settings."
        echo "ALL SOUND OF THE MAC STOPS FOR A MOMENT. Stop what must not be interrupted first."
        printf "Type yes to go on: "
        read -r ANSWER
        [ "$ANSWER" = "yes" ] || { echo "Nothing was changed."; exit 1; }
        echo "macOS asks for the password of an administrator now."
        exec sudo /bin/sh "$0" --confirmed
    fi
    [ "${1:-}" = "--confirmed" ] || { echo "Start it without sudo: it asks first." >&2; exit 1; }
    pkill -f '^/Applications/ATSB VSC.app/Contents/MacOS/' || true
    launchctl bootout "$JOB" 2>/dev/null || true
    rm -f /Library/LaunchDaemons/com.riegergeri.atsb.aoip.plist /Library/PrivilegedHelperTools/atsb-aoip
    rm -rf /var/run/atsb-aoip "/Applications/ATSB VSC.app"
    if [ -d "$DRIVER" ]; then
        rm -rf "$DRIVER"
        killall coreaudiod || true
    fi
    pkgutil --forget com.riegergeri.atsb.vsc.package >/dev/null 2>&1 || true
    rm -rf "/Library/Application Support/ATSB AoIP"
    echo "ATSB VSC is removed."
    exit 0
}

remove "$@"
