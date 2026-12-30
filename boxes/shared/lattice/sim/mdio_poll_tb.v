// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The search for the network chips and the rounds behind it (rtl/mdio_init.v, rtl/mdio_poll.v), connected as top.v does with KSZ_PHYS, against two models of a chip on one wire.
// KIND: 0 no chip, 1 LAN8720A, 2 KSZ8081, for A_ and B_ each, with its address and speed. Every combination of cables, and each change from one to another while the rounds run.
// A change is waited for 500 us. The link of one port is read in every fourth frame of 46 us, a lost link stands in the register until it is read once, and the write of the round can come between: 414 us.
// LATE_NS: the second chip wakes that much later. SLOW_NS: no strong pull-up; the line keeps its level for so long after the last one lets go of it. For two chips only.
`timescale 1ns/1ps
module tb;
    reg clk = 0; always #5 clk = ~clk;
    reg nrst = 0, stuck = 0;
    wire mdio;
    wire mdc, mdo, mdoe; wire [255:0] regs; wire [7:0] rounds; wire [1:0] link;
    wire ready, w_mdc, w_mdo, w_mdoe, p_mdc, p_mdo, p_mdoe;
    mdio_init #(.WAIT_CYCLES(2000)) mi (.clk(clk), .run(nrst), .done(ready), .mdc(w_mdc), .mdo(w_mdo), .mdoe(w_mdoe));
    mdio_poll mp (.clk(clk), .enable(ready), .mdc(p_mdc), .mdo(p_mdo), .mdoe(p_mdoe), .mdi(mdio), .regs(regs), .rounds(rounds), .link(link));
`ifdef QUICK
    defparam mp.QUICK = 1;
