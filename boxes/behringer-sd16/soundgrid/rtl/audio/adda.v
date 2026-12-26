// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Serial link with the converters of the ADDA board: CS5368 (ADC, 8 channels) and CS4385 (DAC, 8 channels), both
// slaves, TDM format (boxes/behringer-sd8/docs/audio-converters-and-preamps.md).
//
// Clocks, derived from the output of the CS2000 PLL (aclk = 512 x Fs, 24.576 MHz at 48 kHz):
//  - BCLK = aclk / 2 = 256 x Fs; MCLK = BCLK (256 x Fs, as required by the value 0x8B that the MCU writes into the
//    CS5368), or aclk if cfg[4] (512 x Fs, test);
//  - FS: one period of BCLK at 1 at the start of each frame of 256 BCLK.
// Frame: 8 slots of 32 bits, MSB first, 24 useful bits left-justified. The MSB of channel 1 comes one BCLK after FS
// rises (cfg[0] = 1, data sheets) or at the same time (cfg[0] = 0).
// The FPGA changes FS and the DAC data on the falling edge of BCLK; it reads the ADC at the end of the bit cell (just
// before the next falling edge), or in the middle if cfg[1].
//
// SD16: two ADCs share the clocks and the frame. din carries inputs 1 to 8 (ball A6), din1 inputs 9 to 16
// (ball B6). The ADC bit is read in the middle of its cell from start-up: at the end, bits are
// misread on the SD8 board (https://github.com/normanalie/OpenStagebox/issues/21).
//
// 88.2 and 96 kHz (dbl = 1): aclk is still 512 x Fs, so 49.152 MHz, and every count below is unchanged. What
// differs, from the data sheets of the CS5368 (DS624F5) and the CS4385 (DS671F2):
//  - MCLK = 128 x Fs (aclk / 4). The ADC finds its speed by itself from MCLK / FS: 256 is single speed, 128 is
//    double speed, with the same undivided MCLK (0x8B) that the controller sets. No write is needed;
//  - FS changes half an aclk period earlier, a quarter of a bit before BCLK falls: the ADC wants FS 20 ns before
//    BCLK rises and half a bit is only 20.3 ns. The DAC wants 5 ns after the previous rise, it gets 10;
//  - the ADC bit is taken half an aclk period (10 ns) after the edge that raises BCLK, not on that edge: the ADC
//    only promises its bit from 5 ns before to 5 ns after BCLK rises at its own pin, and that instant comes back
//    here one round trip later (output buffer, cable, input: 5 to 17 ns). See boxes/behringer-sd16/soundgrid/docs/architecture.md,
//    "Return of the ADC data".
// Capture instant, in quarters of a bit after the FPGA raises BCLK: cfg[1] gives 0 (set) or 2, and cfg[2] moves it
// by one quarter: later at 44.1 and 48 kHz (1, 3), back to 0 or 2 at 88.2 and 96 kHz where 1 and 3 are the default.
//
// Check of the capture. The converters send 24 bits in slots of 32 and zeros in the 8 others. A frame with a 1 among
// these, on either line, was misread: spare_n counts such frames. It only listens. cap changes the capture instant
// while running: it is XORed onto cfg[2:1].
//
// Exchange with the 16 MHz domain: at the end of each frame a snapshot of the 16 samples of the ADCs is taken and
// signalled by a toggle; in the same way the 16 MHz domain signals each new set of 8 samples for the DAC, taken at
// the start of the next frame. As the PLL is locked to the word clock, there is exactly one frame per sample;
// otherwise a sample is repeated or lost now and then, with no other effect.
//
// Seat. Where the 16 MHz sample falls in the frame depends on the instant when the PLL locked. At a hand-over, the jitter
// of the PLL repeats or drops samples, for as long as the lock lasts. So on request (seat_t, a toggle), and only while
// the analogue outputs are muted (mute), the next arrival of a DAC sample sets the cell counter to 128 (or 129, see below): from then
// on the 16 MHz side gives and takes its samples half a frame away from both hand-overs, 10 us at 48 kHz, 5 us at 96 kHz.
// A request made with the outputs open is dropped. The frame being sent is cut: what the ADCs give of it is not passed on.
// At 44.1 and 48 kHz always 128. At 88.2 and 96 kHz 128 or 129, the one that keeps the cell counter in step with MCLK: a
// period of MCLK is two cells there, and FS must rise in the same half of it after every seat. So at every rate the seat is
// the same to within one period of MCLK, 81 ns at 48 and 96 kHz: no finer without a cut or stretched period of MCLK.
// dac_cell tells the cell in which the DAC samples arrive: the seat, then up to 2 cells either way by the 62.5 ns
// steps of the 16 MHz side and the resynchronisation, and what the PLL moves.
module adda(
    input aclk,                          // output of the PLL
    input dbl,                           // 88.2 or 96 kHz (any domain, changes with the converters muted)
    input [7:0] cfg,                     // settings (any domain, nearly static)
    input [1:0] cap,                     // capture instant, XORed onto cfg[2:1] (the same)
    output mclk, output bclk, output fs, output dout, input din, input din1,
    // 16 MHz domain
    input c16,
    input hold,                          // the 16 inputs are being read (audio.v): adc must not change now
    output reg [383:0] adc = 0, output reg adc_new = 0,      // adc_new: one cycle of c16
    input [191:0] dac, input dac_upd,                         // dac_upd: one cycle of c16
    input seat_t, input mute,            // each change of seat_t asks for a seat; mute: analogue outputs muted
    output reg [7:0] dac_cell = 0,       // cell in which the DAC sample before the last one arrived
    output reg [15:0] spare_n = 0,       // frames misread, see above (c16 domain)
    output reg [15:0] frames = 0);                            // frames seen (c16 domain)

    reg [7:0] cf1 = 8'h03, cf = 8'h03;
    reg hi1 = 0, hi = 0;
    always @(posedge aclk) begin cf1 <= cfg ^ {5'b0, cap, 1'b0}; cf <= cf1; hi1 <= dbl; hi <= hi1; end

    // Every output leaves from a flip-flop of its pad, so that BCLK, FS and the data keep the same delay to
    // within about 1 ns: a quarter of a bit is 10 ns at 96 kHz. bc is BCLK for the logic in here.
    reg bc = 0;
    (* IOB = "TRUE" *) reg bclk_o = 0;
    (* IOB = "TRUE" *) reg dout_o = 0;
    assign bclk = bclk_o;
    assign dout = dout_o;

    reg [7:0] n = 0;                     // current bit cell (0 = FS)
    reg mh = 0;                          // half of BCLK, for MCLK, see below
    reg fsr = 0, last_bit = 0;           // FS and its preparation, see below
    wire [7:0] nn = n + 1'b1;
    reg [255:0] dsh = 0, ash = 0, ash1 = 0;  // DAC frame (outgoing) and ADC frames (incoming), MSB first
    reg [191:0] dbuf = 0;                // next frame of the DAC
    reg [383:0] aframe = 0;              // last complete frame of the ADCs
    reg [2:0] ut = 0;                    // "new DAC data" toggle, resynchronised
    reg dt = 0;                          // toggle coming from c16
    reg at = 0;                          // "ADC frame ready" toggle to c16
    // Seat request, resynchronised, waiting for the next DAC sample; cut: this frame was cut by it.
    reg [2:0] st = 0;
    reg [1:0] mu = 0;
    reg pend = 0, cut = 0;
    reg [7:0] na = 0;                    // cell of the last arrival; still for a whole sample when c16 takes it
    wire arrive = ut[2] != ut[1];
    wire seat = arrive & pend & mu[1];
    // ADC data taken in the pad on both edges of aclk: di and di1 on the rising edge, dn and dn1 half a period later.
