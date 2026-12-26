// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Losses of each received stream, for the answer to stream.get_rx_status (fw/sg_tables.c): packets that did not become
// playable, and the gaps that they made.
//
// The dates of the packets of a stream follow each other: a date that jumps ahead means packets that never came, or came
// damaged and were dropped. They are counted when the next good one comes. A packet with channels whose first sample
// should already have been played came too late and counts as well; packets that are late one after the other are one
// gap. Counts stop at 65535, and are cleared when they are read. A stream configured again starts afresh: what stops at a
// switch or at a change of rate is no loss.
//
// Also the time to spare of each stream: how many samples before it was due the first sample of a packet was there, the
// smallest value since it was last read. It tells how close a network is to losing packets while nothing is lost yet.
//
// Everything is worked out at 16 MHz. The receiver (100 MHz) gives a toggle per packet and leaves its stream, its date and
// its length as they are for at least 3.8 us after it: they are only copied here, flip-flop to flip-flop.
module rx_stat (
    input c16,
    input pkt,                           // toggle: a packet with a right CRC
    input [1:0] slot, input [31:0] date, // its stream and the date of its first sample
    input [9:0] words,                   // its words after the header, CRC included: 4 for a clock stream, 9 or more with sound
    input [7:0] lg,                      // samples per packet of each stream, 8 << lg (2 bits each)
    input [31:0] play,                   // date being played
    input restart, input rd, input [1:0] a,   // stream `a`: configured again, or counts read
    output [31:0] q,                     // counts of stream `a`: [31:16] gaps, [15:0] packets
    input spare_rd,                      // `spare` is read, and starts again
    output reg [31:0] spare = 32'hFFFFFFFF);  // stream i in bits 8i+7:8i, samples; 0: a packet came too late; 255: none came, or more

    reg [2:0] ps = 0;
    reg [1:0] sl = 0; reg [31:0] d = 0; reg [9:0] w = 0;
    always @(posedge c16) begin ps <= {ps[1:0], pkt}; sl <= slot; d <= date; w <= words; end
    wire ev = ps[2] != ps[1];

    (* ram_style = "distributed" *) reg [31:0] next [0:3];   // date expected from each stream
    reg [3:0] seen = 0, tardy = 0;       // a date is known; the last packet was late
    wire [1:0] lgs = lg >> {sl, 1'b0};
    // 1: distance to the date expected and to the date being played
    reg v1 = 0, k1 = 0, t1 = 0, a1 = 0; reg [1:0] s1 = 0, l1 = 0; reg [31:0] miss = 0, behind = 0;
    // 2: packets. A date in the past (a packet twice, or a new time base) is no loss.
    reg v2 = 0, g2 = 0; reg [1:0] s2 = 0; reg [16:0] n2 = 0;
    wire late = a1 && !behind[31];
    wire [7:0] ahead = late ? 8'd0 : (&behind[31:8] && behind[7:0] != 0) ? -behind[7:0] : 8'd255;
    wire [28:0] pk8 = miss[31:3] >> l1;
    wire [15:0] lost = (!k1 || miss[31]) ? 16'd0 : pk8 > 29'd65535 ? 16'hFFFF : pk8[15:0];

    // Counts in plain vectors, written through constant indexes only (see the note on XST in meter.v).
    reg [63:0] n_lost = 0, n_gap = 0;
    integer i;
`ifdef SIM
    initial for (i = 0; i < 4; i = i + 1) next[i] = 0;
`endif
    reg [15:0] cl, ql, qg;
    always @* case (s2) 2'd0: cl = n_lost[15:0]; 2'd1: cl = n_lost[31:16]; 2'd2: cl = n_lost[47:32]; default: cl = n_lost[63:48]; endcase
    always @* case (a)
        2'd0: begin ql = n_lost[15:0]; qg = n_gap[15:0]; end
        2'd1: begin ql = n_lost[31:16]; qg = n_gap[31:16]; end
        2'd2: begin ql = n_lost[47:32]; qg = n_gap[47:32]; end
        default: begin ql = n_lost[63:48]; qg = n_gap[63:48]; end
    endcase
    assign q = {qg, ql};
    wire [17:0] total = cl + n2;
    always @(posedge c16) begin
        v1 <= ev; s1 <= sl; l1 <= lgs; k1 <= seen[sl]; t1 <= tardy[sl]; a1 <= w[9:3] != 0;
        miss <= d - next[sl]; behind <= play - d;
        if (ev) next[sl] <= d + (32'd8 << lgs);
        v2 <= v1; s2 <= s1; n2 <= lost + late; g2 <= lost != 0 || (late && !t1);
        for (i = 0; i < 4; i = i + 1) begin
            if (ev && sl == i) seen[i] <= 1;
            if (v1 && s1 == i) tardy[i] <= late;
            // As for the counts, a packet in the cycle of a read is for the next one.
            if (v1 && a1 && s1 == i && (spare_rd || ahead < spare[8*i +: 8])) spare[8*i +: 8] <= ahead;
            else if (spare_rd) spare[8*i +: 8] <= 8'd255;
            if (v2 && s2 == i) begin
                n_lost[16*i +: 16] <= |total[17:16] ? 16'hFFFF : total[15:0];
                if (g2 && n_gap[16*i +: 16] != 16'hFFFF) n_gap[16*i +: 16] <= n_gap[16*i +: 16] + 1'b1;
            end
            // A count that comes in the cycle of a read is not in what is read: it stays for the next one.
            if (rd && a == i) begin
                n_lost[16*i +: 16] <= !(v2 && s2 == i) ? 16'd0 : n2[16] ? 16'hFFFF : n2[15:0];
                n_gap[16*i +: 16] <= v2 && s2 == i && g2;
            end
            if (restart && a == i) begin n_lost[16*i +: 16] <= 0; n_gap[16*i +: 16] <= 0; seen[i] <= 0; tardy[i] <= 0; spare[8*i +: 8] <= 8'd255; end
        end
    end
endmodule
