// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the transmitted streams (rtl/audio/audio.v) switched off, by the program or by a reset of the processor, and on again in the very cycle in
// which a packet starts. The settings are written at 16 MHz and taken at 100 MHz, and the timing between the two is not constrained:
// the bench gives the 100 MHz side a value of which any bits are still the old ones, for one cycle. q_idle holds the packet back until then.
// Every packet on the wire must be whole: right check sequence, and the length that the stream in its header has. After each
// time the four streams must come back. Prints OK or FAILED.
module tb_tx_switch;
    integer seed = 1, i, j, t, errors = 0, packets = 0, wrong = 0;
    function integer rnd(input integer n); rnd = $unsigned($random(seed)) % n; endfunction
    reg clk = 0; always #5 clk = ~clk;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg tgl = 0; always @(posedge clk) tgl <= ~tgl;
    reg [8:0] div = 0; reg tick = 0; reg [31:0] st = 0;
    always @(posedge c16) begin tick <= div == 166; div <= div == 166 ? 9'd0 : div + 1'b1; if (tick) st <= st + 1; end

    reg we = 0, restart = 0, q_idle = 1; reg [4:0] ra = 0; reg [31:0] wd = 0;
    wire txen, hold; wire [1:0] txd;
    audio dut (.c16(c16), .tick(tick), .st(st), .reg_we(we), .reg_re(1'b0), .reg_a(ra), .reg_wd(wd), .reg_rd(), .adc(384'd0), .dac(), .busy(),
        .spare_rd(1'b0), .spare(), .trims(1'b1), .quiet(1'b0), .restart(restart), .aes(), .aes_rate(), .clk(clk), .rx_en(tgl), .rx_dv(1'b0),
        .rx_d(2'd0), .mac(48'd0), .rx_end(1'b0), .rx_ok(1'b0), .tx_en(tgl), .txq_idle(q_idle), .tx_hold(hold), .txen(txen), .txd(txd), .mtx(), .mtt());
    task wr(input [4:0] n, input [31:0] v); begin @(posedge c16) #1 we = 1; ra = n; wd = v; @(posedge c16) #1 we = 0; end endtask

    // Wire
    reg [4:0] chans [0:3]; integer seen [0:3];
    function [31:0] crc8(input [31:0] x, input [7:0] v); integer n; begin
        crc8 = x ^ v; for (n = 0; n < 8; n = n + 1) crc8 = (crc8 >> 1) ^ (crc8[0] ? 32'hEDB88320 : 0); end endfunction
    reg data = 0; integer nd = 0; reg [7:0] sh = 0, id = 0; reg [31:0] crc = 0;
    always @(posedge clk) if (tgl) begin
        if (txen && !data) begin if (txd == 2'b11) begin data = 1; nd = 0; crc = 32'hFFFFFFFF; end end
        else if (txen) begin
            sh = {txd, sh[7:2]}; nd = nd + 1;
            if (nd % 4 == 0) begin crc = crc8(crc, sh); if (nd == 4 * 47) id = sh; end
        end else if (data) begin
            data = 0; packets = packets + 1; seen[id % 4] = seen[id % 4] + 1;
            if (crc != 32'hDEBB20E3 || id > 3 || nd != 4 * (4 + 48 + 32 * chans[id % 4])) begin
                wrong = wrong + 1; if (wrong < 6) $display("packet of stream %0d with %0d bytes instead of %0d", id, nd / 4 - 4, 48 + 32 * chans[id % 4]);
            end
        end
    end

    // Old and new settings of the four streams, and for each bit whether it is there already
    reg [5:0] was0, was1, was2, was3, is0, is1, is2, is3;
    function [5:0] torn(input [5:0] a, input [5:0] b, input [5:0] m); torn = (a & ~m) | (b & m); endfunction
    task mixture; begin
        #0.5 is0 = dut.tctl0; is1 = dut.tctl1; is2 = dut.tctl2; is3 = dut.tctl3;
        force dut.tctl0 = torn(was0, is0, t); force dut.tctl1 = torn(was1, is1, t); force dut.tctl2 = torn(was2, is2, t); force dut.tctl3 = torn(was3, is3, t);
        // taken once: this edge is where a packet may start
        @(posedge clk) #0.5;
        release dut.tctl0; release dut.tctl1; release dut.tctl2; release dut.tctl3;
        dut.tctl0 = is0; dut.tctl1 = is1; dut.tctl2 = is2; dut.tctl3 = is3;
    end endtask
    initial begin
        for (j = 0; j < 4; j = j + 1) for (i = 0; i < 48; i = i + 1) wr(13, {16'd0, j[1:0], i[5:0], i == 46 ? {6'd0, j[1:0]} : 8'd0});
        wr(18, 0); chans[0] = 11; chans[1] = 5; chans[2] = 16; chans[3] = 7;
        repeat (150) begin
            for (j = 0; j < 4; j = j + 1) begin seen[j] = 0; wr(8 + j, 32'h20 | chans[j]); end
            repeat (24) @(posedge tick);
            #1000 for (j = 0; j < 4; j = j + 1) if (seen[j] == 0) begin errors = errors + 1; $display("stream %0d did not come back", j); end
            // the transmitter waits for the queue of the processor, with a stream of this round next
            q_idle = 0; repeat (12) @(posedge tick);
            repeat (rnd(8)) @(posedge clk);
            t = $random(seed);
            was0 = dut.tctl0; was1 = dut.tctl1; was2 = dut.tctl2; was3 = dut.tctl3;
            if (rnd(2)) begin                            // the processor starts again
                @(posedge c16) #1 restart = 1; @(posedge c16) q_idle = 1; mixture; #400 restart = 0;
            end else begin                               // the program: tx_off() of fw/audio.c, the first stream
                @(posedge c16) #1 we = 1; ra = 8; wd = 0; @(posedge c16) q_idle = 1; mixture; #1 we = 0;
                wr(9, 0); wr(10, 0); wr(11, 0);
            end
            repeat (12) @(posedge tick);
            t = packets; repeat (12) @(posedge tick);
            if (packets != t) begin errors = errors + 1; $display("a stream goes on"); end
        end
        $display("%0d packets, %0d not whole, %0d other errors", packets, wrong, errors);
        if (wrong == 0 && errors == 0 && packets > 1000) $display("OK"); else $display("FAILED");
        $finish;
    end
endmodule
