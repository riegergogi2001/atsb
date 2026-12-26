// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the audio block, with receiver and filter of both ports before it and the transmitter of the processor beside it. Knows nothing
// about the format: test_audio_*.py write the frames that come in (frames.hex, at port B frames_b.hex) and what the processor does (cmd.txt), and check
// what is noted here:
//   sent.txt  frames sent (rmii.v); sent_b.txt those of port B
//   dac.txt   at each tick: sample counter of the sample that begins, the outputs of the one that ends, the digital ones last
//   read.txt  values read, in order
//   rings.txt with +rings: what is written into the output rings: time in ns, output, bits 9:0 of the date, sample
// cmd.txt: a line per action: time in cycles of 16 MHz, kind, register, value. Kind 0: write, 1: read, 2: the processor sends a frame of
// `value` bytes, 3: end, 4: port B has a link, 1, or none, 0, as at the start. +odd: the receiver of port B takes its inputs one
// cycle beside that of A, as another sampling phase makes it. +rate=<Hz>: the sample rate, 48000 without it. Input c is {c + 1, bits 18:0 of the sample counter}: a sample tells where and when it comes from.
// INPUTS: 8 for an SD8. The block has 16 all the same; those that the box lacks are at full scale here, so that one that is sent shows.
`ifndef INPUTS
`define INPUTS 16
`endif
//
// BOX_S32: the audio block of the S32, 32 inputs and 16 outputs, all analogue, and its transmitter of the processor. An input is {c + 1 in 6 bits, bits 17:0 of the sample counter} then.
`ifdef BOX_S32
`define GATE_IN 32
`define GATE_OUT 16
`else
`define GATE_IN 16
`define GATE_OUT 12
`endif
module tb_audio;
    localparam [47:0] MAC = 48'h563412_3d5302;           // 02:53:3d:12:34:56
    reg clk = 0; always #5 clk = ~clk;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg en = 0; always @(posedge clk) en <= ~en;
    integer hz; reg [17:0] rate = 18'd48000;
    initial if ($value$plusargs("rate=%d", hz)) rate = hz;
    wire tick; reg [31:0] st = 0;
    sample_clock sc (.clk(c16), .rate(rate), .trim(24'd0), .ctl(2'd1), .tick(tick), .wclk());
    always @(posedge c16) if (tick) st <= st + 1;
    reg [24*`GATE_IN-1:0] adc = 0; integer c;
`ifdef BOX_S32
    always @(st) for (c = 0; c < 32; c = c + 1) adc[24*c +: 24] = {c[5:0] + 6'd1, st[17:0]};
`else
    always @(st) for (c = 0; c < 16; c = c + 1) adc[24*c +: 24] = c < `INPUTS ? {c[4:0] + 5'd1, st[18:0]} : 24'h7FFFFF;
`endif

    reg odd; initial odd = $test$plusargs("odd");
    wire [1:0] dv, start, stb, f_end, f_ok, us, group, udp; wire [3:0] d; wire [23:0] at, f_len; wire [15:0] b; wire [31:0] port;
    rmii_player src (.clk(clk), .en(en), .dv(dv[0]), .d(d[1:0]), .sfd(), .over());
    rmii_player #(.FILE("frames_b.hex")) src_b (.clk(clk), .en(en), .dv(dv[1]), .d(d[3:2]), .sfd(), .over());
    genvar p;
    generate for (p = 0; p < 2; p = p + 1) begin : in
        rx_front #(.SECOND(p)) front (.clk(clk), .en(en ^ (p == 1 && odd)), .dv(dv[p]), .d(d[2*p +: 2]), .mac(p ? MAC ^ 48'h030000 : MAC), .mdns_on(1'b1),
            .sfd(), .start(start[p]), .stb(stb[p]), .at(at[12*p +: 12]), .b(b[8*p +: 8]), .f_end(f_end[p]), .f_ok(f_ok[p]), .f_len(f_len[12*p +: 12]),
            .want(), .low(), .clock(), .us(us[p]), .group(group[p]), .udp(udp[p]), .port(port[16*p +: 16]), .twin(), .n_crc(), .n_start());
    end endgenerate

    reg link_b = 0;
    reg we = 0, re = 0, send = 0, fill = 0; reg [4:0] a = 0; reg [31:0] wd = 0; wire [31:0] rd;
    reg [8:0] fa = 0; reg [10:0] len = 0;
    wire hold, idle, busy, atx, btx, qtx; wire [1:0] atd, btd, qtd; wire [24*`GATE_OUT-1:0] dac;
    audio dut (.c16(c16), .tick(tick), .st(st), .rate(rate), .reg_we(we), .reg_re(re), .reg_a(a), .reg_wd(wd), .reg_rd(rd), .adc(adc),
`ifdef BOX_S32
        .dac(dac),
`else
        .dac(dac[191:0]), .aes(dac[287:192]), .aes_rate(),
`endif
        .busy(), .trims(1'b1), .clk(clk), .link_b(link_b), .rx_start(start), .rx_stb(stb), .rx_at(at), .rx_b(b), .rx_end(f_end), .rx_ok(f_ok), .rx_len(f_len),
        .rx_us(us), .rx_group(group), .rx_udp(udp), .rx_port(port), .tx_en(en), .txq_idle(idle), .tx_hold(hold), .txen(atx), .txd(atd), .txen_b(btx), .txd_b(btd));
    eth_txq txq (.cclk(c16), .we(fill), .waddr(fa), .wdata(32'h55AA55AA), .send(send), .len(len), .busy(busy),
`ifndef BOX_S32
        .stamp(10'd0), .mt(32'd0), .mtt(1'b0), .n_sent(),
`endif
        .clk(clk), .en(en), .hold(hold), .idle(idle), .txen(qtx), .txd(qtd));
    rmii_writer out (.clk(clk), .en(en), .on(1'b1), .txen(atx | qtx), .txd(atd | qtd));
    // What the pads of port B get, whose processor frames nobody sends here.
    rmii_writer #(.FILE("sent_b.txt")) out_b (.clk(clk), .en(en), .on(1'b1), .txen(btx), .txd(btd));
    always @(posedge clk) if (!btx && btd != 0) begin $display("data on port B without a packet"); $finish; end
    always @(posedge clk) if ((atx | btx) & qtx) begin $display("two senders at once"); $finish; end

    // How often both ports did the same thing in the same cycle: a packet ended, a sample wanted to be written.
    integer ends = 0, writes = 0;
    always @(posedge clk) begin if (&f_end) ends = ends + 1; if (dut.rx.sb.a_we && dut.rx.sb.b_t[dut.rx.sb.WAIT-1]) writes = writes + 1; end
    integer fw = 0; initial if ($test$plusargs("rings")) fw = $fopen("rings.txt", "w");
    always @(posedge clk) if (fw != 0 && dut.jwe != 0) $fwrite(fw, "%0d %0d %0d %0d\n", $time, {dut.jwe[1], dut.jwa[10:8]}, {dut.jwd[25:24], dut.jwa[7:0]}, dut.jwd[23:0]);

    integer fc, fd, fr, n, kind, r, q; reg [31:0] when_, v, now = 0;
    always @(posedge c16) now <= now + 1;
    always @(posedge c16) if (tick) begin
        $fwrite(fd, "%0d", st + 1);
        for (q = 0; q < `GATE_OUT; q = q + 1) $fwrite(fd, " %0d", $signed(dac[24*q +: 24]));
        $fwrite(fd, "\n");
    end
    initial begin
        fc = $fopen("cmd.txt", "r"); fd = $fopen("dac.txt", "w"); fr = $fopen("read.txt", "w");
        for (n = 0; n < 512; n = n + 1) begin @(posedge c16); #1 fill = 1; fa = n; end
        @(posedge c16); #1 fill = 0;
        kind = 0;
        while (kind != 3) begin
            n = $fscanf(fc, "%d %d %d %h\n", when_, kind, r, v);
            while (now < when_) @(posedge c16);
            #1 if (kind == 4) link_b = v;
            a = r; wd = v; len = v; we = kind == 0; re = kind == 1; send = kind == 2;
            @(posedge c16); #1 we = 0; re = 0; send = 0;
            if (kind == 1) $fwrite(fr, "%0d\n", rd);
            @(posedge c16); @(posedge c16);
        end
        $fclose(fd); $fclose(fr);
        $display("in one cycle at both ports: %0d ends, %0d writes", ends, writes);
        $display("collisions in the input ring: %0d", dut.ring.hits);
        $display("collisions in the output rings: %0d", dut.jb.hits + dut.jb9.hits);
        $finish;
    end
endmodule
