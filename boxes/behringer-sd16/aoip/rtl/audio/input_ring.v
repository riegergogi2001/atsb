// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The last 32 samples of the 16 inputs, and beside them what the transmitter needs to know about its flows: one block RAM of
// 512 words of 32 bits.
//
//   bits 23:0   sample, at {date[4:0], input[3:0]}
//   bits 31:24  settings, at {flow[2:0], n[5:0]}: n = 0 to 42 the header of the packets, 48 to 55 the input of each slot, 56 size
//
// The two have nothing in common but the block RAM: a sample leaves 12 of its 36 bits free, and the settings in LUTs would
// take some 300 slices. So each half is written by reading the word and writing it back with that half changed, 2 cycles of 16 MHz.
// A sample comes every 8 cycles at most, a store of the processor every 4 at most: one place for each to wait is enough.
//
// Reading (clk): put an address, and 6 cycles later `h` and `s` are right, whatever is written meanwhile. A block RAM gives garbage
// when one port reads a word in the instant when the other writes it, and here a header is read while samples are stored beside
// it. So a half is only believed when two reads in a row agree.
//
// Another FPGA:
//  - This is a TRUE dual port memory of 32 bits: one port reads and writes with `c16`, the other reads with `clk`. The block RAMs of the Spartan-3A do that. Others do not at
//    this width: those of the Lattice ECP5 have two full ports up to 18 bits only and 36 bits with one write and one read port. Look at what the synthesis makes of `mem`:
//    if it builds it from flip-flops, split it.
//  - With block RAM to spare split it anyway: one for the samples (24 bits) and one for the settings (8 bits). Then each has one writer and one reader, the reading and
//    writing back below is not needed, and any FPGA can do it. It is done in one here only because this FPGA has no block RAM left.
//  - The double read stays necessary as long as the two clocks are not related and a word may be read while it is written.
module input_ring (
    input c16,
    input s_we, input [8:0] s_a, input [23:0] s_d,
    input h_we, input [8:0] h_a, input [7:0] h_d,
    input clk, input [8:0] ra,
    output reg [7:0] h = 0, output reg [23:0] s = 0);

    reg [31:0] mem [0:511];
    reg [31:0] aq = 0, q = 0;
    reg s_new = 0, h_new = 0;            // waiting
    reg [8:0] sa = 0, ha = 0, aa = 0; reg [23:0] sd = 0, wd = 0; reg [7:0] hd = 0;
    reg rd = 0, aw = 0, own = 0;         // the word is being read; written; the half that changes is a setting
    always @(posedge c16) begin
        if (aw) mem[aa] <= own ? {wd[7:0], aq[23:0]} : {aq[31:24], wd};
        aq <= mem[aa];
    end
    always @(posedge c16) begin
        rd <= 0; aw <= rd;
        if (!rd) begin
            if (s_new) begin aa <= sa; wd <= sd; own <= 0; s_new <= 0; rd <= 1; end
            else if (h_new) begin aa <= ha; wd <= {16'd0, hd}; own <= 1; h_new <= 0; rd <= 1; end
        end
        if (s_we) begin s_new <= 1; sa <= s_a; sd <= s_d; end
        if (h_we) begin h_new <= 1; ha <= h_a; hd <= h_d; end
    end

    reg [31:0] q1 = 0;
    always @(posedge clk) begin
        q1 <= q;
        if (q[31:24] == q1[31:24]) h <= q[31:24];
        if (q[23:0] == q1[23:0]) s <= q[23:0];
    end
`ifdef SIM
    integer i; initial for (i = 0; i < 512; i = i + 1) mem[i] = 0;
    // The block RAM as its data sheet has it: a read within 5 ns of a write of the same word gives anything.
    realtime tw = -100, tr = -100; reg [8:0] wa = 0, rr = 0; integer hits = 0;      // last write and read: time, word
    always @(posedge c16) if (aw) begin
        tw = $realtime; wa = aa;
        if ($realtime - tr < 5.0 && rr == aa) begin q = $random; hits = hits + 1; end
    end
    always @(posedge clk) begin
        tr = $realtime; rr = ra;
        if ($realtime - tw < 5.0 && wa == ra) begin q <= $random; hits = hits + 1; end else q <= mem[ra];
    end
`else
    always @(posedge clk) q <= mem[ra];
`endif
endmodule
