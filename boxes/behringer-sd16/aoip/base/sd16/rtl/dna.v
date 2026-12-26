// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Reads the Device DNA of the XC3S1400A (57 bits, DNA_PORT primitive), once at start-up.
//
// DNA_PORT: READ at 1 on a rising edge of CLK loads the shift register, DOUT then shows bit 56; after that SHIFT
// at 1 shifts by one bit per rising edge. CLK runs at clk / 16 (1 MHz from 16 MHz), well below the limit of the
// primitive, and DOUT is sampled just before each rising edge. The first bit read (bit 56) ends up as the most
// significant bit of `dna`. Duration: 58 periods, about 60 us. No block RAM.
//
// Simulation (SIM): a model of DNA_PORT returns SIM_DNA; SIM_ABSENT = 1 leaves `done` at 0 for ever (test of the
// "DNA unreadable" case of the firmware).
module dna_read #(parameter [56:0] SIM_DNA = 57'h0, parameter SIM_ABSENT = 0)(
    input clk, output reg [56:0] dna = 0, output reg done = 0);

    reg [3:0] ph = 0;                    // phase within a period of CLK
    reg [5:0] n = 0;                     // bits read
    reg started = 0, dclk = 0, rd = 0, sh = 0;
    wire dout;

`ifdef SIM
    reg [56:0] m = 0;
    always @(posedge dclk) if (rd) m <= SIM_DNA; else if (sh) m <= {m[55:0], 1'b0};
    assign dout = m[56];
`else
    DNA_PORT dp (.CLK(dclk), .READ(rd), .SHIFT(sh), .DIN(1'b0), .DOUT(dout));
`endif

    always @(posedge clk) if (!done) begin
        ph <= ph + 1'b1;
        if (ph == 4'd0) dclk <= 0;
        if (ph == 4'd2) begin rd <= !started; sh <= started; end
        if (ph == 4'd7 && started) begin
            dna <= {dna[55:0], dout};
            n <= n + 1'b1;
            if (n == 6'd56 && !SIM_ABSENT) begin done <= 1; sh <= 0; end
        end
        if (ph == 4'd8) begin dclk <= 1; started <= 1; end
    end
endmodule
