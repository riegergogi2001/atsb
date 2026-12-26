// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// What a JTAG adapter reads and writes while the gateware runs, in the layout that tools/diagnostics/sd8_read.py and sd8_poke.py
// know. From the end of ../../base/sd16/rtl/top.v, with one written register instead of four.
//
// USER1 (read), least significant bit first: 1,024 state bits, taken at the capture; then the firmware console, 1,024 characters of
// which only the last 256 are kept, so they come 4 times; then the first 256 characters of each serial line of the controller.
// USER2 (write): 35 bits {address[2:0], value[31:0]}, least significant bit first. Address 0 only: settings of the converters, `cfg`:
// 7:0 frame format and capture instant (adda.v), 9:8 their reset (0: the controller decides, 1: released, 2 and 3: held),
// 16 outputs of the preamp chain off.
module jtag_port (
    input [1023:0] dbg,
    input drck, input shift, input tdi, output tdo,      // USER1
    output [7:0] con_a, input [7:0] con_c,               // character of the console, one cycle of drck later
    output [7:0] log_a, input [7:0] log0_c, input [7:0] log1_c,          // of the serial lines
    input drck2, input upd, input sel2, output tdo2,     // USER2
    input clk, output reg [31:0] cfg = 32'h00000003);    // 3: MSB one bit after FS, ADC read in the middle of the bit

    reg [1023:0] sr = 0;
    reg [13:0] bc = 0;                   // bits already shifted out
    always @(posedge drck)
        if (!shift) begin sr <= dbg; bc <= 0; end
        else begin sr <= {tdi, sr[1023:1]}; if (bc != 14'h3FFF) bc <= bc + 1'b1; end
    wire [13:0] x = bc - 14'd1024;       // bit of the characters
    wire [13:0] xn = x + 1'b1;           // the next one: the console answers one cycle later
    assign con_a = xn[10:3];
    assign log_a = x[10:3];
    reg lb;
    always @* casez (x[13:11])
        3'b0??: lb = con_c[x[2:0]];
        3'b100: lb = log0_c[x[2:0]];
        3'b101: lb = log1_c[x[2:0]];
        default: lb = 1'b0;
    endcase
    assign tdo = bc < 14'd1024 ? sr[0] : lb;

    reg [34:0] in = 0, held = 0;
    reg jt = 0; reg [2:0] jts = 0;
    assign tdo2 = in[0];
    always @(posedge drck2) if (shift) in <= {tdi, in[34:1]};
    always @(posedge upd) if (sel2) begin held <= in; jt <= ~jt; end
    always @(posedge clk) begin
        jts <= {jts[1:0], jt};
        if (jts[2] != jts[1] && held[34:32] == 0) cfg <= held[31:0];
    end
endmodule
