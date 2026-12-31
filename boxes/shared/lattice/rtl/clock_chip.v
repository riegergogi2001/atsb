// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The clock chip of the converters (CS2000), set up and fed by the FPGA: for a board on which the settings of the original controller give no clock with our word clock.
// A real DL32 of the new revision showed that (public issue 8 of ATSB, 2026-12-30): AoIP 0.3.5 gave the chip 1 x Fs, trusted the controller for x 512, and measured no clock at all.
// Here the chip gets 64 x Fs and the ratio 8, as on the S32 with our AoIP, whose original FPGA image is that of the DL32. What comes back is 512 x Fs, as everywhere else.
// The chip hears nothing of the controller then, which cannot notice: it only writes to it.
//
// ref64 has the rate of `tick` in sample_clock.v exactly, not nearly: both count the same fraction, (rate + trim / 16384) Hz, from the same crystal. With a rounded step the converters would leave
// the seat of their frame after some days.
module clock_chip #(parameter QUICK = 0)(               // QUICK: settings in 0.4 ms and not 2.3, for benches that end soon. Never on a box
    input clk16, input clk100, input locked,
    input on, input [17:0] rate, input [23:0] trim,      // of the 16 MHz domain, as sample_clock.v has them
    output reg ref64 = 0,
    output reg cs_n = 1, output reg sck = 0, output reg din = 0);

    // ---------------------------------------------------------------- settings, once after the start of the FPGA
    wire pace = QUICK ? clk100 : clk16;
    // At 16 MHz the bus runs at 250 kHz. Through flip-flops, because the lines of s32_cs2000 are made of several bits and may twitch.
    wire cs, serial_clock, serial_data;
    reg [1:0] ready = 0;
    always @(posedge pace) ready <= {ready[0], locked};
    s32_cs2000 settings (.clk(pace), .ready(ready[1]), .cs_n(cs), .cclk(serial_clock), .cdata(serial_data), .done());
    always @(posedge pace) begin cs_n <= cs; sck <= serial_clock; din <= serial_data; end

    // ---------------------------------------------------------------- step, into the 100 MHz domain
    // `held` stands still from one change of `ask` until `took` has answered it.
    reg [32:0] held = 0;
    reg ask = 0, took = 0, on16 = 0;
    (* async_reg = "true" *) reg [1:0] took_s = 0;
    (* async_reg = "true" *) reg [2:0] ask_s = 0;
    (* async_reg = "true" *) reg [1:0] on_s = 0;
    wire [32:0] step = {1'b0, rate, 14'b0} + {{9{trim[23]}}, trim};
    always @(posedge clk16) begin
        on16 <= on;
        took_s <= {took_s[0], took};
        if (took_s[1] == ask && held != step) begin held <= step; ask <= ~ask; end
    end

    // ---------------------------------------------------------------- 64 x Fs, from 100 MHz
    // `count` goes up by two steps a cycle and back by TURN when it has passed 0, and ref64 changes then: 128 x Fs changes in a second. Both sums are ready, so a cycle has one addition.
    localparam signed [35:0] TURN = 36'sd25600000000;    // 16384 x 100 MHz / 64
    reg signed [35:0] count = 0, up = 0, back = 0;
    always @(posedge clk100) begin
        ask_s <= {ask_s[1:0], ask};
        on_s <= {on_s[0], on16};
        if (ask_s[2] != took) begin up <= {2'b0, held, 1'b0}; back <= $signed({2'b0, held, 1'b0}) - TURN; took <= ask_s[2]; end
        if (!on_s[1]) begin count <= -TURN; ref64 <= 0; end
        else begin
            count <= count + (count[35] ? up : back);
            if (!count[35]) ref64 <= ~ref64;
        end
    end
endmodule
