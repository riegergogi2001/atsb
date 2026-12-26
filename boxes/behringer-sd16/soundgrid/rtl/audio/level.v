// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Digital level of the 16 inputs and the 12 outputs: one multiplier, one channel per cycle of 16 MHz
// at most.
//
// Each channel has a gain asked for by the processor and the gain in use, which moves towards it by a fixed amount per
// sample and stops on it exactly: a straight ramp, which cannot overshoot. The gain is a multiple of 1/8192 (8192:
// 0 dB, exact copy; 65535: +18 dB). The result is rounded and saturates at full scale, it never wraps.
//
//  - Inputs (channels 0 to 15): the trim that completes the 2.5 dB steps of the relays (fw/sg_gain.c). 16/8192 per
//    sample: 2 dB in 3 ms, 15 dB in 49 ms at 48 kHz. While `trims` is 0 (preamps locked) they stay at 0 dB, whatever
//    the processor has written. With `quiet` they are silent, and come back in 512 samples, 5 ms at 96 kHz.
//  - Outputs (16 to 27): the +18 / +24 choice, which the firmware leaves out for the digital ones from 24 on, and
//    the ends of a gap. A missing sample (`hole`) is replaced by the previous output fading to zero, 1/16 per sample. When samples come back their gain starts again from zero, 64/8192
//    per sample, and what is left of that fade is added: no step at either end. 0 dB is reached after 128 samples.
//    The fade x (15/16)^n and the ramp n/128 add up to full scale at most, but for a last 0.03 % at the end of the ramp,
//    which saturates. The start of a stream is the same, from silence.
//
// The gains are stored XOR 0 dB: the memories are zero after configuration, so every channel starts at 0 dB.
// Result three cycles after the sample. A channel may come back after 3 cycles, it does so once per sample.
module level (
    input c16,
    input we, input [4:0] wa, input [15:0] wg,           // gain asked for channel wa
    input trims,                                         // the inputs follow their gain
    input quiet,                                         // the inputs are silent, at once; then their gain rises from zero
    input v, input [4:0] ch, input [23:0] x,             // one sample
    input live, input hole,                              // outputs: a stream feeds it; this sample is missing
    output reg qv = 0, output reg [4:0] qch = 0, output reg [23:0] q = 0,
    output reg [23:0] qm = 0);                           // for the meters: outputs before their gain, see below

    localparam [15:0] UNITY = 16'd8192, IN_STEP = 16'd16, OUT_STEP = 16'd64;

    (* ram_style = "distributed" *) reg [15:0] want [0:31];
    (* ram_style = "distributed" *) reg [15:0] used [0:31];
    (* ram_style = "distributed" *) reg [23:0] prev [0:15];  // last value given to each output
    (* ram_style = "distributed" *) reg [23:0] tail [0:15];  // what is left of the fade of its last gap
`ifdef SIM
    integer i;
    initial begin
        for (i = 0; i < 32; i = i + 1) begin want[i] = 0; used[i] = 0; end
        for (i = 0; i < 16; i = i + 1) begin prev[i] = 0; tail[i] = 0; end
    end
`endif
    always @(posedge c16) if (we) want[wa] <= wg ^ UNITY;

    // 1: the state of the channel
    reg v1 = 0, live1 = 0, hole1 = 0, quiet1 = 0;
    reg [4:0] c1 = 0; reg [23:0] x1 = 0, prev1 = 0, tail1 = 0; reg [15:0] want1 = 0, used1 = 0;
    always @(posedge c16) begin
        v1 <= v; c1 <= ch; x1 <= x; live1 <= live; hole1 <= hole; quiet1 <= quiet;
        want1 <= (ch[4] | trims) ? want[ch] ^ UNITY : UNITY;
        used1 <= used[ch] ^ UNITY;
        prev1 <= prev[ch[3:0]]; tail1 <= tail[ch[3:0]];
    end

    // 2: product, next gain, next step of the fade
    wire out1 = c1[4], play1 = out1 ? live1 & !hole1 : !quiet1;
    wire [15:0] step = out1 ? OUT_STEP : IN_STEP;
    wire up = want1 > used1;
    wire [15:0] left = up ? want1 - used1 : used1 - want1;
    wire [15:0] next = left <= step ? want1 : up ? used1 + step : used1 - step;
    always @(posedge c16) if (v1) used[c1] <= (play1 ? next : 16'd0) ^ UNITY;
    wire signed [23:0] from = hole1 ? prev1 : tail1;
    wire signed [23:0] part = from >>> 4;                // at least -1 for a negative value: goes all the way to 0
    wire signed [23:0] fade = (from > 0 && from < 16) ? from - 24'sd1 : from - part;
    wire signed [16:0] gain = {1'b0, used1};
    wire signed [23:0] xs = x1;
    reg signed [40:0] prod = 0; reg signed [23:0] fade2 = 0;
    reg v2 = 0, play2 = 0; reg [4:0] c2 = 0; reg [23:0] x2 = 0;
    always @(posedge c16) begin
        v2 <= v1; c2 <= c1; x2 <= x1; play2 <= play1;
        prod <= xs * gain;
        fade2 <= (out1 && live1) ? fade : 24'sd0;
    end

    // 3: rounding, sum, saturation
    wire signed [40:0] half = prod + 41'sd4096;
    wire [28:0] now2 = play2 ? {half[40], half[40:13]} : 29'd0;   // signs extended by hand: a choice drops them
    wire [28:0] sum = now2 + {{5{fade2[23]}}, fade2};
    wire over = sum[28:23] != {6{sum[28]}};
    wire [23:0] res = over ? {sum[28], {23{~sum[28]}}} : sum[23:0];
    always @(posedge c16) begin
        qv <= v2; qch <= c2; q <= res;
        // The panel shows the outputs in dB below the full scale chosen: their meters do not follow +18 / +24.
        qm <= (c2[4] && play2) ? x2 : res;
        if (v2 && c2[4]) begin prev[c2[3:0]] <= res; tail[c2[3:0]] <= fade2; end
    end
endmodule
