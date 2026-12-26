#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Downloads the captures that the tests read. They are packets of real units, published by Inferno-FPGA (Apache-2.0), and are not kept in this repository.
set -e
cd "$(dirname "$0")"
URL=https://raw.githubusercontent.com/Nickster90s/Inferno-FPGA/a9b541bff05f802849f7aae5e9ef30adb2dcc6df/captures
while read -r sum name; do
    [ -f "$name" ] || curl -fsSL -o "$name" "$URL/$name"
    echo "$sum  $name" | shasum -a 256 -c -
done <<'LIST'
80a33d9ff59971af74cc1781b1cd73e4d9981c0e490513db22de5ae2d1cc89f9 dante_audio_multicast.pcap
3d607812425ca5b14007de35d8aa2c9f1fd3de148ed38c7105f5ad91a3f69858 dante_control.pcap
c6f70f4c6fda9988c7dfd8cb3b3a45ba9e31960aca816f6fae9438d7fc343f41 dante_ptpv1.pcap
1dd5a2bd995a32d46788fad7f849c69477fa44e42ae432f2cf63d2382dce6d31 netaudio_arc.txt
e9dc7fb68821e8801d43ba9f9f21507bbf6edb1671e5d3a9b30e1584373ecbb8 netaudio_bund.txt
30fe8c6eebc136658e69794e1e648083fb98c647e2863469516861f116b3a08e netaudio_chan_A16R.txt
625b34d1033c1fbf61166c798f412f298d106661b51d8304f05d8562c7531e8b netaudio_cmc.txt
LIST
