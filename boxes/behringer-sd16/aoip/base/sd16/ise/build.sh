#!/bin/bash
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
# Build the gateware (XC3S1400A-FT256) on a Linux computer with ISE 14.7.
# Usage: build.sh <flat folder: sources, top.ucf, top.prj, top.xst, fw.hex to fw3.hex, check_reports.sh, pads.txt>
# Optional variables: ISE_SETTINGS, XILINXD_LICENSE_FILE, PAR_SEED (cost table of place and route, 1 to 100; without it that of ISE, 1).
# Ends with BUILD_OK, or with BUILD_FAILED and the reason; no top.bit is left then.
[ -n "$BASH_VERSION" ] || exec bash "$0" "$@"      # the settings of ISE are written for bash
dir=$1
failed() { echo "BUILD_FAILED $dir: $*"; exit 1; }
[ -n "$dir" ] && cd "$dir" || failed "no such folder"
rm -f top.bit
settings=${ISE_SETTINGS:-/opt/Xilinx/14.7/ISE_DS/settings64.sh}
[ -f "$settings" ] || failed "no $settings: set ISE_SETTINGS"
set -- "$(dirname "$settings")"                     # they take their first argument for the folder of ISE
. "$settings" >/dev/null
P=xc3s1400a-ft256-4
case "${PAR_SEED:-1}" in [1-9]|[1-9][0-9]|100) ;; *) failed "PAR_SEED is 1 to 100" ;; esac
step() { log=$1; shift; "$@" >"$log" 2>&1 || failed "$1, see $log"; }
gate() { sh ./check_reports.sh "$1" . || failed "gate $1"; }

# top.xst has equivalent_register_removal NO: XST would else make one flip-flop of the RMII clocks of both ports, which must each sit in its own pad.
step xst.log xst -ifn top.xst -ofn top.syr
step ngd.log ngdbuild -p $P -uc top.ucf top.ngc top.ngd
step map.log map -p $P -w -o top_map.ncd top.ngd top.pcf
gate map
step par.log par -w ${PAR_SEED:+-t $PAR_SEED} top_map.ncd top.ncd top.pcf
gate par
gate aes
step trce.log trce -a -v 50 top.ncd -o top.twr
gate pins
# CCLK 25 MHz, DONE driven, compressed bitstream, unused pins pulled down. SAFETY: so L2, the output enable of the 48 V switches, active low, must
# never be an unused pin (constraints/sd16.ucf).
step bitgen.log bitgen -w -g ConfigRate:25 -g DriveDone:Yes -g Compress -g UnusedPin:Pulldown top.ncd top.bit top.pcf
echo "BUILD_OK $dir"
