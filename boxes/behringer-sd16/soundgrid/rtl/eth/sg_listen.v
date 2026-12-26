// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Tells whether SoundGrid is spoken on the port that is not in use: `heard_t` toggles at each SoundGrid frame.
//
// port_select.v changes over to that port only if this has happened lately: in another network, a house Wi-Fi for example, the
// unit must not send. Any frame of EtherType 0x8908 counts, bare or under an 802.1Q tag, whatever its addresses and contents:
//  - with both ports in one network it is enough for the clock master and for a slave: the beacons are broadcast, 10 times a
//    second, and the switch brings them to this port, also those that we send ourselves on the other one;
//  - when the only cable is moved from one socket to the other, our own beacons cannot come back and what a host sends to
//    our address is all there may be. Asking for a beacon, or for a known sender, would miss it.
// The check sequence is not verified: 16 bits at the right place after a preamble do not come out of a foreign network, and a port
// that receives badly is dealt with once it is in use (fw/rxphase.c). A second SoundGrid network is not told from ours.
module sg_listen(
    input clk, input en, input dv, input [1:0] d,
    output reg heard_t = 0);
    localparam SKIP = 0, HUNT = 1, HEAD = 2;         // to the end of the frame; for the delimiter; in the headers
    reg [1:0] state = SKIP;
    reg [6:0] n = 0;                     // dibits since the delimiter
    reg [15:0] last = 0;                 // the last 2 bytes, the first one in the low half
    wire sg = last == 16'h0889, tag = last == 16'h0081;
    // After a change of ports the other one has just lost its link: it is silent, so a frame under way ends here too.
    always @(posedge clk)
        if (en) begin
            last <= {d, last[15:2]};
            n <= n + 1'b1;
            if (!dv) state <= HUNT;
            else case (state)
                HUNT: if (d == 2'b11) begin state <= HEAD; n <= 0; end
                      else if (d == 2'b10) state <= SKIP;
                HEAD: if (n == 4 * 14 || n == 4 * 18) begin
                    if (sg) heard_t <= ~heard_t;
                    if (n[6] | ~tag) state <= SKIP;      // after 18 bytes in any case
                end
                default: ;
            endcase
        end
endmodule
