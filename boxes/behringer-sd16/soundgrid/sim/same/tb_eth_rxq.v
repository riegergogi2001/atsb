// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// rtl/eth/eth_rxq.v beside the one of an earlier commit (old_eth_rxq), same wire: every output must be the same in every cycle.
// Frames: SoundGrid with and without tag, IPv4, ARP, others; to all, to us, almost to us; corrupted, cut at any dibit, too long, short, with a bad
// preamble, with DV toggling at the end, one dibit too many; behind each other from no pause at all. The dibits come in either cycle of the
// 100 MHz clock and change over now and then, `en` also twice in a row, as when the ports change. The processor reads fast, slowly or not
// at all, so the queue fills. LW, NET: parameters of the queue. Prints OK or FAILED.
module tb_eth_rxq_same;
    parameter NET = 1, LW = 8;
    localparam [47:0] MAC = 48'h060504030201;
    integer seed = `SEED, diff = 0, cycles = 0, frames = 0, slow = 60;
    function integer rnd(input integer n); rnd = $unsigned($random(seed)) % n; endfunction
    reg clk = 0; always #5 clk = ~clk;
    reg cclk = 0; always #31.25 cclk = ~cclk;
    reg en = 0, dv = 0; reg [1:0] d = 0; reg [31:0] st = 0; always @(posedge cclk) st <= st + 1;
    reg [8:0] ra = 0; reg pop = 0;
    wire [125:0] a, b;                   // {rdata, ts, len, avail, f_ok, f_end, n_lost, n_bad, n_good}
    eth_rxq #(.LW(LW), .NET(NET)) dut (.clk(clk), .en(en), .dv(dv), .d(d), .mac(MAC), .n_good(a[15:0]), .n_bad(a[31:16]), .n_lost(a[47:32]),
        .f_end(a[48]), .f_ok(a[49]), .cclk(cclk), .st(st), .avail(a[50]), .len(a[61:51]), .ts(a[93:62]), .raddr(ra), .rdata(a[125:94]), .pop(pop));
    old_eth_rxq #(.LW(LW), .NET(NET)) old (.clk(clk), .en(en), .dv(dv), .d(d), .mac(MAC), .n_good(b[15:0]), .n_bad(b[31:16]), .n_lost(b[47:32]),
        .f_end(b[48]), .f_ok(b[49]), .cclk(cclk), .st(st), .avail(b[50]), .len(b[61:51]), .ts(b[93:62]), .raddr(ra), .rdata(b[125:94]), .pop(pop));
    always @(negedge clk) begin
        cycles = cycles + 1;
        if (a !== b) begin diff = diff + 1; if (diff < 5) $display("%0t: %h, before %h", $time, a, b); end
    end
    always @(negedge cclk) begin if (a !== b) diff = diff + 1; ra = $random(seed); pop = a[50] && rnd(slow) == 0; end

    function [31:0] crc8(input [31:0] x, input [7:0] v); integer n; begin
        crc8 = x ^ v; for (n = 0; n < 8; n = n + 1) crc8 = (crc8 >> 1) ^ (crc8[0] ? 32'hEDB88320 : 0); end endfunction
    reg half = 0;                        // which cycle of the two carries the dibit; the other one holds anything
    task dibit(input v, input [1:0] x); begin
        @(posedge clk) #1 en = half; if (half) begin dv = v; d = x; end else begin dv = rnd(2); d = rnd(4); end
        @(posedge clk) #1 en = !half; if (!half) begin dv = v; d = x; end else begin dv = rnd(2); d = rnd(4); end
    end endtask
    reg [7:0] f [0:4095]; reg [31:0] crc; integer n, i, j, kind, cut;
    task frame; begin
        kind = rnd(24); n = rnd(3) == 0 ? 60 : rnd(4) == 0 ? rnd(1500) + 20 : 60 + rnd(300);
        if (kind == 1) n = 1000 + rnd(40);
        if (kind == 2) n = 636 + rnd(12);
        if (kind == 3) n = rnd(70);
        if (kind == 22 && rnd(20) == 0) n = 4090;
        for (i = 0; i < n; i = i + 1) f[i] = $random(seed);
        j = rnd(4); for (i = 0; i < 6; i = i + 1) f[i] = j == 0 ? 8'hFF : MAC >> (8 * i);
        if (j == 3 && rnd(2)) f[rnd(6)] = $random(seed);
        j = 12; if (rnd(4) == 0) begin f[12] = 8'h81; f[13] = 0; j = 16; end
        case (rnd(4))
            0, 1: begin f[j] = 8'h89; f[j+1] = 8'h08; end
            2: begin f[j] = 8'h08; f[j+1] = rnd(2) ? 8'h00 : 8'h06; end
            3: if (rnd(2)) begin f[j] = 8'h89; f[j+1] = $random(seed); end
        endcase
        if (rnd(4) == 0) f[j+12] = 0;
        crc = 32'hFFFFFFFF; for (i = 0; i < n; i = i + 1) crc = crc8(crc, f[i]); crc = ~crc;
        for (i = 0; i < 4; i = i + 1) f[n+i] = crc >> (8 * i);
        if (kind == 4 || kind == 5) f[rnd(n + 4)] = $random(seed);
        cut = kind == 6 || kind == 7 ? rnd(4 * n + 16) : 4 * n + 16;
        if (kind == 8) repeat (rnd(8)) dibit(1, 0);                                  // carrier before the data
        j = rnd(31); for (i = 0; i < (kind == 9 ? j + 9 : 31); i = i + 1) dibit(1, kind == 10 && i == j ? 2'b10 : 2'b01);
        dibit(1, 2'b11);
        for (i = 0; i < cut; i = i + 1) dibit(kind > 10 && kind < 14 && i >= cut - 8 ? i[0] : 1'b1, f[i / 4] >> (2 * (i % 4)));
        if (kind == 14) dibit(1, rnd(4));
        if (kind == 15) repeat (1 + rnd(3)) dibit(rnd(2), rnd(4));
        frames = frames + 1;
        j = rnd(6); repeat (j < 4 ? j : j == 4 ? 48 : rnd(200)) dibit(0, rnd(8) == 0 ? rnd(4) : 0);
        if (rnd(30) == 0) half = !half;
        if (rnd(50) == 0) slow = rnd(3) == 0 ? 3000 : rnd(3) == 0 ? 1 : 40;
        if (rnd(40) == 0) begin @(posedge clk) #1 en = 1; @(posedge clk); @(posedge clk) #1 en = 0; end
    end endtask
    initial begin
        while (frames < `FRAMES) frame;
        #2000 $display("eth_rxq, LW %0d, NET %0d, seed %0d: %0d frames, %0d kept, %0d bad, %0d lost, %0d cycles, %0d different", LW, NET, `SEED, frames,
                       a[15:0], a[31:16], a[47:32], cycles, diff);
        if (diff == 0 && a[15:0] > 50 && a[31:16] > 50 && a[47:32] > 0) $display("OK"); else $display("FAILED");
        $finish;
    end
endmodule
