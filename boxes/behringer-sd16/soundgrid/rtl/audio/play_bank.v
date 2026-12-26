// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Playback memory of a group of outputs: the jitter buffer that the receiver fills, and what each output knows of its
// stream. audio.v has one bank for the 8 analogue outputs and one for outputs 9 to 12, the digital ones:
// two memories whose sizes are powers of 2, because XST rounds a single one of 12 x 256 words up to 8 block RAMs.
//
// A slot is 34 of the 36 bits of a block RAM word: the sample as it came (32-bit float) and, above it, bits 8 and 7 of the
// date of the first sample of its packet. They are copied as they are at 100 MHz; the lap of 256 dates that the sample is
// for is worked out from them at 16 MHz. A slot is emptied once played: a sample that came after its date is so seen as
// missing, not played 256 dates later.
// Written for XST: memory described after the block RAM template, no write with a variable index into a vector.
module play_bank #(
    parameter CH = 8, parameter CW = 3)(     // outputs, a power of 2, and its logarithm
    // receiver (clk): a sample for the output and the date `wa`, never the one being played (jitter_ram.v); `first`: a packet begins for
    // that output
    input clk, input we, input first, input [CW+7:0] wa, input [33:0] wd,
    // sequencer (c16): `rd` asks for the slot of output `ch` at the date `date`, `clr` empties it. What it held is on the
    // outputs below two cycles later, with `v`
    input c16, input tick, input step, input rd, input clr, input [CW-1:0] ch, input [8:0] date,
    output reg v = 0, output reg [CW-1:0] vch = 0, output [31:0] sample,
    output live,                             // a stream has fed the output in the last 255 samples
    output empty,                            // no sample for this date
    output gap,                              // the output had run out of samples and plays again
    // samples after the digital level, given to the converters together at the next tick
    input nv, input [CW-1:0] nch, input [23:0] nq, output reg [24*CH-1:0] out = 0);

    // A toggle per packet and per output: the words follow each other at 100 MHz, one per word would be invisible at 16 MHz.
    reg [CH-1:0] fresh = 0;
    integer qf;
    always @(posedge clk) if (first) for (qf = 0; qf < CH; qf = qf + 1) if (wa[CW+7:8] == qf) fresh[qf] <= ~fresh[qf];

    // A slot is marked empty with an exponent of 255, which a real sample never has.
    reg [CW+7:0] ra = 0; reg cl = 0; wire [33:0] rq;
    jitter_ram #(.AW(CW + 8)) jb (.wclk(clk), .we(we), .wa(wa), .wd(wd), .rclk(c16), .rwe(cl), .ra(ra), .rwd({2'd0, 32'h7F800000}), .rq(rq));
    assign sample = rq[31:0];
    // Lap of the sample: bit 8 of its date. A packet is shorter than 128 dates, so it has gone past a multiple of 256 only
    // if bit 7 was 1 at its start and is 0 here.
    wire lap = rq[33] ^ (rq[32] & ~date[7]);
    assign empty = &rq[30:23] || lap != date[8];

    reg [CH-1:0] f1 = 0, f2 = 0, f3 = 0;
    reg [8*CH-1:0] alive = 0;                // countdowns of 8 bits
    wire [8*CH-1:0] alsh = alive >> {vch, 3'b0};
    assign live = alsh[7:0] != 0;
    // `hole` marks an output that played and then ran out; the gap is counted when it plays again. A stream that simply
    // stops is muted after 255 samples and never counts.
    reg [CH-1:0] ran = 0, hole = 0;
    wire [CH-1:0] hosh = hole >> vch;
    assign gap = v && hosh[0] && !empty && live;
    reg v1 = 0; reg [CW-1:0] c1 = 0;
    reg [24*CH-1:0] next = 0;
    integer qa;
    always @(posedge c16) begin
        f1 <= fresh; f2 <= f1; f3 <= f2;
        v1 <= 0; vch <= c1; v <= v1; cl <= 0;
        if (tick) begin
            out <= next;
            for (qa = 0; qa < CH; qa = qa + 1) if (alive[8*qa +: 8] != 0) alive[8*qa +: 8] <= alive[8*qa +: 8] - 1'b1;
        end else if (step) begin
            ra <= {ch, date[7:0]};
            c1 <= ch; v1 <= rd; cl <= clr;
        end
        if (nv) for (qa = 0; qa < CH; qa = qa + 1) if (nch == qa) next[24*qa +: 24] <= nq;
        if (v) for (qa = 0; qa < CH; qa = qa + 1) if (vch == qa) begin
            ran[qa] <= live && (ran[qa] || !empty);
            hole[qa] <= live && ran[qa] && empty;
        end
        for (qa = 0; qa < CH; qa = qa + 1) if (f3[qa] != f2[qa]) alive[8*qa +: 8] <= 8'd255;
    end
endmodule
