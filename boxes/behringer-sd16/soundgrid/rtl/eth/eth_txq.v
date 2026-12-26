// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Ethernet RMII transmission of a frame prepared by the processor.
//
// Processor side (cclk): write the frame (Ethernet header included, without FCS) in 32-bit words, first byte in
// the least significant byte, then give its length with `send`. `busy` stays at 1 until the end of the
// transmission. Frames that are too short are padded with zeros to 60 bytes; the FCS is added.
//
// Time stamp at departure: if `stamp[9]` is 1 at the request, the 32-bit word of index `stamp[8:0]` of the frame
// is replaced by the master counter (`mt`, copied from the c16 domain at each toggle of `mtt`) taken at the start
// of the preamble: word 0 of a beacon, t3 of a synchronisation reply. The firmware cannot do it: the frame
// sometimes waits behind the audio.
//
// RMII side (clk = 100 MHz, `en` one cycle out of two, strictly: the cycle between is used to prepare the next one): the outputs change when `en` is 1, that is on the falling
// edge of the RMII clock supplied to the PHY.
module eth_txq(
    input cclk, input we, input [8:0] waddr, input [31:0] wdata,
    input send, input [10:0] len, input [9:0] stamp, output busy,
    input [31:0] mt, input mtt,
    input clk, input en,
    input hold, output idle,             // the audio goes first; idle = neither a frame nor a gap in progress
    output reg txen = 0, output reg [1:0] txd = 0, output reg [15:0] n_sent = 0);

    function [31:0] crc2b(input [31:0] c, input [1:0] b);
        reg [31:0] x;
        begin
            x = c;
            x = (x >> 1) ^ ((x[0] ^ b[0]) ? 32'hEDB88320 : 32'h0);
            x = (x >> 1) ^ ((x[0] ^ b[1]) ? 32'hEDB88320 : 32'h0);
            crc2b = x;
        end
    endfunction

    reg [31:0] mem [0:511];
    integer q;
    initial for (q = 0; q < 512; q = q + 1) mem[q] = 0;

    // ---------------------------------------------------------------- processor side
    reg req = 0;                         // toggles at each request
    reg ack = 0;                         // toggles at each frame sent (RMII side)
    reg [10:0] lenr = 0;
    reg [9:0] stampr = 0;
    reg [1:0] ack_s = 0;
    assign busy = req != ack_s[1];
    always @(posedge cclk) begin
        if (we) mem[waddr] <= wdata;
        if (send && !busy) begin req <= ~req; lenr <= len; stampr <= stamp; end
        ack_s <= {ack_s[0], ack};
    end

    // ---------------------------------------------------------------- RMII side
    reg [2:0] req_s = 0;
    reg [13:0] k = 0;                    // current dibit
    reg [13:0] kn = 0;                   // the next one, for what is read ahead
    reg act = 0;
    reg [5:0] gap = 0;
    reg [31:0] crc = 0;
    reg [10:0] L = 0;                    // data bytes, padding included
    reg [10:0] lr = 0;                   // length given
    wire [13:0] kd = kn - 14'd32;
    wire [10:0] bidx = kd[12:2];
    reg [31:0] word = 0;
    always @(posedge clk) word <= mem[bidx[10:2]];
    // master counter in this domain, then as taken when the frame leaves
    reg [2:0] mts = 0; reg [31:0] tnow = 0, tsl = 0; reg [9:0] sr = 0; reg hit = 0;
    always @(posedge clk) begin
        mts <= {mts[1:0], mtt};
        if (mts[2] != mts[1]) tnow <= mt;               // mt has been stable for at least one c16 cycle
        hit <= sr[9] && bidx[10:2] == sr[8:0];           // aligned with `word`
    end
    wire [31:0] wv = hit ? tsl : word;
    assign idle = !act && gap == 0;
    // `word` and `inside` belong to dibit `kn` of the cycle before: just after an `en`, that is `k`. So `dd` is ready for the next `en`, and
    // so are the comparisons of `k`: only the CRC is left behind them (as in audio.v).
    reg inside = 0;                      // a byte of the frame, not of the padding
    reg [1:0] dd = 0;                    // the dibit to send
    reg [13:0] kf = 0, kf16 = 0;         // end of the data, end of the FCS
    reg p_pre = 0, p_sfd = 0, p_dat = 0, p_fcs = 0;
    wire [7:0] b = wv >> {k[3:2], 3'b000};
    always @(posedge clk) begin
        inside <= bidx < lr;
        dd <= inside ? b >> {k[1:0], 1'b0} : 8'h00;
        kf <= 14'd32 + {L, 2'b00}; kf16 <= 14'd48 + {L, 2'b00};
        p_pre <= k < 31; p_sfd <= k == 31; p_dat <= k < kf; p_fcs <= k < kf16;
    end

    always @(posedge clk) begin
        req_s <= {req_s[1:0], req};
        // Between two frames these follow the request in every cycle, so that `en` has no part in them; the start of a frame freezes them.
        if (!act) begin
            k <= 0; kn <= 1; crc <= 32'hFFFFFFFF;
            lr <= lenr; L <= (lenr < 11'd60) ? 11'd60 : lenr;
            sr <= stampr; tsl <= tnow;
        end
        if (en) begin
            if (!act) begin
                txen <= 0; txd <= 0;
                if (gap != 0) gap <= gap - 1'b1;         // gap of 12 bytes between frames
                else if (req_s[2] != ack && !hold) act <= 1;
            end else begin
                k <= k + 1'b1; kn <= kn + 1'b1;
                txen <= 1;
                if (p_pre) txd <= 2'b01;
                else if (p_sfd) txd <= 2'b11;
                else if (p_dat) begin txd <= dd; crc <= crc2b(crc, dd); end
                else if (p_fcs) begin txd <= ~crc[1:0]; crc <= crc >> 2; end
                else begin
                    txen <= 0; txd <= 0; act <= 0; gap <= 6'd48;
                    ack <= ~ack; n_sent <= n_sent + 1'b1;
                end
            end
        end
    end
endmodule
