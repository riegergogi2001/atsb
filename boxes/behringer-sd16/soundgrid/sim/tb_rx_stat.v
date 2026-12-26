// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the loss counters (rtl/audio/rx_stat.v): 4 streams of different packet sizes, interleaved, with packets
// removed, late, repeated, a new time base and a new configuration, against counts kept here. A damaged packet is one that
// never comes, for this block.
module tb_rx_stat;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg pkt = 0, restart = 0, rd = 0; reg [1:0] slot = 0, a = 0; reg [9:0] words = 17;
    reg [31:0] date = 0, play = 0; wire [31:0] q, spare; reg srd = 0;
    localparam [7:0] LG = {2'd2, 2'd0, 2'd2, 2'd1};
    rx_stat dut (.c16(c16), .pkt(pkt), .slot(slot), .date(date), .words(words), .lg(LG), .play(play),
                 .restart(restart), .rd(rd), .a(a), .q(q), .spare_rd(srd), .spare(spare));
    integer errors = 0, i, k, r; integer lost [0:3], gaps [0:3]; reg [31:0] at [0:3];
    function [31:0] fpp(input integer s); fpp = 8 << LG[2*s +: 2]; endfunction

    // A packet every 5 us, the closest two can be: 100 MHz events are not aligned on 16 MHz.
    task packet(input integer s, input [31:0] when_); begin
        #4003 slot = s; date = when_;
        #997 pkt = ~pkt;
    end endtask
    task read(input integer s, input integer l, input integer g); begin
        #1000 @(posedge c16) #1 a = s; rd = 1; #1;
        if (q !== {g[15:0], l[15:0]}) begin errors = errors + 1; $display("ERROR stream %0d: %0d packets %0d gaps, expected %0d and %0d", s, q[15:0], q[31:16], l, g); end
        @(posedge c16) #1 rd = 0; #1;
        if (q !== 0) begin errors = errors + 1; $display("ERROR stream %0d: counts not cleared", s); end
    end endtask
    // Time to spare: read and compared, then nothing left.
    task left(input [31:0] want); begin
        #1000 @(posedge c16) #1 srd = 1; #1;
        if (spare !== want) begin errors = errors + 1; $display("ERROR time to spare %h, expected %h", spare, want); end
        @(posedge c16) #1 srd = 0; #1;
        if (spare !== 32'hFFFFFFFF) begin errors = errors + 1; $display("ERROR time to spare not cleared"); end
    end endtask
    initial begin
        for (i = 0; i < 4; i = i + 1) begin at[i] = 32'hFFFFF000 + 64 * i; lost[i] = 0; gaps[i] = 0; end
        play = 32'hFFFFE000;                             // the dates cross zero during the test
        #1000;
        for (k = 0; k < 6000; k = k + 1) begin
            i = $random & 3; r = $random & 63;
            // what follows a hole shows it, so the good packet comes in the same turn
            if (r < 2 && k > 40) begin r = r ? 1 : 3; lost[i] = lost[i] + r; gaps[i] = gaps[i] + 1; at[i] = at[i] + r * fpp(i); end
            packet(i, at[i]);
            if (r == 2) packet(i, at[i]);                // twice
            at[i] = at[i] + fpp(i);
            if (k % 1000 == 999) for (i = 0; i < 4; i = i + 1) begin read(i, lost[i], gaps[i]); lost[i] = 0; gaps[i] = 0; end
        end
        // The cable out for 4.45867 s at 48 kHz, 32 samples a packet: a real server counts 6687 packets and one gap.
        at[1] = at[1] + 6687 * 32; packet(1, at[1]); at[1] = at[1] + 32; read(1, 6687, 1);
        // Late: the first sample is the one being played, or before it; three in a row are one gap. One sample ahead is in time.
        play = at[1]; packet(1, at[1]); at[1] = at[1] + 32;
        play = at[1]; packet(1, at[1]); at[1] = at[1] + 32;
        play = at[1] + 5; packet(1, at[1]); at[1] = at[1] + 32; read(1, 3, 1);
        play = at[1] - 1; packet(1, at[1]); at[1] = at[1] + 32; read(1, 0, 0);
        play = at[1]; packet(1, at[1]); at[1] = at[1] + 32; read(1, 1, 1);
        // A clock packet: 12 bytes of padding and its CRC, 4 words. Nothing to play, so never late; but a packet missing is
        // missing. The shortest packet with sound, 1 channel of 8 samples, has 9 words.
        words = 4; play = at[1] + 100;
        packet(1, at[1]); at[1] = at[1] + 64; read(1, 0, 0); packet(1, at[1]); at[1] = at[1] + 32; read(1, 1, 1);
        words = 9; play = at[1]; packet(1, at[1]); at[1] = at[1] + 32; read(1, 1, 1); words = 17;
        // A read on each cycle around the one that adds a count: nothing is lost, nothing comes twice.
        for (k = 0; k < 10; k = k + 1) begin
            #5000 slot = 2; date = at[2] + 24; play = date - 1; at[2] = at[2] + 32; @(posedge c16) #1 pkt = ~pkt;
            repeat (k) @(posedge c16);
            #1 a = 2; rd = 1; #1 i = q[15:0]; r = q[31:16]; @(posedge c16) #1 rd = 0;
            repeat (12) @(posedge c16);
            #1 rd = 1; #1 i = i + q[15:0]; r = r + q[31:16]; @(posedge c16) #1 rd = 0;
            if (i != 3 || r != 1) begin errors = errors + 1; $display("ERROR read %0d cycles after a packet: %0d packets %0d gaps in all, expected 3 and 1", k, i, r); end
        end
        // A date in the past is not a loss of millions of packets, and the next date follows from it.
        play = at[2] - 32'd900000; at[2] = at[2] - 32'd500000; packet(2, at[2]); packet(2, at[2] + 8); read(2, 0, 0);
        // The top of the counter.
        packet(3, at[3] + 32'd3200000); read(3, 65535, 1);
        packet(3, at[3] + 32'd5000000); packet(3, at[3] + 32'd9000000); read(3, 65535, 2);
        // A new configuration forgets the date and the counts, and only those of its stream.
        packet(0, at[0] + 16); packet(1, at[1] + 32);
        #1000 @(posedge c16) #1 a = 0; restart = 1; @(posedge c16) #1 restart = 0;
        packet(0, at[0] + 32'd77 * 16); read(0, 0, 0); read(1, 1, 1);
        // Time to spare: the smallest of several, each stream its own, late, far ahead, a clock stream, a new configuration.
        left(spare); at[0] = 32'h100; play = 32'h100;    // across a multiple of 256, where the subtraction borrows
        packet(0, play + 40); packet(0, play + 7); packet(0, play + 90); packet(2, play + 1); packet(3, play + 254); left(32'hFE01FF07);
        packet(0, play + 255); packet(1, play + 256); packet(2, play + 100000); left(32'hFFFFFFFF);
        play = 32'hFFFFFFF0; packet(1, 32'h10); packet(1, 32'hFFFFFFF2); left(32'hFFFF02FF);
        packet(1, play); packet(2, play - 3); packet(2, play + 9); left(32'hFF0000FF);
        words = 4; packet(3, play + 5); #2000 words = 17; left(32'hFFFFFFFF);
        packet(0, play + 6); packet(1, play + 8); #1000 @(posedge c16) #1 a = 0; restart = 1; @(posedge c16) #1 restart = 0; left(32'hFFFF08FF);
        // A read on each cycle around a packet: its value is in one of the two reads.
        for (k = 0; k < 10; k = k + 1) begin
            #5000 slot = 2; date = play + 33; @(posedge c16) #1 pkt = ~pkt;
            repeat (k) @(posedge c16);
            #1 srd = 1; #1 i = spare[23:16]; @(posedge c16) #1 srd = 0; repeat (12) @(posedge c16);
            #1 srd = 1; #1 r = spare[23:16]; @(posedge c16) #1 srd = 0;
            if (!((i == 33 && r == 255) || (i == 255 && r == 33))) begin errors = errors + 1; $display("ERROR time to spare read %0d cycles after a packet: %0d then %0d", k, i, r); end
        end
        if (errors == 0) $display("OK rx_stat: 6000 packets, losses, gaps, late, restart, time to spare"); else $display("FAILED: %0d errors", errors);
        $finish;
    end
endmodule
