// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the counter of digital silence (rtl/audio/cut_watch.v): what is a cut and what is not, on 12 outputs that play a
// 1 kHz tone at different phases.
module tb_cut_watch;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg v = 0, good = 0, rd = 0; reg [3:0] ch = 0; reg [23:0] x = 0; wire [31:0] q;
    cut_watch dut (.c16(c16), .v(v), .ch(ch), .x(x), .good(good), .rd(rd), .q(q));
    integer errors = 0, t = 0, c, k, want = 0;
    reg [11:0] zero = 0, bad = 0, off = 0, hum = 0;       // outputs: silent, without a packet, with nothing playing, with a microphone
    real amp [0:11];
    function [23:0] tone(input integer n, input integer c); tone = $rtoi(amp[c] * 8388607.0 * $sin(6.2831853 * n / 48.0 + 0.7 * c)); endfunction
    // n samples of the 12 outputs, 8 cycles apart: a cycle each, as audio.v gives them
    task play(input integer n); begin
        for (k = 0; k < n; k = k + 1) begin
            for (c = 0; c < 12; c = c + 1) begin
                @(posedge c16) #1 v = 1; ch = c; good = !bad[c] && !off[c];
                x = zero[c] ? (hum[c] ? 24'd3 : 24'd0) : tone(t, c);
            end
            @(posedge c16) #1 v = 0; repeat (8) @(posedge c16);
            t = t + 1;
        end
    end endtask
    task expect_(input integer more, input [11:0] outs, input integer len, input [50*8-1:0] what); begin
        want = want + more; repeat (4) @(posedge c16); #1 rd = 1; #1;
        if (q[9:0] !== want[9:0] || q[31:20] !== outs || q[19:10] !== (len / 16 > 1023 ? 1023 : len / 16)) begin
            errors = errors + 1; $display("ERROR %0s: count %0d, outputs %b, longest %0d", what, q[9:0], q[31:20], 16 * q[19:10]); end
        @(posedge c16) #1 rd = 0; #1;
        if (q[31:10] !== 0) begin errors = errors + 1; $display("ERROR %0s: not cleared by the read", what); end
    end endtask
    task silence(input [11:0] o, input integer n); begin zero = o; play(n); zero = 0; play(100); end endtask
    integer i;
    initial begin
        for (i = 0; i < 12; i = i + 1) amp[i] = 0.25;
        off = 12'hFFF; play(50); off = 0; zero = 12'hFFF; play(500); zero = 0; play(200); expect_(0, 0, 0, "start of a stream, silence first");
        // At every phase of the tone, so at a crest and at a zero crossing too.
        for (i = 0; i < 48; i = i + 1) begin zero = 8'h01; play(400); zero = 0; play(97); end
        expect_(48, 8'h01, 400, "a cut at every phase");
        silence(8'h28, 100); expect_(2, 8'h28, 100, "two outputs at once");
        silence(12'h900, 200); expect_(2, 12'h900, 200, "outputs 9 and 12");
        silence(8'h02, 31); expect_(0, 0, 0, "31 zeros"); silence(8'h02, 34); expect_(1, 8'h02, 34, "34 zeros");
        silence(8'h04, 5000); silence(8'h04, 300); expect_(2, 8'h04, 5000, "the longest is kept");
        silence(8'h10, 65000); expect_(1, 8'h10, 65000, "a long one"); silence(8'h10, 66000); expect_(0, 0, 0, "a pause");
        // A lost packet: before, inside or right after the zeros.
        bad = 8'h40; play(32); bad = 0; play(100); expect_(0, 0, 0, "a lost packet");
        zero = 8'h40; play(100); bad = 8'h40; play(32); bad = 0; play(100); zero = 0; play(100); expect_(0, 0, 0, "a packet lost in the silence");
        // A fade-out to silence, then music again.
        for (i = 0; i < 200; i = i + 1) begin amp[7] = 0.25 * (200 - i) / 200.0; play(16); end
        for (i = 0; i < 10; i = i + 1) begin amp[7] = 0.0008; play(16); end
        amp[7] = 0.25; silence(8'h80, 500); expect_(0, 0, 0, "a fade-out");
        amp[7] = 0.001; play(200); silence(8'h80, 500); expect_(0, 0, 0, "nothing loud before");
        amp[7] = 0.004; play(200); silence(8'h80, 500); expect_(1, 8'h80, 500, "-48 dBFS before");
        hum = 8'h01; silence(8'h01, 500); hum = 0; expect_(0, 0, 0, "a microphone in the mix: not seen");
        off = 8'h01; play(500); off = 0; play(200); expect_(0, 0, 0, "stream gone and back");
        for (i = 0; i < 4100; i = i + 1) begin zero = 8'h01; play(33); zero = 0; play(2); end
        play(20); expect_(4100, 8'h01, 33, "the count wraps");
        if (errors == 0) $display("OK cut_watch"); else $display("FAILED: %0d errors", errors);
        $finish;
    end
endmodule
