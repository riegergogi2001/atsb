// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the way of a frame to the processor, from both ports: rx_front.v for each, rx_queues.v. The frames come from frames.hex and, at port B, frames_b.hex
// (rmii.v). links.txt says what port B has and when: lines of time in units of 10 ns, link, "takes discovery". Without a link nothing is different from
// a unit with one port.
//
// The reader does what the program does: port A before B, but after three frames of A in a row one of B that waits. It takes them at the
// pace given by PACE, in cycles between two frames, 0: as fast as it can, and only from HOLD ns on. queue.txt and queue_b.txt: each
// frame as the processor sees it, with its time stamp; the last line has the counters. sfd.txt, sfd_b.txt: when each start delimiter was over, as the
// processor counts: samples and ns since the sample began. Driven and checked by test_queue.py.
// +odd: the receiver of port B takes its inputs one cycle of 100 MHz beside that of A, as another sampling phase makes it.
`ifndef PACE
`define PACE 0
`endif
`ifndef HOLD
`define HOLD 0
`endif
`ifndef LINKW
`define LINKW 26
`endif
module tb_queue;
    localparam [47:0] MAC = 48'h563412_3d5302;           // 02:53:3d:12:34:56, port B 02:53:3e:12:34:56
    reg clk = 0; always #5 clk = ~clk;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg en = 0; always @(posedge clk) en <= ~en;
    wire tick; reg [31:0] st = 7000; reg [8:0] cyc = 0; realtime ttick = 0;
    sample_clock sc (.clk(c16), .rate(18'd48000), .trim(24'd0), .ctl(2'd1), .tick(tick), .wclk());
    always @(posedge c16) if (tick) begin st <= st + 1; cyc <= 0; ttick = $realtime; end else cyc <= cyc + 1;

    reg link = 0, mdns = 0, odd = 0; initial odd = $test$plusargs("odd");
    wire [1:0] dv, over, t0, sfd, start, stb, f_end, f_ok, want, low, clock, twin; wire [3:0] d; wire [23:0] at, f_len; wire [15:0] b;
    rmii_player src (.clk(clk), .en(en), .dv(dv[0]), .d(d[1:0]), .sfd(t0[0]), .over(over[0]));
    rmii_player #(.FILE("frames_b.hex")) src_b (.clk(clk), .en(en), .dv(dv[1]), .d(d[3:2]), .sfd(t0[1]), .over(over[1]));
    genvar p;
    generate for (p = 0; p < 2; p = p + 1) begin : port
        rx_front #(.SECOND(p)) front (.clk(clk), .en(en ^ (p == 1 && odd)), .dv(dv[p]), .d(d[2*p +: 2]), .mac(p ? MAC ^ 48'h030000 : MAC), .mdns_on(p == 0 || mdns),
            .sfd(sfd[p]), .start(start[p]), .stb(stb[p]), .at(at[12*p +: 12]), .b(b[8*p +: 8]), .f_end(f_end[p]), .f_ok(f_ok[p]), .f_len(f_len[12*p +: 12]),
            .want(want[p]), .low(low[p]), .clock(clock[p]), .us(), .group(), .udp(), .port(), .twin(twin[p]), .n_crc(), .n_start());
    end endgenerate
    wire [1:0] avail; wire [10:0] len; wire [31:0] ts, rdata; wire [8:0] tc; reg [8:0] raddr = 0; reg pop = 0, who = 0;
    wire [31:0] n_good, n_bad, n_lost;
    rx_queues #(.LINKW(`LINKW)) rxq (.clk(clk), .sfd(sfd), .start(start), .stb(stb), .at(at), .b(b), .f_end(f_end), .f_ok(f_ok), .f_len(f_len), .want(want), .low(low), .clock(clock),
        .n_good(n_good), .n_bad(n_bad), .n_lost(n_lost), .cclk(c16), .st(st), .cyc(cyc), .link_b(link), .port(who), .avail(avail), .len(len), .ts(ts), .tc(tc),
        .raddr(raddr), .rdata(rdata), .pop(pop));
    integer changes = 0; always @(rxq.half) if ($time > 0) changes = changes + 1;
    integer twins [0:1]; initial begin twins[0] = 0; twins[1] = 0; end
    always @(posedge clk) begin if (twin[0]) twins[0] = twins[0] + 1; if (twin[1]) twins[1] = twins[1] + 1; end

    integer fl, n, when_, l, m;
    initial begin
        fl = $fopen("links.txt", "r"); n = 3;
        while (n == 3) begin
            n = $fscanf(fl, "%d %d %d\n", when_, l, m);
            if (n == 3) begin while ($time < 10 * when_) @(posedge c16); #1 link = l; mdns = m; end
        end
    end

    integer fq [0:1], fs [0:1], i, row = 0;
    initial begin fq[0] = $fopen("queue.txt", "w"); fs[0] = $fopen("sfd.txt", "w"); fq[1] = $fopen("queue_b.txt", "w"); fs[1] = $fopen("sfd_b.txt", "w"); end
    // The first bit after the delimiter begins when its last dibit ends: one period of the RMII clock after the toggle's dibit.
    always @(t0[0]) if ($time > 0) $fwrite(fs[0], "%0d %0d\n", st, $rtoi($realtime + 10.0 - ttick));
    always @(t0[1]) if ($time > 0) $fwrite(fs[1], "%0d %0d\n", st, $rtoi($realtime + 10.0 - ttick));
    initial begin
        #(`HOLD);
        forever begin
            @(posedge c16);
            if (avail != 0) begin
                #1 who = avail[1] && (!avail[0] || row == 3); row = who ? 0 : row + (row != 3); @(posedge c16);
                $fwrite(fq[who], "%0d %0d %0d ", ts, tc, len);
                for (i = 0; i < len; i = i + 1) begin
                    if (i % 4 == 0) begin #1 raddr = i / 4; @(posedge c16); #1; end
                    $fwrite(fq[who], "%02x", rdata[8 * (i % 4) +: 8]);
                end
                $fwrite(fq[who], "\n");
                #1 pop = 1; @(posedge c16); #1 pop = 0;
                repeat (3 + `PACE) @(posedge c16);
            end else if (&over) begin
                repeat (50) @(posedge c16);
                if (avail == 0) begin
                    for (i = 0; i < 2; i = i + 1) $fwrite(fq[i], "end %0d %0d %0d %0d\n", n_good[16*i +: 16], n_bad[16*i +: 16], n_lost[16*i +: 16], twins[i]);
                    $display("changes of the memory: %0d", changes);
                    $finish;
                end
            end
        end
    end
endmodule
