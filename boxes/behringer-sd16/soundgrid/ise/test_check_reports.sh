#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Test of check_reports.sh on short excerpts of reports, with the values of a build that is right, then of build.sh with
# false ISE tools. No ISE needed.
set -e
here="$(cd "$(dirname "$0")" && pwd)"
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
fail() { echo "FAILED: $*"; exit 1; }

# reports: a set that passes, in the layout of ISE 14.7
reports() {
    rm -rf "$W/r"; mkdir "$W/r"
    echo "Mapping completed." > "$W/r/map.log"
    cat > "$W/r/top_map.mrp" <<'R'
Section 6 - IOB Properties
| IOB Name    | Type | Direction | IO Standard | Diff | Drive    | Slew | Reg (s) | Resistor | IBUF/IFD | SUSPEND |
|             |      |           |             | Term | Strength | Rate |         |          | Delay    |         |
| ada_sclk    | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW |         |          | 0 / 0    | 3STATE  |
| adc_d0      | IBUF | INPUT     | LVCMOS33    |      |          |      | IDDR2   |          | 0 / 5    |         |
| adc_d1      | IBUF | INPUT     | LVCMOS33    |      |          |      | IDDR2   | PULLDOWN | 0 / 5    |         |
| aes_a_n     | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| aes_a_p     | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| aes_b_n     | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| aes_b_p     | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| bclk        | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| dac_d0      | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| fsync       | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | ODDR2   |          | 0 / 0    | 3STATE  |
| mclk        | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | ODDR2   |          | 0 / 0    | 3STATE  |
| phy0_dv     | IBUF | INPUT     | LVCMOS33    |      |          |      | IDDR2   |          | 0 / 5    |         |
| phy0_rclk   | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| phy0_rxd<0> | IBUF | INPUT     | LVCMOS33    |      |          |      | IDDR2   |          | 0 / 5    |         |
| phy0_rxd<1> | IBUF | INPUT     | LVCMOS33    |      |          |      | IDDR2   |          | 0 / 5    |         |
| phy0_txd<0> | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| phy0_txd<1> | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| phy0_txen   | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| phy1_dv     | IBUF | INPUT     | LVCMOS33    |      |          |      | IDDR2   |          | 0 / 5    |         |
| phy1_rclk   | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| phy1_rxd<0> | IBUF | INPUT     | LVCMOS33    |      |          |      | IDDR2   |          | 0 / 5    |         |
| phy1_rxd<1> | IBUF | INPUT     | LVCMOS33    |      |          |      | IDDR2   |          | 0 / 5    |         |
| phy1_txd<0> | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| phy1_txd<1> | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |
| phy1_txen   | IOB  | OUTPUT    | LVCMOS33    |      | 6        | SLOW | OFF1    |          | 0 / 0    | 3STATE  |

Area Group Information
----------------------

Area Group "program"
  No RANGE specified for Area Group "program"
  Area Group Logic Utilization:
  Number of Block RAMs:                     14
R
    # The introduction of the pad report, which has the words of the heading too, and the columns that count here; the real one has more.
    cat > "$W/r/top_pad.txt" <<'R'
Release 14.7 - par P.20131013 (lin64)
3. The <design name>.pad file designed for parsing by customers.  It uses the "|" as a data field separator.

INPUT FILE:       top_map.ncd
OUTPUT FILE:      top_pad.txt
PACKAGE:          ft256

Pinout by Pin Number:

|Pin Number|Signal Name|Pin Usage|Pin Name|Direction|IO Standard|IO Bank Number|Drive (mA)|Slew Rate|Termination|
|P8|pll_in|IOB|IO_L12N_2|OUTPUT|LVCMOS33|2|6|SLOW||
|P12|aes_b_p|IOB|IO_L17P_2|OUTPUT|LVCMOS33|2|6|SLOW||
|P13|aes_b_n|IOB|IO_L20P_2|OUTPUT|LVCMOS33|2|6|SLOW||
|R13|aes_a_n|IOB|IO_L17N_2|OUTPUT|LVCMOS33|2|6|SLOW||
|T13|aes_a_p|IOB|IO_L18N_2|OUTPUT|LVCMOS33|2|6|SLOW||
R
    echo 'module top();' > "$W/r/top.v"
    cat > "$W/r/top.par" <<'R'
  TS_clkfx = PERIOD TIMEGRP "clkfx" TS_fpga | SETUP       |     0.012ns|     9.588ns|       0|           0
  clk / 6.25 HIGH 50%                       | HOLD        |     0.759ns|            |       0|           0
All constraints were met.
R
    cat > "$W/r/top.twr" <<'R'
Setup/Hold to clock fpgaclk
------------+------------+------------+------------------+--------+
            |Max Setup to|Max Hold to |                  | Clock  |
Source      | clk (edge) | clk (edge) |Internal Clock(s) | Phase  |
------------+------------+------------+------------------+--------+
phy0_dv     |    0.891(R)|    0.772(R)|clk               |   0.000|
            |    0.891(F)|    0.772(F)|clk               |   0.000|
phy0_rxd<0> |    0.900(R)|    0.762(R)|clk               |   0.000|
            |    0.900(F)|    0.762(F)|clk               |   0.000|
phy0_rxd<1> |    0.887(R)|    0.778(R)|clk               |   0.000|
            |    0.887(F)|    0.778(F)|clk               |   0.000|
phy1_dv     |    0.891(R)|    0.772(R)|clk               |   0.000|
            |    0.891(F)|    0.772(F)|clk               |   0.000|
phy1_rxd<0> |    0.900(R)|    0.762(R)|clk               |   0.000|
            |    0.900(F)|    0.762(F)|clk               |   0.000|
phy1_rxd<1> |    0.887(R)|    0.778(R)|clk               |   0.000|
            |    0.887(F)|    0.778(F)|clk               |   0.000|
------------+------------+------------+------------------+--------+

Setup/Hold to clock pll_out
adc_d0      |    2.073(R)|   -0.704(R)|pll_clk           |   0.000|
            |    2.073(F)|   -0.704(F)|pll_clk           |   0.000|
adc_d1      |    2.073(R)|   -0.704(R)|pll_clk           |   0.000|
            |    2.073(F)|   -0.704(F)|pll_clk           |   0.000|
------------+------------+------------+------------------+--------+

Clock fpgaclk to Pad
Destination |   to PAD   |Internal Clock(s) | Phase  |
------------+------------+------------------+--------+
ada_sclk    |   16.135(R)|clk16             |   0.000|
phy0_rclk   |   10.848(R)|clk               |   0.000|
phy0_txd<0> |   10.797(R)|clk               |   0.000|
phy0_txd<1> |   10.796(R)|clk               |   0.000|
phy0_txen   |   10.804(R)|clk               |   0.000|
phy1_rclk   |   10.801(R)|clk               |   0.000|
phy1_txd<0> |   10.797(R)|clk               |   0.000|
phy1_txd<1> |   10.796(R)|clk               |   0.000|
phy1_txen   |   10.804(R)|clk               |   0.000|
------------+------------+------------------+--------+

Clock pll_out to Pad
bclk        |    9.333(R)|pll_clk           |   0.000|
dac_d0      |    9.345(R)|pll_clk           |   0.000|
fsync       |    9.333(R)|pll_clk           |   0.000|
            |    9.333(F)|pll_clk           |   0.000|
mclk        |    9.388(R)|pll_clk           |   0.000|
            |    9.388(F)|pll_clk           |   0.000|
------------+------------+------------------+--------+
R
}
edit() { sed "$2" "$W/r/$1" > "$W/x"; cmp -s "$W/x" "$W/r/$1" && fail "nothing changed in $1: $2"; mv "$W/x" "$W/r/$1"; }
passes() { sh "$here/check_reports.sh" "$1" "$W/r" > "$W/log" || { cat "$W/log"; fail "$1: a good build is refused"; }; }
# refused <gate> <text of the reason> <what it is>
refused() {
    if sh "$here/check_reports.sh" "$1" "$W/r" > "$W/log"; then fail "accepted: $3"; fi
    grep -q "$2" "$W/log" || { cat "$W/log"; fail "$3: the reason does not say \"$2\""; }
}

