#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Gates of build.sh: reads the ISE reports of one build and says why its image must not be used. No ISE needed.
#
#   check_reports.sh map|par|aes|pins <folder of the reports>      exit 0: passed; 1: refused, the reason is printed
#
#   map   the flip-flops of the pads of pads.txt are in their pads, with the input delay chosen; the program is in the 14
#         block RAMs of its column (constraints/sd16.ucf), without which the image may be too large to write. 12 will do
#         when neither the program nor the web page reaches the last two: ISE may leave out a memory of zeros
#   par   every timing constraint is met (PAR succeeds even when one is not); prints the slack at 100 MHz, that is
#         against 10 ns and not against the constraint, which asks for less (constraints/sd16.ucf)
#   aes   the balls of the digital outputs: driven by them, or in an image with AES_PINS=0 left alone
#   pins  delays of these pads (trce -a), within 0.3 ns of pads.txt: no constraint covers them, and 3 ns more on the
#         RMII clock made an image that met its timing deaf
LC_ALL=C; export LC_ALL             # awk reads 14.9 as 14 where the decimal sign is a comma
pads="$(cd "$(dirname "$0")" && pwd)/pads.txt"
cd "$2" || exit 1
refuse() { echo "$*"; exit 1; }
# Digital outputs left out: the first line of top.v (toolchains/xilinx-ise/build_remote.sh)
off=0; if [ -f top.v ] && head -1 top.v | grep -qx '`define AES_PINS_OFF'; then off=1; fi

case "$1" in
map)
    [ -s map.log ] && [ -s top_map.mrp ] || refuse "no MAP report"
    # MAP only warns when a flip-flop marked IOB stays out of its pad
    grep -q 'Pack:1542' map.log && refuse "flip-flop outside its pad: see Pack:1542 in map.log"
    least=14; [ -s fw3.hex ] && ! grep -q '[1-9a-f]' fw3.hex && least=12
    awk -v least=$least '/^Area Group "program"/ { on = 1 } on && /Number of Block RAMs:/ { n = $NF; exit }
        END { if (n < least || n > 14) { print "program: " n + 0 " block RAMs in its column, " least " expected"; exit 1 } }' top_map.mrp || exit 1
    awk -v off=$off '
        function trim(s) { gsub(/^ +| +$/, "", s); return s }
        FNR == 1 { file++ }
        file == 1 { if ($1 !~ /^#/ && NF && !(off && $1 ~ /^aes_/)) { reg[$1] = $2; delay[$1] = $3 } next }
        /IOB Properties/ { table = 1 }
        table && split($0, c, "|") > 11 && (trim(c[2]) in reg) {
            pin = trim(c[2]); seen[pin] = 1; d = c[11]; gsub(/ /, "", d)
            if (trim(c[9]) != reg[pin]) { print pin ": register \"" trim(c[9]) "\" in the pad, " reg[pin] " expected"; bad = 1 }
            if (d != delay[pin]) { print pin ": input delay " d ", " delay[pin] " expected"; bad = 1 }
        }
        END { for (p in reg) if (!(p in seen)) { print p ": not in the IOB table"; bad = 1 } exit bad }
    ' "$pads" top_map.mrp ;;
par)
    [ -s top.par ] || refuse "no PAR report"
    awk '/TS_clkfx = PERIOD/ { split($0, c, "|"); printf "slack at 100 MHz: %.3fns\n", 10 - c[4] }' top.par
    grep -q 'All constraints were met\.' top.par || refuse "timing constraints not met: see top.par" ;;
aes)
    [ -s top_pad.txt ] || refuse "no pad report"
    awk -F'|' -v off=$off '
        function trim(s) { gsub(/^ +| +$/, "", s); return s }
        BEGIN { want["T13"] = "aes_a_p"; want["R13"] = "aes_a_n"; want["P12"] = "aes_b_p"; want["P13"] = "aes_b_n" }
        # The heading of the table: the introduction of the report has the same words, "Pinout by Pin Number:".
        !head && /^[|]Pin Number/ { head = 1; for (i = 1; i <= NF; i++) at[trim($i)] = i; next }
        head {
            ball = trim($at["Pin Number"]); net = trim($at["Signal Name"])
            if (ball in want) {
                seen++
                is = net == "" ? "nothing" : net " " trim($at["Direction"]) " " trim($at["IO Standard"]) " " trim($at["Drive (mA)"]) " " trim($at["Slew Rate"])
                must = off ? "nothing" : want[ball] " OUTPUT LVCMOS33 6 SLOW"
                if (is != must) { print ball ": " is ", " must " expected"; bad = 1 }
            } else if (net ~ /^aes_/) { print ball ": " net " on a ball that is not for it"; bad = 1 }
        }
        END { if (seen != 4) { print "the 4 balls of the digital outputs are not in the pad report"; bad = 1 } exit bad }
    ' top_pad.txt ;;
pins)
    [ -s top.twr ] || refuse "no timing report of the pins"
    # A pin has a second line, without its name, when both clock edges use it.
    awk -v tol=0.3 '
        function far(v, w) { v -= w; return v > tol + 1e-6 || v < -tol - 1e-6 }
        FNR == 1 { file++ }
        file == 1 { if ($1 !~ /^#/ && NF > 3) { dir[$1] = $4; a[$1] = $5; b[$1] = $6 } next }
        /^Setup\/Hold to clock/ { table = "in"; pin = ""; next }
        /^Clock .* to Pad/ { table = "out"; pin = ""; next }
        !/\|/ { if (!/^-/) table = ""; next }
        table != "" {
            split($0, c, "|"); name = c[1]; gsub(/ /, "", name); if (name != "") pin = name
            if (!(pin in dir) || dir[pin] != table || c[2] !~ /[0-9]/) next
            seen[pin] = 1
            if (far(c[2] + 0, a[pin])) { print pin ": " (table == "in" ? "set-up " : "clock to pad ") c[2] + 0 " ns, " a[pin] " expected"; bad = 1 }
            if (table == "in" && far(c[3] + 0, b[pin])) { print pin ": hold " c[3] + 0 " ns, " b[pin] " expected"; bad = 1 }
        }
        END { for (p in dir) if (!(p in seen)) { print p ": not in the timing report"; bad = 1 } exit bad }
    ' "$pads" top.twr ;;
*)  refuse "usage: check_reports.sh map|par|aes|pins <folder>" ;;
esac
