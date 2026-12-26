// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Counts cuts in the sound that are not a fault of the network: an output that plays, then gets exact digital zeros inside
// good packets, then sound again. The source, or a computer on the way, had nothing to send for a moment. It only listens,
// behind the jitter buffer and before the level: the audio is not touched.
//
// A cut: a sample above -54 dBFS, then within 32 samples the first of 32 zeros or more, then a sample that is not zero.
//  - A tone that crosses zero, or a fade that ends, is none: too few zeros, or nothing loud right before them.
//  - A missing or late packet ends the watch: rx_stat.v and the gap counter of audio.v have it already.
//  - 65535 zeros, 0.7 s at 96 kHz, are a pause and not a cut.
// So it sees nothing when anything else, an open microphone for example, is mixed into the output: the count is a minimum.
module cut_watch (
    input c16,
    input v, input [3:0] ch, input [23:0] x,             // one sample of output ch; every output once per sample
    input good,                                          // it came from the network, in time
    input rd,                                            // `q` is read: outputs and longest start again, the count runs on
    output [31:0] q);                                    // [31:20] outputs that had one, [19:10] longest in steps of 16
                                                         // samples, 1023 at most, [9:0] count, wraps

    // Of each output: 0 to 15 zeros in a row; 16 to 21 samples since a loud one, stops at 63; 22 the zeros began soon after it
    (* ram_style = "distributed" *) reg [22:0] past [0:15];
    integer i;
`ifdef SIM
    initial for (i = 0; i < 16; i = i + 1) past[i] = 0;
`endif
    reg v1 = 0, good1 = 0, zero1 = 0, loud1 = 0; reg [3:0] c1 = 0; reg [22:0] p1 = 0;
    always @(posedge c16) begin
        v1 <= v; c1 <= ch; good1 <= good; p1 <= past[ch];
        zero1 <= x == 0; loud1 <= x[23:14] != {10{x[23]}};
    end
    wire [15:0] run = p1[15:0];
    wire [5:0] since = p1[21:16];
    wire soon = run == 0 ? !since[5] : p1[22];
    always @(posedge c16) if (v1)
        past[c1] <= !good1 ? {1'b0, 6'd63, 16'd0} :
                    zero1 ? {soon, since, &run ? run : run + 1'b1} :
                    {1'b0, loud1 ? 6'd0 : &since ? since : since + 1'b1, 16'd0};
    wire cut = v1 && good1 && !zero1 && p1[22] && run[15:5] != 0 && !(&run);

    reg [11:0] outs = 0; reg [9:0] longest = 0, n = 0;
    wire [9:0] len = run[15:14] != 0 ? 10'h3FF : run[13:4];
    assign q = {outs, longest, n};
    always @(posedge c16) begin
        if (rd) begin outs <= 0; longest <= 0; end
        if (cut) begin
            n <= n + 1'b1;
            for (i = 0; i < 12; i = i + 1) if (c1 == i) outs[i] <= 1;
            if (rd || len > longest) longest <= len;
        end
    end
endmodule