`endif
    assign mdc = ready ? p_mdc : w_mdc, mdo = ready ? p_mdo : w_mdo, mdoe = ready ? p_mdoe : w_mdoe;
    assign mdio = mdoe ? mdo : 1'bz;

    // A chip that sleeps for a while (LATE_NS) is one that misses the first searches.
    reg [1:0] cable = 0; reg awake = 0;
    localparam A_SPEED = 6, B_SPEED = 5;
    generate
        if (`A_KIND != 0) begin : a phy_model #(.ADDR(`A_ADDR), .KIND(`A_KIND), .SPEED(A_SPEED)) chip (.nrst(nrst), .mdc(mdc), .mdio(mdio), .link(cable[0])); end
        if (`B_KIND != 0) begin : b phy_model #(.ADDR(`B_ADDR), .KIND(`B_KIND), .SPEED(B_SPEED)) chip (.nrst(nrst && awake), .mdc(mdc), .mdio(mdio), .link(cable[1])); end
    endgenerate
`ifdef SLOW_NS
    wire driven = mdoe | a.chip.oe | b.chip.oe;
    reg rest = 1;
    assign (weak1, weak0) mdio = rest;
    always @(mdio or driven) if (driven) rest = mdio;
    always @(negedge driven) begin #(`SLOW_NS) if (!driven) rest = 1; end
`else
    pullup (mdio);
`endif
    localparam CHIPS = (`A_KIND != 0) + (`B_KIND != 0), ONE_AT_ALL = CHIPS == 2 && `A_ADDR == `B_ADDR;
    localparam BOTH = CHIPS == 2 && !ONE_AT_ALL;
`ifndef LATE_NS
`define LATE_NS 0
`endif

    integer wrong = 0;
    task must(input ok, input [8*60-1:0] what);
        if (ok !== 1'b1) begin wrong = wrong + 1; if (wrong < 12) $display("FAILED at %0d us: %0s", $time / 1000, what); end
    endtask

    // Every frame on the wire: a write only to register 0x16 of address 0, with 0x0202, and none at all without a KSZ8081.
    reg [31:0] ones = 0; reg [31:0] f = 0; integer n = 0, writes = 0;
    always @(posedge mdc) begin
        if (n == 0) begin ones <= {ones[30:0], mdio}; if (&ones && !mdio) begin n = 1; f = 0; end end
        else begin
            f = {f[30:0], mdio}; n = n + 1;
            if (n == 32) begin
                if (f[29:28] == 2'b01) begin
                    writes = writes + 1;
                    must(`A_KIND == 2 || `B_KIND == 2, "a write, and there is no KSZ8081");
                    must(f[27:0] == {5'd0, 5'h16, 2'b10, 16'h0202}, "another write than that of B-CAST_OFF");
                end
                n = 0; ones <= 0;
            end
        end
    end
    // Nobody drives against another one once the search is over, not even two chips at the same address.
    reg calm = 0;
    always @(posedge mdc) if (calm) must(mdio !== 1'bx, "two drivers on MDIO");

    function [31:0] who(input integer kind); who = kind == 2 ? 32'h00221561 : kind == 1 ? 32'h0007C0F1 : 32'd0; endfunction
    // The chips in the order in which they answer.
    localparam A_FIRST = `A_KIND != 0;
    localparam [4:0] FIRST = A_FIRST ? `A_ADDR : `B_ADDR;
    integer c, d;
    initial begin
        #1000 nrst = 1;
        #(`LATE_NS) awake = 1;
        #100000 must(link === 2'b00, "a link during the search");
        wait (mp.state == 3);
        calm = 1;
        #1700000;
        for (c = 0; c < 4; c = c + 1) for (d = 0; d < 4; d = d + 1) begin
            cable = c; #500000;
            must(link === (BOTH ? c : 3), "link, before the change");
            cable = d; #500000;
            must(link === (BOTH ? d : 3), "link, after the change");
        end
        if (BOTH) begin                  // a loss shorter than the time between two reads is seen all the same
            cable = 3; #500000 cable = 1; #2000 cable = 3;
            d = 0; for (c = 0; c < 500; c = c + 1) begin #1000 if (link === 2'b01) d = 1; end
            must(d == 1 && link === 2'b11, "a short loss of port B");
        end
        if (CHIPS) begin
            must(regs[16*6 +: 16] === {11'd0, FIRST}, "address of port A");
            must({regs[16*2 +: 16], regs[16*3 +: 16]} === (A_FIRST ? who(`A_KIND) : who(`B_KIND)), "identity of port A");
            if (!BOTH) must({regs[16*7 +: 16], regs[16*4 +: 32], regs[16*0 +: 32]} === 80'd0, "more than the identity of a chip that is not surely alone");
        end else must(regs[127:0] === {16'd0, 16'hFFFF, 96'd0}, "registers of port A without a chip");
        if (BOTH) begin
            must(regs[16*14 +: 16] === `B_ADDR, "address of port B");
            must({regs[16*10 +: 16], regs[16*11 +: 16]} === who(`B_KIND), "identity of port B");
            must(regs[16*7 +: 3] === A_SPEED && regs[16*15 +: 3] === B_SPEED, "speed");
        end else must(regs[255:128] === {16'd0, 16'hFFFF, 96'd0}, "registers of port B without a chip");
        must(`A_KIND == 2 || `B_KIND == 2 ? writes >= 1 : writes == 0, "number of writes");
        if (BOTH) begin                  // a chip that falls silent has no link, and the other one keeps its own
            calm = 0; cable = 3; #500000 awake = 0; #500000 must(link === 2'b01, "a link of a chip that does not answer"); awake = 1;
            // It is back, and has forgotten the write: two rounds later it must be quiet at address 0, and each port have its own link again.
            #3200000 calm = 1;
            for (c = 0; c < 4; c = c + 1) begin cable = c; #500000 must(link === c, "link, after one chip has started again by itself"); end
            must(regs[16*7 +: 3] === A_SPEED && regs[16*15 +: 3] === B_SPEED, "speed, after one chip has started again by itself");
        end
        // A reset of the chips, as after a loss of the clock: all again.
        calm = 0; nrst = 0; #3000 must(link === 2'b00 && !mdoe && regs === {2{16'd0, 16'hFFFF, 96'd0}}, "a link or a register of before in the reset"); nrst = 1; cable = 3;
        #100000 wait (mp.state == 3); #1700000 must(link === 2'b11, "after another reset");
        if (BOTH) must(regs[16*14 +: 16] === `B_ADDR && regs[16*6 +: 16] === `A_ADDR, "addresses after another reset");
        if (wrong) $display("FAILED %0d times", wrong);
        else if (BOTH) $display("OK kinds %0d and %0d at %0d and %0d: %0d writes, link and speed right, all 16 changes of cables", `A_KIND, `B_KIND, `A_ADDR, `B_ADDR, writes);
        else $display("OK kinds %0d and %0d at %0d and %0d: %0d writes, no two answers, so both cables count as plugged in", `A_KIND, `B_KIND, `A_ADDR, `B_ADDR, writes);
        $finish;
    end
    initial #60000000 begin $display("FAILED: no end"); $finish; end
endmodule
