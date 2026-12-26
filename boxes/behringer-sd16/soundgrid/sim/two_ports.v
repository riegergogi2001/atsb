// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Both Ethernet ports in the bench of the complete system (an instance named `ports` in tb_top.v, with PORTS): a switch between the two
// sockets and the rest of the network, the hand that pulls the cables, and what tests/sim/ports.py looks at.
//
// The switch: a broadcast goes to both ports, also one that the SD16 sends itself, which comes back on the other one; a frame for
// one address goes where that address was last heard. Other traffic of the network, every 0.3 ms: SoundGrid broadcasts on both
// ports, which nobody answers. When port B is in a foreign network instead, it only gets IPv4 broadcasts.
//
// ports.txt, one line per event, times in ns:
//   tx <start> <port> <dibits>          a frame of the SD16, in the order of tx.txt
//   cable <time> <plugged in, bit 0 A> <dibit of the frame that was leaving, -1: none>
//   reg <time> <links read from the PHYs>       use <time> <port in use>        rx <time>: a right frame received
//   r0f <time> <register 0x0F>          as the controller reads it
//   box <time> <port in use> <4 words>  a message that the controller took out of its mailbox
//   pre <time> <relays> <outputs off>   preamps, at each change
//   wrong <time> <what>                 what must never happen
module two_ports;
    integer f; initial begin f = $fopen("ports.txt", "w"); end
    reg same = 1, noise = 0;             // B is in the network of A; other traffic
    reg last_b = 0;                      // where the switch heard the SD16 last

    function [1:0] route(input group);
        route = group ? {same, 1'b1} : last_b ? 2'b10 : 2'b01;
    endfunction

    // ---------------------------------------------------------------- the frames of the SD16
    wire [1:0] txen = {tb_top.txen1, tb_top.txen0};
    integer n = 0, i; realtime t0 = 0; reg p = 0; reg [7:0] b = 0;
    reg [7:0] sent [0:2047]; reg echo = 0, echo_b = 0, keep = 0; integer elen = 0;
    always @(posedge tb_top.clk100) if (&txen || (!txen[0] && tb_top.txd0 != 0) || (!txen[1] && tb_top.txd1 != 0))
        $fwrite(f, "wrong %0.0f both ports, or data without a frame\n", $realtime);
    always @(posedge tb_top.rclk0)
        if (txen != 0) begin
            if (n == 0) begin t0 = $realtime; p = txen[1]; keep = !echo; end
            else if (p != txen[1]) $fwrite(f, "wrong %0.0f a frame goes on through the other port\n", $realtime);
            b = {txen[1] ? tb_top.txd1 : tb_top.txd0, b[7:2]};
            if (n >= 32 && n % 4 == 3 && keep && n / 4 - 8 < 2048) sent[n / 4 - 8] = b;
            n = n + 1;
        end else if (n != 0) begin
            $fwrite(f, "tx %0.0f %0d %0d\n", t0, p, n);
            if (tb_top.cable[p] && (same || !p)) begin
                last_b = p;
                if (keep && sent[0][0] && same) begin elen = n / 4 - 8; echo_b = !p; echo = 1; end
            end
            n = 0;
        end

    // ---------------------------------------------------------------- what comes out of the switch by itself
    task start; begin for (i = 0; i < 7; i = i + 1) tb_top.send_byte(8'h55); tb_top.send_byte(8'hD5); end endtask
    task stop; begin tb_top.phy(1'b0, 2'b0); repeat (48) @(posedge tb_top.rclk0); tb_top.wire_busy = 0; end endtask
    integer j; reg [31:0] c; reg [7:0] v;
    always begin                         // our own broadcast on the other port, check sequence included
        wait (echo); tb_top.take_wire; tb_top.to = echo_b ? 2'b10 : 2'b01;
        start; for (j = 0; j < elen; j = j + 1) tb_top.send_byte(sent[j]);
        stop; echo = 0;
    end
    integer k;
    always begin                         // SoundGrid with opcode 0, or IPv4
        #300000; if (noise) begin
            tb_top.take_wire; tb_top.to = same ? 2'b11 : 2'b10;
            start; c = 32'hFFFFFFFF;
            for (k = 0; k < 60; k = k + 1) begin
                v = k < 6 ? 8'hFF : k < 12 ? 8'h22 : k == 12 ? (same ? 8'h89 : 8'h08) : k == 13 ? (same ? 8'h08 : 8'h00) : 8'h00;
                tb_top.send_byte(v); c = tb_top.crc8(c, v);
            end
            for (k = 0; k < 4; k = k + 1) tb_top.send_byte(~c >> 8 * k);
            stop;
        end
    end

    // ---------------------------------------------------------------- the cables
    // {point[7:0], 0000, noise, same, B plugged in, A plugged in}. point 0: the PHY says it, the gateware reads it when it comes to it.
    // 1 to 254: the link register changes when 20 x point dibits of a frame of the SD16 have left; 255: between two frames.
    task cables(input [15:0] what);
        begin
            if (what[15:8] == 255) begin wait (n == 0); wait (n == 1); wait (n == 0); #100; end
            else if (what[15:8] != 0) wait (n == 20 * what[15:8]);
            tb_top.cable = what[1:0]; same = what[2]; noise = what[3];
            if (what[15:8] != 0) tb_top.dut.mp.link = tb_top.dut.mp.link & what[1:0];
            $fwrite(f, "cable %0.0f %0d %0d\n", $realtime, what[1:0], n - 1);
        end
    endtask

    // ---------------------------------------------------------------- the gateware
    always @(tb_top.dut.mp.link) $fwrite(f, "reg %0.0f %0d\n", $realtime, tb_top.dut.mp.link);
    always @(tb_top.dut.port_b) $fwrite(f, "use %0.0f %0d\n", $realtime, tb_top.dut.port_b);
    always @(posedge tb_top.clk100) if (tb_top.dut.f_end && tb_top.dut.f_ok) $fwrite(f, "rx %0.0f\n", $realtime);
    always @(tb_top.relays or tb_top.ada_soen_n) $fwrite(f, "pre %0.0f %036x %b\n", $realtime, tb_top.relays, tb_top.ada_soen_n);
    // The sample counter: every 333 or 334 cycles, one more.
    integer cyc = 0; reg [31:0] st = 0;
    always @(posedge tb_top.clk16) begin
        cyc = cyc + 1;
        if (tb_top.dut.st != st) begin
            if (st != 0 && (tb_top.dut.st != st + 1 || cyc < 333 || cyc > 334)) $fwrite(f, "wrong %0.0f sample counter: %0d cycles\n", $realtime, cyc);
            st = tb_top.dut.st; cyc = 0;
        end else if (cyc == 400) $fwrite(f, "wrong %0.0f sample counter stands still\n", $realtime);
    end
    // The original controller, after each read of 0x0F: it looks into the mailbox only if port A is reported with a link, takes
    // the message and sends the preamp word that follows from it, here one that tells which message it was.
    reg [31:0] w; reg [127:0] m; integer boxes = 0, q;
    task controller;
        begin
            $fwrite(f, "r0f %0.0f %08x\n", $realtime, tb_top.r0f);
            if (!tb_top.r0f[2]) begin
                tb_top.mcu_rd(32'h43002, w);
                if (w[0]) begin
                    for (q = 2; q < 6; q = q + 1) begin tb_top.mcu_rd(32'h42000 + q, w); m = {m[95:0], w}; end
                    $fwrite(f, "box %0.0f %0d %032x\n", $realtime, tb_top.dut.port_b, m);
                    tb_top.mcu_wr(32'h43002, 32'h1);
                    boxes = boxes + 1; tb_top.mcu_spi(1, `CHAIN, {`INPUTS{9'h180 + boxes[8:0]}});
                end
            end
        end
    endtask
endmodule
