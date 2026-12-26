// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// What a received frame is, and whether the processor gets it (table: docs/interfaces.md, section 4). An audio network carries
// thousands of multicast packets a second that a processor of 16 MHz cannot even look at, so the choice is made here.
//
// The results are right from byte 38 of the frame to the start of the next one; `want` says nothing about the CRC.
//
// One of these for each port, each with the address of its port; the two addresses differ in their third byte only (OTHER_XOR). A frame that has one of
// OUR addresses as its sender is wanted by nobody, neither the processor nor the audio: it can only be our own, come back because both cables lead
// into one network. `twin` says that it was sent through the other port; the program then keeps port B silent (docs/redundancy.md, section 4).
//
// Where the bytes that it looks at are, counted from the first byte after the SFD, without a VLAN tag:
//
//    0 target address      6 source address     12 type: 08 00 IPv4, 08 06 ARP
//   14 45 = IPv4 with a header of 20 bytes      20 flags and fragment offset       23 protocol: 17 UDP, 2 IGMP
//   26 source IP          30 target IP          34 source port      36 target port      38 UDP length      42 first byte of the UDP payload
//
// The kinds of traffic: 319 and 320 are the network clock (PTPv1, group 224.0.1.129), 5353 discovery (mDNS, 224.0.0.251), 68 the answer of a DHCP server,
// 14336 to 14343 audio to us (packet_in.v takes that, the processor never sees it), 239.255.x.x the multicast audio; on the second port 239.254.x.x may
// be that too (SECOND).
//
// Another FPGA: plain logic, nothing to change. A faster processor could do with less of a filter, but keep at least the audio away from it: 1,500 to 6,000
// packets a second for each flow. Another first UDP port for audio has to be changed here, in packet_in.v and in fw/device.h together. With one port only: SECOND = 0,
// `mdns_on` = 1, `twin` open.
module rx_filter #(parameter SECOND = 0,          // 1: the port of the second network, whose multicast audio may be 239.254.x.x
                   parameter [7:0] OTHER_XOR = 8'h03)(    // byte 2 of the address of the other port is ours with these bits changed: MAC_B_XOR in fw/hal.h
    input clk, input start, input stb, input [11:0] at, input [7:0] b,      // eth_rx.v
    input [47:0] mac,                    // our address on this port, byte 0 (first on the wire) in the low bits
    input mdns_on,                       // discovery is wanted; may change at any time, in force from the next frame on
    output reg want = 0,                 // for the processor
    output reg low = 0,                  // of that kind, but only while the queue has plenty of room: anybody can send many
    output reg clock = 0,                // a message of the network clock: these find room when nothing else does
    output reg us = 0,                   // to our own address
    output reg group = 0,                // to 01:00:5e:7f:xx:xx, the groups 239.255.x.x of the audio; with SECOND 01:00:5e:7e:xx:xx too
    output twin,                         // from the address of our other port
    output udp,                          // UDP over IPv4 without options, not a fragment
    output reg [15:0] port = 0);         // its target port

    reg bc = 0, m0 = 0, ptp = 0, mdns = 0, all = 0;      // broadcast; 01:00:5e:00:xx:xx and the three addresses of it
    reg e08 = 0, ip = 0, arp = 0, v4 = 0, plain = 0, whole = 0, is_udp = 0, igmp = 0;
    reg own = 0, oth = 0;                // sender: our address on this port, on the other one
    // Bytes 0 to 5 are compared as the target, 6 to 11 as the sender: the same six of ours. The one for the next byte is fetched while that is still on the
    // wire: `at`, this choice and the comparison in one cycle were the longest path of the whole gateware.
    reg [2:0] k = 0; reg [7:0] ours = 0;
    wire [47:0] macsh = mac >> {k, 3'b000};
    wire [7:0] mc = at[1:0] == 2'd0 ? 8'h01 : at[1:0] == 2'd1 ? 8'h00 : 8'h5E;
    assign udp = ip & plain & whole & is_udp;
    assign twin = oth;

    always @(posedge clk) begin
        ours <= macsh[7:0];
        if (start) begin
            k <= 0;
            us <= 1; bc <= 1; m0 <= 1; group <= 1; ptp <= 1; mdns <= mdns_on; all <= 1;
            own <= 1; oth <= 1;
            e08 <= 0; ip <= 0; arp <= 0; v4 <= 0; plain <= 0; whole <= 0; is_udp <= 0; igmp <= 0;
        end else if (stb) begin
            k <= k == 3'd5 ? 3'd0 : k + 1'b1;
            if (at < 6) begin
                if (b != ours) us <= 0;
                if (b != 8'hFF) bc <= 0;
            end
            if (at >= 6 && at < 12) begin
                if (b != ours) own <= 0;
                if (b != (ours ^ (k == 3'd2 ? OTHER_XOR : 8'h00))) oth <= 0;
            end
            // Everything that is wanted has one of these four.
            if (at == 12 && (own || oth)) begin us <= 0; bc <= 0; m0 <= 0; group <= 0; end
            if (at < 3 && b != mc) begin m0 <= 0; group <= 0; end
            // Each flag starts at 1 and is cleared by the first byte that does not fit: no comparison of 48 bits anywhere.
            case (at)
                12'd3: begin if (b != 8'h00) m0 <= 0; if (b != 8'h7F && !(SECOND && b == 8'h7E)) group <= 0; end
                12'd4: begin if (b != 8'h01) ptp <= 0; if (b != 8'h00) begin mdns <= 0; all <= 0; end end
                12'd5: begin if (b != 8'h81) ptp <= 0; if (b != 8'hFB) mdns <= 0; if (b != 8'h01) all <= 0; end
                12'd12: e08 <= b == 8'h08;
                12'd13: begin ip <= e08 && b == 8'h00; arp <= e08 && b == 8'h06; end
                12'd14: begin v4 <= b[7:4] == 4'd4; plain <= b == 8'h45; end
                12'd20: whole <= b[5:0] == 0;                    // no more fragments, offset 0
                12'd21: if (b != 0) whole <= 0;
                12'd23: begin is_udp <= b == 8'd17; igmp <= b == 8'd2; end
                12'd36, 12'd37: port <= {port[7:0], b};
                default: ;
            endcase
        end
        // IGMP comes with an option (router alert), nothing else that we want does.
        want <= (us & (arp | (ip & plain & whole & ~(is_udp && port[15:3] == 13'd1792))))      // audio: 14336 to 14343
              | (bc & (arp | (udp && port == 16'd68)))
              | (m0 & ptp & udp & (port == 16'd319 || port == 16'd320))
              | (m0 & mdns & udp & (port == 16'd5353))
              | ((us | group | (m0 & (ptp | all))) & ip & v4 & whole & igmp);
        low <= (bc & arp) | (m0 & mdns);
        clock <= m0 & ptp;               // what else of that group is wanted, IGMP, may share the room
    end
endmodule