`ifdef SIM
    reg di = 0, di1 = 0, dn = 0, dn1 = 0;
    always @(posedge aclk) begin di <= din; di1 <= din1; end
    always @(negedge aclk) begin dn <= din; dn1 <= din1; end
`else
    wire di, di1, dn, dn1;
    IDDR2 #(.DDR_ALIGNMENT("NONE")) i0 (.C0(aclk), .C1(~aclk), .CE(1'b1), .D(din), .R(1'b0), .S(1'b0), .Q0(di), .Q1(dn));
    IDDR2 #(.DDR_ALIGNMENT("NONE")) i1 (.C0(aclk), .C1(~aclk), .CE(1'b1), .D(din1), .R(1'b0), .S(1'b0), .Q0(di1), .Q1(dn1));
`endif
    wire late = cf[2] ^ hi;
    wire dq = late ? dn : di, dq1 = late ? dn1 : di1;

    // 8 channels of 24 bits laid out in slots of 32 bits, channel 0 first (explicit concatenations: XST 14.7
    // synthesises part selects in a function badly).
    wire [255:0] dpk = {dbuf[23:0], 8'h0, dbuf[47:24], 8'h0, dbuf[71:48], 8'h0, dbuf[95:72], 8'h0,
                        dbuf[119:96], 8'h0, dbuf[143:120], 8'h0, dbuf[167:144], 8'h0, dbuf[191:168], 8'h0};
    // An ADC bit is stored once per bit cell: at the end of the cell (read on the falling edge of BCLK, stored on
    // the next edge of aclk, cell n - 1), or in the middle (stored on the falling edge, cell n). The frame is
    // complete when the bit of rank 255 is stored: cell 0 with the delay of one bit, 255 without.
    wire mid = cf[1];
    wire store = mid ? bc : !bc;
    wire [7:0] slot = mid ? n : n - 1'b1;
    wire last = slot == (cf[0] ? 8'd0 : 8'd255);
    wire [255:0] nash = {ash[254:0], dq}, nash1 = {ash1[254:0], dq1};
    wire [191:0] nfr = {nash[31:8], nash[63:40], nash[95:72], nash[127:104],
                        nash[159:136], nash[191:168], nash[223:200], nash[255:232]};
    wire [191:0] nfr1 = {nash1[31:8], nash1[63:40], nash1[95:72], nash1[127:104],
                         nash1[159:136], nash1[191:168], nash1[223:200], nash1[255:232]};
    always @(posedge aclk) begin
        ut <= {ut[1:0], dt};
        if (arrive) begin dbuf <= dac; na <= n; end
        st <= {st[1:0], seat_t}; mu <= {mu[0], mute};
        if (!mu[1] || seat) pend <= 0; else if (st[2] != st[1]) pend <= 1;
        bc <= ~bc; bclk_o <= ~bc;
        if (store) begin
            ash <= nash; ash1 <= nash1;
            if (last) begin cut <= 0; if (!cut) begin aframe <= {nfr1, nfr}; at <= ~at; end end
        end
        if (bc) begin                    // falling edge of BCLK: next cell
            n <= nn;
            fsr <= last_bit;
            if (nn == 8'd0) begin
                if (cf[0]) begin dout_o <= 1'b0; dsh <= dpk; end
                else begin dout_o <= dpk[255]; dsh <= {dpk[254:0], 1'b0}; end
            end else begin
                dout_o <= dsh[255]; dsh <= {dsh[254:0], 1'b0};
            end
        end
        if (seat) begin n <= {7'd64, hi & (mh ^ bc)}; cut <= 1; end      // see mh: n[0] stays equal to it
    end

    // Spare bits, ranks 24 to 31 of each slot, looked at one cycle after they are stored: no new path starts at the pads.
    wire [4:0] rank = slot[4:0] - {4'd0, cf[0]};         // rank in its slot of the bit being stored
    reg sp = 0, fin = 0, skip = 0;                       // the bit just stored is a spare one; it ends a frame, a cut one
    reg wrong = 0, et = 0;                               // a 1 seen in this frame; toggle to c16, one per wrong frame
    wire one = sp & (ash[0] | ash1[0]);
    always @(posedge aclk) begin
        sp <= store & rank[4] & rank[3]; fin <= store & last; skip <= cut;
        if (fin) begin wrong <= 0; if ((wrong | one) & ~skip) et <= ~et; end
        else if (one) wrong <= 1;
    end

    // FS: its value after the next rising edge of aclk, taken by the pad on that edge, or half a period before it
    // at 88.2 and 96 kHz. last_bit is n == 255 worked out one cycle ahead: only one LUT is left before the pad,
    // where half a period is all the time there is.
    always @(posedge aclk) last_bit <= n == 8'd255;
    wire fsn = bc ? last_bit : fsr;
    wire fs1 = hi ? fsn : fsr;

    // MCLK: copy of BCLK, or aclk itself, output through a DDR flip-flop (no clock on ordinary logic).
    // At 88.2 and 96 kHz, half of BCLK: mh, always equal to n[0]. Both change on falling edges of aclk.
    // Below, MCLK does not come from mh, so there a seat moves mh to the cell and not the cell to mh.
    always @(posedge aclk) if (seat & ~hi) mh <= 0; else if (bc) mh <= ~mh;
    wire ml = hi ? mh : ~bc;
    wire d0 = cf[4] ? 1'b1 : ml;
    wire d1 = cf[4] ? 1'b0 : ml;
`ifdef SIM
    reg mq = 0, fq = 0;
    always @(posedge aclk) begin mq <= d0; fq <= fsn; end
    always @(negedge aclk) begin mq <= d1; fq <= fs1; end
    assign mclk = mq;
    assign fs = fq;
