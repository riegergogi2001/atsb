#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
#
# After the files are in place: the service first, so that it answers when the driver looks for it, then Core Audio anew,
# which is the only way to make it look for drivers. ALL SOUND OF THE MAC STOPS FOR A MOMENT: the Installer says so before.
launchctl bootstrap system /Library/LaunchDaemons/com.riegergeri.atsb.aoip.plist || { echo "The service of ATSB VSC could not be started."; exit 1; }
killall coreaudiod
exit 0
