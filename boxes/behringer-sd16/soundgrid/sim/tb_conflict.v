// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of packets that come in the very moment in which their samples are played or their slots emptied, on outputs 1 to 12, with a
// block RAM that gives any value when both ports meet in one word (jitter_ram_conflict.v). Each sample is worth 0.25 of full scale and
// says in its last bits for which output and date it is. What is played must be such a sample, the right one, or nothing: every value that
// leaves the jitter buffer is compared, and no output may ever go above 0.3 of full scale. Two writes must never meet in one word, and in
// the first two scenes the two sides must not meet at all.
// Each time: a packet in time, the outputs at full level, then a packet whose first date is due just when it comes, up to 6.5 us after the
// tick; most of them so that some of its samples are written as their slots are read or emptied, 1.0 to 2.6 us after the tick, in the
// gateware that let them meet. Then the same with packets that come 20 samples early while the playback delay is made 20 samples
// shorter, just before or after that tick. Last, packets that come around the end of the sample in which their first date is played, in steps of
// 2.5 ns: there a write can meet a read of the idle address, whose value nobody uses. Prints OK or FAILED.
// For another jitter buffer: put its memory into a module with the ports of rtl/audio/jitter_ram.v, and adapt the instance of `audio`, the
// two checks of what is played, `packet` and the moments below.
module tb_conflict;
    reg bad = 0; integer seed = 1, i, q, n, packets = 0, played = 0, wrong = 0, loud = 0;
    function integer rnd(input integer n); rnd = $unsigned($random(seed)) % n; endfunction
    reg clk = 0; always #5 clk = ~clk;
    reg c16 = 0; initial #1.7 forever #31.25 c16 = ~c16;
    reg tgl = 0; always @(posedge clk) tgl <= ~tgl;
    reg [8:0] div = 0; reg tick = 0; reg [31:0] st = 0;
    always @(posedge c16) begin tick <= div == 332; div <= div == 332 ? 9'd0 : div + 1'b1; if (tick) st <= st + 1; end

    localparam [47:0] MAC = 48'h010038445302;
    localparam [7:0] LAT = 40;
    reg we = 0; reg [4:0] ra = 0; reg [31:0] wd = 0; reg dv = 0, rx_end = 0; reg [1:0] d = 0; wire [191:0] dac; wire [95:0] aes;
    audio dut (.c16(c16), .tick(tick), .st(st), .reg_we(we), .reg_re(1'b0), .reg_a(ra), .reg_wd(wd), .reg_rd(), .adc(384'd0), .dac(dac), .busy(),
        .spare_rd(1'b0), .spare(), .trims(1'b1), .quiet(1'b0), .restart(1'b0), .aes(aes), .aes_rate(), .clk(clk), .rx_en(tgl), .rx_dv(dv), .rx_d(d),
        .mac(MAC), .rx_end(rx_end), .rx_ok(1'b1), .tx_en(tgl), .txq_idle(1'b1), .tx_hold(), .txen(), .txd(), .mtx(), .mtt());
    task wr(input [4:0] a, input [31:0] v); begin @(posedge c16) #1 we = 1; ra = a; wd = v; @(posedge c16) #1 we = 0; end endtask

    // Sample of output `o` (0 to 11) for a date: 0.25 and a little, the sign changes every date
    function [31:0] value(input [3:0] o, input [31:0] date); value = {date[0], 8'h7D, 7'd0, o, date[11:0]}; endfunction
    always @(posedge c16) begin          // as the next register takes it
        if (dut.bank.v && dut.bank.live && !dut.bank.empty) begin
            played = played + 1;
            if (dut.bank.sample !== value({1'b0, dut.bank.vch}, dut.played)) begin
                wrong = wrong + 1; if (wrong < 5) $display("output %0d plays %h, %h is right", dut.bank.vch + 1, dut.bank.sample, value({1'b0, dut.bank.vch}, dut.played));
            end
        end
        if (dut.far_bank.v && dut.far_bank.live && !dut.far_bank.empty) begin
            played = played + 1;
            if (dut.far_bank.sample !== value({2'b10, dut.far_bank.vch}, dut.played)) begin
                wrong = wrong + 1; if (wrong < 5) $display("output %0d plays %h, %h is right", dut.far_bank.vch + 9, dut.far_bank.sample, value({2'b10, dut.far_bank.vch}, dut.played));
            end
        end
    end
    wire [287:0] outs = {aes, dac}; reg signed [23:0] o;
    always @(posedge tick) #100 for (i = 0; i < 12; i = i + 1) begin o = outs[24*i +: 24]; if (o > 24'sd2516582 || o < -24'sd2516582) loud = loud + 1; end

    reg [7:0] f [0:511]; reg [31:0] v;
    task dibit(input x, input [1:0] y); begin @(posedge clk); while (tgl) @(posedge clk); #1 dv = x; d = y; end endtask
    // 12 channels of 8 samples; the check sequence is left out, `rx_end` says that it was right
    task packet(input [31:0] date); begin
        for (q = 0; q < 48; q = q + 1) f[q] = 0;
        for (q = 0; q < 6; q = q + 1) f[q] = MAC >> (8 * q);
        f[9] = 8'hAA; f[10] = 8'hBB; f[11] = 8'hCC; f[12] = 8'h89; f[13] = 8'h08; f[20] = 1; f[22] = 1; f[44] = 8; f[46] = 7;
        for (q = 0; q < 4; q = q + 1) f[40 + q] = date >> (8 * q);
        for (q = 0; q < 96; q = q + 1) begin v = value(q / 8, date + (q % 8)); {f[51 + 4*q], f[50 + 4*q], f[49 + 4*q], f[48 + 4*q]} = v; end
        for (q = 0; q < 31; q = q + 1) dibit(1, 2'b01);
        dibit(1, 2'b11);
        for (q = 0; q < 4 * (48 + 384); q = q + 1) dibit(1, f[q / 4] >> (2 * (q % 4)));
        dibit(0, 0);
    end endtask
    task over; begin @(posedge clk) #1 rx_end = 1; @(posedge clk) #1 rx_end = 0; packets = packets + 1; end endtask
    reg [31:0] first; integer jump, scene, step, reads = 0, writes = 0;
    initial begin
        for (q = 0; q < 12; q = q + 1) wr(12, {21'd0, q[3], 2'd0, q[3:0], 1'b1, q[2:0]});
        wr(18, 0); wr(1, 0); wr(2, LAT); wr(3, 0); wr(4, 32'h87CCBBAA); wr(0, 1);
        repeat (270) @(posedge tick);                    // every slot emptied once
        for (scene = 0; scene < 3; scene = scene + 1) begin
            jump = scene == 1 ? 20 : 0;
            for (step = 0; step < `TIMES; step = step + 1) begin
                @(posedge tick) #1 first = st - LAT + 14 + jump;                     // the next tick plays the date st - LAT
                packet(first - 8); over;
                packet(first);
                while (st - LAT + jump != first) @(posedge c16);
                // 0 dB and nothing left of a fade, as in a stream that has played for a while
                for (q = 16; q < 28; q = q + 1) begin dut.lv.used[q] = 0; dut.lv.tail[q - 16] = 0; end
                if (jump && rnd(2)) wr(2, LAT - jump);
                @(posedge tick);
                if (scene == 2) #(333 * 62.5 - 760 + 2.5 * step) over;
                else fork
                    #(rnd(4) == 0 ? 500 + rnd(6000) : 850 + 250 * rnd(4) + rnd(200)) over;
                    if (jump) #(rnd(900)) wr(2, LAT - jump);
                join
                repeat (10) @(posedge tick);
                if (jump) begin wr(2, LAT); repeat (4) @(posedge tick); end
            end
            reads = dut.bank.jb.reads + dut.far_bank.jb.reads - reads; writes = dut.bank.jb.writes + dut.far_bank.jb.writes - writes;
            case (scene) 0: $write("late packets"); 1: $write("shorter delay"); default: $write("end of the first date"); endcase
            $display(": %0d packets, %0d samples played, %0d wrong, %0d outputs too loud; a read met a write %0d times, two writes %0d times",
                packets, played, wrong, loud, reads, writes);
            if (wrong != 0 || loud != 0 || writes != 0 || (scene < 2 && reads != 0) || played < 60 * packets) bad = 1;
            reads = dut.bank.jb.reads + dut.far_bank.jb.reads; writes = dut.bank.jb.writes + dut.far_bank.jb.writes;
            packets = 0; played = 0; wrong = 0; loud = 0;
        end
        if (!bad) $display("OK"); else $display("FAILED");
        $finish;
    end
endmodule
