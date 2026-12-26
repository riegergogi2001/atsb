// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Memory of a jitter buffer (play_bank.v): written with the receiver's clock, read and emptied with the converters' side.
//
// In a file of its own because of what a block RAM does when both ports meet in one word, with clocks that have nothing to do with each
// other (UG331, "Dual-Port RAM Conflicts"): a read within one minimum period, about 3 ns, of a write on the other port gives any value,
// and two writes leave any value in the word. This description shows neither. sim/jitter_ram_conflict.v does and takes its place in
// `make test-conflict`; whoever uses the memory keeps the two sides out of one word (audio.v).
// Written after the block RAM template of XST. A read gives what was there before a write on the same port.
module jitter_ram #(parameter AW = 11, parameter W = 34)(
    input wclk, input we, input [AW-1:0] wa, input [W-1:0] wd,
    input rclk, input rwe, input [AW-1:0] ra, input [W-1:0] rwd, output reg [W-1:0] rq = 0);
    reg [W-1:0] mem [0:(1<<AW)-1];
`ifdef SIM
    integer q;
    initial for (q = 0; q < (1 << AW); q = q + 1) mem[q] = 0;
`endif
    always @(posedge wclk) if (we) mem[wa] <= wd;
    always @(posedge rclk) begin if (rwe) mem[ra] <= rwd; rq <= mem[ra]; end
endmodule
