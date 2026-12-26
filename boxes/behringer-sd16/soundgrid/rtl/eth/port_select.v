// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Which of the two Ethernet ports is in use. B is the backup of A: one network engine, one address, and this choice in front.
//
// Rule, at 16 MHz. The port in use changes when it has no link, the other one has, and
//  - SoundGrid was heard on the other one in the last 2 s (sg_listen.v), since that port has its link; or
//  - the port in use has had no link since power-on, while the other one has had its own for 4 s: only B is plugged in. The 4 s
//    are for two cables at once, of which one comes up later than the other.
// It never goes back by itself: from B to A the same rule holds, so a loose cable cannot make it swing to and fro.
//
// Hand-over, at 100 MHz. `port_b` moves between two frames of our own, so each frame leaves whole through one port and never
// through both (top.v puts it in front of the flip-flops of the pads). What is received from the new port starts with a whole frame:
// nothing passes until it has been silent for 16 RMII periods. A frame cut on the old port has a wrong check sequence.
module port_select #(parameter TW = 26)(             // 2^TW cycles of 16 MHz: 4.2 s; half of it for SoundGrid heard
    input c16,
    input [1:0] link,                    // bit 0 port A, bit 1 port B
    input heard_t,                       // toggles when SoundGrid is heard on the port not in use
    output reg use_b = 0,                // the choice
    output reg link_used = 0,            // the port in use has a link; stays at 1 while the ports change
    input clk, input tgl,                // 100 MHz, transmission changes when tgl is 1
    input tx_any,                        // a frame of ours is leaving
    output reg port_b = 0,               // the choice, as the pads follow it
    input en_a, input [2:0] s_a, input en_b, input [2:0] s_b,        // both receptions: {dv, d}
    output reg rx_en = 0, output reg [2:0] rx_s = 0,                 // the port in use
    output reg other_en = 0, output reg [2:0] other_s = 0);          // the other one, for sg_listen.v
    localparam [TW:0] OVER = 1 << TW;

    // One timer for both conditions. Before the first link: how long only the other port has had one. After it: how long since
    // SoundGrid was heard there, OVER if not since that port has its link.
    reg [TW:0] t = 0;
    reg had = 0;                         // the port in use has had a link since power-on
    reg [2:0] ht = 0;
    // Written out: an index such as link[~use_b] may be widened before it is inverted.
    wire up = use_b ? link[1] : link[0], other = use_b ? link[0] : link[1];
    wire may = had ? t[TW:TW-1] == 0 : t[TW];
    always @(posedge c16) begin
        ht <= {ht[1:0], heard_t};
        if (!t[TW]) t <= t + 1'b1;
        if (!had) begin
            if (!other) t <= 0;
            if (up) begin had <= 1; t <= OVER; end
        end else if (!other) t <= OVER;
        else if (ht[2] != ht[1]) t <= 0;
        link_used <= up | (other & may);
        if (!up && other && may) begin use_b <= ~use_b; had <= 1; t <= OVER; end
    end

    reg [1:0] want = 0;
    reg [3:0] idle = 0;
    reg opening = 0;                     // the ports have changed, no silence yet
    wire en = port_b ? en_b : en_a;
    wire [2:0] s = port_b ? s_b : s_a;
    always @(posedge clk) begin
        want <= {want[0], use_b};
        if (tgl && !tx_any && want[1] != port_b) begin port_b <= want[1]; opening <= 1; idle <= 0; end
        else if (en && opening) begin
            idle <= s[2] ? 4'd0 : idle + 1'b1;
            if (idle == 4'd15 && !s[2]) opening <= 0;
        end
        rx_en <= en; rx_s <= opening ? 3'd0 : s;
        other_en <= port_b ? en_a : en_b; other_s <= port_b ? s_a : s_b;
    end
endmodule
