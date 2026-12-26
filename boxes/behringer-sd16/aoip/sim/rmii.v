// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// The network side of the benches: a sender that plays frames, from a file or as a test hands them over while the simulation runs,
// and a listener that writes down what the unit sends.

// Plays `FILE`: for each frame 4 bytes of start time (in periods of `clk`, big-endian; the first bit of the preamble), 2 bytes of length,
// 1 byte of faults (bit 0: wrong CRC, bit 1: DV toggles over the last 4 bytes as a PHY may do, bit 2: DV falls in the middle, as when the cable is
// pulled, and the rest never comes), then the bytes without the FCS. A
// frame waits until the one before it is over and 12 bytes have passed. A length of 0 ends the file. The instant of every start delimiter, the end
// of its last dibit, goes to `sfd` as a toggle.
//
// LIVE = 1: no file. rmii_live below puts the frames into `m` behind those that wait, moves `w`, and sets `ended`. TAG is then the word before the instant of
// the start delimiter of each frame, on the standard output.
module rmii_player #(parameter FILE = "frames.hex", parameter SIZE = 1000000, parameter LIVE = 0, parameter TAG = "r")(
    input clk, input en, output reg dv = 0, output reg [1:0] d = 0, output reg sfd = 0, output reg over = 0);
    localparam OUT = 32'h8000_0001;
    reg [7:0] m [0:SIZE-1];
    integer p = 0, w = 0, n, i, k; reg [31:0] at, crc, now = 0; reg [7:0] fault, b; reg ended = 0;
    always @(posedge clk) now <= now + 1;
    function [31:0] crc8(input [31:0] c, input [7:0] b);
        integer j; reg [31:0] r;
        begin
            r = c ^ b;
            for (j = 0; j < 8; j = j + 1) r = r[0] ? (r >> 1) ^ 32'hEDB88320 : r >> 1;
            crc8 = r;
        end
    endfunction
    task dibit(input v, input [1:0] x);
        begin @(posedge clk); while (en) @(posedge clk); #1 dv = v; d = x; @(posedge clk); end
    endtask
    task out(input [7:0] x); for (k = 0; k < 4; k = k + 1) dibit(1, x >> (2 * k)); endtask
    initial begin
        if (!LIVE) begin $readmemh(FILE, m); w = SIZE; end
        while (LIVE && p == w && !ended) @(posedge clk);
        n = p == w ? 0 : {m[p + 4], m[p + 5]};
        while (n != 0) begin
            at = {m[p], m[p+1], m[p+2], m[p+3]}; fault = m[p+6]; p = p + 7;
            while (now < at) @(posedge clk);
            for (i = 0; i < 7; i = i + 1) out(8'h55);
            out(8'hD5); sfd = ~sfd;
            if (LIVE) begin $fdisplay(OUT, "%s %0d", TAG, $time); $fflush(OUT); end
            crc = 32'hFFFFFFFF;
            for (i = 0; i < (fault[2] ? n / 2 : n); i = i + 1) begin out(m[p + i]); crc = crc8(crc, m[p + i]); end
            crc = fault[0] ? crc : ~crc;
            for (i = 0; i < 4 && !fault[2]; i = i + 1) begin
                b = crc >> (8 * i);
                for (k = 0; k < 4; k = k + 1) dibit(!(fault[1] && !k[0]), b >> (2 * k));
            end
            for (i = 0; i < 48; i = i + 1) dibit(0, 0);
            p = p + n;
            while (LIVE && p == w && !ended) @(posedge clk);
            n = p == w ? 0 : {m[p + 4], m[p + 5]};
        end
        over = 1;
    end
endmodule

// The two networks of a test that is there while the simulation runs (sim/cosim.py). Every STEP periods, once `quiet` says that no line of a listener is
// under way, the bench writes "t <periods>" to its standard output and reads lines from its standard input:
//   F <frame>  a frame for port A, as above in hexadecimal; the frames of a port are played in the order in which they come
//   G <frame>  the same for port B
//   C <a> <b>  the cables from now on: 1 in, 0 out. At the start A is in and B out
//   .          goes on;  E  ends the play
// So a test can answer what the unit has just sent. "r <ns>" on the standard output is the instant of the start delimiter of each frame played at port A, "s <ns>"
// at port B. A frame that is played while the cable is out has its line too, and is lost.
module rmii_live #(parameter STEP = 10000, parameter SIZE = 4000000)(input clk, input en, input quiet,
    output [1:0] dv, output [3:0] d, output [1:0] sfd, output over, output reg [1:0] cable = 2'b01);
    localparam IN = 32'h8000_0000, OUT = 32'h8000_0001;
    wire over_a, over_b; assign over = over_a & over_b;
    rmii_player #(.LIVE(1), .TAG("r"), .SIZE(SIZE)) a (.clk(clk), .en(en), .dv(dv[0]), .d(d[1:0]), .sfd(sfd[0]), .over(over_a));
    rmii_player #(.LIVE(1), .TAG("s"), .SIZE(SIZE)) b (.clk(clk), .en(en), .dv(dv[1]), .d(d[3:2]), .sfd(sfd[1]), .over(over_b));
    integer c, got, j, n, ca, cb; reg [7:0] x; reg [8*16-1:0] rest; reg ended = 0;
    task listen;
        begin
            $fdisplay(OUT, "t %0d", a.now); $fflush(OUT);
            c = $fgetc(IN);
            while (c == "F" || c == "G" || c == "C") begin
                if (c == "C") begin got = $fscanf(IN, "%d %d", ca, cb); cable = {cb != 0, ca != 0}; end
                else begin
                    n = 7;
                    for (j = 0; j < n; j = j + 1) begin
                        got = $fscanf(IN, "%2h", x);
                        if (c == "F") a.m[a.w + j] = x; else b.m[b.w + j] = x;
                        if (j == 5) n = 7 + (c == "F" ? {a.m[a.w + 4], x} : {b.m[b.w + 4], x});
                    end
                    if (c == "F") a.w = a.w + n; else b.w = b.w + n;
                    if (a.w >= SIZE || b.w >= SIZE) begin $display("more frames than SIZE has room for"); $finish; end
                end
                got = $fgets(rest, IN);
                c = $fgetc(IN);
            end
            if (c != ".") begin ended = 1; a.ended = 1; b.ended = 1; end           // "E", or the test is gone
            got = $fgets(rest, IN);
        end
    endtask
    always begin
        repeat (STEP) @(posedge clk);
        if (!ended) begin while (!quiet) @(posedge clk); listen; end
    end
endmodule

// Writes each frame of an RMII output as one line, once it is over: time of the start delimiter in ns after the silence before the frame in dibits, bytes in
// hexadecimal, FCS included. TAG comes before it. A frame in which `on` was 0 for a moment is not written: the cable was out.
module rmii_writer #(parameter FILE = "sent.txt", parameter TAG = "")(input clk, input en, input on, input txen, input [1:0] txd);
    integer f, quiet = 1000, before = 0, len = 0, i, at = 0; reg [7:0] b; reg [7:0] m [0:4095]; reg [1:0] n = 0; reg body = 0, was = 0, whole = 1;
    initial f = $fopen(FILE, "w");
    always @(posedge clk) if (en) begin
        was <= txen;
        if (txen) begin
            if (!was) begin before = quiet; quiet = 0; len = 0; at = 0; whole = 1; end
            if (!on) whole = 0;
            b = {txd, b[7:2]};
            if (!body) begin if (txd == 2'b11) begin body <= 1; n <= 0; at = $time; end end
            else begin n <= n + 1'b1; if (n == 2'd3) begin m[len] = b; len = len + 1; end end
        end else begin
            if (was) begin
                if (whole) begin
                    if (TAG != "") $fwrite(f, "%s ", TAG);
                    $fwrite(f, "%0d %0d ", before, at);
                    for (i = 0; i < len; i = i + 1) $fwrite(f, "%02x", m[i]);
                    $fwrite(f, "\n"); $fflush(f);
                end
                body <= 0;
            end
            quiet = quiet + 1;
        end
    end
endmodule
