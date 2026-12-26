// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The multiplications of Zmmul (base/sd16/rtl/cpu/rv32i.v, ZMMUL): mul, mulh, mulhsu and mulhu, one bit of the second operand a cycle, 34 cycles in
// all (2.1 us at 16 MHz, where the routine of the compiler takes up to 40 us). No multiplier block of the FPGA is used: each of them
// shares input wires with a block RAM, this firmware uses every block RAM, and whether four more multipliers can be placed
// beside them only place and route can tell. Adders need no such proof.
// A program that scales positions and levels gets about 0.9 % smaller without the calls of that routine.
//
// `run` stays 1 while the processor waits with the operands `a` and `b` unchanged; `kind` is funct3 of the instruction: 0 the low
// word of the product, 1 the high word of signed x signed, 2 of signed x unsigned, 3 of unsigned x unsigned. `done` is 1 in the
// last cycle, with the result on `v`; the next `run` starts another one.
module mul_steps(input clk, input run, input [1:0] kind, input [31:0] a, input [31:0] b, output done, output [31:0] v);
    reg [5:0] n = 0;                     // 0: idle; 1 to 32: the bit of b that is added next, plus 1; 33: done
    reg [33:0] hi = 0;                   // upper part of the sum so far, signed
    reg [31:0] lo = 0;                   // what is left of b, then the low word of the product
    wire a_signed = kind == 2'd1 || kind == 2'd2, b_signed = kind == 2'd1;
    wire [33:0] ax = {{2{a_signed & a[31]}}, a};
    // The highest bit of a signed b counts negative.
    wire [33:0] sum = !lo[0] ? hi : (b_signed && n == 6'd32) ? hi - ax : hi + ax;
    assign done = n == 6'd33;
    assign v = kind == 2'd0 ? lo : hi[31:0];
    always @(posedge clk) begin
        if (!run || done) n <= 0;
        else if (n == 0) begin n <= 6'd1; hi <= 0; lo <= b; end
        else begin n <= n + 1'b1; {hi, lo} <= {sum[33], sum, lo[31:1]}; end
    end
endmodule
