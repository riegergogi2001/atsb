// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// AES3 (AES/EBU) transmitter: two pairs of 24-bit channels, for outputs 9 to 12.
//
// Clock: the output of the audio PLL, 512 x Fs at every rate (adda.v), so 4 cycles for each half of a bit cell and one
// AES3 frame for one sample. Nothing here depends on the rate except what the channel status says of it.
//
// A frame is two subframes of 32 slots: preamble (4 slots), 24 bits of audio from the least significant one, validity (0:
// fit for conversion), user bit (0), channel status, even parity over slots 4 to 31. Biphase mark: the line changes at the
// start of each bit, and in its middle for a 1. The preambles break that rule: Z at the start of a block of 192 frames, X at
// any other first subframe, Y at the second one. All of it is written here as changes of the line, so the polarity of the
// line does not matter.
//
// The stream never waits for samples. The frame counter runs by itself; a sample that does not come leaves the last one in
// place, and silence is a normal stream of zeros. Fades and mutes are made before, by level.v.
//
// Channel status, the same in both channels: professional, linear PCM, no emphasis, sample rate, two independent
// channels, 24 bits, CRC. The rate is taken at the start of a block: a block never contradicts its own CRC.
module aes3_tx(
    input aclk,                          // output of the PLL
    input on,                            // the PLL runs (from a flip-flop of any domain). 0: both wires of both pairs low, at once, without a
                                         // clock: a line left at rest would put a direct voltage across a transformer
    input [1:0] rate,                    // {twice the rate, 48 kHz family}: 0 44.1, 1 48, 2 88.2, 3 96 kHz (nearly static)
    // 16 MHz domain
    input c16,
    input [95:0] pcm, input upd,         // 4 channels, first pair first; upd: one cycle at each new set, which then stays
    output [1:0] mon,                    // the lines before the flip-flops of the pads (AES_PINS_OFF in top.v)
    output [1:0] p, output [1:0] n);     // the two pairs, direct and inverted

    reg dt = 0;
    always @(posedge c16) if (upd) dt <= ~dt;

    // ---------------------------------------------------------------- samples to the clock of the PLL
    // A new set comes once per frame, at a moment of the frame that depends on how the PLL has locked, and with one period of
    // 16 MHz of jitter. If it came around the moment when the frame takes it, that jitter would now and then repeat a sample
    // and lose the next. So the set is copied when it is announced, or half a frame later: whichever is far from there. The
    // choice only changes when the copy comes too near.
    reg [2:0] ut = 0;
    reg [8:0] t = 0;                     // cycle of the frame: subframe, slot, half of the bit, 4 cycles
    reg [8:0] wt = 9'd256;               // cycles since the announcement, up to 256
    reg half = 0;
    reg [95:0] hold = 0;
    wire news = ut[2] != ut[1];
    wire copy = half ? wt == 9'd255 : news;
    wire near = t[8:5] == 4'd15 || t[8:5] == 4'd0;
    always @(posedge aclk) begin
        ut <= {ut[1:0], dt};
        if (news) wt <= 0; else if (!wt[8]) wt <= wt + 1'b1;
        if (copy) begin hold <= pcm; if (near) half <= ~half; end
    end

    // ---------------------------------------------------------------- framing
    reg [7:0] fr = 0;                    // frame of the block, 0 to 191
    reg [1:0] rt1 = 2'd1, rt2 = 2'd1, rt = 2'd1;
    wire frame_end = &t, block_end = fr == 8'd191;
    wire [5:0] h = t[7:2];               // half of a bit cell
    wire [4:0] slot = h[5:1];
    wire step = t[1:0] == 2'd3;
    always @(posedge aclk) begin
        t <= t + 1'b1;
        rt1 <= rate; rt2 <= rt1;
        if (frame_end) begin fr <= block_end ? 8'd0 : fr + 1'b1; if (block_end) rt <= rt2; end
    end

    // Channel status, bytes 0 to 4, least significant bit first; bytes 5 to 22 are 0, byte 23 is the CRC.
    wire [39:0] cs = {rt == 2'd3 ? 8'h10 : rt == 2'd2 ? 8'h50 : 8'h00, 8'h00, 8'h2C, 8'h08,
                      rt == 2'd1 ? 8'h85 : rt == 2'd0 ? 8'h45 : 8'h05};
    // CRC over bits 0 to 183, all ones at first, x^8 + x^4 + x^3 + x^2 + 1. c: the bit of this frame, ready long before it.
    reg [7:0] crc = 8'hFF;
    reg c = 0;
    wire sending = fr[7:3] == 5'd23;
    wire [39:0] csh = cs >> fr[5:0];
    always @(posedge aclk) begin
        c <= sending ? crc[0] : fr < 8'd40 && csh[0];
        if (frame_end) crc <= block_end ? 8'hFF : {1'b0, crc[7:1]} ^ (!sending && (crc[0] ^ c) ? 8'hB8 : 8'h00);
    end

    // ---------------------------------------------------------------- line
    // Changes of the line in the 8 halves of a preamble, first one in bit 0.
    wire [7:0] pre = t[8] ? 8'b01101001 : fr == 8'd0 ? 8'b00111001 : 8'b11001001;
    reg [1:0] go = 0;                    // clear of the pads released with the clock
    always @(posedge aclk or negedge on) if (!on) go <= 0; else go <= {go[0], 1'b1};
    genvar i;
    generate for (i = 0; i < 2; i = i + 1) begin : pair
        reg [47:0] sh = 0;               // both channels of the frame, next bit in bit 0
        reg par = 0, chg = 0, line = 0;
        wire b = slot < 5'd28 ? sh[0] : slot == 5'd30 ? c : slot == 5'd31 && par;
        (* IOB = "TRUE" *) reg po = 0;
        (* IOB = "TRUE" *) reg no = 0;
        always @(posedge aclk) begin
            chg <= step && (slot < 5'd4 ? pre[h[2:0]] : !h[0] || b);
            if (step && h[0]) begin
                par <= slot >= 5'd4 && slot != 5'd31 && (par ^ b);
                if (slot >= 5'd4 && slot < 5'd28) sh <= {1'b0, sh[47:1]};
            end
            if (frame_end) sh <= hold[48*i +: 48];
            line <= line ^ chg;
        end
        always @(posedge aclk or negedge go[1])
            if (!go[1]) begin po <= 0; no <= 0; end else begin po <= line; no <= ~line; end
        assign mon[i] = line;
        assign p[i] = po;
        assign n[i] = no;
    end endgenerate
endmodule
