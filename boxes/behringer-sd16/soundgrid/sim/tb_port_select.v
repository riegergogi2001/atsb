// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the choice of the port: port_select.v and sg_listen.v, with a transmitter that never rests and two networks that
// send at will. Times are 2^12 times shorter than on the unit: 1 ms for "only this port has a link", 0.5 ms for SoundGrid heard.
module tb_port_select;
    localparam TW = 14;
    localparam real GRACE = 62.5 * (1 << TW), HEARD = GRACE / 2;
    reg clk = 0; always #5 clk = ~clk;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg tgl = 0; always @(posedge clk) tgl <= ~tgl;
    reg [1:0] link = 0;
    integer bad = 0;
    task automatic check(input ok, input [8*70-1:0] what);
        begin if (!ok) begin bad = bad + 1; $display("WRONG at %0t: %0s", $time, what); end end
    endtask

    // ---------------------------------------------------------------- the two networks: frames of `len` bytes on port p
    reg [2:0] w [0:1];                   // {dv, d}
    initial begin w[0] = 0; w[1] = 0; end
    wire heard_t, use_b, link_used, port_b, rx_en, o_en;
    wire [2:0] rx_s, o_s;
    reg tx_any = 0;
    // The two ports are taken at different instants, as with two phases.
    reg en_a = 0, en_b = 0; reg [2:0] s_a = 0, s_b = 0;
    always @(posedge clk) begin en_a <= tgl; en_b <= ~tgl; s_a <= w[0]; s_b <= w[1]; end
    port_select #(.TW(TW)) dut (.c16(c16), .link(link), .heard_t(heard_t), .use_b(use_b), .link_used(link_used), .clk(clk), .tgl(tgl),
        .tx_any(tx_any), .port_b(port_b), .en_a(en_a), .s_a(s_a), .en_b(en_b), .s_b(s_b), .rx_en(rx_en), .rx_s(rx_s),
        .other_en(o_en), .other_s(o_s));
    sg_listen sl (.clk(clk), .en(o_en), .dv(o_s[2]), .d(o_s[1:0]), .heard_t(heard_t));

    // Kinds: 0 IPv4, 1 SoundGrid, 2 SoundGrid under a tag, 3 IPv4 under a tag, 4 IPv4 with the type of SoundGrid further on, at
    // every even place, 5 SoundGrid one byte late, 6 a SoundGrid frame without its preamble and delimiter
    task automatic frame(input p, input integer kind, input integer len);
        integer i, k; reg [7:0] b;
        begin
            for (i = kind == 6 ? 0 : -8; i < len; i = i + 1) begin
                b = i < -1 ? 8'h55 : i == -1 ? 8'hD5 : i < 6 ? 8'hFF : i < 12 ? 8'h0A + i : 8'h11;
                case (kind)
                    0: if (i == 12) b = 8'h08; else if (i == 13) b = 8'h00;
                    1, 6: if (i == 12) b = 8'h89; else if (i == 13) b = 8'h08;
                    2: case (i) 12: b = 8'h81; 13: b = 0; 14: b = 8'hE0; 15: b = 0; 16: b = 8'h89; 17: b = 8'h08; endcase
                    3: case (i) 12: b = 8'h81; 13: b = 0; 14: b = 8'hE0; 15: b = 0; 16: b = 8'h08; 17: b = 0; 20: b = 8'h89; 21: b = 8'h08; endcase
                    4: if (i == 12) b = 8'h08; else if (i == 13) b = 0; else if (i > 13) b = i[0] ? 8'h08 : 8'h89;
                    5: if (i == 13) b = 8'h89; else if (i == 14) b = 8'h08;
                endcase
                for (k = 0; k < 4; k = k + 1) begin @(negedge clk) w[p] = {1'b1, b[2*k +: 2]}; @(negedge clk); end
            end
            w[p] = 0; repeat (100) @(negedge clk);
        end
    endtask

    // ---------------------------------------------------------------- the transmitter and the pads, as in top.v
    localparam LEN = 200, GAP = 48;
    integer k = 0, frames = 0; reg txen0 = 0, txen1 = 0;
    always @(posedge clk) if (tgl) begin
        k <= k == LEN + GAP - 1 ? 0 : k + 1;
        tx_any <= k < LEN;
        txen0 <= tx_any & ~port_b; txen1 <= tx_any & port_b;
    end
    integer n0 = 0, n1 = 0;
    always @(posedge clk) if (!tgl) begin
        check(!(txen0 && txen1), "a frame on both ports");
        if (txen0) n0 = n0 + 1; else begin if (n0) begin frames = frames + 1; check(n0 == LEN, "cut frame on A"); end n0 = 0; end
        if (txen1) n1 = n1 + 1; else begin if (n1) begin frames = frames + 1; check(n1 == LEN, "cut frame on B"); end n1 = 0; end
    end

    // ---------------------------------------------------------------- what the receiver gets: after a change, whole frames only
    reg [2:0] was = 0; reg first = 0; integer partial = 0, got = 0;
    always @(posedge clk) if (rx_en) begin
        was <= rx_s;
        if (rx_s[2] && !was[2]) begin got = got + 1; if (rx_s[1:0] != 2'b01) partial = partial + 1; end
    end

    // Ends when the port in use is `b`, or after `t` ns.
    task until_port(input b, input real t, output real took);
        real t0;
        begin t0 = $realtime; while (port_b != b && $realtime - t0 < t) @(posedge clk); took = $realtime - t0; end
    endtask
    task stays(input b, input real t, input [8*70-1:0] what);
        real t0; reg left;
        begin t0 = $realtime; left = 0; while ($realtime - t0 < t) begin @(posedge clk); if (port_b != b || use_b != b) left = 1; end check(!left, what); end
    endtask
    integer low = 0;
    always @(posedge c16) low <= link_used ? 0 : low + 1;

    real took, worst = 0; integer i, side;
    reg talk = 0;                        // B sends all the time
    always begin @(posedge clk); if (talk) frame(1, 0, 120); end
    initial begin
        // Both cables, B is first: A is used as soon as it has its link, and B only when SoundGrid is heard there.
        #20000 link = 2; #(GRACE * 0.9) check(!use_b, "B used too early"); link = 3; #1000 check(link_used, "link of A not shown");
        stays(0, 2 * GRACE, "left A although it has its link");
        link = 2; #1000 check(!link_used, "loss of A not shown");
        stays(0, 2 * GRACE, "B used without SoundGrid there, silent");
        // A foreign network on B: nothing in it counts.
        for (i = 0; i < 6; i = i + 1) if (i != 1 && i != 2) begin frame(1, i, 100); stays(0, 20000, "a foreign frame counted as SoundGrid"); end
        frame(1, 6, 100); stays(0, 20000, "a frame without its start counted");
        // SoundGrid there, A without a link: at once, and it stays when A is back.
        frame(1, 1, 60); until_port(1, 20000, took); check(port_b, "no change-over, SoundGrid heard");
        #1000 check(link_used, "link of B not shown as that of the port in use");
        link = 3; frame(0, 1, 60); stays(1, 2 * GRACE, "went back by itself");
        // B lost: nothing heard on A for too long.
        link = 1; stays(1, GRACE, "back to A without SoundGrid lately"); check(!link_used, "loss of B not shown");
        frame(0, 2, 60); until_port(0, 20000, took); check(!port_b, "no way back to A, tagged SoundGrid heard");
        // Heard on B just within the time, then just too long ago.
        link = 3; frame(1, 1, 60); #(HEARD * 0.95) link = 2; until_port(1, 20000, took); check(port_b, "forgotten too early");
        link = 3; frame(0, 1, 60); #(HEARD * 1.05) link = 1; stays(1, 20000, "remembered for too long");
        frame(0, 1, 60); until_port(0, 20000, took);
        // Heard on B, but its cable was moved to another network meanwhile.
        link = 3; frame(1, 1, 60); link = 1; #1000 link = 3; #1000 link = 2; stays(0, 20000, "B used after its cable was moved");
        // Both gone: nothing moves, and the first one that is back and allowed is used.
        link = 0; stays(0, 2 * GRACE, "changed with both links down"); check(!link_used, "both down not shown");
        link = 1; #1000 check(link_used && !port_b, "A back, not used");
        // Loss at every point of a frame of ours, both ways; "no link" is not shown meanwhile. B is in the middle of a frame.
        low = 0; talk = 1;
        for (i = 0; i < 2 * (LEN + GAP); i = i + 1) begin
            side = i & 1;                // the port in use
            link = 3; if (side) frame(0, 1, 60); else begin talk = 0; #15000 frame(1, 1, 60); talk = 1; end
            while (k != i / 2 * 2 % (LEN + GAP)) @(posedge clk);
            #(i * 7) partial = 0; low = 0;
            link = side ? 1 : 2; until_port(!side, 20000, took); check(port_b == !side, "no change-over at some point of a frame");
            if (took > worst) worst = took;
            check(low == 0, "no link shown during a change-over");
            #8000 check(partial == 0, "part of a frame received after a change-over");
        end
        check(frames > 500 && got > 200, "the bench did nothing");
        // Only B plugged in from the start.
        force dut.had = 0; force dut.use_b = 0; link = 0; #1000 release dut.had; release dut.use_b;
        #(2 * GRACE) link = 2; #(GRACE * 0.95) check(!use_b, "only B: too early"); until_port(1, GRACE * 0.1, took);
        check(port_b, "only B plugged in: not used");
        $display("change-over: %0.2f us at most from the link register to the pads, a frame of ours takes %0.2f us", worst / 1000, LEN * 0.02);
        if (bad) $display("FAILED"); else $display("OK");
        $finish;
    end
endmodule
