// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
`timescale 1ns/1ps
// Bench of the MCU bus (rtl/mcu/mcu_bus.v), its additions: auxiliary mailbox of port A and latch of the preamps. The
// MCU is simulated with its levels of 190 ns.
// CHAIN: length of the preamp chain, 144 or 72 (SD8). Prints OK or WRONG.
`ifndef CHAIN
`define CHAIN 144
`endif
module tb_mcu;
    reg clk = 0; always #31.25 clk = ~clk;
    reg sck = 0, sel0_n = 1, sel1_n = 1, mosi = 0;
    wire miso, miso_oe;
    reg mb_we = 0, mb_go = 0; reg [3:0] mb_a = 0; reg [31:0] mb_wd = 0;
    wire mb_full, slat; wire [15:0] mb_acks, mb_reads;
    wire [31:0] r0e, r0b;
    wire [15:0] r0e_n;
    reg restart = 0;
    reg run = 1; reg link = 1; reg [3:0] led = 0;
    reg pre_ok = 0, ada_busy = 0; wire rp_busy;
    wire rp_act, rp_sclk, rp_sdo; wire [7:0] chain_len;
    localparam BYTES = `CHAIN / 8;
    localparam [`CHAIN-1:0] WORD = 144'hA0A1A2A3A4A5A6A7A8A9AAABACADAEAFB0B1 >> (144 - `CHAIN);
    mcu_bus #(.CHAIN(`CHAIN)) dut (.clk(clk), .sck(sck), .sel0_n(sel0_n), .sel1_n(sel1_n), .mosi(mosi),
        .miso(miso), .miso_oe(miso_oe), .run(run), .link(link), .led(led), .r0e(r0e), .r0b(r0b), .r0e_n(r0e_n),
        .last_addr(), .last_data(), .last_raddr(), .last_rval(), .wcount(), .rcount(), .nframes(),
        .nbad(), .nspi(), .minlo(), .minhi(), .fptr(), .wptr(), .sptr(),
        .fra(7'd0), .frd(), .wra(6'd0), .wrd(), .sra(8'd0), .srd(),
        .mb_we(mb_we), .mb_a(mb_a), .mb_wd(mb_wd), .mb_go(mb_go),
        .mb_full(mb_full), .mb_acks(mb_acks), .mb_reads(mb_reads), .pre_ok(pre_ok), .restart(restart), .ada_busy(ada_busy), .rp_busy(rp_busy), .slat(slat), .nlat(), .chain_len(chain_len), .rp_act(rp_act), .rp_sclk(rp_sclk), .rp_sdo(rp_sdo));
    // Pads as rtl/top.v builds them: the clock line is shared with the converters, the latch is one cycle later.
    wire cnv_sel = ~sel1_n & (r0b[2:0] == 3'd2 || r0b[2:0] == 3'd3);
    wire ada_sclk = rp_act ? rp_sclk : cnv_sel & sck;
    wire ada_sdout = rp_act ? rp_sdo : cnv_sel & mosi;
    reg ada_slat = 0; always @(posedge clk) ada_slat <= slat;
    // Model of the 595 chain. stray: clock edges between the last bit of a word and the end of its latch pulse.
    reg [`CHAIN-1:0] chain = 0, outq = 0;
    integer nbit = 0, stray = 0;
    always @(posedge rp_act) nbit = 0;
    always @(posedge ada_sclk) begin
        chain <= {chain[`CHAIN-2:0], ada_sdout};
        nbit = nbit + 1; if (nbit > `CHAIN) stray = stray + 1;
    end
    always @(posedge ada_slat) outq <= chain;
    always @(negedge ada_slat) nbit = -1000000;          // free until the next word

    task frame(input typ, input [31:0] v, output [31:0] rd);
        integer i; reg [32:0] w;
        begin
            w = {typ, v}; rd = 0;
            sel0_n = 0; #400;
            for (i = 32; i >= 0; i = i - 1) begin
                mosi = w[i]; #190 sck = 1; #100 if (i < 32) rd = {rd[30:0], miso}; #90 sck = 0;
            end
            #200 sel0_n = 1; #400;
        end
    endtask
    reg [31:0] dummy;
    task wr(input [31:0] a, input [31:0] d); begin frame(1, a & 32'h7fffffff, dummy); frame(0, d, dummy); end endtask
    task rdr(input [31:0] a, output [31:0] d); begin frame(1, a | 32'h80000000, dummy); frame(0, 0, d); end endtask
    task spi1(input [7:0] b); integer i; begin
        for (i = 7; i >= 0; i = i - 1) begin mosi = b[i]; #190 sck = 1; #190 sck = 0; end end endtask

    integer ok = 1, nl = 0, i, ph, nclk = 0;
    always @(posedge rp_sclk) nclk = nclk + 1;
    reg [31:0] v;
    always @(posedge slat) nl = nl + 1;
    initial begin
        #1000;
        // stray SEL1 frame before any write of 0x0B (seen on the board at start-up): nothing
        sel1_n = 0; #300; for (i = 0; i < 9; i = i + 1) spi1(8'hFF); #300 sel1_n = 1; #2000;
        if (nl != 0) begin ok = 0; $display("latch on a stray frame"); end
        rdr(32'h10, v); if (v != 32'h80020000) begin ok = 0; $display("version %h", v); end
        // preamps: the bytes of a word under SEL1 with 0x0B = 1 -> one latch pulse
        wr(32'h0B, 1);
        // Preamps not released: words of the right length, in any number, neither clock nor latch the chain. The
        // last one goes out at the release, once the FPGA has done writing to the DAC.
        sel1_n = 0; #300; for (i = 0; i < BYTES; i = i + 1) spi1(8'hFF); #300 sel1_n = 1; #200000;
        sel1_n = 0; #300; for (i = 0; i < BYTES; i = i + 1) spi1(8'hA0 + i); #300 sel1_n = 1; #200000;
        sel1_n = 0; #300; for (i = 0; i < 5; i = i + 1) spi1(8'hFF); #300 sel1_n = 1; #200000;
        if (nclk != 0 || nl != 0 || rp_busy) begin ok = 0; $display("locked: %0d clocks, %0d latches", nclk, nl); end
        ada_busy = 1; pre_ok = 1; #200000;
        if (nclk != 0 || !rp_busy) begin ok = 0; $display("preamp word sent during a write to the DAC"); end
        ada_busy = 0; #200000;
        if (nclk != `CHAIN || rp_busy) begin ok = 0; $display("release: %0d clocks", nclk); end
        sel1_n = 0; #300; for (i = 0; i < BYTES; i = i + 1) spi1(8'h00); #300 sel1_n = 1;
        if (outq != WORD) begin ok = 0; $display("word at the release %h", outq); end
        #200000;
        if (outq != 0 || nl != 2) begin ok = 0; $display("next word %h, %0d latches", outq, nl); end
        nl = 0;
        sel1_n = 0; #300; for (i = 0; i < BYTES; i = i + 1) spi1(8'hA0 + i); #300 sel1_n = 1; #200000;
        if (chain_len != `CHAIN) begin ok = 0; $display("length %0d", chain_len); end
        if (nl != 1) begin ok = 0; $display("latches %0d", nl); end
        if (outq != WORD) begin ok = 0; $display("latched word %h", outq); end
        // the length of the other box, one edge less and one more: no latch, but the length is noted
        sel1_n = 0; #300; for (i = 0; i < 216 - `CHAIN; i = i + 1) begin #190 sck = 1; #190 sck = 0; end #300 sel1_n = 1; #2000;
        if (chain_len != 216 - `CHAIN) begin ok = 0; $display("length %0d", chain_len); end
        sel1_n = 0; #300; for (i = 0; i < `CHAIN - 1; i = i + 1) begin #190 sck = 1; #190 sck = 0; end #300 sel1_n = 1; #2000;
        sel1_n = 0; #300; for (i = 0; i < `CHAIN + 1; i = i + 1) begin #190 sck = 1; #190 sck = 0; end #300 sel1_n = 1; #2000;
        #200000;
        if (nl != 1) begin ok = 0; $display("latch on a wrong length"); end
        // converters: no latch
        wr(32'h0B, 2);
        sel1_n = 0; #300; spi1(8'h9E); spi1(8'h01); spi1(8'h8B); #300 sel1_n = 1; #2000;
        if (nl != 1) begin ok = 0; $display("one latch too many"); end
        // The controller talks to a converter while a word is sent again: its clock crosses the end of the word, at
        // every phase. What is latched must be the word, with no edge of that clock before the latch pulse is over.
        for (ph = 0; ph < 19; ph = ph + 1) begin
            wr(32'h0B, 1);
            stray = 0;
            sel1_n = 0; #300; for (i = 0; i < BYTES; i = i + 1) spi1(8'hA0 + i); #300 sel1_n = 1; #3000;
            wr(32'h0B, 2);
            if (!rp_act) begin ok = 0; $display("the word was over too early for this test"); end
            #(20 * ph) sel1_n = 0; #300; for (i = 0; i < 45; i = i + 1) spi1(8'h55); #300 sel1_n = 1; #20000;
            if (outq != WORD || stray != 0) begin
                ok = 0; $display("converter clock %0d ns later: %0d edges before the end of the latch, latched %h", 20 * ph, stray, outq);
            end
        end
        // mailbox
        rdr(32'h43002, v); if (v != 0) begin ok = 0; $display("mailbox full at the start"); end
        for (i = 0; i < 15; i = i + 1) begin
            @(posedge clk) begin mb_we <= 1; mb_a <= i; mb_wd <= 32'h1000 * i + 7; end
        end
        @(posedge clk) begin mb_we <= 0; mb_go <= 1; end
        @(posedge clk) mb_go <= 0;
        rdr(32'h43002, v); if (v != 1) begin ok = 0; $display("state %h", v); end
        for (i = 0; i < 15; i = i + 1) begin
            rdr(32'h42000 + i, v); if (v != 32'h1000 * i + 7) begin ok = 0; $display("word %0d = %h", i, v); end
        end
        wr(32'h43002, 1);
        rdr(32'h43002, v); if (v != 0 || mb_acks != 1 || mb_reads != 1) begin ok = 0; $display("acknowledgement %h %0d %0d", v, mb_acks, mb_reads); end
        rdr(32'h42100, v); if (v != 0) begin ok = 0; $display("buffer 1 not empty"); end
        // The processor starts again while a message waits, half read, and with a word that waits for the DAC. Nothing old may
        // reach the chain: not that word, not the one that the MCU makes of the old message, whose acknowledgement comes late.
        wr(32'h0B, 1); nl = 0;
        @(posedge clk) mb_go <= 1; @(posedge clk) mb_go <= 0;
        rdr(32'h43002, v); if (v != 1) begin ok = 0; $display("message before the restart: %h", v); end
        ada_busy = 1; sel1_n = 0; #300; for (i = 0; i < BYTES; i = i + 1) spi1(8'hEE); #300 sel1_n = 1; #2000;
        if (!rp_busy) begin ok = 0; $display("no word waits before the restart"); end
        @(posedge clk) begin restart <= 1; pre_ok <= 0; end #8000; @(posedge clk) restart <= 0; ada_busy = 0;
        rdr(32'h42000, v);
        @(posedge clk) mb_go <= 1; @(posedge clk) mb_go <= 0;          // the message of the new start
        wr(32'h43002, 1);
        sel1_n = 0; #300; for (i = 0; i < BYTES; i = i + 1) spi1(8'hEE); #300 sel1_n = 1; #2000;
        pre_ok = 1; #200000;
        sel1_n = 0; #300; for (i = 0; i < BYTES; i = i + 1) spi1(8'hEE); #300 sel1_n = 1; #200000;
        if (nl != 0) begin ok = 0; $display("an old word latched after a restart: %h", outq); end
        rdr(32'h43002, v); if (v != 1) begin ok = 0; $display("the message of the new start was lost"); end
        wr(32'h43002, 1);
        rdr(32'h43002, v); if (v != 0) begin ok = 0; $display("the message of the new start is not consumed"); end
        sel1_n = 0; #300; for (i = 0; i < BYTES; i = i + 1) spi1(8'h11); #300 sel1_n = 1; #200000;
        if (nl != 1 || outq != {BYTES{8'h11}}) begin ok = 0; $display("the new word is not latched: %0d, %h", nl, outq); end
        // register 0x0F: bits 3:0 of the firmware, a loss of link on the port in use always visible (bit 2)
        for (i = 0; i < 64; i = i + 1) begin
            led = i[3:0]; link = i[4]; run = i[0] ^ i[5];
            rdr(32'h0F, v);
            if (v != {run, 27'b0, led[3], led[2] | ~link, led[1:0]} || (!link && !v[2])) begin
                ok = 0; $display("0x0F = %h for led %b link %b", v, led, link);
            end
        end
        // counter of the writes of 0x0E (the firmware waits for the first one before it reads the switch)
        if (r0e_n != 0) begin ok = 0; $display("0x0E written %0d times at the start", r0e_n); end
        wr(32'h0E, 32'h00008000); wr(32'h0D, 5); wr(32'h0E, 32'h00028000);
        if (r0e_n != 2 || r0e != 32'h00028000) begin ok = 0; $display("0x0E: %0d writes, %h", r0e_n, r0e); end
        if (ok) $display("OK"); else $display("WRONG");
        $finish;
    end
endmodule
