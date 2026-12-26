#!/bin/sh
# Build the FPGA image of a firmware with ISE 14.7 on a Linux computer reached by SSH.
#
#   BOX=behringer-sd16 FIRMWARE=soundgrid toolchains/xilinx-ise/build_remote.sh [IDENTITY]
#
# Configuration: local.env next to this script, or the environment (see local.env.example).
#   OUT       results (default build/$BOX/$FIRMWARE/ise); the image is $BOX-$FIRMWARE.bit there, or $BOX-$FIRMWARE-$VARIANT.bit.
#             Another OUT and ISE_DIR are needed to build one firmware twice at once
#   NET       1 (default), or 0 for an image without the web page, DHCP and ping
#   AES_PINS  1 (default), or 0 for an image that does not drive the balls of the digital outputs (ULTRANET sockets) and
#             is the same otherwise
#   PAR_SEED  cost table of place and route, 1 to 100, for a design that misses its timing with that of ISE (1)
#   VARIANT   no-preamps: preamplifier outputs hard-wired off, for a first converter board test
#   IDENTITY  empty: the identities of the box, chosen by the output selector; D: test image
#   FWDEFS    extra firmware definitions, for a test image: -DSG_MAX_TX=1 -DSG_MAX_RX=1 lowers the stream limits
set -e
. "$(dirname "$0")/remote.sh"
ise_config
# Checked after the configuration has been read. No default: the image of one unit must never be built by mistake for
# another. The SD8 is built from the sources of the SD16, for 8 inputs (fw/box.h there): another program, and a preamp chain of 72 bits.
case "${BOX:-}/${FIRMWARE:-}" in
    behringer-sd16/soundgrid|behringer-sd8/soundgrid) ;;
    *) echo "set BOX and FIRMWARE: behringer-sd16 or behringer-sd8, soundgrid" >&2; exit 2 ;;
esac
NAME=$BOX-$FIRMWARE
case "${NET:=1}" in 0|1) ;; *) echo "NET is 0 or 1" >&2; exit 2 ;; esac
case "${AES_PINS:=1}" in 0|1) ;; *) echo "AES_PINS is 0 or 1" >&2; exit 2 ;; esac
case "${PAR_SEED:-}" in
    ""|[1-9]|[1-9][0-9]|100) ;;
    *) echo "PAR_SEED is 1 to 100" >&2; exit 2 ;;
esac
ise_folder "$NAME"
cd "$(dirname "$0")/../.."
T=boxes/behringer-sd16/$FIRMWARE
OUT="${OUT:-build/$BOX/$FIRMWARE/ise}"
S=$OUT/src
rm -rf "$OUT"
mkdir -p "$S"
make -s -C $T/fw BOX="${BOX#behringer-}" B="$(cd "$OUT" && pwd)/fw" IDENTITY="${1:-}" NET="$NET" FWDEFS="${FWDEFS:-}"
cp $T/rtl/top.v $T/rtl/soc.v $T/rtl/dna.v $T/rtl/cpu/*.v $T/rtl/eth/*.v $T/rtl/mcu/*.v $T/rtl/audio/*.v \
   $T/ise/top.prj $T/ise/top.xst "$S"/
cp $T/ise/build.sh $T/ise/check_reports.sh $T/ise/pads.txt "$S"/       # script of the firmware, and its gates
cp $T/constraints/sd16.ucf "$S"/top.ucf
cp "$OUT"/fw/fw*.hex "$S"/     # ISE reads them next to the sources
if [ "$BOX" = behringer-sd8 ]; then
    sed -i.orig "s/parameter CHAIN = 144/parameter CHAIN = 72/" "$S"/top.v
    rm -f "$S"/top.v.orig
    grep -q "parameter CHAIN = 72," "$S"/top.v || { echo "preamp chain of the SD8 not applied" >&2; exit 1; }
fi
case "${VARIANT:-}" in
    "") ;;
    no-preamps)
        sed -i.orig "s/parameter NO_PREAMPS = 0/parameter NO_PREAMPS = 1/" "$S"/top.v
        rm -f "$S"/top.v.orig
        grep -q "parameter NO_PREAMPS = 1" "$S"/top.v || { echo "variant not applied" >&2; exit 1; } ;;
    *) echo "unknown VARIANT $VARIANT" >&2; exit 2 ;;
esac
if [ "$AES_PINS" = 0 ]; then
    { echo '`define AES_PINS_OFF'; cat "$S"/top.v; } > "$S"/top.v.new && mv "$S"/top.v.new "$S"/top.v
    sed '/^NET "aes_[ab]_[pn]" /d' $T/constraints/sd16.ucf > "$S"/top.ucf
    VARIANT=${VARIANT:+$VARIANT-}aes-pins-off
fi
# Program and gateware agree: the receive queue lets IPv4 through, or does not.
if [ "$NET" = 0 ]; then
    sed -i.orig "s/parameter NET = 1/parameter NET = 0/" "$S"/top.v
    rm -f "$S"/top.v.orig
    grep -q "parameter NET = 0" "$S"/top.v || { echo "NET=0 not applied" >&2; exit 1; }
    VARIANT=${VARIANT:+$VARIANT-}no-net
fi
ise_build top.bit top.par top_pad.txt top.syr xst.log ngd.log map.log par.log bitgen.log top_map.mrp top.twr
# Size written to flash and limits: boxes/behringer-sd8/docs/flash-memory.md
IMAGE="$OUT/$NAME${VARIANT:+-$VARIANT}.bit"          # a file that says what it is for
mv "$OUT"/top.bit "$IMAGE"
python3 tools/firmware/image_size.py "$IMAGE" "$BOX"
