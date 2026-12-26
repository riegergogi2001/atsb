// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// rtl/eth/eth_txq.v beside the one of an earlier commit (old_eth_txq), same wires: every output must be the same in every cycle.
// Frames of 0 to 1600 bytes, with and without a time stamp in any word, while the audio holds the wire now and then; the request wires
// move once the request is made, and others come while the queue is busy. Prints OK or FAILED.
module tb_eth_txq_same;
    integer seed = `SEED, diff = 0, cycles = 0, i, n;
    function integer rnd(input integer n); rnd = $unsigned($random(seed)) % n; endfunction
    reg clk = 0; always #5 clk = ~clk;
    reg cclk = 0; initial #(`SEED) forever #31.25 cclk = ~cclk;
    reg tgl = 0; always @(posedge clk) tgl <= ~tgl;
    reg we = 0, send = 0, hold = 0, mtt = 0; reg [8:0] wa = 0; reg [31:0] wd = 0, mt = 0; reg [10:0] len = 0; reg [9:0] stamp = 0;
    wire [20:0] a, b;                    // {n_sent, txd, txen, idle, busy}
    eth_txq dut (.cclk(cclk), .we(we), .waddr(wa), .wdata(wd), .send(send), .len(len), .stamp(stamp), .busy(a[0]), .mt(mt), .mtt(mtt),
        .clk(clk), .en(tgl), .hold(hold), .idle(a[1]), .txen(a[2]), .txd(a[4:3]), .n_sent(a[20:5]));
    old_eth_txq old (.cclk(cclk), .we(we), .waddr(wa), .wdata(wd), .send(send), .len(len), .stamp(stamp), .busy(b[0]), .mt(mt), .mtt(mtt),
        .clk(clk), .en(tgl), .hold(hold), .idle(b[1]), .txen(b[2]), .txd(b[4:3]), .n_sent(b[20:5]));
    always @(negedge clk) begin
        cycles = cycles + 1;
        if (a !== b) begin diff = diff + 1; if (diff < 5) $display("%0t: %h, before %h", $time, a, b); end
        if (rnd(300) == 0) hold = ~hold;
    end
    always @(posedge cclk) if (rnd(300) == 0) begin mt <= mt + 1; mtt <= ~mtt; end
    initial begin
        #100 repeat (`FRAMES) begin
            n = rnd(3) == 0 ? rnd(70) : rnd(12) == 0 ? 1500 + rnd(100) : rnd(500);
            for (i = 0; i < (n + 3) / 4; i = i + 1) begin @(posedge cclk) #1 we = 1; wa = i; wd = $random(seed); end
            @(posedge cclk) #1 we = 0; send = 1; len = n; stamp = rnd(2) ? {1'b1, 9'd0} + rnd((n + 3) / 4 + 2) : rnd(1024);
            @(posedge cclk) #1 send = 0; if (rnd(2)) begin len = $random(seed); stamp = $random(seed); end
            if (rnd(4) == 0) begin repeat (1 + rnd(30)) @(posedge cclk); #1 send = a[0]; len = $random(seed); @(posedge cclk) #1 send = 0; end
            while (a[0]) @(posedge cclk);
            if (rnd(2)) repeat (rnd(60)) @(posedge cclk);
        end
        $display("eth_txq, seed %0d: %0d frames sent, %0d cycles, %0d different", `SEED, a[20:5], cycles, diff);
        if (diff == 0 && a[20:5] >= `FRAMES) $display("OK"); else $display("FAILED");
        $finish;
    end
endmodule
