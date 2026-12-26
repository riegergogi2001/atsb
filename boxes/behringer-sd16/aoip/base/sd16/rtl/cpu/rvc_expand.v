// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Compressed instructions of RV32C: makes of a 16-bit code the 32-bit instruction that does the same (combinational).
// Codes that RV32C reserves or leaves to extensions this processor does not have (floating point) give 0, which
// is no instruction either: the processor stops on it. C.EBREAK gives EBREAK, which stops it too.
// ZCB = 1 adds the codes of Zcb that become instructions of RV32I: loads and stores of bytes and halves, C.ZEXT.B and C.NOT. A program
// full of byte accesses gets about 1.2 % smaller by them. With 0 they give 0 as before, and the logic is the one of before.
// One code of Zcb stands for a multiplication: ZMMUL says whether the processor has that.
// `c` must not end in 11: that is the low half of a 32-bit instruction.
module rvc_expand #(parameter ZCB = 0, parameter ZMMUL = 0)(input [15:0] c, output reg [31:0] i);
    localparam LUI = 7'b0110111, OP = 7'b0110011, OPI = 7'b0010011, LOAD = 7'b0000011, STORE = 7'b0100011,
               JAL = 7'b1101111, JALR = 7'b1100111, BRANCH = 7'b1100011;

    wire [4:0] rd = c[11:7], rs2 = c[6:2];                      // full register numbers
    wire [4:0] ra = {2'b01, c[9:7]}, rb = {2'b01, c[4:2]};      // the short ones, x8 to x15
    wire [11:0] imm = {{7{c[12]}}, c[6:2]};                     // signed, 6 bits
    wire [11:0] wimm = {5'b0, c[5], c[12:10], c[6], 2'b00};     // offset of C.LW and C.SW
    wire [11:0] simm = {4'b0, c[8:7], c[12:9], 2'b00};          // offset of C.SWSP
    wire [31:0] jump = {c[12], c[8], c[10:9], c[6], c[7], c[2], c[11], c[5:3], {9{c[12]}}, 4'b0, ~c[15], JAL};

    always @* begin
        i = 32'd0;
        case ({c[1:0], c[15:13]})
            // quadrant 0
            5'b00_000: if (c[12:5] != 0) i = {2'b0, c[10:7], c[12:11], c[5], c[6], 2'b00, 5'd2, 3'd0, rb, OPI};  // C.ADDI4SPN
            5'b00_010: i = {wimm, ra, 3'd2, rb, LOAD};                                                          // C.LW
            5'b00_110: i = {wimm[11:5], rb, ra, 3'd2, wimm[4:0], STORE};                                        // C.SW
            5'b00_100: if (ZCB) case (c[12:10])
                3'd0: i = {10'b0, c[5], c[6], ra, 3'd4, rb, LOAD};                                              // C.LBU
                3'd1: i = {10'b0, c[5], 1'b0, ra, c[6] ? 3'd1 : 3'd5, rb, LOAD};                                // C.LH, C.LHU
                3'd2: i = {7'b0, rb, ra, 3'd0, 3'b0, c[5], c[6], STORE};                                        // C.SB
                3'd3: if (!c[6]) i = {7'b0, rb, ra, 3'd1, 3'b0, c[5], 1'b0, STORE};                             // C.SH
                default: ;
            endcase
            // quadrant 1
            5'b01_000: i = {imm, rd, 3'd0, rd, OPI};                                                            // C.ADDI, C.NOP
            5'b01_010: i = {imm, 5'd0, 3'd0, rd, OPI};                                                          // C.LI
            5'b01_011: if ({c[12], c[6:2]} != 0)
                i = rd == 5'd2 ? {{3{c[12]}}, c[4:3], c[5], c[2], c[6], 4'b0, rd, 3'd0, rd, OPI}                // C.ADDI16SP
                               : {{15{c[12]}}, c[6:2], rd, LUI};                                                // C.LUI
            5'b01_100: case (c[11:10])
                2'd0, 2'd1: if (!c[12]) i = {1'b0, c[10], 5'b0, rs2, ra, 3'd5, ra, OPI};                        // C.SRLI, C.SRAI
                2'd2: i = {imm, ra, 3'd7, ra, OPI};                                                             // C.ANDI
                default: if (!c[12]) case (c[6:5])
                    2'd0: i = {7'b0100000, rb, ra, 3'd0, ra, OP};                                               // C.SUB
                    2'd1: i = {7'b0, rb, ra, 3'd4, ra, OP};                                                     // C.XOR
                    2'd2: i = {7'b0, rb, ra, 3'd6, ra, OP};                                                     // C.OR
                    default: i = {7'b0, rb, ra, 3'd7, ra, OP};                                                  // C.AND
                endcase else if (ZCB && c[6:5] == 2'd3) case (c[4:2])
                    3'd0: i = {12'h0ff, ra, 3'd7, ra, OPI};                                                     // C.ZEXT.B
                    3'd5: i = {12'hfff, ra, 3'd4, ra, OPI};                                                     // C.NOT
                    default: ;
                endcase else if (ZCB && ZMMUL && c[6:5] == 2'd2) i = {7'b0000001, rb, ra, 3'd0, ra, OP};        // C.MUL
            endcase
            5'b01_001, 5'b01_101: i = jump;                                                                     // C.JAL, C.J
            5'b01_110, 5'b01_111:                                                                               // C.BEQZ, C.BNEZ
                i = {{4{c[12]}}, c[6:5], c[2], 5'd0, ra, 2'b00, c[13], c[11:10], c[4:3], c[12], BRANCH};
            // quadrant 2
            5'b10_000: if (!c[12]) i = {7'b0, rs2, rd, 3'd1, rd, OPI};                                          // C.SLLI
            5'b10_010: if (rd != 0) i = {4'b0, c[3:2], c[12], c[6:4], 2'b00, 5'd2, 3'd2, rd, LOAD};             // C.LWSP
            5'b10_100:
                if (rs2 != 0) i = {7'b0, rs2, c[12] ? rd : 5'd0, 3'd0, rd, OP};                                 // C.ADD, C.MV
                else if (rd != 0) i = {12'b0, rd, 3'd0, 4'b0, c[12], JALR};                                     // C.JALR, C.JR
                else if (c[12]) i = 32'h00100073;                                                               // C.EBREAK
            5'b10_110: i = {simm[11:5], rs2, 5'd2, 3'd2, simm[4:0], STORE};                                     // C.SWSP
            default: ;
        endcase
    end
endmodule
