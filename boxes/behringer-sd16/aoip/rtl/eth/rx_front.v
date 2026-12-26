// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// What stands behind the pads of one port: the bytes of its frames (eth_rx.v), what each frame is (rx_filter.v), and the counters that say whether the port
// hears at all. One of these for each network; the queue of the processor and the audio take its outputs.
//
// The counters are for the choice of the sampling instant (register 0x78): frames whose CRC is right, whatever their address, and frame starts, seen even
// when the data cannot be read. A start is DV after 16 idle periods: DV may toggle at the end of a frame.
//
// Another FPGA: plain logic, nothing to change. The pads are in front of it (rmii_in.v).
module rx_front #(parameter SECOND = 0)( // 1: port B (rx_filter.v)
    input clk, input en, input dv, input [1:0] d,        // rmii_in.v
    input [47:0] mac, input mdns_on,     // our address on this port; it takes discovery
    output sfd, output start, output stb, output [11:0] at, output [7:0] b, output f_end, output f_ok, output [11:0] f_len,        // eth_rx.v
    output want, output low, output clock, output us, output group, output udp, output [15:0] port,                               // rx_filter.v
    output twin,                         // one cycle: a whole frame has come that we sent through the other port
    output reg [15:0] n_crc = 0, output reg [7:0] n_start = 0);

    wire oth;
    eth_rx rx (.clk(clk), .en(en), .dv(dv), .d(d), .sfd(sfd), .start(start), .stb(stb), .at(at), .b(b), .f_end(f_end), .f_ok(f_ok), .f_len(f_len));
    rx_filter #(.SECOND(SECOND)) flt (.clk(clk), .start(start), .stb(stb), .at(at), .b(b), .mac(mac), .mdns_on(mdns_on), .want(want), .low(low), .clock(clock),
        .us(us), .group(group), .twin(oth), .udp(udp), .port(port));
    assign twin = f_end && f_ok && f_len >= 64 && oth;

    reg [4:0] idle = 0;
    always @(posedge clk) begin
        if (f_end & f_ok) n_crc <= n_crc + 1'b1;
        if (en) begin
            if (dv) idle <= 0; else if (!idle[4]) idle <= idle + 1'b1;
            if (dv & idle[4]) n_start <= n_start + 1'b1;
        end
    end
endmodule
