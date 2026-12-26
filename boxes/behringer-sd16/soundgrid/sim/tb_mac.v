// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
`timescale 1ns/1ps
// Bench of the MAC: the transmit queue is looped back to the receive queue.
// Checks the filtering (destination, EtherType, audio discarded), the lengths, the content, the arrival date and the
// behaviour with the queue full. RXLW: size limit of a frame of the receive queue (9: 2 KB, 8: 1 KB), given by
// -DRXLW=8.
`ifndef RXLW
`define RXLW 9
`endif
module tb_mac;
    reg clk = 0; always #5 clk = ~clk;
    reg cclk = 0; always #31.25 cclk = ~cclk;
    reg tgl = 0; always @(posedge clk) tgl <= ~tgl;
    reg [31:0] st = 0; always @(posedge cclk) st <= st + 1;

    reg we = 0, send = 0, pop = 0; reg [8:0] waddr = 0, raddr = 0; reg [31:0] wdata = 0; reg [10:0] slen = 0;
    wire busy, txen, avail; wire [1:0] txd; wire [10:0] len; wire [31:0] rdata, ts;
    wire [15:0] n_sent, n_good, n_bad, n_lost;
    eth_txq tx (.cclk(cclk), .we(we), .waddr(waddr), .wdata(wdata), .send(send), .len(slen), .stamp(10'd0), .busy(busy), .mt(32'd0), .mtt(1'b0), .hold(1'b0), .idle(),
                .clk(clk), .en(tgl), .txen(txen), .txd(txd), .n_sent(n_sent));
    wire #13 ldv = txen; wire [1:0] #13 ld = txd;
    eth_rxq #(.LG(2), .LW(`RXLW)) rx (.clk(clk), .en(tgl), .dv(ldv), .d(ld), .mac(48'h060504030201),
                .n_good(n_good), .n_bad(n_bad), .n_lost(n_lost),
                .cclk(cclk), .st(st), .avail(avail), .len(len), .ts(ts),
                .raddr(raddr), .rdata(rdata), .pop(pop));

    reg [7:0] f [0:2047];
    integer i, errors = 0, lost0 = 0;
    task put(input integer n);           // sends the first n bytes of f
        begin
            for (i = 0; i < n; i = i + 4) begin
                @(posedge cclk); we <= 1; waddr <= i / 4; wdata <= {f[i+3], f[i+2], f[i+1], f[i]};
            end
            @(posedge cclk); we <= 0; send <= 1; slen <= n;
            @(posedge cclk); send <= 0;
            repeat (4) @(posedge cclk);
            while (busy) @(posedge cclk);
            repeat (40) @(posedge cclk);
        end
    endtask
    task hdr(input [47:0] dst, input tag, input [7:0] opcode);
        integer p;
        begin
            for (i = 0; i < 2048; i = i + 1) f[i] = i * 7 + 3;
            for (i = 0; i < 6; i = i + 1) f[i] = dst >> (8 * i);
            p = 12;
            if (tag) begin f[12] = 8'h81; f[13] = 8'h00; f[14] = 8'hE0; f[15] = 8'h00; p = 16; end
            f[p] = 8'h89; f[p+1] = 8'h08; f[p+2+10] = opcode;
        end
    endtask
    task expect_frame(input integer n);
        reg [31:0] w;
        begin
            if (!avail) begin $display("ERROR: frame of %0d bytes missing", n); errors = errors + 1; end
            else begin
                if (len != (n < 60 ? 60 : n)) begin $display("ERROR: length %0d instead of %0d", len, n); errors = errors + 1; end
                for (i = 0; i < n; i = i + 4) begin
                    @(posedge cclk); raddr <= i / 4; @(posedge cclk); @(posedge cclk);
                    w = {f[i+3], f[i+2], f[i+1], f[i]};
                    if (i + 4 <= n && rdata !== w) begin
                        $display("ERROR: word %0d = %h instead of %h", i / 4, rdata, w); errors = errors + 1;
                    end
                end
                if (st - ts > 2000) begin $display("ERROR: date %0d too old (%0d)", ts, st); errors = errors + 1; end
                @(posedge cclk); pop <= 1; @(posedge cclk); pop <= 0; repeat (6) @(posedge cclk);
            end
        end
    endtask
    task expect_none;
        begin
            if (avail) begin $display("ERROR: unexpected frame (%0d bytes)", len); errors = errors + 1;
                @(posedge cclk); pop <= 1; @(posedge cclk); pop <= 0; repeat (6) @(posedge cclk); end
        end
    endtask

    initial begin
        #1000;
        hdr(48'hFFFFFFFFFFFF, 0, 8'h06); put(100); expect_frame(100);   // broadcast
        hdr(48'h060504030201, 0, 8'h05); put(64);  expect_frame(64);    // to us
        hdr(48'h060504030201, 0, 8'h05); put(61);  expect_frame(61);    // length not a multiple of 4
        hdr(48'h060504030201, 0, 8'h02); put(40);  expect_frame(40);    // short: padded to 60
        hdr(48'h060504030201, 1, 8'h01); put(120); expect_frame(120);   // 802.1Q tag
        hdr(48'h060504030299, 0, 8'h05); put(100); expect_none;         // not for us
        hdr(48'hFFFFFFFFFFFF, 0, 8'h00); put(1058); expect_none;        // audio
        hdr(48'hFFFFFFFFFFFF, 1, 8'h00); put(200); expect_none;         // tagged audio
        hdr(48'hFFFFFFFFFFFF, 0, 8'h06); f[12] = 8'h08; f[13] = 8'h00; put(100); expect_none;  // IPv4
        if (`RXLW >= 9) begin
            hdr(48'hFFFFFFFFFFFF, 0, 8'h1e); put(1514); expect_frame(1514); // longest frame
        end else begin
            // limit of 1 KB: 1016 bytes (1020 with the FCS) fit, 1017 are lost and counted
            hdr(48'hFFFFFFFFFFFF, 0, 8'h1e); put(1016); expect_frame(1016);
            hdr(48'hFFFFFFFFFFFF, 0, 8'h1e); put(1017); expect_none;
            put(1514); expect_none;
            if (n_lost != 2) begin $display("ERROR: %0d frames too long counted instead of 2", n_lost); errors = errors + 1; end
            hdr(48'hFFFFFFFFFFFF, 0, 8'h1e); put(600); expect_frame(600);   // the queue goes on
        end
        // queue full: 5 frames without a read, the 5th is lost
        hdr(48'hFFFFFFFFFFFF, 0, 8'h06);
        lost0 = n_lost;
        put(70); put(71); put(72); put(73); put(74);
        if (n_lost != lost0 + 1) begin $display("ERROR: %0d frames lost instead of 1", n_lost - lost0); errors = errors + 1; end
        expect_frame(70); expect_frame(71); expect_frame(72); expect_frame(73); expect_none;
        if (n_bad != 0) begin $display("ERROR: %0d wrong CRCs", n_bad); errors = errors + 1; end
        $display("tb_mac: %0d frames sent, %0d received, %0d errors", n_sent, n_good, errors);
        if (errors == 0) $display("OK"); else $display("FAILED");
        $finish;
    end
endmodule
