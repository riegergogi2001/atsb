// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the jitter buffer of the audio block (rtl/audio/audio.v): packets that come after their date, and packets whose
// dates are not multiples of their size. The block receives its own packets, 32 samples of 2 channels:
//  - input 1 carries its date (x 256), so output 1 tells how old each sample is;
//  - input 2 is constant and changes sign every 256 dates, so a sample played one lap late has the wrong sign on output 2.
module tb_late;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg clk = 0; always #5 clk = ~clk;
    reg en = 0; always @(posedge clk) en <= ~en;
    localparam signed [23:0] X = 24'sd4000000;
    reg [8:0] div = 0; reg tick = 0; reg [31:0] st = 1000;
    wire [31:0] mt = st + 32'd5000, nx = mt + 1;
    reg [383:0] adc = 0; reg mute = 0;                   // mute: input 2 sends zeros
    always @(posedge c16) begin
        tick <= 0;
        if (div == 332) begin div <= 0; tick <= 1; st <= st + 1; adc[47:0] <= {mute ? 24'd0 : nx[8] ? X : -X, 4'd0, nx[11:0], 8'd0}; end
        else div <= div + 1;
    end
    reg we = 0, re = 0; reg [4:0] ra = 0; reg [31:0] wd = 0; wire [31:0] rd;
    wire txen, hold; wire [1:0] txd; wire [191:0] dac; wire f_end, f_ok;
    // On the way, 8 is added to the date (bits 3 and 2 of byte 40); the CRC is then wrong, and said to be right.
    reg shift = 0;
    wire [1:0] rxd = txd | {shift && dut.k == 14'd32 + 14'd161 + 14'd1, 1'b0};
    localparam [47:0] MAC = 48'h010038445302;
    eth_rxq #(.LW(8)) rxq (.clk(clk), .en(en), .dv(txen), .d(rxd), .mac(MAC), .n_good(), .n_bad(), .n_lost(),
        .f_end(f_end), .f_ok(f_ok), .cclk(c16), .st(st), .avail(), .len(), .ts(), .raddr(9'd0), .rdata(), .pop(1'b0));
    reg srd = 0; wire [31:0] spare; reg [7:0] s0, s1;
    audio dut (.c16(c16), .tick(tick), .st(st), .reg_we(we), .reg_re(re), .reg_a(ra), .reg_wd(wd), .reg_rd(rd),
        .adc(adc), .dac(dac), .busy(), .trims(1'b1), .quiet(1'b0), .restart(1'b0), .clk(clk), .rx_en(en), .rx_dv(txen), .rx_d(rxd), .mac(MAC),
        .rx_end(f_end), .rx_ok(f_ok | shift), .tx_en(en), .txq_idle(1'b1), .tx_hold(hold), .txen(txen), .txd(txd),
        .mtx(), .mtt(), .spare_rd(srd), .spare(spare));
    task rds(output [7:0] v); begin @(posedge c16); #1 srd = 1; v = spare[7:0]; @(posedge c16); #1 srd = 0; end endtask
    task wr(input [4:0] a, input [31:0] d); begin @(posedge c16); #1 we = 1; ra = a; wd = d; @(posedge c16); #1 we = 0; end endtask
    task rdr(input [4:0] a, output [31:0] v); begin @(posedge c16); #1 re = 1; ra = a; @(posedge c16); #1 re = 0; v = rd; end endtask

    integer on = 0, n = 0, moved = 0, wrong = 0, big = 0, age = -1, i, errors = 0; reg [31:0] v, g0, g1;
    reg [7:0] lat = 80;
    wire signed [23:0] o2 = dac[47:24];
    // What is played now was due 2 ticks ago. The first 40 dates of a lap may still fade the sign of the lap before.
    wire [31:0] due = mt - lat - 32'd2 - (shift ? 32'd8 : 32'd0);
    always @(posedge c16) if (tick && on) begin
        n = n + 1;
        if (((mt[11:0] - dac[19:8]) & 12'hFFF) != age) begin moved = moved + 1; age = (mt[11:0] - dac[19:8]) & 12'hFFF; end
        if (due[7:0] >= 40 && o2 != 0 && (o2 > 0) != due[8]) wrong = wrong + 1;
        if (o2 == X || o2 == -X) big = big + 1;
    end
    task measure; begin
        #10000000 rdr(5'd2, g0); rdr(5'd4, v); n = 0; moved = 0; wrong = 0; big = 0; age = -1; on = 1;
        #40000000 on = 0; rdr(5'd2, v); g0 = v - g0; rdr(5'd4, v);
    end endtask
    task want(input ok, input [40*8-1:0] what); if (!ok) begin errors = errors + 1; $display("ERROR %0s", what); end endtask
    initial begin
        for (i = 0; i < 48; i = i + 1) dut.hdr0[i] = 0;
        {dut.hdr0[0], dut.hdr0[1], dut.hdr0[2], dut.hdr0[3], dut.hdr0[4], dut.hdr0[5]} = 48'h025344380001;
        {dut.hdr0[7], dut.hdr0[8], dut.hdr0[9], dut.hdr0[10], dut.hdr0[11], dut.hdr0[12], dut.hdr0[13]} = 56'h1cd1aabbcc8908;
        {dut.hdr0[14], dut.hdr0[15], dut.hdr0[16], dut.hdr0[18], dut.hdr0[19], dut.hdr0[20], dut.hdr0[22]} = 56'h01050301100101;
        {dut.hdr0[28], dut.hdr0[29], dut.hdr0[30], dut.hdr0[31], dut.hdr0[44], dut.hdr0[46]} = 48'h785634122007;
        #2000 wr(1, 32'd5000); wr(2, 32'd80);
        #6000000 wr(18, 32'h0000AAAA); wr(3, 32'h12345678); wr(4, 32'h87ccbbaa);
        wr(12, {22'b0, 2'd0, 4'd0, 1'b1, 3'd0}); wr(12, {22'b0, 2'd0, 4'd1, 1'b1, 3'd1});
        wr(14, 32'h10); wr(23, 32'hfffc); wr(8, 32'h22); wr(0, 32'h1);
        measure;
        // The first sample of a packet of 32 left the converter 31 samples and its time on the wire before it arrives.
        rds(s0); #20000000 rds(s1);
        $display("time to spare with a delay of 80: %0d samples", s1); want(s1 >= 40 && s1 <= 48, "time to spare");
        lat = 60; wr(2, 32'd60); #5000000 rds(s0); #20000000 rds(s0); want(s1 - s0 == 20, "20 samples of delay less: 20 to spare less");
        lat = 80; wr(2, 32'd80); #5000000;
        $display("in time: %0d samples, age %0d, %0d age(s), %0d of the wrong lap, %0d gaps", n, age, moved, wrong, g0);
        want(moved == 1 && wrong == 0 && g0 == 0 && v == 0 && big == n, "packets in time");
        // The source stops for 100 samples and nothing is lost: a cut on output 2, and no gap.
        rdr(5'd3, v); rdr(5'd2, g0); mute = 1; repeat (100) @(posedge tick); mute = 0; #10000000 rdr(5'd3, v);
        $display("source silent for 100 samples: %0d cut(s), outputs %b, %0d samples or up to 15 more", v[9:0], v[31:20], 16 * v[19:10]);
        want(v == {12'h002, 10'd6, 10'd1}, "silence in good packets");
        rdr(5'd2, v); want(v == g0, "silence is no gap");
        shift = 1; measure;
        $display("dates off by 8: %0d samples, age %0d, %0d age(s), %0d of the wrong lap, %0d gaps", n, age, moved, wrong, g0);
        want(moved == 1 && wrong == 0 && g0 == 0 && v == 0 && big == n, "dates that are not multiples of 32");
        shift = 0; lat = 20; wr(2, 32'd20); measure;
        $display("each packet late for its first samples: %0d samples, %0d of the wrong lap, %0d gaps heard, %0d packets late", n, wrong, g0, v[15:0]);
        rdr(5'd3, g1); want(g1[9:0] == 1, "late packets are no silence");
        want(wrong == 0 && g0 > 100 && v[15:0] >= 59, "late packets"); rds(s0); want(s0 == 0, "late: nothing to spare");
        if (errors == 0) $display("OK late: nothing old is played"); else $display("FAILED");
        $finish;
    end
endmodule
