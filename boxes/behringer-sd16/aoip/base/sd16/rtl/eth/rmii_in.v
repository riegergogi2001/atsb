// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// RMII inputs of one Ethernet port, taken at the instant chosen by `phase`. One of these for port A, one for port B, so that
// both receive the same way.
//
// Each input is taken on both edges of the 100 MHz clock, so at 4 instants per RMII bit. `phase` (soc.v, register 0x74)
// chooses which one is used: 0, 1, 2, 3 = 10, 5, 0 and 15 ns after the internal edge that raises the RMII clock of the port.
// The PHY (LAN8720A) times its data from the clock at its own pin, and only promises it from 14 to 23 ns after a
// rising edge there. That clock leaves the pad 6 to 11 ns after the internal edge, so phase 1 falls 14.5 to 18.5 ns
// after it and phase 3 at 4.5 to 8.5 ns, where the data may be changing. On port A of one SD8 board all 4 received 300,000
// frames without an error (test gateware), and phases 3 and 1 both work on port A of one SD16: a typical
// PHY is better than its data sheet. So the phase can be changed while running, for a unit that hears nothing with the first one.
module rmii_in #(parameter [1:0] PHASE = 1)(         // the phase at power-up
    input clk, input tgl,                // 100 MHz; the internal copy of the RMII clock, half as fast
    input [3:0] pad,                     // {err, dv, d}
    input [1:0] phase,                   // 16 MHz domain, nearly static
    output reg en = 0, output reg [2:0] s = 0,       // once per RMII period: {dv, d}
    output [3:0] raw);                   // {err, dv, d} on the rising edges, for the counters over JTAG
    wire [3:0] p, n;
    genvar i;
    generate for (i = 0; i < 4; i = i + 1) begin : ddr
        reg rp = 0, rn = 0, sn = 0;
        // IDDR2 without alignment (the C0 alignment cannot be placed on these balls): the falling edge is taken
        // again by a flip-flop on the falling edge, then brought back to the rising edge.
`ifdef SIM
        reg qp = 0, qn = 0;
        always @(posedge clk) qp <= pad[i];
        always @(negedge clk) qn <= pad[i];
`else
        wire qp, qn;
        IDDR2 #(.DDR_ALIGNMENT("NONE")) d0 (.C0(clk), .C1(~clk), .CE(1'b1), .D(pad[i]),
                                           .R(1'b0), .S(1'b0), .Q0(qp), .Q1(qn));
`endif
        always @(negedge clk) sn <= qn;
        always @(posedge clk) begin rp <= qp; rn <= sn; end
        assign p[i] = rp; assign n[i] = rn;
    end endgenerate
    assign raw = p;

    reg [1:0] ph1 = PHASE, ph = PHASE;
    always @(posedge clk) begin
        ph1 <= phase; ph <= ph1;
        en <= ph[1] ? ~tgl : tgl;
        s <= ph[0] ? n[2:0] : p[2:0];
    end
endmodule
