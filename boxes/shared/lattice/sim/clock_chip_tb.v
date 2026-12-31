// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// rtl/clock_chip.v beside sample_clock.v: the settings that the chip gets, 64 periods of its reference for each sample at every rate and trim, never one more or less, and silence when it is off.
`timescale 1ns / 1ps
module tb;
    reg clk16 = 0, clk100 = 0; always #31.25 clk16 = ~clk16; always #5 clk100 = ~clk100;
    reg locked = 0, on = 0; reg [17:0] rate = 48000; reg [23:0] trim = 0;
    wire ref64, cs_n, sck, din, tick;
    clock_chip dut (.clk16(clk16), .clk100(clk100), .locked(locked), .on(on), .rate(rate), .trim(trim), .ref64(ref64), .cs_n(cs_n), .sck(sck), .din(din));
    sample_clock sc (.clk(clk16), .rate(rate), .trim(trim), .ctl({1'b0, on}), .tick(tick), .wclk());
    wire [31:0] ratio; wire on_air;
    clock_chip_model chip (.cs_n(cs_n), .sck(sck), .din(din), .ratio(ratio), .ready(on_air));

    integer edges = 0, ticks = 0, lead, least, most; realtime last = 0, gap, longest = 0, shortest = 1e9;
    always @(posedge ref64) begin
        edges = edges + 1; gap = $realtime - last; last = $realtime;
        if (edges > 2) begin if (gap > longest) longest = gap; if (gap < shortest) shortest = gap; end
    end
    always @(posedge clk16) if (tick) begin
        ticks = ticks + 1; lead = edges - 64 * ticks;
        if (ticks > 2) begin if (lead < least) least = lead; if (lead > most) most = lead; end
    end
    task must(input ok, input [40*8-1:0] what); if (!ok) begin $display("WRONG: %0s, at %0t", what, $time); $finish; end endtask
    // Counted against the samples for 0.1 s: a wrong step runs away. A change of the trim may move it by less than one period.
    task play(input [17:0] r, input signed [23:0] t);
        begin
            on = 0; rate = r; trim = t; #20000 must(ref64 === 0, "reference while off");
            edges = 0; ticks = 0; least = 1000000; most = -1000000; longest = 0; shortest = 1e9;
            on = 1; #50000000 trim = -t; #50000000;
            must(ticks > 4000 && most - least <= 2, "64 periods for each sample");
            must(longest - shortest < 20.1, "even periods");
            $display("%0d Hz, trim %0d: lead %0d to %0d in %0d samples, period %0.0f to %0.0f ns", r, t, least, most, ticks, shortest, longest);
        end
    endtask
    initial begin
        #5000 must(cs_n === 1 && sck === 0 && ref64 === 0, "levels before the start");
        locked = 1; #4000000 must(on_air && ratio == 32'h00800000, "ratio 8 and the output on");
        play(48000, 0); play(44100, 0); play(48000, 24'sd78643); play(44100, -24'sd78643);       // 100 ppm of 48 kHz
        must(on_air && ratio == 32'h00800000, "the settings stay");
        $display("OK clock chip"); $finish;
    end
endmodule
