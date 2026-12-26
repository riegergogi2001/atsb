// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
`timescale 1ns/1ps
// Bench of the audio path: the test signal is sent in SoundGrid packets, the packets are looped back to the reception,
// and the outputs must give the signal back, delayed. Transmit streams 1 to 3 go to other addresses
// (02:53:44:38:00:11 to 13, streams 8 to 10): the reception ignores them.
// Writes audio_tx.txt (one transmitted frame per line, FCS included) and audio_dac.txt (one line per sample: master
// counter, 8 outputs).
// Packet size: -DLG=0, 1 or 2 for 8, 16 or 32 samples (16 by default), transmit stream 0 and received stream;
// -DLG1, -DLG2, -DLG3 for transmit streams 1 to 3 (by default, as LG). Playback delay 48, or 80 with 32 samples.
// Digital level: input k (odd) at 8192 + 256 k, output 7 at half, everything else at 0 dB.
// -DK96: 96 kHz as LV1 uses it: playback delay 160, streams 1 and 2 carry the 16 inputs to one receiver as 10 + 6
// channels, stream 3 is a clock stream, and the processor sends control frames of the largest size, 1,514 bytes,
// as often as the audio lets it. What is sent, the age of each sample when it leaves and its margin before the
// buffer is overwritten go to audio_age.txt.
`ifndef LG
`define LG 1
`endif
`ifndef LG1
`define LG1 `LG
`endif
`ifndef LG2
`define LG2 `LG
`endif
`ifndef LG3
`define LG3 `LG
`endif
module tb_audio;
    localparam [1:0] LG = `LG;
    localparam [7:0] FPP = LG == 0 ? 8'd8 : LG == 1 ? 8'd16 : 8'd32;
    localparam [1:0] LG1 = `LG1, LG2 = `LG2, LG3 = `LG3;
    function [7:0] fppof(input [1:0] g); fppof = g == 2'd0 ? 8'd8 : g == 2'd1 ? 8'd16 : 8'd32; endfunction
`ifdef K96
    localparam [7:0] LAT = 8'd160;
    localparam integer CYCLES = 166;                     // 96.4 kHz: a little faster than real
`else
    localparam [7:0] LAT = LG == 2 ? 8'd80 : 8'd48;
    localparam integer CYCLES = 333;
`endif
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg clk = 0; always #5 clk = ~clk;
    reg en = 0; always @(posedge clk) en <= ~en;

    // one sample every 333 cycles (48,048 Hz, it does not matter here), 166 at 96 kHz
    reg [8:0] div = 0; reg tick = 0; reg [31:0] st = 1000;
    always @(posedge c16) begin
        tick <= 0;
        if (div == CYCLES - 1) begin div <= 0; tick <= 1; st <= st + 1; end else div <= div + 1;
    end

    reg we = 0, re = 0; reg [4:0] ra = 0; reg [31:0] wd = 0; wire [31:0] rd;
    wire txen; wire [1:0] txd; wire hold;
    wire [191:0] dac;
    localparam [47:0] MAC = 48'h010038445302;            // 02:53:44:38:00:01, first byte in the least significant one
    reg loop = 1;
    reg hurt = 0;                                        // flips bits of the looped packet
    wire [1:0] rxd = txd ^ {2{hurt}};
    wire f_end, f_ok;
    reg q_idle = 1;                                      // the processor's queue, see below
    eth_rxq #(.LW(8)) rxq (.clk(clk), .en(en), .dv(txen & loop), .d(rxd), .mac(MAC), .n_good(), .n_bad(), .n_lost(),
        .f_end(f_end), .f_ok(f_ok), .cclk(c16), .st(st), .avail(), .len(), .ts(), .raddr(9'd0), .rdata(), .pop(1'b0));
    // ADC: a different value per channel (channel k = (k + 1) x 2^16, x 2^11 from the 9th on: below the test signal,
    // otherwise the peak keeps the value from before it was switched on), read on the odd inputs (without the test
    // signal); an error in the channel selection changes the peak read.
    localparam [383:0] ADC = {24'h010000 >> 1, 24'h00F000 >> 1, 24'h00E000 >> 1, 24'h00D000 >> 1, 24'h00C000 >> 1, 24'h00B000 >> 1,
                              24'h00A000 >> 1, 24'h009000 >> 1, 24'h080000, 24'h070000, 24'h060000, 24'h050000,
                              24'h040000, 24'h030000, 24'h020000, 24'h010000};
    audio dut (.aes(), .aes_rate(), .c16(c16), .tick(tick), .st(st),
               .reg_we(we), .reg_re(re), .reg_a(ra), .reg_wd(wd), .reg_rd(rd),
               .adc(ADC), .dac(dac), .trims(1'b1), .quiet(1'b0), .restart(1'b0),
               .clk(clk), .rx_en(en), .rx_dv(txen & loop), .rx_d(rxd), .mac(MAC), .rx_end(f_end), .rx_ok(f_ok),
               .tx_en(en), .txq_idle(q_idle), .tx_hold(hold), .txen(txen), .txd(txd));

    // The processor's queue (eth_txq): starts a frame when the audio does not hold the wire, and finishes it.
`ifdef K96
    integer nctl = 0;
    initial begin #5000000; forever begin
        @(posedge clk); if (!hold && dut.gap == 0 && !txen) begin q_idle <= 0; #123040 @(posedge clk) q_idle <= 1; nctl = nctl + 1; #400000; end
    end end
