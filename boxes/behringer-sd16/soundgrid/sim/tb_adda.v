// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
`timescale 1ns/1ps
// Bench of the TDM link with the converters (rtl/audio/adda.v), at 48 and 96 kHz, against the models of
// converters.v, through the delays of the board: `tout` from the clock edge in the FPGA to the pin, `cable` each
// way, `tin` from the pin to the capture (set-up time of the input flip-flop, its delay element included).
//
// Checked at each speed with the capture instant chosen at start-up (cfg = 3), for every way the ADC may time its
// data and every plausible round trip: each of the 16 inputs gives its own samples, none lost nor repeated; the
// DAC gets what the 16 MHz side gave, and no set-up or hold time of either converter is broken. Then a table of
// the four capture instants against the round trip (adda_eye.txt), and the switch from one speed to the other.
// Then the counter of misread frames, and the capture instants chosen with `cap` against the same table.
// Prints OK or WRONG.
module tb_adda;
    reg dbl = 0;
    real half = 20.345;                                  // 24.576 MHz, 49.152 at 96 kHz
    reg aclk = 0; always #(half) aclk = ~aclk;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg [7:0] cfg = 8'h03; reg [1:0] cap = 0; wire [15:0] spare_n;
    real tout = 6.3, cable = 1.0, tin = 5.0, skew = 1.0; // skew: FS and data later than BCLK, by the pads
    wire mclk, bclk, fs, dout; reg din = 0, din1 = 0;
    reg hold = 0;                                        // see below
    wire [383:0] adc; wire adc_new; reg [191:0] dac = 0; reg dac_upd = 0; wire [15:0] frames;
    adda dut (.aclk(aclk), .dbl(dbl), .cfg(cfg), .cap(cap), .mclk(mclk), .bclk(bclk), .fs(fs), .dout(dout), .din(din), .din1(din1),
              .c16(c16), .hold(hold), .adc(adc), .adc_new(adc_new), .dac(dac), .dac_upd(dac_upd), .frames(frames),
              .seat_t(1'b0), .mute(1'b1), .dac_cell(), .spare_n(spare_n));

    reg bclk_b = 0, mclk_b = 0, fs_b = 0, dout_b = 0; wire sd0, sd1;
    always @(bclk) bclk_b <= #(tout + cable) bclk;
    always @(mclk) mclk_b <= #(tout + cable) mclk;
    always @(fs) fs_b <= #(tout + cable + skew) fs;
    always @(dout) dout_b <= #(tout + cable + skew) dout;
    always @(sd0) din <= #(cable + tin) sd0;
    always @(sd1) din1 <= #(cable + tin) sd1;
    adc_model #(.FIRST(0)) a0 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd0));
    adc_model #(.FIRST(8)) a1 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd1));
    // Control port of the DAC: written here as the controller, then the FPGA, would (tb_top does it for real).
    reg cs_n = 1, cclk = 0, cdin = 0, rst_n = 0; wire [191:0] played; wire strobe;
    dac_model d (.rst_n(rst_n), .cs_n(cs_n), .cclk(cclk), .cdin(cdin), .mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdin(dout_b),
                 .dout(played), .strobe(strobe));
    task spi(input [7:0] a, input [7:0] v); integer i; reg [23:0] w; begin
        w = {8'h30, a, v}; #1500 cs_n = 0;
        for (i = 23; i >= 0; i = i - 1) begin cdin = w[i]; #250 cclk = 1; #250 cclk = 0; end
        cs_n = 1; end endtask

    // 16 MHz side: every frame of the ADC is checked and its first eight channels go back to the DAC
    // `hold` for 1 us in every 5, at no fixed place in the frame: adc must not move meanwhile.
    reg hold_d = 0; reg [383:0] held = 0; integer moved = 0;
    always begin #4000 @(posedge c16) hold <= 1; #1000 @(posedge c16) hold <= 0; end
    always @(posedge c16) begin held <= adc; hold_d <= hold; if (hold && hold_d && adc != held) moved = moved + 1; end
    integer nok = 0, nbad = 0, dok = 0, dbad = 0, c;
    reg [19:0] last = 0, dlast = 0; reg good, first = 1, dfirst = 1;
    always @(posedge c16) begin
        dac_upd <= 0;
        if (adc_new) begin
            good = first || adc[19:0] == last + 20'd1;
            for (c = 0; c < 16; c = c + 1) if (adc[24*c +: 24] != {c[3:0], adc[19:0]}) good = 0;
            if (good) nok = nok + 1; else nbad = nbad + 1;
            last = adc[19:0]; first = 0;
            dac <= adc[191:0]; dac_upd <= 1;
        end
    end
    always @(strobe) begin
        good = dfirst || played[19:0] == dlast + 20'd1;
        for (c = 0; c < 8; c = c + 1) if (played[24*c +: 24] != {c[3:0], played[19:0]}) good = 0;
        if (good) dok = dok + 1; else dbad = dbad + 1;
        dlast = played[19:0]; dfirst = 0;
    end

    integer fails = 0, eye, rt, q, ft;
    task speed(input d); begin                           // the clock and the DAC change together, as after a mute
        half = d ? 10.1725 : 20.345; dbl = d;
        spi(8'h02, 8'h81); spi(8'h03, d ? 8'hC1 : 8'hC0); spi(8'h02, 8'h80);
        #100000; end endtask
    // one setting for 12 frames, after 5 to settle
    task try_it(input [7:0] c0, input integer e, input real roundtrip, output res); begin
        cfg = c0; a0.eye = e; a1.eye = e;
        tin = 5.0; cable = 1.0; tout = roundtrip - 7.0;
        if (tout < 0.5) begin tout = 0.5; cable = 0.5; tin = roundtrip - 1.5; end
        #(half * 1024 * 5); @(posedge c16) #1 nok = 0; nbad = 0; dok = 0; dbad = 0; first = 1; dfirst = 1;
        a0.errors = 0; a1.errors = 0; d.errors = 0;
        #(half * 1024 * 12);
        res = nok >= 11 && nbad == 0 && dok >= 11 && dbad == 0 && a0.errors == 0 && a1.errors == 0 && d.errors == 0;
    end endtask
    reg res;
    // Frames counted as misread among `nf`, with the capture instant of start-up
    reg [15:0] s0, sd;
    task misread(input integer e, input real roundtrip, input integer nf, input integer lo, input integer hi); begin
        try_it(8'h03, e, roundtrip, res); s0 = spare_n;
        #(half * 1024 * nf); sd = spare_n - s0;
        if (sd < lo || sd > hi) begin
            fails = fails + 1; $display("ADC timing %0d, round trip %0.1f ns: %0d frames of %0d counted as misread", e, roundtrip, sd, nf);
        end end endtask
    reg [15:1] row [0:11];
    task expect_ok(input [7:0] c0, input integer e, input real roundtrip); begin
        try_it(c0, e, roundtrip, res);
        if (!res) begin
            fails = fails + 1;
            $display("%0d kHz, cfg %0d, ADC timing %0d, round trip %0.1f ns: WRONG (ADC %0d good %0d bad, DAC %0d good %0d bad, timing %0d %0d %0d)",
                     dbl ? 96 : 48, c0, e, roundtrip, nok, nbad, dok, dbad, a0.errors, a1.errors, d.errors);
        end end endtask

    initial begin
        ft = $fopen("adda_eye.txt", "w");
        #1000 rst_n = 1;
        speed(0);
        // 48 kHz: the capture on the edge that raises BCLK (cfg 3), and the former one at the end of the bit
        for (rt = 5; rt <= 25; rt = rt + 5) begin expect_ok(8'h03, 1, rt); expect_ok(8'h03, 2, rt); expect_ok(8'h01, 2, rt); end
        $display("48 kHz: %0d wrong", fails);
        // 96 kHz, start-up setting: what the data sheet promises, then the two likely ways to keep it
        speed(1);
        for (rt = 55; rt <= 150; rt = rt + 5) expect_ok(8'h03, 0, rt / 10.0);
        for (rt = 6; rt <= 20; rt = rt + 2) begin expect_ok(8'h03, 1, rt); expect_ok(8'h03, 2, rt); end
        $display("96 kHz: %0d wrong", fails);
        // Table: capture instant (quarters of a bit after BCLK rises), ADC timing, then good or not per round trip
        for (q = 0; q < 4; q = q + 1) for (eye = 0; eye < 3; eye = eye + 1) begin
            $fwrite(ft, "quarter %0d, ADC timing %0d, round trip 2 to 30 ns: ", q, eye);
            for (rt = 2; rt <= 30; rt = rt + 2) begin
                try_it({5'd0, ~q[0], ~q[1], 1'b1}, eye, rt, res); $fwrite(ft, "%s", res ? "#" : "."); row[3 * q + eye][rt / 2] = res;
            end
            $fwrite(ft, "\n");
        end
        $fclose(ft);
        // The same instants through `cap`, start-up setting: 1, 2, 3 = that of cfg 01, 07, 05
        for (q = 1; q < 4; q = q + 1) for (eye = 0; eye < 3; eye = eye + 1) for (rt = 2; rt <= 30; rt = rt + 2) begin
            cap = q; try_it(8'h03, eye, rt, res);
            if (res !== row[3 * (q == 1 ? 3 : q == 2 ? 0 : 2) + eye][rt / 2]) begin
                fails = fails + 1; $display("cap %0d, ADC timing %0d, round trip %0d ns: not as in the table", q, eye, rt);
            end
        end
        cap = 0;
        // Misread frames: none inside the window, each one outside it, each one with a spare bit at 1 on either line
        misread(0, 10.0, 1000, 0, 0); misread(1, 10.0, 100, 0, 0); misread(2, 10.0, 100, 0, 0);
        misread(0, 4.0, 100, 99, 101); misread(0, 18.0, 100, 99, 101);
        a0.spare = 8'h80; misread(0, 10.0, 100, 99, 101); a0.spare = 8'h01; misread(0, 10.0, 100, 99, 101); a0.spare = 0;
        a1.spare = 8'h10; misread(0, 10.0, 100, 99, 101); a1.spare = 0; misread(0, 10.0, 100, 0, 0);
        $display("misread frames: %0d wrong", fails);
        // Back to 48 kHz
        speed(0);
        expect_ok(8'h03, 2, 12.0);
        if (moved != 0) $display("adc changed while held");
        if (fails == 0 && moved == 0) $display("OK"); else $display("WRONG");
        $finish;
    end
endmodule
