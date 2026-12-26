// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the hand-over between the 16 MHz side and the converter frame (rtl/audio/adda.v), for every phase at which the
// audio PLL may lock. FS is the sample rate. The PLL is ideal, 512 x FS, its phase stepped over one sample; with WANDER it
// also moves by +-600 ns, slowly. The 16 MHz side is that of audio.v and top.v: 16 inputs read one by one after the
// tick, a new set of outputs one cycle after it.
// Per phase: one request to seat the frame while the outputs are muted (not with NOSEAT), then 30 samples. No sample may be
// repeated, lost or mixed in either direction, and the place where the outputs arrive must read 126 to 130 (more with WANDER).
// At the pins, FS must rise in the same half of the MCLK period as before the first request, at every phase: at 88.2 and
// 96 kHz MCLK is half of BCLK, so a frame moved by an odd number of cells would change it. The half of MCLK that such a rate
// would use must agree with the cell at 44.1 and 48 kHz too, for the next change of rate.
// Seats: always cell 128 at 44.1 and 48 kHz, 128 or 129 above. While the frame moves, the 16 inputs still come from one frame, and
// they stay in order. Missing are the ADC frame that is cut, the one before if it was just being handed over, and the one after,
// which the model refuses (24'h555555) because its MCLK count is wrong: what the real part gives there is not known.
// Then the request is ignored while the outputs are open. Prints OK or WRONG.
// With NOSEAT the bench measures instead: the cells of arrival at which samples are spoilt, nearest to the middle on both sides.
`ifndef FS
`define FS 48000
`endif
`ifndef STEP
`define STEP 20
`endif
module tb_adda_seat;
    localparam real T = 1.0e9 / `FS;                     // one sample, ns
    reg c16 = 0; always #31.25 c16 = ~c16;
    wire dbl = `FS > 50000;

    // PLL output: every edge from the start of time, so that nothing adds up but `shift`, the phase under test.
    reg aclk = 0; real shift = 0, k = 0, at;
    always begin
        k = k + 1; at = k * T / 1024.0 + shift;
