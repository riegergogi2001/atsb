// Copyright (c) 2026 xiaoyu and the S32Flex+ contributors
// Reads the link of both PHYs over and over (Clause 22, register 1, bit 2), so that a
// pulled cable is known within a tenth of a millisecond. The processor would need some
// 10 ms of SPI for it, in which it does nothing else.
//
// The bit is latch-low: a link that was away for a moment reads 0 once. A read that no
// PHY answers (turnaround not driven low) counts as no link.
module link_poll(
 input clk,               // 50 MHz
 input en,
 input [4:0] addr_a,
 input [4:0] addr_b,
 input mdio_i,            // synchronised to clk
 output reg mdc,
 output reg mdio_o,
 output reg mdio_oe,
 output reg [1:0] up,     // bit 0 port A, bit 1 port B
 output reg valid,        // both have been read since `en`
 output busy              // MDC and MDIO are in use here: until the end of a frame that has begun
);
 initial begin mdc = 0; mdio_o = 1; mdio_oe = 0; up = 0; valid = 0; end
 reg [4:0] div = 0;       // MDC = 50 MHz / 32 = 1.56 MHz, the PHY takes 2.5 MHz at least
 reg [6:0] n = 0;         // bit of the frame: 32 of preamble, 14 of command, 2 of turnaround, 16 of data
 assign busy = en || (n != 7'd0) || (div != 5'd0);
 reg side = 0, answered = 0, bit2 = 0;
 wire [13:0] cmd = {4'b0110, side ? addr_b : addr_a, 5'd1};

 always @(posedge clk) begin
  if (!busy) begin
   side <= 0; mdc <= 0; mdio_oe <= 0; up <= 0; valid <= 0;
  end else begin
   div <= div + 5'd1;
   if (div == 5'd0) begin                                    // MDC falls: the next bit goes out
    mdc     <= 1'b0;
    mdio_oe <= (n < 7'd46);
    mdio_o  <= (n < 7'd32) || cmd[7'd45 - n];
   end
   if (div == 5'd16) begin                                   // MDC rises; the PHY changes its bit only after that
    mdc <= 1'b1;
    if (n == 7'd47) answered <= !mdio_i;
    if (n == 7'd61) bit2 <= mdio_i;                          // data bits 15..0 are 48..63
   end
   if (div == 5'd31) begin
    if (n == 7'd64) begin                                    // one idle clock between two frames
     up[side] <= answered && bit2;
     if (side) valid <= 1'b1;
     side <= !side;
     n <= 0;
    end else n <= n + 7'd1;
   end
  end
 end
endmodule
