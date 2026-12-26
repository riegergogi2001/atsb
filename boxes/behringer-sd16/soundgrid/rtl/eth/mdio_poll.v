// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Cyclic read, over MDIO, of 8 registers of the PHYs of address 0 and 1. No write.
// regs[16*(8*phy + i) +: 16] = register number {0,1,2,3,4,5,18,31}[i] of PHY `phy`.
//
// Every second read is for the link, register 1 of the two PHYs in turns, so that a change of ports does not wait for the whole
// round: one read takes 46 us, each link is read every 184 us at least, and a round of all registers 1.5 ms.
module mdio_poll(
    input clk, output reg mdc = 0, output reg mdo = 1, output reg mdoe = 0, input mdi,
    output [255:0] regs, output reg [7:0] rounds = 0,
    // Bit `phy`: link. Bit 2 of register 1, which stays at 0 after a loss until it is read. Bit 15 is always 0 in a LAN8720A:
    // a PHY that does not answer, in its reset for example, reads as all ones and has no link.
    output reg [1:0] link = 0);

    reg [15:0] r [0:15];
    integer q;
    initial for (q = 0; q < 16; q = q + 1) r[q] = 0;
    genvar g;
    generate for (g = 0; g < 16; g = g + 1) begin : flat
        assign regs[16*g +: 16] = r[g];
    end endgenerate

    reg [5:0] div = 0;       // MDC = clk / 64
    reg [6:0] bit = 0;       // 0..31 preamble, 32..45 header, 46..47 turnaround, 48..63 data
    reg [3:0] idx = 0;       // {phy, register selection}, of the round
    reg lnk = 0, lphy = 0;   // this read is for the link, of that PHY
    wire [3:0] sel = lnk ? {lphy, 3'd1} : idx;
    reg [15:0] sh = 0;
    reg [4:0] ra;
    always @* case (sel[2:0])
        0: ra = 0; 1: ra = 1; 2: ra = 2; 3: ra = 3; 4: ra = 4; 5: ra = 5; 6: ra = 18; default: ra = 31;
    endcase
    // What happens at 0, 32 and 60 of `div`, decided one cycle ahead; `last`: all bits are in. `bit` stands still for 64 cycles. At
    // once, these were the longest path at 100 MHz.
    reg fall = 1, rise = 0, step = 0, last = 0;
    always @(posedge clk) begin fall <= div == 63; rise <= div == 31; step <= div == 59; last <= bit == 64; end
    wire [13:0] hdr = {2'b01, 2'b10, 4'b0000, sel[3], ra};   // start, read, PHY, register

    always @(posedge clk) begin
        div <= div + 1'b1;
        if (fall) begin                  // falling edge: the output changes
            mdc <= 0;
            if (bit < 32) begin mdo <= 1; mdoe <= 1; end
            else if (bit < 46) begin mdo <= hdr[45 - bit]; mdoe <= 1; end
            else mdoe <= 0;
        end
        if (rise) begin                  // rising edge: the PHY set this bit after the previous edge
            mdc <= 1;
            if (bit >= 48 && bit < 64) sh <= {sh[14:0], mdi};
        end
        if (step) begin
            if (last) begin
                r[sel] <= sh;
                if (sel == 4'd1) link[0] <= sh[2] & ~sh[15];
                if (sel == 4'd9) link[1] <= sh[2] & ~sh[15];
                lnk <= ~lnk;
                if (lnk) lphy <= ~lphy;
                else begin
                    idx <= idx + 1'b1;
                    if (idx == 15) rounds <= rounds + 1'b1;
                end
            end
            bit <= (bit == 71) ? 7'd0 : bit + 1'b1;
        end
    end
endmodule
