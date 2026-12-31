// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// What a CS2000 hears on its serial port, for the benches of a board whose FPGA sets it up (FPGA_SETS_PLL): the ratio in 12.20 format from its registers 6 to 9, and whether its output is on.
// The other benches take x 512 for granted, whatever the chip was told. So they could not show that a real DL32 B gets no clock.
// Any write that is not 24 bits for the address of the chip, and any other register than those known, ends the run.
module clock_chip_model (input cs_n, input sck, input din, output reg [31:0] ratio = 0, output reg ready = 0);
    reg [23:0] word = 0; integer n = 0; reg output_on = 0, frozen = 0, enabled1 = 0, enabled2 = 0;
    always @(negedge cs_n) n = 0;
    always @(posedge sck) if (!cs_n) begin word = {word[22:0], din}; n = n + 1; end
    always @(posedge cs_n) if (n != 0) begin
        if (n != 24 || word[23:16] != 8'h9E) begin $display("ERROR: the clock chip got %0d bits, %h", n, word); $finish; end
        case (word[15:8])
            8'h02: output_on = !word[0];
            8'h03: enabled1 = word[0];
            8'h04: ;
            8'h05: begin enabled2 = word[0]; frozen = word[3]; end
            8'h06: ratio[31:24] = word[7:0];
            8'h07: ratio[23:16] = word[7:0];
            8'h08: ratio[15:8] = word[7:0];
            8'h09: ratio[7:0] = word[7:0];
            8'h16, 8'h17, 8'h1E: ;
            default: begin $display("ERROR: the clock chip has no register %h here", word[15:8]); $finish; end
        endcase
        ready = output_on && enabled1 && enabled2 && !frozen && ratio != 0;
    end
endmodule
