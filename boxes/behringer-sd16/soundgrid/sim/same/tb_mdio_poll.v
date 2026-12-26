// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// rtl/eth/mdio_poll.v beside the one of an earlier commit (old_mdio_poll): every output must be the same in every cycle, over 27 rounds of
// reads of random data. Prints OK or FAILED.
module tb_mdio_poll_same;
    integer seed = `SEED, diff = 0, cycles = 0;
    reg clk = 0; always #5 clk = ~clk;
    reg mdi = 1;
    wire [268:0] a, b;                   // {link, rounds, regs, mdoe, mdo, mdc}
    mdio_poll dut (.clk(clk), .mdc(a[0]), .mdo(a[1]), .mdoe(a[2]), .mdi(mdi), .regs(a[258:3]), .rounds(a[266:259]), .link(a[268:267]));
    old_mdio_poll old (.clk(clk), .mdc(b[0]), .mdo(b[1]), .mdoe(b[2]), .mdi(mdi), .regs(b[258:3]), .rounds(b[266:259]), .link(b[268:267]));
    always @(negedge clk) begin
        cycles = cycles + 1; if (a !== b) diff = diff + 1;
        if ($random(seed) % 7 == 0) mdi = $random(seed);
    end
    initial begin
        #40000000 $display("mdio_poll: %0d cycles, %0d rounds, %0d different", cycles, a[266:259], diff);
        if (diff == 0 && a[266:259] > 20) $display("OK"); else $display("FAILED");
        $finish;
    end
endmodule
