// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The words of the received frames that wait for the processor: 1,024 of 32 bits in two halves. Port A has both, or with `half` each port has one.
// Who has what is decided in rx_queues.v, what lies where by the queue of each port (eth_rxq.v).
//
// Both ports may write in the same cycle: with `half` each has a memory of its own, and without it only A writes. So there is nobody to wait.
//
// Another FPGA:
//  - Two block RAMs, each with one write port and one read port of different clocks, 32 bits wide: every FPGA has that. This file is the only one of the queue that
//    knows of them.
//  - With more block RAM give each port a memory of its own for good, and leave `half` out here, in eth_rxq.v and in rx_queues.v.
module rx_memory (
    input clk, input half,
    input a_we, input [9:0] a_wa, input [31:0] a_wd,
    input b_we, input [8:0] b_wa, input [31:0] b_wd,     // written with `half` only
    input cclk, input half_c,            // `half` as the reader knows it: it changes while nothing waits
    input port, input [9:0] ra, output [31:0] q);        // the word at `ra` of the ring of port A (0) or B (1), one cycle of `cclk` later

    reg [31:0] lower [0:511];
    reg [31:0] upper [0:511];
`ifdef SIM
    integer i; initial for (i = 0; i < 512; i = i + 1) begin lower[i] = 0; upper[i] = 0; end
`endif
    wire l_we = a_we && (half || !a_wa[9]), u_we = half ? b_we : a_we && a_wa[9];
    wire [8:0] u_wa = half ? b_wa : a_wa[8:0]; wire [31:0] u_wd = half ? b_wd : a_wd;
    always @(posedge clk) if (l_we) lower[a_wa[8:0]] <= a_wd;
    always @(posedge clk) if (u_we) upper[u_wa] <= u_wd;

    reg [31:0] lq = 0, uq = 0; reg up = 0;
    always @(posedge cclk) begin lq <= lower[ra[8:0]]; uq <= upper[ra[8:0]]; up <= port || (!half_c && ra[9]); end
    assign q = up ? uq : lq;
endmodule