`else
    ODDR2 #(.DDR_ALIGNMENT("NONE"), .SRTYPE("SYNC")) ofs (.Q(fs), .C0(aclk), .C1(~aclk),
        .CE(1'b1), .D0(fsn), .D1(fs1), .R(1'b0), .S(1'b0));
    ODDR2 #(.DDR_ALIGNMENT("NONE"), .SRTYPE("SYNC")) om (.Q(mclk), .C0(aclk), .C1(~aclk),
        .CE(1'b1), .D0(d0), .D1(d1), .R(1'b0), .S(1'b0));
`endif

    // ---------------------------------------------------------------- 16 MHz domain
    // A frame that ends while the inputs are read one by one waits, 1 us at most: otherwise the first inputs would
    // come from one frame and the others from the next. aframe stays as it is for a whole frame.
    reg [2:0] as = 0, es = 0;
    reg ready = 0;
    always @(posedge c16) begin
        as <= {as[1:0], at}; es <= {es[1:0], et};
        if (es[2] != es[1]) spare_n <= spare_n + 1'b1;
        adc_new <= 0;
        if (as[2] != as[1]) ready <= 1;
        else if (ready && !hold) begin ready <= 0; adc <= aframe; adc_new <= 1; frames <= frames + 1'b1; end
        if (dac_upd) begin dt <= ~dt; dac_cell <= na; end
    end
endmodule