reports; passes map; passes par; passes pins
grep -q "0.412ns" "$W/log" && fail "slack printed by the wrong gate"
passes par; grep -q "slack at 100 MHz: 0.412ns" "$W/log" || fail "slack not printed"
echo "WARNING:Pack:1542 - The register rclk0 ..." >> "$W/r/map.log"; refused map Pack:1542 "warning of MAP"
reports; edit top_map.mrp '/phy0_rclk/s/OFF1/    /'; refused map phy0_rclk "clock flip-flop outside its pad"
reports; edit top_map.mrp '/adc_d1/s,0 / 5,0 / 0,'; refused map adc_d1 "input delay changed"
reports; edit top_map.mrp '/phy1_txen/s/OFF1/    /'; refused map phy1_txen "transmit flip-flop of port B outside its pad"
reports; edit top_map.mrp '/phy1_rxd<1>/s/IDDR2/     /'; refused map 'phy1_rxd<1>' "port B received on one edge only"
reports; edit top_map.mrp '/fsync/d'; refused map fsync "pad missing from the table"
reports; edit top_map.mrp '/Block RAMs:/s/14/12/'; refused map "12 block RAMs in its column, 14" "a program memory outside its column"
echo 000000013 > "$W/r/fw3.hex"; refused map "14 expected" "the same with a program that reaches the last memory"
echo 000000000 > "$W/r/fw3.hex"; passes map
reports; edit top_map.mrp '/^Area Group "program"/,$d'; refused map "0 block RAMs" "no area group"
reports; edit top.par '/All constraints/d'; refused par "not met" "timing not met"
# The digital outputs: on their four balls, or in an image that says so on none.
pins_off() { reports; { echo '`define AES_PINS_OFF'; echo 'module top();'; } > "$W/r/top.v"; edit top_map.mrp '/aes_/d'; edit top_pad.txt 's/|aes_[^|]*|IOB|\([^|]*\)|.*/||IOB|\1|UNUSED|||||/'; }
reports; passes aes; pins_off; passes map; passes aes; passes pins
reports; edit top_pad.txt '/T13/s/aes_a_p/aes_a_n/'; refused aes "T13: aes_a_n" "wires of a pair swapped"
reports; edit top_pad.txt '/P12/s/|6|/|12|/'; refused aes "P12: .* 12 SLOW" "another drive"
reports; edit top_pad.txt '/P13/s/|aes_b_n|IOB|\([^|]*\)|.*/||IOB|\1|UNUSED|||||/'; refused aes "P13: nothing" "a pad missing"
reports; edit top_pad.txt '/P13/d'; refused aes "not in the pad report" "a ball missing"
reports; edit top_pad.txt '/P8/s/pll_in/aes_b_n/'; refused aes "P8: aes_b_n" "a digital output on another ball"
pins_off; edit top_pad.txt '/T13/s/||IOB|\([^|]*\)|.*/|aes_a_p|IOB|\1|OUTPUT|LVCMOS33|2|6|SLOW||/'; refused aes "T13: aes_a_p" "a ball driven that must not be"
reports; edit top_map.mrp '/aes_a_n/s/OFF1/    /'; refused map aes_a_n "a digital output outside its pad"
reports; edit top.twr '/phy0_rclk/s/10.848/11.649/'; refused pins "phy0_rclk: clock to pad 11.649" "clock 0.8 ns late"
reports; edit top.twr '/phy0_rclk/s/10.848/11.100/'; passes pins
reports; edit top.twr '/adc_d0/s/-0.704/-0.304/'; refused pins "adc_d0: hold" "hold time changed"
reports; edit top.twr 's/9.388(F)/9.988(F)/'; refused pins "mclk" "second edge of a pin"
reports; edit top.twr '/phy1_txd<0>/s/10.797/11.797/'; refused pins 'phy1_txd<0>: clock to pad' "transmission of port B 1 ns late"
reports; edit top.twr '/phy0_txen/d'; refused pins phy0_txen "pin missing from the timing report"
reports; rm "$W/r/top.twr"; refused pins "no timing report" "report missing"
echo "check_reports.sh: right"

