// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The samples of the packets that come in, until the check sequence of each is known and they have been copied: 512 of 24 bits, one memory for both ports.
//
// A packet of port A begins at place 0, one of port B at 256, and B goes on at 0 after 511. Who may use which place, and when, is decided in audio_rx.v.
//
// A sample is written WAIT cycles after it is given (`a_new`, `b_new`), and its value and rank stand still until then. In that time audio_rx.v stops the copy of
// whatever lies in its way, so no sample is ever read after another one has taken its place. One write port for two receivers: when both want it, B waits
// a cycle. Samples of one port are 24 cycles apart, and 36 before the end of the frame, so WAIT may be 20 at the most.
//
// Another FPGA:
//  - A block RAM with one clock, one write and one read port: every FPGA has that. Nothing here is of a maker.
//  - With a block RAM to spare give each port one of its own, OWN = 1, as the S32 has it: A never displaces B then, and each writes when it wants. WAIT may then be 22: B never waits for A.
module packet_memory #(parameter WAIT = 17, parameter OWN = 0)(         // OWN: a memory for each port, and each packet from its place 0 on
    input clk,
    input a_new, input [8:0] a_n, input [23:0] a_d,      // a sample of port A, its rank in the packet
    input b_new, input [8:0] b_n, input [23:0] b_d,
    input b_not,                         // what of B still waits here is not written any more
    input port, input [8:0] rn, output [23:0] q);        // port and rank, one cycle later the sample

    reg [WAIT-1:0] a_t = 0, b_t = 0;     // shift registers: LUTs, where the FPGA has them for that
    always @(posedge clk) begin a_t <= {a_t[WAIT-2:0], a_new}; b_t <= {b_t[WAIT-2:0], b_new}; end
    wire a_we = a_t[WAIT-1];
    generate if (OWN) begin : each
        reg [23:0] mem_a [0:511]; reg [23:0] mem_b [0:511];
        reg [23:0] qa = 0, qb = 0; reg who = 0;
        always @(posedge clk) begin if (a_we) mem_a[a_n] <= a_d; qa <= mem_a[rn]; end
        always @(posedge clk) begin if (b_t[WAIT-1] && !b_not) mem_b[b_n] <= b_d; qb <= mem_b[rn]; end
        always @(posedge clk) who <= port;
        assign q = who ? qb : qa;
`ifdef SIM
        integer j; initial for (j = 0; j < 512; j = j + 1) begin mem_a[j] = 0; mem_b[j] = 0; end
`endif
    end else begin : one
        reg [23:0] mem [0:511];
        reg [23:0] mq = 0; reg b_go = 0;
        wire b_we = (b_t[WAIT-1] || b_go) && !a_we && !b_not;
        wire [8:0] wa = a_we ? a_n : {!b_n[8], b_n[7:0]};
        wire [23:0] wd = a_we ? a_d : b_d;
        always @(posedge clk) b_go <= b_t[WAIT-1] && a_we;
        always @(posedge clk) begin if (a_we || b_we) mem[wa] <= wd; mq <= mem[{rn[8] ^ port, rn[7:0]}]; end
        assign q = mq;
`ifdef SIM
        integer i; initial for (i = 0; i < 512; i = i + 1) mem[i] = 0;
`endif
    end endgenerate
endmodule
