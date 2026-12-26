// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the speed mode of the DAC (rtl/mcu/dac_speed.v). The controller is simulated on its peripheral bus,
// the lines are switched as in rtl/top.v and the DAC is the model of converters.v. Every frame that reaches the
// DAC is recorded whole. Prints OK or WRONG.
module tb_dac_speed;
    reg clk = 0; always #31.25 clk = ~clk;
    reg dbl = 0, run = 0, rst_n = 0, sel0_n = 1, sel1_n = 1, sck = 0, mosi = 0, rp_busy = 0;
    reg [2:0] r0b = 0;
    wire act, ds_cs, ds_sclk, ds_sdo;
    localparam IDLEW = 8;                                // quiet time of 16 us, 16 ms on the board
    dac_speed #(.IDLEW(IDLEW)) dut (.clk(clk), .dbl(dbl), .run(run), .rst_n(rst_n), .sel0_n(sel0_n), .sel1_n(sel1_n),
        .dest_dac(r0b == 3'd3), .rp_busy(rp_busy), .act(act), .cs_n(ds_cs), .sclk(ds_sclk), .sdo(ds_sdo));
    wire cnv = ~sel1_n & (r0b == 2 || r0b == 3);         // as in top.v
    wire sclk = act ? ds_sclk : cnv & sck, sdo = act ? ds_sdo : cnv & mosi;
    wire cs_da_n = act ? ds_cs : ~(~sel1_n & r0b == 3);
    dac_model dac (.rst_n(rst_n), .cs_n(cs_da_n), .cclk(sclk), .cdin(sdo), .mclk(1'b0), .sclk(1'b0), .fs(1'b0), .sdin(1'b0));

    // set-up and hold of each bit (data sheet: 40 and 15 ns), and the frames seen
    integer ok = 1, n = 0, k, m; reg [23:0] seen [0:63]; realtime tr = 0, td = 0;
    always @(posedge sclk) begin tr = $realtime; if (act && $realtime - td < 40) begin ok = 0; $display("set-up"); end end
    always @(sdo) begin td = $realtime; if (act && !cs_da_n && $realtime - tr < 15) begin ok = 0; $display("hold"); end end
    always @(posedge cs_da_n) if (rst_n) begin seen[n] = dac.nb == 24 ? dac.spi : 24'hEEEEEE; n = n + 1; end

    // A selection must come from one sender only: the controller's bits after ours would be one long write.
    reg ours = 0, theirs = 0; integer mixed = 0;
    always @(negedge cs_da_n) begin ours = 0; theirs = 0; end
    always @(posedge sclk) if (!cs_da_n) begin if (act) ours = 1; else theirs = 1; end
    always @(posedge cs_da_n) if (rst_n && ours && theirs) mixed = mixed + 1;
    task register_write; integer f, i; begin             // two frames of 33 bits, SEL0 at 1 for 800 ns between them
        for (f = 0; f < 2; f = f + 1) begin
            sel0_n = 0; #400 for (i = 0; i < 33; i = i + 1) begin #190 sck = 1; #190 sck = 0; end
            #200 sel0_n = 1; #400;
        end end endtask

    task spi(input [2:0] dest, input [23:0] w); integer i; begin
        r0b = dest; #2000 sel1_n = 0; #300;
        for (i = 23; i >= 0; i = i - 1) begin mosi = w[i]; #190 sck = 1; #190 sck = 0; end
        #300 sel1_n = 1; #1500; end endtask
    task controller; begin                               // its start-up of the DAC, as seen on the SD8
        spi(3, 24'h300281); spi(3, 24'h3003C0); spi(3, 24'h300280); end endtask
    task want(input integer count, input [23:0] a, input [23:0] b, input [23:0] c, input [255:0] what); begin
        if (n != count || (count >= 3 && (seen[count-3] != a || seen[count-2] != b || seen[count-1] != c))) begin
            ok = 0; $display("%0s: %0d frames, last %h %h %h", what, n, seen[n-3], seen[n-2], seen[n-1]); end
        n = 0; end endtask

    initial begin
        #1000 rst_n = 1; run = 1; controller; #300000;
        want(3, 24'h300281, 24'h3003C0, 24'h300280, "48 kHz: only the controller writes");
        // To 96 kHz: nothing while normal operation is withdrawn, then the three frames
        run = 0; dbl = 1; #300000 want(0, 0, 0, 0, "muted: nothing");
        run = 1; #10000 want(0, 0, 0, 0, "bus not quiet for long enough");
        #300000 want(3, 24'h300281, 24'h3003C1, 24'h300280, "double speed");
        // The controller sets the converters up again: ours come again after it. Its reads of 0x0F change nothing
        controller; #300000;
        want(6, 24'h300281, 24'h3003C1, 24'h300280, "again after the controller");
        for (k = 0; k < 20; k = k + 1) begin sel0_n = 0; #20000 sel0_n = 1; #20000; end
        spi(2, 24'h9E018B); spi(0, 24'h9E0101); #300000 want(0, 0, 0, 0, "other destinations: nothing");
        // Both chip selects at rest before a frame, and never during a preamp word
        controller; sel0_n = 0; #300000 want(3, 24'h300281, 24'h3003C0, 24'h300280, "register bus busy: waits");
        rp_busy = 1; sel0_n = 1; #300000 want(0, 0, 0, 0, "preamp word: waits");
        rp_busy = 0; #300000 want(3, 24'h300281, 24'h3003C1, 24'h300280, "then writes");
        // The controller cuts in at any point of the sequence: the DAC ends up right all the same
        for (k = 0; k < 90; k = k + 7) begin
            controller; @(posedge act); #(k * 1000 + 37);
            spi(1, 24'hABCDEF);
            #300000;
            if (dac.r02 != 8'h80 || dac.r03 != 8'hC1) begin ok = 0; $display("cut at %0d us: %h %h", k, dac.r02, dac.r03); end
        end
        n = 0;
        // The register write that announces a selection of the DAC starts at any point around the end of the quiet time
        for (k = 0; k < 24; k = k + 1) begin
            run = 0; r0b = 0; rst_n = 0; #20000 rst_n = 1; run = 1; #(4000 + k * 1000);
            register_write; r0b = 3; sel1_n = 0; #400;
            for (m = 23; m >= 0; m = m - 1) begin mosi = 24'h300281 >> m; #190 sck = 1; #190 sck = 0; end
            #200 sel1_n = 1; #1600 controller; n = 0; #300000;
            if (dac.r02 != 8'h80 || dac.r03 != 8'hC1) begin ok = 0; $display("write at %0d us: %h %h", 4 + k, dac.r02, dac.r03); end
        end
        if (mixed != 0) begin ok = 0; $display("%0d selections of the DAC mix both senders", mixed); end
        n = 0;
        // Converters reset: their registers are lost, everything comes again
        rst_n = 0; #10000 rst_n = 1; #300000 want(3, 24'h300281, 24'h3003C1, 24'h300280, "after a reset");
        // Back to 48 kHz without the controller writing: single speed put back, once
        run = 0; dbl = 0; #100000 run = 1; #300000 want(3, 24'h300281, 24'h3003C0, 24'h300280, "single speed");
        #300000 want(0, 0, 0, 0, "48 kHz again: nothing more");
        if (dac.errors != 0) begin ok = 0; $display("DAC model: %0d errors", dac.errors); end
        if (ok) $display("OK"); else $display("WRONG");
        $finish;
    end
endmodule
