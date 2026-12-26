// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Speed mode of the DAC (CS4385) at 88.2 and 96 kHz.
//
// The original controller only knows 44.1 and 48 kHz: it sets the DAC to TDM, single speed (register 0x03 =
// 0xC0), so the FPGA writes double speed (0xC1) over the controller's setting. The automatic mode of the DAC
// (0xC3) would need a write as well, and does not take every MCLK ratio. The ADC needs nothing: a slave CS5368
// finds its speed from its clocks (rtl/audio/adda.v).
//
// Three SPI frames of 24 bits {chip address 0x30, register, value}: power down, format and speed, release. The
// DAC measures its clocks when it is released, so the speed must be written in between. With `dbl` = 0 the same
// frames put 0xC0 back.
//
// When: only if what the DAC holds is not what is wanted. `held` follows that: our own writes, and any selection
// of the DAC by the controller, which leaves single speed. So the sequence comes again by itself each time the
// controller sets the converters up, and never at 44.1 or 48 kHz on a unit that has not left them.
//  - `run` is "normal operation" as the controller sees it. The analogue outputs stay muted for about 0.9 s
//    after it rises; everything here is over within 20 ms of the controller's last write;
//  - the peripheral bus must have been quiet for 2^IDLEW cycles (16 ms), and both buses of the controller must be
//    at rest when a frame starts. A frame lasts 25 us, less than the register write that announces a selection;
//  - if the controller uses either bus all the same, the lines go back to it at once and the whole sequence starts
//    again after the next quiet period. Its register bus counts: a write there announces a selection of the DAC, and a
//    frame of ours still going on would run into it, one long write for the DAC.
// The preamp chain is out of reach: its latch and its output enable do not depend on anything here. Its shift
// registers see this clock, as they see all converter traffic, and are never latched from it.
module dac_speed #(parameter IDLEW = 18)(
    input clk,                           // 16 MHz
    input dbl, input run, input rst_n,   // rst_n: converters out of reset
    input sel0_n, input sel1_n,          // chip selects of the controller, not synchronised
    input dest_dac,                      // register 0x0B designates the DAC
    input rp_busy,                       // the FPGA is sending the preamp word (mcu_bus), or about to
    output reg act = 0,                  // the lines below replace the controller's
    output reg cs_n = 1, output reg sclk = 0, output sdo);

    reg [1:0] s0 = 2'b11, s1 = 2'b11;
    always @(posedge clk) begin s0 <= {s0[0], sel0_n}; s1 <= {s1[0], sel1_n}; end

    reg held = 0;                        // 1: the DAC is in double speed
    reg redo = 0;                        // a sequence was cut short: the DAC may be powered down
    reg [IDLEW:0] idle = 0;              // top bit: quiet for long enough
    reg [1:0] step = 0;                  // frame 0 to 2
    reg [4:0] bits = 0;                  // bits still to send
    reg [3:0] ph = 0;                    // one bit lasts 16 cycles: 1 MHz, clock high in the second half
    reg [23:0] sh = 0;
    reg pause = 0;                       // chip select high between two frames: 32 cycles, 1 us at least
    // register 0x02 = 0x81 power down; 0x03 = 0xC0 single or 0xC1 double speed, TDM; 0x02 = 0x80 release
    wire [15:0] frame = step == 2'd0 ? 16'h0281 : step == 2'd1 ? {15'h01E0, dbl} : 16'h0280;
    assign sdo = act & sh[23];

    always @(posedge clk) begin
        ph <= ph + 1'b1;
        if (!run || !rst_n || !s1[1] || !s0[1]) begin
            idle <= 0; act <= 0; cs_n <= 1; sclk <= 0; step <= 0; pause <= 0;
            if (!rst_n || (!s1[1] && dest_dac)) held <= 0;     // reset value, or written by the controller
            if (!rst_n) redo <= 0; else if (act || step != 0) redo <= 1;
        end else if (!idle[IDLEW]) idle <= idle + 1'b1;
        else if (!act) begin
            sclk <= 0;
            if ((held != dbl || redo || step != 0) && s0[1] && !rp_busy) begin
                act <= 1; cs_n <= 0; ph <= 0; sh <= {8'h30, frame}; bits <= 5'd24;
            end
        end else if (pause) begin        // still ours: nothing else may start between two frames
            if (ph == 4'd15) begin
                bits <= bits - 1'b1;
                if (bits == 5'd1) begin pause <= 0; act <= 0; end
            end
        end else begin
            if (ph == 4'd7) sclk <= 1;                   // data set 8 cycles before, held 8 cycles after
            if (ph == 4'd15) begin
                sclk <= 0; sh <= {sh[22:0], 1'b0}; bits <= bits - 1'b1;
                if (bits == 5'd1) begin
                    cs_n <= 1; pause <= 1; bits <= 5'd2;
                    if (step == 2'd2) begin step <= 0; held <= dbl; redo <= 0; end else step <= step + 1'b1;
                end
            end
        end
    end
endmodule
