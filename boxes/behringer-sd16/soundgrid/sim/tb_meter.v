// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the peak meters (rtl/audio/meter.v) against a list kept here: random samples and random reads in every cycle, so
// also a sample and a read of the same channel in the same one. Nothing may be lost: what a read does not give, the next one
// does. Then every channel alone, so that none can answer for another.
module tb_meter;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg v = 0, rd = 0; reg [4:0] ch = 0, a = 0; reg [23:0] x = 0; wire [23:0] q;
    meter dut (.c16(c16), .v(v), .ch(ch), .x(x), .rd(rd), .a(a), .q(q));
    reg [23:0] peak [0:27];
    integer errors = 0, both = 0, k, i;
    initial begin
        for (i = 0; i < 28; i = i + 1) peak[i] = 0;
        #1000;
        for (k = 0; k < 200000; k = k + 1) begin
            @(posedge c16) #1;
            v = $random; rd = $random;
            ch = $unsigned($random) % 28; a = $random & 1 ? ch : $unsigned($random) % 28;
            // small, large and equal values, 0 and full scale
            x = $random & 3 ? $unsigned($random) >> ($unsigned($random) % 24 + 8) : $random & 1 ? 24'h800000 : peak[ch];
            #20;
            if (rd && q !== peak[a]) begin errors = errors + 1; if (errors < 5) $display("ERROR channel %0d: %0d, expected %0d", a, q, peak[a]); end
            if (rd) peak[a] = 0;
            if (v && x > peak[ch]) peak[ch] = x;
            if (rd && v && a == ch) both = both + 1;
        end
        @(posedge c16) #1 v = 0; rd = 0;
        for (i = 0; i < 28; i = i + 1) begin
            for (k = 0; k < 28; k = k + 1) begin @(posedge c16) #1 rd = 1; a = k; end
            @(posedge c16) #1 rd = 0; v = 1; ch = i; x = 24'h100 + i; @(posedge c16) #1 v = 0;
            for (k = 0; k < 28; k = k + 1) begin
                @(posedge c16) #1 rd = 1; a = k; #20;
                if (q !== (k == i ? 24'h100 + i : 0)) begin errors = errors + 1; $display("ERROR channel %0d shows channel %0d", k, i); end
            end
            @(posedge c16) #1 rd = 0;
        end
        if (errors == 0) $display("OK meter: 200000 cycles, %0d with a sample and a read of one channel", both); else $display("FAILED: %0d errors", errors);
        $finish;
    end
endmodule
