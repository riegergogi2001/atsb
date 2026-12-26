// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the AES3 transmitter (rtl/audio/aes3_tx.v) alone. Every change of the four wires is written to aes.txt with its
// time, in picoseconds; every set of samples given to it to pcm.txt. tests/sim/aes3.py is the receiver: it knows only those
// times. Driven by tests/sim/test_aes3.py.
//
// RATE: sample rate. PHASE: moment of the announcement in the frame, in cycles of the PLL; it then moves by one cycle a
// frame around it, as the 16 MHz clock makes it do. NEWRATE: the rate that the PLL glides to in the middle, in about 150
// frames; what is said of it comes at the start of that. The clock stops at the end.
`ifndef RATE
`define RATE 48000
`endif
`ifndef NEWRATE
`define NEWRATE `RATE
`endif
`ifndef PHASE
`define PHASE 100
`endif
module tb_aes3;
    integer rate = `RATE;
    function [1:0] code(input integer r); code = r == 44100 ? 0 : r == 48000 ? 1 : r == 88200 ? 2 : 3; endfunction
    reg aclk = 0, stop = 0;
    real fs = `RATE;
    always begin #(1.0e9 / 1024.0 / fs) if (!stop) aclk = ~aclk; fs = fs + (rate - fs) / 20000.0; end
    reg c16 = 0; always #31.25 c16 = ~c16;

    reg on = 0, ask = 0; reg [2:0] asked = 0;
    reg [95:0] pcm = 0; reg upd = 0;
    wire [1:0] p, n;
    aes3_tx dut (.aclk(aclk), .on(on), .rate(code(rate)), .c16(c16), .pcm(pcm), .upd(upd), .p(p), .n(n));

    // The sample clock: one toggle a frame, moved by -2 to +2 cycles.
    reg [8:0] ph = 0; integer seed = 7, jit = 0, sets = 0, k, fa, fp;
    wire [8:0] at = `PHASE + jit, far = `PHASE + 256;     // modulo 512: one announcement a frame, whatever the phase
    always @(posedge aclk) begin ph <= ph + 1; if (ph == far) jit = $random(seed) % 3; if (ph == at) ask <= ~ask; end
    always @(posedge c16) begin
        asked <= {asked[1:0], ask}; upd <= 0;
        if (asked[2] != asked[1]) begin
            // counters first, then noise, and the values that a sign or a shift would break
            for (k = 0; k < 4; k = k + 1)
                pcm[24*k +: 24] <= sets < 300 ? {k[3:0] + 4'd1, sets[19:0]} : sets % 50 == 0 ? 24'h800000 : sets % 50 == 1 ? 24'h7FFFFF :
                                   sets % 50 == 2 ? 24'h000001 : $random(seed);
            sets = sets + 1; upd <= 1;
        end
        if (upd) $fwrite(fp, "%0.0f %06x %06x %06x %06x\n", $realtime * 1000.0, pcm[23:0], pcm[47:24], pcm[71:48], pcm[95:72]);
    end
    always @(p or n) $fwrite(fa, "%0.0f %b %b %b %b\n", $realtime * 1000.0, p[0], n[0], p[1], n[1]);

    integer i;
    initial begin
        fa = $fopen("aes.txt", "w"); fp = $fopen("pcm.txt", "w");
        #100000; if (p !== 0 || n !== 0) begin $display("ERROR: a wire is not low before the PLL runs"); $finish; end
        on = 1;
        #(1.0e9 / rate * 800);
        rate = `NEWRATE;
        #(1.0e9 / rate * 1200);
        // The clock stops: all wires low although no edge comes any more.
        stop = 1; #1000 on = 0; #10;
        if (p !== 0 || n !== 0) $display("ERROR: a wire is not low once the PLL has stopped"); else $display("OK wires low without the PLL");
        $finish;
    end
endmodule