`ifdef WANDER
        at = at + 600.0 * $sin(6.2831853 * k / 1024.0 / 24.0);
`endif
        if (at > $realtime) #(at - $realtime);
        aclk = ~aclk;
    end

    wire tick, mclk, bclk, fs, dout; reg din = 0, din1 = 0;
    sample_clock sc (.clk(c16), .rate(18'd`FS), .trim(24'd0), .ctl(2'b01), .tick(tick), .wclk());
    reg hold = 0; reg [3:0] c = 0; reg tick_d = 0;
    wire [383:0] adc; reg [191:0] dac = 0; wire [15:0] frames;
    reg seat = 0, mute = 1; wire [7:0] dac_cell;
    adda dut (.aclk(aclk), .dbl(dbl), .cfg(8'h03), .cap(2'd0), .mclk(mclk), .bclk(bclk), .fs(fs), .dout(dout), .din(din), .din1(din1),
              .c16(c16), .hold(hold), .adc(adc), .adc_new(), .dac(dac), .dac_upd(tick_d), .frames(frames),
              .seat_t(seat), .mute(mute), .dac_cell(dac_cell), .spare_n());

    reg bclk_b = 0, mclk_b = 0, fs_b = 0, dout_b = 0; wire sd0, sd1;
    always @(bclk) bclk_b <= #7 bclk;
    always @(mclk) mclk_b <= #7 mclk;
    always @(fs) fs_b <= #8 fs;
    always @(dout) dout_b <= #8 dout;
    always @(sd0) din <= #6 sd0;
    always @(sd1) din1 <= #6 sd1;
    adc_model #(.FIRST(0)) a0 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd0));
    adc_model #(.FIRST(8)) a1 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd1));
    reg cs_n = 1, cclk = 0, cdin = 0, rst_n = 0; wire [191:0] played; wire strobe;
    dac_model d (.rst_n(rst_n), .cs_n(cs_n), .cclk(cclk), .cdin(cdin), .mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdin(dout_b),
                 .dout(played), .strobe(strobe));
    task spi(input [7:0] a, input [7:0] v); integer i; reg [23:0] w; begin
        w = {8'h30, a, v}; #1500 cs_n = 0;
        for (i = 23; i >= 0; i = i - 1) begin cdin = w[i]; #250 cclk = 1; #250 cclk = 0; end
        cs_n = 1; end endtask

    // 16 MHz side
    integer nin = 0, bin = 0, nout = 0, bout = 0, q; reg [19:0] f = 0, fl = 0, w = 0, pl = 0; reg good, i1 = 1, o1 = 1;
    integer f_now = 0, f_was = 0; reg mixed = 0, moving = 0;         // the same for the seat, whatever `good` starts from
    always @(posedge c16) begin
        tick_d <= tick;
        if (tick) begin
            w = w + 1; for (q = 0; q < 8; q = q + 1) dac[24*q +: 24] <= {q[3:0], w};
            hold <= 1; c <= 0;
        end else if (hold) begin
            if (c == 0) begin f = adc[19:0]; f_now = f; if (!moving) f_was = f; mixed = 0; good = i1 || f == fl + 20'd1; end
            if (adc[24*c +: 24] != {c, f}) begin good = 0; mixed = 1; end
            c <= c + 1'b1;
            if (c == 15) begin hold <= 0; fl = f; i1 = 0; if (good) nin = nin + 1; else bin = bin + 1; end
        end
    end
    reg ogood;
    always @(strobe) begin
        ogood = o1 || played[19:0] == pl + 20'd1;
        for (q = 0; q < 8; q = q + 1) if (played[24*q +: 24] != {q[3:0], played[19:0]}) ogood = 0;
        pl = played[19:0]; o1 = 0; if (ogood) nout = nout + 1; else bout = bout + 1;
    end

    // Level of MCLK once FS has risen. Both leave the FPGA on the same edge, hence the wait, shorter than half an MCLK period.
    reg mfs = 0; integer mdiff = 0; reg mref = 0, mcheck = 0;
    always @(posedge fs) begin #15 mfs = mclk; if (mcheck && mfs !== mref) mdiff = mdiff + 1; end

    // Cell taken by each seat
    integer n128 = 0, n129 = 0, nelse = 0; reg seated = 0;
    always @(posedge aclk) begin
        if (seated) case (dut.n) 8'd128: n128 = n128 + 1; 8'd129: n129 = n129 + 1; default: nelse = nelse + 1; endcase
        seated <= dut.seat;
    end
    // Inputs around a seat, frame f_now after f_was, one read per sample
    integer torn = 0, missing = 0, most = 0;
    always @(negedge hold) if (moving) begin
        if (adc != {16{24'h555555}}) begin
            if (mixed || f_now < f_was || f_now > f_was + 3) torn = torn + 1;
            if (f_now > f_was) missing = missing + f_now - f_was - 1;
            f_was = f_now;
        end
    end

    // The PLL may move by 1,200 ns between the seat and the reading.
`ifdef WANDER
    integer tol = 1200.0 * 256.0 / T + 2;
`else
    integer tol = 1;
`endif
    // Cells of arrival that spoil samples: the last one below the middle, the first one above it
    integer inlo = -1, inhi = 256, outlo = -1, outhi = 256;
    task spoil(input integer bad, input integer place, inout integer below, inout integer above);
        if (bad != 0) begin if (place < 128) begin if (place > below) below = place; end else if (place < above) above = place; end
    endtask
    integer p, badin = 0, badout = 0, badn = 0, badm = 0, lo = 255, hi = 0; reg [7:0] was; reg ok;
    initial begin
        #1000 rst_n = 1; spi(8'h02, 8'h81); spi(8'h03, dbl ? 8'hC1 : 8'hC0); spi(8'h02, 8'h80); #(6 * T);
        mref = mfs;
        for (p = 0; p * `STEP < T; p = p + 1) begin
            // Seated, the frame starts from the same place each time: the whole phase is added. Else one step is.
`ifdef NOSEAT
            shift = shift + `STEP;
`else
            shift = shift + p * `STEP;
            #(6 * T) @(posedge c16) seat <= ~seat; moving = 1; missing = 0;     // 6: the ADC model has forgotten the jump of the clock
`endif
            #(6 * T) moving = 0; if (missing > most) most = missing; nin = 0; bin = 0; nout = 0; bout = 0; i1 = 1; o1 = 1; mdiff = 0; mcheck = 1;
            #(30 * T) mcheck = 0;
            if (mdiff != 0 || dut.mh !== dut.n[0]) badm = badm + 1;
            if (bin != 0) badin = badin + 1;
            if (bout != 0) badout = badout + 1;
            if (nin < 29 || nout < 29) badn = badn + 1;
            spoil(bin, dac_cell, inlo, inhi); spoil(bout, dac_cell, outlo, outhi);
            if (dac_cell < lo) lo = dac_cell; if (dac_cell > hi) hi = dac_cell;
        end
        $display("%0d Hz, %0d phases: %0d with a wrong input sample, %0d with a wrong output sample, outputs arrive at cell %0d to %0d, %0d with FS in the other half of MCLK",
                 `FS, p, badin, badout, lo, hi, badm);
`ifdef NOSEAT
        $display("spoilt: inputs at cells up to %0d and from %0d, outputs up to %0d and from %0d", inlo, inhi, outlo, outhi);
        $finish;
`endif
        $display("seats at cell 128: %0d, at 129: %0d, elsewhere: %0d; at most %0d ADC frames missing around one, %0d reads of the inputs mixed or out of order",
                 n128, n129, nelse, most, torn);
        ok = nelse == 0 && most <= 3 && (dbl || n129 == 0) && torn == 0 && badin == 0 && badout == 0 && badn == 0 && badm == 0 && lo >= 127 - tol && hi <= 129 + tol;
        // Outputs open: the request is dropped, also for later.
        @(posedge c16) mute <= 0; shift = shift + T / 4; #(3 * T) was = dac_cell;
        @(posedge c16) seat <= ~seat; #(3 * T) @(posedge c16) mute <= 1; #(4 * T);
        if (dac_cell > was + tol || dac_cell + tol < was || was > 66 + tol || dac_cell > 66 + tol) begin ok = 0; $display("a request with the outputs open moved the frame: cell %0d, then %0d", was, dac_cell); end
        if (ok) $display("OK"); else $display("WRONG");
        $finish;
    end
endmodule
