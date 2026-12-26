// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// The processor and its memories alone (rtl/soc.v) with the program sim/cost.c: how long each call between the mark of its step in the
// debug word and the 0 behind it takes at 16 MHz, against the most that each may. The limits are what was measured plus a half: they keep a call from getting slower
// unseen, they are not the 1 ms of the rule (docs/interfaces.md, rule 5).
module tb;
    reg clk = 0; always #31.25 clk = ~clk;
    reg resetn = 0; initial #1000 resetn = 1;
    wire [127:0] dbg; wire trap;
    soc cpu (.clk(clk), .resetn(resetn), .trap(trap), .rx_avail(1'b0), .rx_len(11'd0), .rx_ts(32'd0), .rx_tc(9'd0), .rx_data(32'd0),
             .tx_clk(1'b0), .tx_ra(8'd0), .tx_busy(1'b0), .tx_on(1'b0), .link(2'b01), .speed(6'd0), .counters(32'd0), .mcu_r0e(32'd0), .pll_mon(32'd0),
             .aud_rd(32'd0), .mb_full(1'b0), .mb_acks(16'd0), .adda_frames(16'd0), .dac_cell(8'd0), .adc_spare(16'd0),
             .pre_on(1'b0), .rx_check(32'd0), .mcu_r0e_n(16'd0), .dna(57'd0), .dna_done(1'b1), .con_clk(1'b0), .con_ra(8'd0),
             .dbg(dbg));

    // us that each step may take
    function integer limit(input integer step);
        case (step)
            1: limit = `LIMIT_1;
            2: limit = `LIMIT_2;
            3: limit = `LIMIT_3;
            4: limit = `LIMIT_4;
            default: limit = `LIMIT_5;
        endcase
    endfunction

    integer step = 0, failed = 0;
    realtime began = 0, took;
    always @(dbg[31:0]) begin
        if (step) begin
            took = ($realtime - began) / 1000.0;
            $display("step %0d %0.0f us of %0d%s", step, took, limit(step), took > limit(step) ? "  FAIL" : "");
            if (took > limit(step)) failed = 1;
        end
        step = dbg[31:0]; began = $realtime;
        if (step == 6) begin
            if (dbg[63:32]) $display("FAIL: the calls did not do what they should, %0d", dbg[63:32]);
            else if (!failed) $display("OK cost");
            $finish;
        end
    end
    always @(posedge trap) begin $display("FAIL: trap"); $finish; end
    initial #400000000 begin $display("FAIL: not finished after 400 ms"); $finish; end
endmodule
