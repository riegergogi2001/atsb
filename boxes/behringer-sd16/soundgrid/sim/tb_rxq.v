// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Stress bench of the receive queue rtl/eth/eth_rxq.v, with the parameters of rtl/top.v: frames come at wire
// speed straight on the RMII side while the processor side reads at its own pace.
//
// Every frame is followed to its end. The bench keeps its own list of the frames that must be in the queue
// and checks: counters, f_end and f_ok for each frame on the wire; order, length, every byte and arrival date
// of each frame read; that nothing shows before it is complete; that a frame is lost only for one of the
// three allowed reasons (2^LG frames waiting, too long, no room left in the ring), and always then.
// Directed cases first, then RUNS random frames with changing reader speeds.
// NET = 1: IPv4 and ARP frames too, kept only while fewer than 2 frames wait and never counted as lost.
`ifndef RUNS
`define RUNS 1000
`endif
`ifndef NET
`define NET 0
`endif
module tb_rxq;
    localparam LG = 4, LW = 8, AW = 10;
    localparam [47:0] MAC = 48'h060504030201;
    localparam N = 1 << LG, RING = 1 << AW, LMAX = (4 << LW) - 8;    // longest frame, without FCS

    reg clk = 0; always #5 clk = ~clk;
    reg cclk = 0; always #31.25 cclk = ~cclk;
    reg en = 0; always @(posedge clk) en <= ~en;
    reg [31:0] st = 0; always @(posedge cclk) st <= st + 1;

    reg dv = 0; reg [1:0] d = 0;
    reg [8:0] raddr = 0; reg pop = 0;
    wire [15:0] n_good, n_bad, n_lost;
    wire f_end, f_ok, avail; wire [10:0] len; wire [31:0] ts, rdata;
    eth_rxq #(.LG(LG), .LW(LW), .AW(AW), .NET(`NET)) dut (.clk(clk), .en(en), .dv(dv), .d(d), .mac(MAC),
        .n_good(n_good), .n_bad(n_bad), .n_lost(n_lost), .f_end(f_end), .f_ok(f_ok),
        .cclk(cclk), .st(st), .avail(avail), .len(len), .ts(ts), .raddr(raddr), .rdata(rdata), .pop(pop));

    integer errors = 0, seed = 1;
    task fail(input [40*8-1:0] what);
        begin
            errors = errors + 1;
            $display("ERROR at %0t: %0s", $time, what);
            if (errors > 20) begin $display("FAILED"); $finish; end
        end
    endtask
    function integer rnd(input integer n); rnd = $unsigned($random(seed)) % n; endfunction

    // ---------------------------------------------------------------- frames that must be in the queue
    reg [7:0] q_data [0:32*2048-1];      // 32 places of 2 KB, more than the queue holds
    integer q_len [0:31];
    reg [31:0] q_st [0:31];
    integer qw = 0, qr = 0;              // frames put, frames read
    integer words = 0;                   // room they take in the ring
    integer nread = 0;
    function integer room_of(input integer l); room_of = l / 4 + 1; endfunction

    // ---------------------------------------------------------------- wire side
    localparam OURS = 0, BCAST = 1, OTHER = 2, AUDIO = 3, IPV4 = 4, TAGGED = 5, KINDS = 6;
    integer ends = 0; reg end_ok = 0;
    always @(posedge clk) if (f_end) begin ends = ends + 1; end_ok = f_ok; end

    reg [7:0] f [0:2047];
    task dibit(input v, input [1:0] b);
        begin @(posedge clk); while (en) @(posedge clk); #1 dv = v; d = b; @(posedge clk); end
    endtask
    task byte_out(input [7:0] b);
        integer k; for (k = 0; k < 4; k = k + 1) dibit(1, b >> (2 * k));
    endtask
    function [31:0] crc8(input [31:0] c, input [7:0] b);
        integer k; reg [31:0] r;
        begin
            r = c ^ b;
            for (k = 0; k < 8; k = k + 1) r = r[0] ? (r >> 1) ^ 32'hEDB88320 : r >> 1;
            crc8 = r;
        end
    endfunction

    // One frame of `l` bytes without FCS, then `gap` silent bytes (12 on a real wire at the least).
    // `spoil`: byte damaged on the way, -1 for none.
    integer i, p, ends0; reg [31:0] c; reg [15:0] g0, b0, l0; reg mine, must, may, net;
    task send(input integer kind, input integer l, input integer spoil, input integer gap);
        begin
            for (i = 0; i < l; i = i + 1) f[i] = $random(seed);
            for (i = 0; i < 6; i = i + 1) f[i] = kind == BCAST ? 8'hFF : MAC >> (8 * i);
            if (kind == OTHER) f[rnd(6)] = 8'h77;
            p = 12;
            if (kind == TAGGED) begin f[12] = 8'h81; f[13] = 8'h00; p = 16; end
            f[p] = kind == IPV4 ? 8'h08 : 8'h89; f[p+1] = kind == IPV4 ? 8'h00 : 8'h08;
            if (`NET && kind == IPV4) begin f[p+1] = rnd(3) ? 8'h00 : 8'h06; if (rnd(3) == 0) for (i = 0; i < 6; i = i + 1) f[i] = 8'hFF; end
            f[p+12] = kind == AUDIO || (kind == IPV4 && rnd(2)) ? 8'h00 : 1 + rnd(255);
            net = `NET && kind == IPV4;
            mine = kind == OURS || kind == BCAST || kind == TAGGED || net;
            g0 = n_good; b0 = n_bad; l0 = n_lost; ends0 = ends;
            c = 32'hFFFFFFFF;
            // The reader can only make room from here on. Taken before the preamble: what it has just given
            // back needs a few cycles to reach this side.
            must = qw - qr < (net ? 2 : N) && l <= (net ? 636 : LMAX) && words + room_of(l) <= RING;
            for (i = 0; i < 7; i = i + 1) byte_out(8'h55);
            byte_out(8'hD5);
            for (i = 0; i < l; i = i + 1) begin
                byte_out(i == spoil ? ~f[i] : f[i]);
                c = crc8(c, f[i]);
            end
            c = ~c;
            for (i = 0; i < 4; i = i + 1) byte_out(c >> (8 * i));
            may = qw - qr < (net ? 2 : N) && l <= (net ? 636 : LMAX) && words + room_of(l) <= RING;
            dibit(0, 0); dibit(0, 0); dibit(0, 0);
            if (ends != ends0 + 1) fail("f_end is not a single pulse per frame");
            if (end_ok != (spoil < 0)) fail("f_ok");
            if (n_bad != b0 + (spoil >= 0)) fail("n_bad");
            if (spoil >= 0 || !mine) begin
                if (n_good != g0 || n_lost != l0) fail("unwanted frame kept or counted as lost");
            end else if (n_good == g0 + 1'b1 && n_lost == l0) begin
                if (!may) fail("frame kept without room for it");
                for (i = 0; i < l; i = i + 1) q_data[2048 * (qw % 32) + i] = f[i];
                q_len[qw % 32] = l; q_st[qw % 32] = st; words = words + room_of(l); qw = qw + 1;
            end else if (n_lost == l0 + 1'b1 && n_good == g0) begin
                if (must) fail("frame lost although there was room");
            end else if (net && n_good == g0 && n_lost == l0) begin
                if (must) fail("IPv4 frame dropped although there was room");
            end else fail("frame neither kept nor lost");
            for (i = 3; i < 4 * gap; i = i + 1) dibit(0, 0);
        end
    endtask

    // ---------------------------------------------------------------- processor side
    reg reading = 0; integer pace = 0;   // pause between two frames read, up to `pace` cycles
    integer j, m; reg [31:0] w;
    always @(posedge cclk) if (reading && avail) begin
        // `avail` may come a little before the bench has noted the frame
        for (j = 0; j < 40 && qr == qw; j = j + 1) @(posedge cclk);
        if (qr == qw) fail("frame shown that should not be there");
        else begin
            m = qr % 32;
            if (len != q_len[m]) fail("length");
            if (ts - q_st[m] + 32'd4 > 32'd8) fail("arrival date");
            for (j = 0; j < q_len[m]; j = j + 1) begin
                if (j % 4 == 0) begin #1 raddr = j / 4; @(posedge cclk); #1 w = rdata; end
                if (w[8 * (j % 4) +: 8] !== q_data[2048 * m + j]) begin fail("content"); j = q_len[m]; end
            end
            #1 pop = 1; @(posedge cclk); #1 pop = 0;
            words = words - room_of(q_len[m]); qr = qr + 1; nread = nread + 1;
            repeat (3 + (pace ? rnd(pace) : 0)) @(posedge cclk);
        end
    end
    integer k2;
    task drain;
        begin
            reading = 1; pace = 0;
            for (k2 = 0; k2 < 200000 && qr != qw; k2 = k2 + 1) @(posedge cclk);
            repeat (20) @(posedge cclk);
            reading = 0;
            if (qr != qw || avail) fail("queue not empty after reading everything");
        end
    endtask

    task kept(input integer n); if (qw - qr != n) begin $display("%0d frames waiting, not %0d", qw - qr, n); fail("directed case"); end endtask
    integer r, lost0, x;
    initial begin
        #1000;
        // back-to-back minimum-size frames: 16 wait, the 17th is lost
        for (r = 0; r < 17; r = r + 1) send(OURS, 60, -1, 12);
        kept(16); if (n_lost != 1) fail("17th frame not counted as lost");
        drain;
        // burst of 16 small frames with a set_config of 560 bytes among them, damaged frames and audio between
        for (r = 0; r < 16; r = r + 1) begin
            send(r % 3 ? BCAST : TAGGED, r == 9 ? 560 : 60 + 3 * r, -1, 12);
            send(OURS, 90 + r, 70, 12);                      // bad CRC
            send(AUDIO, 1072, -1, 12);
        end
        kept(16); if (n_lost != 1 || n_bad != 16) fail("burst of 16 frames");
        drain;
        // longest frame, one byte too long, much too long; the queue goes on
        lost0 = n_lost;
        send(OURS, LMAX, -1, 12); kept(1);
        send(OURS, LMAX + 1, -1, 12); send(OURS, 1514, -1, 12); kept(1);
        if (n_lost != lost0 + 2) fail("oversized frames not counted");
        send(OURS, 61, -1, 12); kept(2);
        drain;
        // room to the word: three long frames leave 1024 - 3 x 255 = 259 words, 796 bytes take 200 of
        // them and leave 59: 236 bytes (60 words) do not fit, 235 (59 words) do and fill the ring.
        for (r = 0; r < 3; r = r + 1) send(OURS, LMAX, -1, 12);
        send(OURS, 796, -1, 12); kept(4);
        lost0 = n_lost;
        send(OURS, 236, -1, 12); kept(4);
        send(OURS, 236, 100, 12); send(OTHER, 900, -1, 12); kept(4);
        if (n_lost != lost0 + 1) fail("frame without room not counted once");
        send(OURS, 235, -1, 12); kept(5);
        if (words != RING) fail("bench: the ring should be full");
        send(OURS, 60, -1, 12); kept(5);                     // no word left
        drain;
        send(BCAST, 333, -1, 12); kept(1); drain;            // everything was given back
        if (`NET) begin
            // two of them wait, no more; SoundGrid still has its 14 places, and they none
            for (r = 0; r < 5; r = r + 1) send(IPV4, 590, -1, 12);
            kept(2);
            for (r = 0; r < 14; r = r + 1) begin send(OURS, 60, -1, 12); send(IPV4, 60, -1, 12); end
            kept(16);
            drain;
            send(OURS, 60, -1, 12); send(IPV4, 60, -1, 12); send(IPV4, 60, -1, 12); kept(2); drain;
            send(IPV4, 636, -1, 12); kept(1); drain;
            send(IPV4, 637, -1, 12); send(IPV4, 1514, -1, 12); send(IPV4, 100, 50, 12); kept(0);
        end else begin send(IPV4, 60, -1, 12); kept(0); end
        // random frames, with a reader that is off, slow or quick, over many turns of the ring
        for (r = 0; r < `RUNS; r = r + 1) begin
            if (r % 40 == 0) begin reading = rnd(4) != 0; pace = rnd(3) == 0 ? 0 : 1 << (6 + rnd(9)); end
            x = rnd(20);
            send(x < 12 ? rnd(2) : rnd(KINDS),
                 x < 13 ? 60 + rnd(60) : x < 17 ? 60 + rnd(600) : x < 19 ? 900 + rnd(LMAX - 899) : 900 + rnd(615),
                 rnd(8) == 0 ? rnd(60) : -1, rnd(3) ? 12 : 12 + rnd(400));
        end
        drain;
        $display("tb_rxq: %0d frames kept and read, %0d lost, %0d bad CRC, %0d errors", nread, n_lost, n_bad, errors);
        if (n_good != nread) fail("n_good");
        if (errors == 0) $display("OK"); else $display("FAILED");
        $finish;
    end
endmodule