`endif
    // Age, in samples, of what is read from the transmit buffer: 128 or more would be another sample.
    integer age = 0, late = 0, fage;
    always @(posedge clk) if (en && dut.act && dut.p_dat && dut.ni >= 48 && !dut.zq && dut.nch != 0) begin
        if ($signed(dut.mtl - dut.ts0) - $signed({1'b0, dut.tpos}) > age) age = $signed(dut.mtl - dut.ts0) - $signed({1'b0, dut.tpos});
        if ($signed(dut.mtl - dut.gend) > late) late = $signed(dut.mtl - dut.gend);
    end

    task wr(input [4:0] a, input [31:0] d);
        begin @(posedge c16); #1 we = 1; ra = a; wd = d; @(posedge c16); #1 we = 0; end
    endtask
    task rdpk(input [4:0] n, output [31:0] v);           // reads a peak (and resets it to zero)
        begin @(posedge c16); #1 re = 1; ra = n; @(posedge c16); #1 re = 0; v = rd; end
    endtask
    task hdr(input [1:0] slot, input [5:0] i, input [7:0] b);
        wr(13, {16'b0, slot, i, b});
    endtask

    // frames sent, byte by byte
    integer ft, fd, nb = 0, k;
    reg [1:0] cnt = 0; reg [7:0] sh = 0; reg in_f = 0, sfd = 0;
    always @(posedge clk) if (en) begin
        if (txen) begin
            if (!sfd) begin if (txd == 2'b11) begin sfd <= 1; cnt <= 0; end end
            else begin
                sh = {txd, sh[7:2]}; cnt <= cnt + 1;
                if (cnt == 3) begin $fwrite(ft, "%02x", sh); nb = nb + 1; end
            end
            in_f <= 1;
        end else if (in_f) begin in_f <= 0; sfd <= 0; $fwrite(ft, "\n"); end
    end
    always @(posedge c16) if (tick) begin
        $fwrite(fd, "%0d", st + 32'd5000);
        for (k = 0; k < 8; k = k + 1) $fwrite(fd, " %0d", $signed(dac[24*k +: 24]));
        $fwrite(fd, "\n");
    end

    reg [47:0] eth_dst; integer i, j; integer fp; reg [31:0] pv;
    reg [7:0] h [0:47];
    initial begin
        ft = $fopen("audio_tx.txt", "w"); fd = $fopen("audio_dac.txt", "w");
        // header of an audio packet addressed to ourselves, coming from 00:1c:d1:aa:bb:cc, stream 7
        for (i = 0; i < 48; i = i + 1) h[i] = 0;
        h[0] = 8'h02; h[1] = 8'h53; h[2] = 8'h44; h[3] = 8'h38; h[4] = 8'h00; h[5] = 8'h01;
        h[6] = 8'h00; h[7] = 8'h1c; h[8] = 8'hd1; h[9] = 8'haa; h[10] = 8'hbb; h[11] = 8'hcc;
        h[12] = 8'h89; h[13] = 8'h08;
        h[14] = 8'h01; h[15] = 8'h05; h[16] = 8'h03; h[18] = 8'h01; h[19] = 8'h10;
        h[20] = 8'h01; h[22] = 8'h01;
        h[28] = 8'h78; h[29] = 8'h56; h[30] = 8'h34; h[31] = 8'h12;        // token 0x12345678
        h[44] = FPP; h[46] = 8'h07;
        #2000;
        for (i = 0; i < 48; i = i + 1) hdr(0, i, h[i]);
        for (j = 1; j < 4; j = j + 1)
            for (i = 0; i < 48; i = i + 1)
                hdr(j, i, i == 5 ? 8'h10 + j : i == 46 ? 8'd7 + j :
                          i == 44 ? fppof(j == 1 ? LG1 : j == 2 ? LG2 : LG3) : h[i]);
        wr(1, 32'd5000);                                 // master counter = st + 5000
        wr(2, {24'b0, LAT});                             // playback delay
        for (i = 1; i < 16; i = i + 2) wr(27, {11'b0, i[4:0], 16'd8192 + 16'd256 * i[15:0]});
        wr(27, {11'b0, 5'd22, 16'd4096});
        #6000000;                                        // idle for 288 samples: every slot has been emptied once, as on the board
        wr(18, {16'b0, 6'b0, LG, LG3, LG2, LG1, LG});     // sizes: received stream 0, transmit streams 0 to 3
        wr(3, 32'h12345678);
        wr(4, 32'h87ccbbaa);                             // received stream 0: source ..aa:bb:cc, stream 7
        // 3 channels sent: input 0, silence, input 2; stored in outputs 6, 4 and 1
        wr(12, {22'b0, 2'd0, 4'd0, 1'b1, 3'd6});
        wr(12, {22'b0, 2'd0, 4'd1, 1'b1, 3'd4});
        wr(12, {22'b0, 2'd0, 4'd2, 1'b1, 3'd1});
        wr(14, {20'b0, 4'd2, 4'd9, 4'd0});               // input 0, silence, input 2
        wr(23, 32'hfffa);
        wr(8, 32'h23);                                   // transmit stream 0 on, 3 channels
`ifdef K96
        wr(15, 32'h76543210); wr(20, 32'h98);            // stream 1: inputs 1 to 10
        wr(24, 32'hfc00);
        wr(9, 32'h2A);
        wr(16, 32'h00FEDCBA);                            // stream 2: inputs 11 to 16
        wr(25, 32'hffc0);
        wr(10, 32'h26);
`else
        wr(15, 32'd1);                                   // stream 1: input 1
        wr(24, 32'hfffe);
        wr(9, 32'h21);
        // stream 2: the 16 inputs, or with 32 samples the last 11 (the most that a frame carries)
        wr(16, LG2 == 2 ? 32'hCBA98765 : 32'h76543210);
        wr(21, LG2 == 2 ? 32'h00000FED : 32'hFEDCBA98);
        wr(25, LG2 == 2 ? 32'hF800 : 32'h0);
        wr(10, LG2 == 2 ? 32'h2B : 32'h30);
`endif
        wr(26, 32'hffff);                                // stream 3: no channel, all silent
        wr(11, 32'h20);                                  // stream 3: clock stream, header only
        wr(0, 32'h555501);                               // reception; test signal on the even inputs
        #20000000;                                       // 20 ms: the 24 peaks (inputs 9 to 16, inputs 1 to 8, outputs)
        fp = $fopen("audio_pk.txt", "w");
        for (i = 8; i < 32; i = i + 1) begin rdpk(i, pv); $fwrite(fp, "%0d\n", pv); end
        $fclose(fp);
        // One damaged packet of stream 0: high bytes of samples of channel 1, in the middle of the payload
        @(posedge clk) while (!(dut.act && dut.tslot == 0 && dut.k == 14'd32 + 4 * (48 + 2 * 4))) @(posedge clk);
        $fwrite(fd, "X\n");
        hurt = 1; #400 hurt = 0;
        #5000000;
        rdpk(5'd1, pv); fp = $fopen("audio_err.txt", "w"); $fwrite(fp, "%0d", pv[15:0]);
        rdpk(5'd2, pv); $fwrite(fp, " %0d", pv[15:0]);
        for (i = 4; i < 8; i = i + 1) begin rdpk(i, pv); $fwrite(fp, " %0d,%0d", pv[31:16], pv[15:0]); end
        rdpk(5'd4, pv); $fwrite(fp, " %0d\n", pv); $fclose(fp);
        loop = 0;                                        // no more packets: the outputs must fall silent
        #10000000;
        $fclose(ft); $fclose(fd);
        fage = $fopen("audio_age.txt", "w"); $fwrite(fage, "%0d %0d\n", age, late); $fclose(fage);
        $finish;
    end
endmodule
