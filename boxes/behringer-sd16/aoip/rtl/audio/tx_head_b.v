// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The header bytes in which the packets of the second network differ from those of the first, for each transmit flow: target address (0 to 5), checksum of the
// IPv4 header (24, 25), addresses of the sender (26 to 29) and of the target (30 to 33), target port (36, 37). Everything else in a packet is the same on both
// ports, but for byte 8 of our own address, which audio_tx.v changes, and the check sequence. Written by the processor, other bytes are ignored.
//
// Our IPv4 address is the same in all flows, so it is kept once: the last one written holds. To give another one, stop the flows on port B first.
//
// Another FPGA:
//  - `mem` is a small RAM, 128 x 8, written with `c16` and read without a clock: LUT RAM here, because this FPGA has no block RAM left. Any other memory with a read
//    port of its own will do; `q` has 5 cycles of `clk` from a new `n` on until it is taken.
//  - One network only: leave this file out, and what audio_tx.v does with `b_`.
module tx_head_b (
    input c16, input we, input [2:0] wf, input [5:0] wn, input [7:0] wd,         // flow, byte
    input clk, input [2:0] f, input [5:0] n,
    output reg other = 0, output reg [7:0] q = 0);       // two cycles after `f` and `n`: byte n is another one on port B, and which

    // 14 of the 18 bytes in 16 places: 0 to 5, 24 and 25 at 8 and 9, 30 and 31 at 14 and 15, 32 and 33 at 10 and 11, 36 and 37 at 12 and 13.
    function [3:0] place(input [5:0] n); place = n[5] ? {1'b1, n[2], !n[2], n[0]} : n[3:0]; endfunction
    function is_from(input [5:0] n); is_from = n >= 26 && n < 30; endfunction
    function is_ours(input [5:0] n); is_ours = n < 6 || (n >= 24 && n < 34) || n[5:1] == 5'd18; endfunction

    (* ram_style = "distributed" *) reg [7:0] mem [0:127];
    reg [31:0] from = 0;
    always @(posedge c16) begin
        if (we && is_ours(wn) && !is_from(wn)) mem[{wf, place(wn)}] <= wd;
        if (we && is_from(wn)) case (wn[1:0])
            2'd2: from[7:0] <= wd;
            2'd3: from[15:8] <= wd;
            2'd0: from[23:16] <= wd;
            default: from[31:24] <= wd;
        endcase
    end
    reg [7:0] mq = 0, fq = 0; reg sel = 0;
    always @(posedge clk) begin
        mq <= mem[{f, place(n)}];
        case (n[1:0])
            2'd2: fq <= from[7:0];
            2'd3: fq <= from[15:8];
            2'd0: fq <= from[23:16];
            default: fq <= from[31:24];
        endcase
        sel <= is_from(n); other <= is_ours(n); q <= sel ? fq : mq;
    end
`ifdef SIM
    integer i; initial for (i = 0; i < 128; i = i + 1) mem[i] = 0;
`endif
endmodule
