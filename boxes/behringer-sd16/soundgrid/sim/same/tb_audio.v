// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// rtl/audio/audio.v beside the one of an earlier commit (old_audio), same wires: every output must be the same in every cycle.
// Received: packets of the streams that it plays, at 8, 16 or 32 samples, for outputs 1 to 12, with dates around the one being played;
// some corrupted, cut at any dibit, too long, with a wrong header byte, for others, or right behind each other, in both phases of
// the 100 MHz clock. Sent: four streams of random sizes and channels, with the queue of the processor in the way.
// DIV: 16 MHz cycles per sample: 363, 333, 181 or 167. The set-up changes 40 times, as fw/audio.c does it: streams off first.
// Prints OK or FAILED.
module tb_audio_same;
    integer seed = `SEED, diff = 0, cycles = 0, frames = 0;
    function integer rnd(input integer n); rnd = $unsigned($random(seed)) % n; endfunction
    reg clk = 0; always #5 clk = ~clk;
    reg c16 = 0; initial #(`SEED) forever #31.25 c16 = ~c16;
    reg tgl = 0; always @(posedge clk) tgl <= ~tgl;
    localparam [47:0] MAC = 48'h010038445302;

    reg [8:0] div = 0; reg tick = 0, tick1 = 0; reg [31:0] st = 1000; reg [383:0] adc = 0; integer c;
    always @(posedge c16) begin
        tick <= div == `DIV - 1; tick1 <= tick;
        div <= div == `DIV - 1 ? 9'd0 : div + 1'b1;
        if (tick) st <= st + 1;
        if (tick1) for (c = 0; c < 12; c = c + 1) adc[32*c +: 32] <= $random(seed);
    end

    reg en = 0, dv = 0; reg [1:0] d = 0;
    reg we = 0, re = 0, srd = 0, quiet = 0, trims = 1; reg [4:0] ra = 0; reg [31:0] wd = 0;
    wire f_end, f_ok; reg q_idle = 1;
    eth_rxq #(.LW(8)) rxq (.clk(clk), .en(en), .dv(dv), .d(d), .mac(MAC), .n_good(), .n_bad(), .n_lost(), .f_end(f_end), .f_ok(f_ok),
        .cclk(c16), .st(st), .avail(), .len(), .ts(), .raddr(9'd0), .rdata(), .pop(1'b0));
    wire [391:0] a, b;
    audio dut (.c16(c16), .tick(tick), .st(st), .reg_we(we), .reg_re(re), .reg_a(ra), .reg_wd(wd), .reg_rd(a[31:0]), .adc(adc), .dac(a[223:32]),
        .busy(a[224]), .spare_rd(srd), .spare(a[256:225]), .trims(trims), .quiet(quiet), .restart(1'b0), .aes(a[352:257]), .aes_rate(a[354:353]),
        .clk(clk), .rx_en(en), .rx_dv(dv), .rx_d(d), .mac(MAC), .rx_end(f_end), .rx_ok(f_ok), .tx_en(tgl), .txq_idle(q_idle),
        .tx_hold(a[355]), .txen(a[356]), .txd(a[358:357]), .mtx(a[390:359]), .mtt(a[391]));
    old_audio old (.c16(c16), .tick(tick), .st(st), .reg_we(we), .reg_re(re), .reg_a(ra), .reg_wd(wd), .reg_rd(b[31:0]), .adc(adc), .dac(b[223:32]),
        .busy(b[224]), .spare_rd(srd), .spare(b[256:225]), .trims(trims), .quiet(quiet), .restart(1'b0), .aes(b[352:257]), .aes_rate(b[354:353]),
        .clk(clk), .rx_en(en), .rx_dv(dv), .rx_d(d), .mac(MAC), .rx_end(f_end), .rx_ok(f_ok), .tx_en(tgl), .txq_idle(q_idle),
        .tx_hold(b[355]), .txen(b[356]), .txd(b[358:357]), .mtx(b[390:359]), .mtt(b[391]));
    always @(negedge clk) begin
        cycles = cycles + 1;
        if (a !== b) begin diff = diff + 1; if (diff < 5) $display("%0t: %h, before %h", $time, a, b); end
    end
    // The queue of the processor: a frame whenever the audio lets it, now and then
    initial forever begin
        #(rnd(300000)) @(negedge clk);
        if (!a[355] && !a[356]) begin q_idle = 0; #(5000 + rnd(118000)) @(negedge clk) q_idle = 1; end
    end

    // Registers. `wr` and the reads share the bus.
    reg bus = 0;
    task wr(input [4:0] n, input [31:0] v); begin
        while (bus) @(posedge c16); bus = 1;
        @(posedge c16) #1 we = 1; ra = n; wd = v; @(posedge c16) #1 we = 0; bus = 0;
    end endtask
    always begin
        #(rnd(40000)) if (!bus) begin
            bus = 1; @(posedge c16) #1 re = 1; ra = 1 + rnd(31); srd = rnd(9) == 0; @(posedge c16) #1 re = 0; srd = 0; bus = 0;
        end
    end
    reg [31:0] offset = 0, token = 0; reg [7:0] rlg = 0, tlg = 0, lat = 48; integer i, j; reg settled = 0;
    task setup; begin
        settled = 0;
        wr(0, 0); for (i = 8; i < 12; i = i + 1) wr(i, 0);
        #2000000 offset = $random(seed); token = $random(seed); lat = 40 + rnd(120);
        rlg = 0; tlg = 0; for (i = 0; i < 8; i = i + 2) begin rlg[i +: 2] = rnd(3); tlg[i +: 2] = rnd(3); end
        wr(18, {rlg, tlg}); wr(1, offset); wr(2, lat); wr(3, token); wr(28, rnd(4)); wr(29, rnd(2));
        for (i = 0; i < 4; i = i + 1) wr(4 + i, {rnd(8) != 0, 7'd7 + i[6:0], 24'hCCBBA0 + i[23:0]});
        for (i = 0; i < 64; i = i + 1) wr(12, {21'd0, rnd(3) == 0, i[5:0], rnd(4) != 0, 3'd0} | rnd(8));
        for (j = 0; j < 4; j = j + 1) for (i = 0; i < 48; i = i + 1) wr(13, {16'd0, j[1:0], i[5:0], 8'd0} | rnd(256));
        for (i = 0; i < 4; i = i + 1) begin wr(14 + i, $random(seed)); wr(19 + i, $random(seed)); wr(23 + i, rnd(3) ? 0 : $random(seed)); end
        for (i = 0; i < 4; i = i + 1) wr(8 + i, {26'd0, rnd(4) != 0, 5'd0} | (rnd(5) == 0 ? 0 : 1 + rnd(tlg[2*i +: 2] == 2 ? 11 : 16)));
        for (i = 0; i < 28; i = i + 1) wr(27, {11'd0, i[4:0], rnd(3) == 0 ? 16'd0 : 16'd4096 + rnd(8192)});
        quiet = rnd(8) == 0; trims = rnd(8) != 0;
        wr(0, {8'd0, rnd(3) == 0 ? 16'h5A00 : 16'd0, 7'd0, 1'b1}); settled = 1;
    end endtask

    // Wire
    reg half = 0;                        // which cycle of the two carries the dibit; the other one holds anything
    task dibit(input v, input [1:0] x); begin
        @(posedge clk) #1 en = half; if (half) begin dv = v; d = x; end else begin dv = rnd(2); d = rnd(4); end
        @(posedge clk) #1 en = !half; if (!half) begin dv = v; d = x; end else begin dv = rnd(2); d = rnd(4); end
    end endtask
    function [31:0] crc8(input [31:0] x, input [7:0] v); integer n; begin
        crc8 = x ^ v; for (n = 0; n < 8; n = n + 1) crc8 = (crc8 >> 1) ^ (crc8[0] ? 32'hEDB88320 : 0); end endfunction
    reg [7:0] f [0:2047]; reg [31:0] crc, date; integer n, q, kind, cut, s, fpp, ch; reg [31:0] next [0:3];
    task packet; begin
        kind = rnd(20); s = rnd(4); fpp = 8 << rlg[2*s +: 2]; ch = rnd(6) == 0 ? 0 : 1 + rnd(fpp == 32 ? 11 : 16);
        n = ch == 0 ? 60 : 48 + 4 * ch * fpp;
        for (q = 0; q < n; q = q + 1) f[q] = $random(seed);
        for (q = 0; q < 6; q = q + 1) f[q] = MAC >> (8 * q);
        f[9] = 8'hA0 + s; f[10] = 8'hBB; f[11] = 8'hCC; f[12] = 8'h89; f[13] = 8'h08; f[20] = 1; f[21] = 0; f[22] = 1; f[23] = 0; f[24] = 0;
        // most follow each other, some start anywhere around the date being played
        date = next[s]; if ($signed(date - (st + offset)) > 40 || $signed(date - (st + offset)) < -250 || rnd(12) == 0) date = st + offset - rnd(200);
        next[s] = date + fpp;
        for (q = 0; q < 4; q = q + 1) begin f[28 + q] = token >> (8 * q); f[40 + q] = date >> (8 * q); end
        f[44] = fpp; f[45] = 0; f[46] = 7 + s; f[47] = 0;
        // samples of a level that a float can have, a few of any kind
        for (q = 48; q + 3 < n; q = q + 4) if (rnd(50)) begin f[q + 3] = {f[q + 3][7], 7'h3E}; end
        if (kind == 0) f[rnd(48)] = $random(seed);
        if (kind == 1) begin q = 12 + rnd(36); f[q] = f[q] ^ (1 << rnd(8)); end
        if (kind == 2) for (q = n; q < 1400; q = q + 1) f[q] = $random(seed);
        if (kind == 2) n = 1400;
        crc = 32'hFFFFFFFF; for (q = 0; q < n; q = q + 1) crc = crc8(crc, f[q]); crc = ~crc;
        for (q = 0; q < 4; q = q + 1) f[n + q] = crc >> (8 * q);
        if (kind == 3 || kind == 4) begin q = rnd(n + 4); f[q] = f[q] ^ (1 << rnd(8)); end
        cut = kind == 5 || kind == 6 ? rnd(4 * n + 16) : kind == 7 ? rnd(210) : 4 * n + 16;
        for (q = 0; q < (kind == 8 ? rnd(40) : 31); q = q + 1) dibit(1, 2'b01);
        dibit(1, 2'b11);
        for (q = 0; q < cut; q = q + 1) dibit(kind == 9 && q >= cut - 8 ? q[0] : 1'b1, f[q / 4] >> (2 * (q % 4)));
        if (kind == 10) dibit(1, rnd(4));
        frames = frames + 1; s = rnd(4);
        for (q = 0; q < (s == 0 ? rnd(4) : s == 1 ? 48 : rnd(3000)); q = q + 1) dibit(0, 0);
        if (rnd(30) == 0) half = !half;
    end endtask
    initial begin
        for (i = 0; i < 4; i = i + 1) next[i] = 0;
        #10000 repeat (40) begin setup; repeat (40) packet; end
        $display("audio, %0d cycles a sample, seed %0d: %0d frames, %0d taken, %0d sent, %0d cycles, %0d different", `DIV, `SEED, frames,
                 dut.n_rx, dut.n_txr, cycles, diff);
        if (diff == 0 && dut.n_rx > 500 && dut.n_txr > 400) $display("OK"); else $display("FAILED");
        $finish;
    end
endmodule