# build.sh: each false tool writes the reports of $W/r that the real one writes; bitgen makes the image.
mkdir "$W/bin"; : > "$W/settings64.sh"
tool() { printf '#!/bin/sh\necho %s >> "%s/steps"\n%s\n' "$1" "$W" "$2" > "$W/bin/$1"; chmod +x "$W/bin/$1"; }
tool xst ''; tool ngdbuild ''; tool map "cat $W/r/map.log; cp $W/r/top_map.mrp ."; tool par "echo \"\$*\" > $W/par_arguments; cp $W/r/top.par $W/r/top_pad.txt ."
tool trce "cp $W/r/top.twr ."; tool bitgen "echo image > top.bit"
build() {
    rm -rf "$W/b" "$W/steps"; mkdir "$W/b"; cp "$here"/build.sh "$here"/check_reports.sh "$here"/pads.txt "$W/r"/top.v "$W/b"/
    echo old > "$W/b/top.bit"
    PATH="$W/bin:$PATH" ISE_SETTINGS="$W/settings64.sh" sh "$W/b/build.sh" "$W/b" > "$W/log"
}
stops() {      # <last tool that runs> <reason> <what it is>
    if build; then fail "build.sh accepts: $3"; fi
    grep -q "BUILD_FAILED.*$2" "$W/log" && ! grep -q BUILD_OK "$W/log" || { cat "$W/log"; fail "$3: not reported"; }
    [ "$(tail -1 "$W/steps")" = "$1" ] && [ ! -e "$W/b/top.bit" ] || fail "$3: went on, or left an image"
}
reports; build || { cat "$W/log"; fail "build.sh refuses a good build"; }
[ "$(cat "$W/b/top.bit")" = image ] && grep -q "^BUILD_OK" "$W/log" && grep -q "slack at 100 MHz" "$W/log" || fail "good build"
[ "$(cat "$W/par_arguments")" = "-w top_map.ncd top.ncd top.pcf" ] || fail "place and route without a cost table"
export PAR_SEED=3; build || fail "PAR_SEED=3 refused"
[ "$(cat "$W/par_arguments")" = "-w -t 3 top_map.ncd top.ncd top.pcf" ] || fail "PAR_SEED=3 not given to PAR"
for PAR_SEED in 0 101 x "3 -x"; do build && fail "PAR_SEED=$PAR_SEED accepted"; grep -q "BUILD_FAILED.*PAR_SEED" "$W/log" && [ ! -e "$W/b/top.bit" ] || fail "PAR_SEED=$PAR_SEED"; done
unset PAR_SEED
edit top_map.mrp '/phy0_rclk/s/OFF1/    /'; stops map "gate map" "pads"
reports; edit top.par '/All constraints/d'; stops par "gate par" "timing"
reports; edit top_pad.txt '/T13/s/aes_a_p/aes_a_n/'; stops par "gate aes" "ball of a digital output"
reports; edit top.twr '/phy0_rclk/s/10.848/11.649/'; stops trce "gate pins" "delay of a pin"
reports; tool bitgen "exit 1"; stops bitgen "bitgen, see bitgen.log" "a tool that fails"
echo "build.sh: right"
echo OK
