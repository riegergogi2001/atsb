// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The queues of the processor for both ports, and who has the memory. Bit 0 or the lower half of each pair of signals is port A, the other port B.
//
// Without a cable in B port A has the whole memory, as if there were no B. Once B has a link each port gets one half: at the next instant at which nothing of A
// waits and none of its frames is coming in, so A loses nothing by it, and until then what comes at B is lost. A takes the half of B back when B has had no
// link for 2^LINKW cycles of `cclk` (4.2 s) and both queues are quiet: a cable that is pulled and put in again changes nothing.
//
// The processor reads one port at a time, that of `port`. `avail` speaks of both.
//
// Another FPGA: the memory is in rx_memory.v, the rest is plain logic. If the program runs on a microcontroller beside the FPGA, put its SPI or bus on `port`,
// `avail`, `len`, `ts`, `tc`, `raddr`, `rdata` and `pop`.
module rx_queues #(parameter LINKW = 26)(
    input clk,
    input [1:0] sfd, input [1:0] start, input [1:0] stb, input [23:0] at, input [15:0] b, input [1:0] f_end, input [1:0] f_ok, input [23:0] f_len,   // rx_front.v
    input [1:0] want, input [1:0] low, input [1:0] clock,
    output [31:0] n_good, output [31:0] n_bad, output [31:0] n_lost,
    input cclk, input [31:0] st, input [8:0] cyc,
    input link_b,                        // port B has a link (cclk)
    input port, output [1:0] avail, output [10:0] len, output [31:0] ts, output [8:0] tc,
    input [8:0] raddr, output [31:0] rdata, input pop);

    // B counts from its link on, and until it has been without one for long.
    reg [LINKW-1:0] gone = 0; reg b_in = 0;
    always @(posedge cclk)
        if (link_b) begin gone <= 0; b_in <= 1; end
        else if (&gone) b_in <= 0;
        else gone <= gone + 1'b1;

    wire [1:0] quiet;
    reg [1:0] b_s = 0; reg half = 0;
    always @(posedge clk) begin
        b_s <= {b_s[0], b_in};
        if (quiet[0] && (half ? !b_s[1] && quiet[1] : b_s[1])) half <= !half;
    end
    reg [1:0] half_s = 0;                // known to the reader 0.2 us later; the next frame of anybody is complete after 5 us at the earliest
    always @(posedge cclk) half_s <= {half_s[0], half};

    wire [1:0] we; wire [19:0] wa, first; wire [63:0] wd, tss; wire [21:0] lens; wire [17:0] tcs;
    genvar p;
    generate for (p = 0; p < 2; p = p + 1) begin : q
        eth_rxq rxq (.clk(clk), .sfd(sfd[p]), .start(start[p]), .stb(stb[p]), .at(at[12*p +: 12]), .b(b[8*p +: 8]), .f_end(f_end[p]), .f_ok(f_ok[p]),
            .f_len(f_len[12*p +: 12]), .want(want[p]), .low(low[p]), .clock(clock[p]), .take(p == 0 || half), .half(half), .quiet(quiet[p]),
            .n_good(n_good[16*p +: 16]), .n_bad(n_bad[16*p +: 16]), .n_lost(n_lost[16*p +: 16]),
            .we(we[p]), .wa(wa[10*p +: 10]), .wd(wd[32*p +: 32]), .cclk(cclk), .st(st), .cyc(cyc), .avail(avail[p]), .len(lens[11*p +: 11]),
            .ts(tss[32*p +: 32]), .tc(tcs[9*p +: 9]), .first(first[10*p +: 10]), .pop(pop && port == p));
    end endgenerate
    assign len = port ? lens[21:11] : lens[10:0];
    assign ts = port ? tss[63:32] : tss[31:0];
    assign tc = port ? tcs[17:9] : tcs[8:0];
    wire [9:0] ra = (port ? first[19:10] : first[9:0]) + raddr;
    rx_memory mem (.clk(clk), .half(half), .a_we(we[0]), .a_wa(wa[9:0]), .a_wd(wd[31:0]), .b_we(we[1]), .b_wa(wa[18:10]), .b_wd(wd[63:32]),
        .cclk(cclk), .half_c(half_s[1]), .port(port), .ra(ra), .q(rdata));
endmodule
