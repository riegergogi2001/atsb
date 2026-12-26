// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// rtl/audio/jitter_ram.v as a block RAM may behave when both ports meet in one word (UG331 v1.8, pages 179 to 181), for tb_conflict:
//  - a read within WINDOW ns of a write on the other port, before or after it, gives any value; the write is good;
//  - two writes that near leave any value in the word, until the next write;
//  - HARSH: a write on the other port also spoils what the last read of that word gave, whenever it comes (table 4-14, WRITE_FIRST).
// "Any value": half of the time a mixture of the bits before and after, which is where a full-scale sample comes from, else random bits.
module jitter_ram #(parameter AW = 11)(
    input wclk, input we, input [AW-1:0] wa, input [33:0] wd,
    input rclk, input rwe, input [AW-1:0] ra, input [33:0] rwd, output reg [33:0] rq = 0);
    // TBPWH + TBPWL of the speed grade -4 is a little over 3 ns.
    localparam real WINDOW = 3.4;
    reg [33:0] mem [0:(1<<AW)-1];
    integer q, seed = 5, reads = 0, writes = 0;          // conflicts so far
    initial for (q = 0; q < (1 << AW); q = q + 1) mem[q] = 0;
    reg [67:0] r;
    function [33:0] any(input [33:0] a, input [33:0] b, input [67:0] m); any = m[67] ? (a & ~m[33:0]) | (b & m[33:0]) : m[33:0]; endfunction
    realtime tw = -100, tr = -100, tc = -100; reg [AW-1:0] aw = 0, ar = 0, ac = 0; reg [33:0] before = 0, cd = 0;
    always @(posedge wclk) if (we) begin
        r = {$random(seed), $random(seed), $random(seed)};
        before = mem[wa]; mem[wa] = wd; tw = $realtime; aw = wa;
        if (wa == ac && tw - tc < WINDOW) begin mem[wa] = any(cd, wd, r); writes = writes + 1; end
        if (wa == ar && (tw - tr < WINDOW
`ifdef HARSH
            || 1'b1
`endif
            )) begin rq = any(before, wd, r); reads = reads + 1; end
    end
    always @(posedge rclk) begin
        r = {$random(seed), $random(seed), $random(seed)};
        rq <= mem[ra]; ar = ra; tr = $realtime;
        if (ra == aw && tr - tw < WINDOW) begin rq <= any(before, mem[ra], r); reads = reads + 1; end
        if (rwe) begin
            cd = rwd; ac = ra; tc = tr;
            if (ra == aw && tr - tw < WINDOW) begin mem[ra] = any(mem[ra], rwd, r); writes = writes + 1; end else mem[ra] = rwd;
        end
    end
endmodule
