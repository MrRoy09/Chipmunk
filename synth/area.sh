#!/usr/bin/env bash
# Quick cell count / area against the IHP CMOS5L (sg13cmos5l) liberty (synthesis only;
# expect ~45% more after CTS, hold fixing and routing in the real flow).
#   ./synth/area.sh [top-module] [sources...]
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
TOP="${1:-tt_um_mrroy09_chipmunk}"; shift || true
SRCS="${*:-src/uart_tx.sv src/tt_um_mrroy09_chipmunk.sv}"
CLOCK_PERIOD_NS="${CLOCK_PERIOD_NS:-16.667}"
LIB=synth/pdk/sg13cmos5l_stdcell_typ_1p20V_25C.lib
if [ ! -f "$LIB" ]; then
  mkdir -p synth/pdk
  curl -sSL -o "$LIB" https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/main/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
fi
docker run --rm -v "$PWD:/work" -w /work hdlc/yosys:latest yosys -q -p "
  read_verilog -sv $SRCS;
  synth -top $TOP -flatten;
  check -assert;
  dfflibmap -liberty $LIB;
  abc -liberty $LIB -D ${CLOCK_PERIOD_NS}000;
  setundef -zero; splitnets; opt_clean -purge;
  tee -o synth/area.txt stat -liberty $LIB;
"
grep -E "cells|Chip area" synth/area.txt
