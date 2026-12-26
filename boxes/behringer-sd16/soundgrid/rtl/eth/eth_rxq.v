// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Ethernet RMII reception into a queue of at most 2^LG frames read by the processor. The frames lie one after
// the other in a ring of 2^AW words of 32 bits, so a frame only takes the room it needs: 4 KB (2 block RAMs)
// hold a burst of 16 frames of 250 bytes. Fixed slots of 1 KB took 8 block RAMs for the same 16 frames.
// LW limits the length of one frame to 2^LW words, FCS included (LW = 8: 1016 bytes without the FCS;
// LW = 9: any Ethernet frame).
//
// RMII side (clk = 100 MHz, `en` once per 20 ns period at the sampling instant): checks the CRC, keeps only the
// SoundGrid control frames addressed to us:
//  - destination = broadcast or our address `mac` (byte 0 = first byte on the wire);
//  - EtherType 0x8908, bare or under an 802.1Q tag;
//  - SoundGrid opcode other than 0 (opcode 0 is the audio, which must not drown the processor).
// With NET = 1 also IPv4 and ARP frames addressed to us, but only while fewer than 2 frames of any kind wait: whatever a
// host sends us, 14 places and two thirds of the ring stay free for SoundGrid, and a control frame has 2 of the others
// before it at most. They have 636 bytes at most, without the FCS: the program takes 590 (fw/net.h). One that is not kept
// is not counted in n_lost: TCP and the like send it again.
// The whole frame (Ethernet header included, FCS excluded) is stored in 32-bit words, first byte in the least
// significant byte. A frame that finds 2^LG frames waiting, does not fit in the free part
// of the ring or is longer than LW allows is lost and counted in n_lost. The processor only sees a frame
// once it is complete and checked: until then nothing but `wcur` has moved.
//
// f_end pulses for one clk cycle at the end of every frame on the wire, kept or not; f_ok then tells whether
// its CRC is right. The audio block waits for it before it uses the samples.
//
// Processor side (cclk): `avail` tells that a frame is waiting; `len` its length in bytes, `ts` the value of `st`
// (sample counter) when it arrived; words are read through `raddr` (data on the next cycle); `pop` moves on to
// the next frame.
module eth_rxq #(parameter LG = 4,      // queue of 2^LG frames
                 parameter LW = 9,      // longest frame: 2^LW words, FCS included
                 parameter AW = 10,     // ring of 2^AW words, shared by all the frames
                 parameter NET = 0)(    // 1: IPv4 and ARP as well
    input clk, input en, input dv, input [1:0] d, input [47:0] mac,
    output reg [15:0] n_good = 0, output reg [15:0] n_bad = 0, output reg [15:0] n_lost = 0,
    output reg f_end = 0, output reg f_ok = 0,
    input cclk, input [31:0] st,
    output avail, output [10:0] len, output [31:0] ts,
    input [8:0] raddr, output reg [31:0] rdata = 0, input pop);

    localparam IDLE = 0, PRE = 1, DATA = 2, DROP = 3;
    localparam RESIDUE = 32'hDEBB20E3;   // Ethernet CRC-32 (reflected form) after data + FCS

    function [31:0] crc2b(input [31:0] c, input [1:0] b);
        reg [31:0] x;
        begin
            x = c;
            x = (x >> 1) ^ ((x[0] ^ b[0]) ? 32'hEDB88320 : 32'h0);
            x = (x >> 1) ^ ((x[0] ^ b[1]) ? 32'hEDB88320 : 32'h0);
            crc2b = x;
        end
    endfunction

    localparam N = 1 << LG;
    localparam W = 1 << LW;
    reg [31:0] mem [0:(1<<AW)-1];
    integer q;
    initial for (q = 0; q < (1 << AW); q = q + 1) mem[q] = 0;

    function [LG:0] g2b(input [LG:0] g);     // Gray code to binary
        integer k;
        begin
            g2b[LG] = g[LG];
            for (k = LG - 1; k >= 0; k = k - 1) g2b[k] = g2b[k+1] ^ g[k];
        end
    endfunction

    // ---------------------------------------------------------------- RMII side
    reg [LG:0] wp = 0;                   // frames stored (modulo 2N)
    reg [LG:0] wpg = 0;                   // the same in Gray code, for the other domain
    reg [LG:0] rpb = 0, rpg = 0;         // frames read, processor side (binary and Gray)
    reg [LG:0] rg1 = 0, rg2 = 0;         // read pointer (Gray), resynchronised
    wire [LG:0] rp = g2b(rg2);
    wire [LG:0] used = wp - rp;
    wire full = used[LG];
    reg [10:0] lens [0:N-1];
    initial for (q = 0; q < N; q = q + 1) lens[q] = 0;

    reg [1:0] s = IDLE;
    // The real data of a frame ends one dibit before the last one taken (CRS_DV, below): good1 and nm1 are the check and the count up to there.
    reg [31:0] crc = 0;
    reg good1 = 0;                       // that CRC is right. In place of the CRC itself: its comparison ended the longest paths
    reg [13:0] n = 0;                    // dibits received since the SFD
    reg dv1 = 0;
    reg [5:0] bsh = 0;
    reg [23:0] wsh = 0;
    reg ok_dst_b = 0, ok_dst_m = 0, et_plain = 0, tagged = 0, et_tag = 0, op_ok = 0, over = 0, room = 0;
    wire [7:0] bv = {d, bsh};            // byte complete when n[1:0] == 3
    wire [11:0] bi = n[13:2];            // its rank in the frame
    // Byte complete, of rank 0 to 5, 12, 13, 16, 17, 24, 28: known one dibit ahead, as the comparisons then come before those of `bv`.
    reg at_mac = 0, at12 = 0, at13 = 0, at16 = 0, at17 = 0, at24 = 0, at28 = 0;
    reg we = 0; reg [AW-1:0] wa = 0; reg [31:0] wd = 0;
    // Ring pointers, in words, with one more bit to tell full from empty. Only the count of frames read
    // crosses the clock domains (Gray code): each side works out the start of the oldest frame from `lens`.
    // A frame of `len` bytes takes len / 4 + 1 words: what was written of it, so that `wcur` is the start of
    // the next frame as it stands, without arithmetic at the end of the frame.
    reg [AW:0] wbase = 0;                // start of the frame being received
    reg [AW:0] wcur = 0;                 // its next word
    reg [AW:0] tail = 0;                 // start of the oldest frame not yet released by the processor
    reg [LG:0] rpq = 0, tp = 0;          // frames read; frames whose room is given back
    reg rel = 0; reg [8:0] relw = 0;     // one of them on its way into `tail`
    wire [AW:0] fill = wcur - tail;
    // A word takes 32 cycles to arrive, so this register is always up to date when the next one is stored.
    reg nospace = 0;
    reg ip8 = 0, ip = 0, few = 0;        // EtherType 08xx; frame of IPv4 or ARP; fewer than 2 frames wait
    // `wbase` follows `wp` one cycle later, long before the next frame: `accept` ends the longest path of this
    // clock domain and must not drive more registers.
    reg wp0 = 0;
    wire [47:0] macsh = mac >> {bi[2:0], 3'b000};
    // number of bytes received, FCS included, known at the end of the frame: nm1 / 4, where nm1 is n - 1
    reg [13:0] nm1 = 0;
    reg min64 = 0;                       // 64 or more
    wire [11:0] total = nm1[13:2];
    wire whole = good1 && nm1[1:0] == 2'b00;
    wire accept = whole && min64 && !over && room &&
                  (ok_dst_b || ok_dst_m) && ((et_plain || (tagged && et_tag)) && op_ok);

    always @(posedge clk) begin
        rg1 <= rpg; rg2 <= rg1;
        rpq <= rp; rel <= 0;
        if (tp != rpq) begin relw <= lens[tp[LG-1:0]] >> 2; rel <= 1; tp <= tp + 1'b1; end
        if (rel) tail <= tail + relw + 1'b1;
        nospace <= fill[AW]; few <= NET != 0 && used[LG:1] == 0;
        wp0 <= wp[0]; if (wp0 != wp[0]) wbase <= wcur;
        we <= 0; f_end <= 0;
        if (we) mem[wa] <= wd;
        if (en) case (s)
            IDLE: if (dv && d == 2'b01) s <= PRE;
            PRE:
                if (!dv) s <= IDLE;
                else if (d == 2'b11) begin
                    s <= DATA; crc <= 32'hFFFFFFFF; good1 <= 0; n <= 0; nm1 <= 14'h3FFF; min64 <= 1; dv1 <= 1;
                    ok_dst_b <= 1; ok_dst_m <= 1; et_plain <= 0; tagged <= 0; et_tag <= 0;
                    op_ok <= 0; over <= 0; room <= !full; wcur <= wbase; ip8 <= 0; ip <= 0;
                end else if (d != 2'b01) s <= DROP;
            DATA: begin
                crc <= crc2b(crc, d);
                good1 <= crc == RESIDUE;
                if (n != 14'h3FFF) begin n <= n + 1'b1; nm1 <= n; min64 <= n[13:8] != 0; end
                at_mac <= n[1:0] == 2'b10 && bi < 6;
                at12 <= n == 4 * 12 + 2; at13 <= n == 4 * 13 + 2; at16 <= n == 4 * 16 + 2; at17 <= n == 4 * 17 + 2;
                at24 <= n == 4 * 24 + 2; at28 <= n == 4 * 28 + 2;
                dv1 <= dv;
                bsh <= {d, bsh[5:2]};
                if (n[1:0] == 2'b11) begin               // one more byte
                    if (at_mac && bv != 8'hFF) ok_dst_b <= 0;
                    if (at_mac && bv != macsh[7:0]) ok_dst_m <= 0;
                    if (at12) begin et_plain <= bv == 8'h89; tagged <= bv == 8'h81; ip8 <= bv == 8'h08; end
                    if (at13) begin
                        if (bv != 8'h08) et_plain <= 0;
                        if (bv != 8'h00) tagged <= 0;
                        // Passed on as a SoundGrid frame whose opcode is right: nothing more in `accept`.
                        if (few && room && ip8 && (bv == 8'h00 || bv == 8'h06)) begin ip <= 1; et_plain <= 1; op_ok <= 1; end
                    end
                    if (at16) et_tag <= bv == 8'h89;
                    if (at17 && bv != 8'h08) et_tag <= 0;
                    if (at24 && et_plain && !ip) op_ok <= bv != 0;
                    if (at28 && tagged) op_ok <= bv != 0;
                    if (bi >= 4 * W - 4) over <= 1;    // too long, FCS included
                    if (ip && bi[9] && bi[7]) begin over <= 1; op_ok <= 0; end    // from byte 640 on
                    wsh <= {bv, wsh[23:8]};
                    if (bi[1:0] == 2'b11 && !over && room) begin
                        if (nospace) begin over <= 1; if (ip) op_ok <= 0; end
                        else begin we <= 1; wa <= wcur[AW-1:0]; wd <= {bv, wsh}; wcur <= wcur + 1'b1; end
                    end
                end
                // CRS_DV may toggle at the end of a frame: the frame is over after two dibits at 0. The real data is
                // then dibits 0 to n-2, whose CRC good1 judges.
                if (!dv && !dv1) begin
                    s <= IDLE;
                    f_end <= 1; f_ok <= whole;
                    // The 4 bytes of the FCS are always the last word or straddle two words: the useful bytes left
                    // (3 at most) are in a word already written or in the current word, which then only
                    // holds FCS; nothing to flush.
                    if (accept) begin
                        lens[wp[LG-1:0]] <= total[10:0] - 11'd4;
                        wp <= wp + 1'b1;
                        wpg <= (wp + 1'b1) ^ ((wp + 1'b1) >> 1);
                        n_good <= n_good + 1'b1;
                    end else if (whole && (ok_dst_b || ok_dst_m) &&
                                 (et_plain || (tagged && et_tag)) && op_ok) n_lost <= n_lost + 1'b1;
                    else if (!good1) n_bad <= n_bad + 1'b1;
                end
            end
            DROP: if (!dv) s <= IDLE;
        endcase
    end

    // ---------------------------------------------------------------- processor side
    reg [LG:0] wg1 = 0, wg2 = 0;
    wire [LG:0] wpc = g2b(wg2);
    reg [LG:0] wpc1 = 0;                 // frames already dated
    reg [31:0] tss [0:N-1];
    initial for (q = 0; q < N; q = q + 1) tss[q] = 0;
    reg [AW-1:0] rbase = 0;              // start of the frame being read
    wire [AW-1:0] ra = rbase + raddr;
    assign avail = wpc1 != rpb;          // a frame is visible only once dated
    assign len = lens[rpb[LG-1:0]];
    assign ts = tss[rpb[LG-1:0]];
    always @(posedge cclk) begin
        wg1 <= wpg; wg2 <= wg1;
        // arrival date: one frame per cycle, even if several arrived at once
        if (wpc != wpc1) begin tss[wpc1[LG-1:0]] <= st; wpc1 <= wpc1 + 1'b1; end
        if (pop && avail) begin
            rpb <= rpb + 1'b1; rpg <= (rpb + 1'b1) ^ ((rpb + 1'b1) >> 1);
            rbase <= rbase + len[10:2] + 1'b1;
        end
        rdata <= mem[ra];
    end
endmodule
