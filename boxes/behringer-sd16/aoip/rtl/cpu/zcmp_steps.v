// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Push and pop of Zcmp: what one 16-bit code stands for, as instructions of RV32I that the processor does one after the other
// (base/sd16/rtl/cpu/rv32i.v, ZCMP). A program that saves registers in nearly every function gets about 1.3 % smaller by these codes, against the
// save and restore routines of the compiler (-msave-restore), and faster: no call, no return.
//
//   cm.push {ra, s0-sN}, -adj       sw of each register below sp, the highest register at sp - 4; then sp - adj
//   cm.pop {ra, s0-sN}, adj         lw of each from below sp + adj; then sp + adj
//   cm.popret                       the same, then ret
//   cm.popretz                      the same with a0 = 0 before the ret
//   cm.mvsa01 r1s, r2s              r1s = a0, r2s = a1 (two different saved registers of s0 to s7)
//   cm.mva01s r1s, r2s              a0 = r1s, a1 = r2s
//
// `f`: a code as it is fetched; `hit` says that it is one of these. Reserved forms (fewer registers than ra, mvsa01 with one
// register twice) are none, so the processor stops on them as on every unknown code.
// `c`, `step`: the code that is being done and which of its instructions is wanted, from 0; `i` is that instruction, `last` says
// that none follows. Combinational.
module zcmp_steps(input [15:0] f, output hit, input [15:0] c, input [4:0] step, output reg [31:0] i, output reg last);
    localparam OPI = 7'b0010011, LOAD = 7'b0000011, STORE = 7'b0100011, JALR = 7'b1100111;
    localparam [4:0] SP = 5'd2, RA = 5'd1, A0 = 5'd10, A1 = 5'd11;

    wire f_mv = f[12:10] == 3'b011 && f[5] && (f[6] || f[9:7] != f[4:2]);
    wire f_stack = f[12:11] == 2'b11 && !f[8] && f[7:4] >= 4'd4;
    assign hit = f[15:13] == 3'b101 && f[1:0] == 2'b10 && (f_mv || f_stack);

    // ---- push and pop
    wire [3:0] rlist = c[7:4];
    wire [3:0] n = &rlist ? 4'd13 : rlist - 4'd3;        // registers: ra, then s0 to s(n - 2); 15 means up to s11, s10 alone is no form
    // Stack frame: the room of the registers in steps of 16 bytes, plus 16 times the two bits of the code.
    wire [2:0] base = &rlist ? 3'd4 : rlist[3:2];
    wire [11:0] adj = {5'b0, base + {1'b0, c[3:2]}, 4'b0};
    wire pop = |c[10:9], ret = c[10], zero = c[10:9] == 2'b10;
    // Register of step s: the highest first, at the highest address.
    wire [3:0] j = n - 4'd1 - step[3:0];                 // 0 ra, 1 s0, 2 s1, 3 and up s2 (x18) to s11
    wire [4:0] r = j == 0 ? RA : j < 3 ? {3'b010, j[1:0] - 2'd1} : 5'd15 + {1'b0, j};
    wire [11:0] below = {6'b0, step[3:0] + 4'd1, 2'b00}; // of the top of the frame
    wire [11:0] at = pop ? adj - below : -below;
    wire [4:0] after = step - {1'b0, n};                 // steps behind the registers

    // ---- moves
    function [4:0] saved(input [2:0] s);                 // s0, s1 are x8, x9; s2 to s7 are x18 to x23
        saved = {s[2:1] != 0, ~|s[2:1], s};
    endfunction
    wire [4:0] s1 = saved(c[9:7]), s2 = saved(c[4:2]);
    wire [4:0] ms = step[0] ? s2 : s1, ma = step[0] ? A1 : A0;

    always @* begin
        i = {12'd0, ma, 3'd0, ms, OPI}; last = step[0];                          // cm.mvsa01: addi s, a, 0
        if (c[12:10] == 3'b011) begin
            if (c[6]) i = {12'd0, ms, 3'd0, ma, OPI};                            // cm.mva01s: addi a, s, 0
        end else if (step < {1'b0, n}) begin
            last = 0;
            if (pop) i = {at, SP, 3'd2, r, LOAD};
            else i = {at[11:5], r, SP, 3'd2, at[4:0], STORE};
        end else if (!pop) begin
            i = {-adj, SP, 3'd0, SP, OPI}; last = 1;                             // cm.push ends: addi sp, sp, -adj
        end else case (after - {4'b0, zero})                                     // with the step of a0 = 0, the others come one later
            5'h1f: begin i = {12'd0, 5'd0, 3'd0, A0, OPI}; last = 0; end         // cm.popretz: addi a0, x0, 0
            5'd0: begin i = {adj, SP, 3'd0, SP, OPI}; last = !ret; end           // addi sp, sp, adj
            default: begin i = {12'd0, RA, 3'd0, 5'd0, JALR}; last = 1; end      // ret
        endcase
    end
endmodule
