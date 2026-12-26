// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of lines 9 to 12 through the audio block: 12 outputs fed
// by the packets that the block sends to itself.
//  - LG = 2: 32 samples, as LV1 sends them: 10 channels in one stream, 2 in another. LG = 1: 16 samples, 12 channels in
//    one stream. HI: 96 kHz, 166 cycles for the 40 steps of the sequencer.
//  - Input c carries {c + 1, date}: a sample lost, repeated, stale or of another channel shows on its own.
//  - Output k plays input 11 - k, so no bit of the map can be missing.
// Checked at every sample: outputs 1 to 12 exact and all of the same date; one damaged packet: a fade and a fade-in on every
// output it fed, no step, and one gap each; lines 9 to 12 at level zero, as the firmware mutes them: 1 to 8 do not notice; meters; levels.
`ifndef LG
`define LG 2
`endif
module tb_aes_lines;
`ifdef HI
    localparam integer CYCLES = 166; localparam [7:0] LAT = 160;
`else
    localparam integer CYCLES = 333; localparam [7:0] LAT = 80;
`endif
    localparam [1:0] LG = `LG; localparam integer FPP = 8 << LG;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg clk = 0; always #5 clk = ~clk;
    reg en = 0; always @(posedge clk) en <= ~en;
    reg [8:0] div = 0; reg tick = 0; reg [31:0] st = 1000;
    wire [31:0] mt = st + 32'd5000, nx = mt + 1;
    reg [383:0] adc = 0; integer k;
    // Top bits: the channel, from 1 to 12, as a signed number of 5 bits: some are negative.
    always @(posedge c16) begin
        tick <= 0;
        if (div == CYCLES - 1) begin
            div <= 0; tick <= 1; st <= st + 1;
            for (k = 0; k < 12; k = k + 1) adc[24*k +: 24] <= {k[3:0] + 4'd1, 4'd0, nx[15:0]};
        end else div <= div + 1;
    end
    reg we = 0, re = 0; reg [4:0] ra = 0; reg [31:0] wd = 0; wire [31:0] rd;
    wire txen, hold; wire [1:0] txd; wire [191:0] dac; wire [95:0] aes; wire f_end, f_ok;
    reg hurt = 0; wire [1:0] rate;
    wire [1:0] rxd = txd ^ {2{hurt}};
    localparam [47:0] MAC = 48'h010038445302;
    eth_rxq #(.LW(8)) rxq (.clk(clk), .en(en), .dv(txen), .d(rxd), .mac(MAC), .n_good(), .n_bad(), .n_lost(),
        .f_end(f_end), .f_ok(f_ok), .cclk(c16), .st(st), .avail(), .len(), .ts(), .raddr(9'd0), .rdata(), .pop(1'b0));
    audio dut (.aes(aes), .aes_rate(rate),
        .c16(c16), .tick(tick), .st(st), .reg_we(we), .reg_re(re), .reg_a(ra), .reg_wd(wd), .reg_rd(rd),
        .adc(adc), .dac(dac), .busy(), .trims(1'b1), .quiet(1'b0), .restart(1'b0), .clk(clk), .rx_en(en), .rx_dv(txen), .rx_d(rxd), .mac(MAC),
        .rx_end(f_end), .rx_ok(f_ok), .tx_en(en), .txq_idle(1'b1), .tx_hold(hold), .txen(txen), .txd(txd),
        .mtx(), .mtt());
    task wr(input [4:0] a, input [31:0] d); begin @(posedge c16); #1 we = 1; ra = a; wd = d; @(posedge c16); #1 we = 0; end endtask
    task rdr(input [4:0] a, output [31:0] v); begin @(posedge c16); #1 re = 1; ra = a; @(posedge c16); #1 re = 0; v = rd; end endtask
    task sound(input integer n); begin repeat (n) @(posedge tick); end endtask

    integer errors = 0;
    task want(input ok, input [60*8-1:0] what); begin
        if (!ok) errors = errors + 1;
        $display("  %-0s: %0s", what, ok ? "right" : "WRONG");
    end endtask

    // ---- every output at every sample
    wire [287:0] all = {aes, dac};
    reg signed [23:0] now [0:11], was [0:11];
    integer exact [0:11], step [0:11], n = 0, o, d, uneven = 0, moved = 0; reg [15:0] age = 0, age0 = 0; reg [15:0] a1;
    wire signed [23:0] full [0:11];
    genvar g; generate for (g = 0; g < 12; g = g + 1) begin : f assign full[g] = {4'd12 - g[3:0], 20'd0}; end endgenerate
    always @(posedge c16) if (tick) begin
        age = mt[15:0] - all[15:0];
        for (o = 0; o < 12; o = o + 1) begin
            now[o] = all[24*o +: 24];
            a1 = mt[15:0] - now[o][15:0];
            if (now[o][23:16] === {4'd12 - o[3:0], 4'd0} && a1 >= LAT && a1 < LAT + 4) begin
                exact[o] = exact[o] + 1;
                if (n > 0 && exact[0] == n + 1 && a1 != age) uneven = uneven + 1;
            end
            d = now[o] - was[o]; if (d < 0) d = -d;
            if (n > 0 && d > step[o]) step[o] = d;
            was[o] = now[o];
        end
        if (n > 0 && age != age0) moved = moved + 1;
        age0 = age; n = n + 1;
    end
    task start; begin @(negedge tick); n = 0; uneven = 0; moved = 0; for (k = 0; k < 12; k = k + 1) begin exact[k] = 0; step[k] = 0; end end endtask
    function same(input integer from, input integer to); begin     // exact at every sample since `start`
        same = n > 190; for (k = from; k <= to; k = k + 1) if (exact[k] != n) same = 0; end
    endfunction
    // The largest step allowed: 1/16 of the level, plus one for the counter, plus rounding.
    function smooth(input integer from, input integer to); begin
        smooth = 1; for (k = from; k <= to; k = k + 1) if (step[k] > (full[k] < 0 ? -full[k] : full[k]) / 16 + 5000) smooth = 0; end
    endfunction

    reg [7:0] h [0:47]; integer i, j; reg [31:0] v, g0; reg ok;
    initial begin
        for (i = 0; i < 48; i = i + 1) h[i] = 0;
        {h[0], h[1], h[2], h[3], h[4], h[5]} = 48'h025344380001;
        {h[7], h[8], h[9], h[10], h[11], h[12], h[13]} = 56'h1cd1aabbcc8908;
        {h[14], h[15], h[16], h[18], h[19], h[20], h[22]} = 56'h01050301100101;
        {h[28], h[29], h[30], h[31], h[44], h[46]} = 48'h785634120007;
        h[44] = FPP;
        #2000 for (j = 0; j < 2; j = j + 1) for (i = 0; i < 48; i = i + 1) wr(13, {16'b0, j[1:0], i[5:0], i == 46 ? 8'd7 + j[7:0] : h[i]});
        wr(1, 32'd5000); wr(2, {24'd0, LAT}); wr(3, 32'h12345678);
        sound(300);
        start; sound(100);
        ok = 1; for (k = 0; k < 12; k = k + 1) if (now[k] !== 0 || step[k] !== 0) ok = 0;
        want(ok, "nothing patched: 12 outputs at zero");
        wr(18, {16'd0, {8{LG}}});
        wr(4, 32'h87ccbbaa); wr(5, 32'h88ccbbaa);        // streams 7 and 8
        // Position p of the first stream carries input p, played by output 11 - p; the second stream has what is left
        for (i = 0; i < 12; i = i + 1) begin
            j = 11 - i;
            wr(12, {21'd0, j[3], (LG == 2 && i >= 10) ? {2'd1, i[3:0] - 4'd10} : {2'd0, i[3:0]}, 1'b1, j[2:0]});
        end
        wr(14, 32'h76543210); wr(19, 32'h0000BA98); wr(15, 32'h000000BA);
        wr(23, LG == 2 ? 32'hFC00 : 32'hF000); wr(24, 32'hFFFC);
        if (LG == 2) begin wr(9, 32'h22); wr(8, 32'h2A); end else wr(8, 32'h2C);
        wr(27, {11'd0, 5'd20, 16'd4096});                // output 5 at +18: the others must not move
        wr(0, 32'h1);
        sound(600); start; sound(1500);
        want(same(0, 3) && same(5, 11), "12 outputs: every sample exact, output 5 at -6 dB apart");
        want(moved == 0 && uneven == 0, "all of the same date, delay constant");
        $display("  delay: %0d samples behind the clock (set: %0d)", age, LAT);
        wr(27, {11'd0, 5'd20, 16'd8192}); sound(100);

        // meters of lines 9 to 12, then of outputs 8 and 1 (their addresses are the old ones)
        ok = 1;
        for (i = 0; i < 4; i = i + 1) begin
            wr(29, 1); rdr(24 + i, v); sound(300); rdr(24 + i, v); wr(29, 0);
            j = full[8 + i]; if (j < 0) j = -j;
            if (v < j - 65536 || v > j + 65536) ok = 0;
        end
        want(ok, "meters of lines 9 to 12");
        rdr(24, v); rdr(31, g0); sound(200); rdr(24, v); rdr(31, g0);
        want(v[23:16] >= 63 && v[23:16] <= 64 && g0[23:16] >= 80 && g0[23:16] <= 81, "meters of outputs 1 and 8");

        // One damaged packet of stream 7
        rdr(2, g0); rdr(4, v); rdr(5, v);
        @(posedge clk) while (!(dut.act && dut.tslot == 0 && dut.k == 14'd32 + 4 * 100)) @(posedge clk);
        start; hurt = 1; #400 hurt = 0;
        sound(LAT + FPP + 300);
        want(smooth(0, 11), "damaged packet: no step on any output");
        ok = 1; for (k = LG == 2 ? 2 : 0; k < 12; k = k + 1) if (n - exact[k] < FPP + 100 || n - exact[k] > FPP + 260) ok = 0;
        want(ok, "damaged packet: the outputs it fed fade out and in again");
        if (LG == 2) want(same(0, 1), "damaged packet: outputs of the other stream do not notice");
        rdr(2, v); want(v - g0 == (LG == 2 ? 10 : 12), "one gap counted for each output that it fed");
        rdr(4, v); want(v == 32'h00010001, "one packet lost in its stream");

        // Mute of the digital outputs, as at a change of rate
        start; for (i = 24; i < 28; i = i + 1) wr(27, {11'd0, i[4:0], 16'd0}); sound(400);
        want(same(0, 7) && smooth(8, 11), "mute: lines 9 to 12 without a step, outputs 1 to 8 exact");
        ok = 1; for (k = 8; k < 12; k = k + 1) if (now[k] !== 0) ok = 0;
        want(ok, "mute: lines 9 to 12 at zero");
        rdr(2, g0);
        start; for (i = 24; i < 28; i = i + 1) wr(27, {11'd0, i[4:0], 16'd8192}); sound(400);
        want(same(0, 7) && smooth(8, 11), "end of the mute: no step");
        start; sound(200); rdr(2, v);
        want(same(0, 11) && v == g0, "end of the mute: 12 outputs exact again, no gap counted");

        // The stream stops: a fade, then silence
        start; wr(8, 0); wr(9, 0); sound(700);
        ok = smooth(0, 11); for (k = 0; k < 12; k = k + 1) if (now[k] !== 0) ok = 0;
        want(ok, "end of the streams: fade, then zero");
        want(rate == 1, "rate said at start-up: 48 kHz"); wr(28, 2); @(posedge c16); #1 want(rate == 2, "rate said: as written");
        if (errors == 0) $display("OK lines 9 to 12"); else $display("FAILED: %0d", errors);
        $finish;
    end
endmodule
