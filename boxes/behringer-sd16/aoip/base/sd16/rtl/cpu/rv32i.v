// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Small multi-cycle RV32I processor with compressed instructions (RV32IC), without interrupts or CSRs. With the memory
// of soc.v: 4 cycles per instruction, 2 when its code is already here, 2 more for a load or a store.
// Memory interface of the same kind as PicoRV32's (mem_valid / mem_ready), so that this core could replace it
// without touching the rest: a transaction lasts as long as mem_valid is 1 and ends on the cycle where mem_ready
// is 1; mem_wstrb != 0 for a write.
// Only whole words are asked for. The upper half of the last one is kept: it holds a compressed instruction or the start
// of a 32-bit one across two words, so code that runs straight on never fetches a word twice. Only a jump to the upper
// half of a word costs more: 3 cycles, plus the second word when a 32-bit instruction starts there.
// ECALL, EBREAK and any unknown code stop the processor (`trap` at 1 until the reset).
//
// Instructions beyond RV32IC, each behind a parameter that is 0 unless a target asks for it. With all of them 0 the processor is the
// one of before, cycle for cycle. A program must not hold instructions that its processor lacks: fw/check_instructions.py refuses it at the build.
//   ZCB    more compressed codes for loads, stores, C.ZEXT.B and C.NOT (rvc_expand.v)
//   ZCMP   push and pop of several registers in one code (rtl/cpu/zcmp_steps.v of the AoIP firmware), done here as the instructions that it stands for
//   ZMMUL  multiplication (rtl/cpu/mul_steps.v of the AoIP firmware), 34 cycles in EXEC
module rv32i #(parameter RESET_PC = 32'h0, parameter ZCB = 0, parameter ZCMP = 0, parameter ZMMUL = 0)(
    input clk, input resetn, output reg trap = 0,
    output reg mem_valid = 0, output reg mem_instr = 0,
    output reg [31:0] mem_addr = 0, output reg [31:0] mem_wdata = 0, output reg [3:0] mem_wstrb = 0,
    input [31:0] mem_rdata, input mem_ready);

    localparam FETCH = 0, EXEC = 1, MEM = 2, HALT = 3;
    reg [1:0] state = FETCH;
    reg [31:0] pc = RESET_PC, ir = 0;    // ir: always a 32-bit instruction, compressed ones are expanded on the way in
    reg short = 0;                       // the one in ir was compressed
    reg [15:0] half = 0;                 // upper half of the last word fetched
    reg half_ok = 0;                     // no jump since: when pc is on the upper half of a word, it is this one
    // In LUTs (about 320): left to itself XST spends two block RAMs on these 128 bytes, one per operand read.
    // The way from `ir` through the registers and the ALU has the 62.5 ns of the 16 MHz clock.
    (* ram_style = "distributed" *) reg [31:0] x [0:31];
    integer q;
    initial for (q = 0; q < 32; q = q + 1) x[q] = 0;

    wire [6:0] op = ir[6:0];
    wire [4:0] rd = ir[11:7], rs1 = ir[19:15], rs2 = ir[24:20];
    wire [2:0] f3 = ir[14:12];
    wire [31:0] a = x[rs1], b = x[rs2];          // x[0] is never written: it is always 0
    wire [31:0] imm_i = {{20{ir[31]}}, ir[31:20]};
    wire [31:0] imm_s = {{20{ir[31]}}, ir[31:25], ir[11:7]};
    wire [31:0] imm_b = {{19{ir[31]}}, ir[31], ir[7], ir[30:25], ir[11:8], 1'b0};
    wire [31:0] imm_u = {ir[31:12], 12'b0};
    wire [31:0] imm_j = {{11{ir[31]}}, ir[31], ir[19:12], ir[20], ir[30:21], 1'b0};

    wire is_op = op == 7'b0110011, is_opi = op == 7'b0010011;
    wire [31:0] o2 = is_op ? b : imm_i;
    wire [4:0] sh = o2[4:0];
    wire lt = $signed(a) < $signed(o2), ltu = a < o2;
    reg [31:0] alu;
    always @* case (f3)
        3'd0: alu = (is_op && ir[30]) ? a - o2 : a + o2;
        3'd1: alu = a << sh;
        3'd2: alu = {31'b0, lt};
        3'd3: alu = {31'b0, ltu};
        3'd4: alu = a ^ o2;
        3'd5: alu = ir[30] ? $unsigned($signed(a) >>> sh) : a >> sh;
        3'd6: alu = a | o2;
        default: alu = a & o2;
    endcase
    // A multiplication keeps the processor in EXEC until its result is there.
    wire is_mul, mul_done; wire [31:0] mul_v;
    generate if (ZMMUL) begin : zmmul
        assign is_mul = is_op && ir[31:25] == 7'b0000001 && !f3[2];
        mul_steps mul (.clk(clk), .run(state == EXEC && is_mul), .kind(f3[1:0]), .a(a), .b(b), .done(mul_done), .v(mul_v));
    end else begin : no_zmmul
        assign is_mul = 0, mul_done = 0, mul_v = 0;
    end endgenerate
    wire waits = is_mul && !mul_done;

    wire blt = $signed(a) < $signed(b), bltu = a < b;
    reg take;
    always @* case (f3)
        3'd0: take = a == b;
        3'd1: take = a != b;
        3'd4: take = blt;
        3'd5: take = !blt;
        3'd6: take = bltu;
        3'd7: take = !bltu;
        default: take = 0;
    endcase

    // Next instruction; during a fetch, the word after the one of a pc on an upper half.
    wire [31:0] pcn = pc + (state == EXEC && !short ? 32'd4 : 32'd2);
    wire have = pc[1] && half_ok;
    wire [15:0] code = pc[1] ? half : mem_rdata[15:0];
    wire long = code[1:0] == 2'b11;
    wire [31:0] expanded;
    rvc_expand #(.ZCB(ZCB), .ZMMUL(ZMMUL)) rvc (.c(code), .i(expanded));
    wire [31:0] la = a + imm_i, sa = a + imm_s;
    reg [1:0] lo = 0;                    // two low bits of the address of a load
    wire [31:0] sv = mem_rdata >> {lo, 3'b000};
    reg [31:0] lv;
    always @* case (f3)
        3'd0: lv = {{24{sv[7]}}, sv[7:0]};
        3'd1: lv = {{16{sv[15]}}, sv[15:0]};
        3'd4: lv = {24'b0, sv[7:0]};
        3'd5: lv = {16'b0, sv[15:0]};
        default: lv = sv;
    endcase

    // A code of Zcmp is done as a row of instructions in `ir`, the pc standing on the code until the last of them.
    reg more = 0;                        // the instruction in ir is one of such a row and not its last
    reg [4:0] step = 0;                  // which of the row comes after it
    reg [15:0] cmc = 0;                  // the code
    wire cm_hit, cm_last; wire [31:0] cm_i;
    generate if (ZCMP) begin : zcmp
        zcmp_steps steps (.f(code), .hit(cm_hit), .c(cmc), .step(step), .i(cm_i), .last(cm_last));
    end else begin : no_zcmp
        assign cm_hit = 0, cm_last = 1, cm_i = 0;
    end endgenerate
    task next_step; begin ir <= cm_i; step <= step + 1'b1; more <= !cm_last; state <= EXEC; end endtask

    reg wr; reg [31:0] wv;               // write of register rd
    always @(posedge clk) if (wr && rd != 0) x[rd] <= wv;

    always @* begin
        wr = 0; wv = alu;
        if (state == EXEC) case (op)
            7'b0110111: begin wr = 1; wv = imm_u; end                 // LUI
            7'b0010111: begin wr = 1; wv = pc + imm_u; end            // AUIPC
            7'b1101111, 7'b1100111: begin wr = 1; wv = pcn; end       // JAL, JALR
            7'b0110011, 7'b0010011: begin wr = !waits; wv = is_mul ? mul_v : alu; end       // arithmetic and logic
            default: ;
        endcase
        if (state == MEM && mem_ready && mem_wstrb == 0) begin wr = 1; wv = lv; end
    end

    always @(posedge clk) begin
        if (!resetn) begin
            state <= FETCH; pc <= RESET_PC; mem_valid <= 0; mem_wstrb <= 0; trap <= 0; mem_instr <= 0;
            half_ok <= 0; more <= 0;
        end else case (state)
            FETCH: begin
                if (!have || long) begin
                    mem_valid <= 1; mem_instr <= 1; mem_addr <= {have ? pcn[31:2] : pc[31:2], 2'b00}; mem_wstrb <= 0;
                end
                if (mem_valid && mem_ready) begin
                    mem_valid <= 0; mem_instr <= 0; half <= mem_rdata[31:16]; half_ok <= 1;
                end
                // After a jump to an upper half, the first word only fills `half`.
                if (have && !long || mem_valid && mem_ready && (have || !pc[1])) begin
                    ir <= long ? {pc[1] ? mem_rdata[15:0] : mem_rdata[31:16], code} : expanded;
                    short <= !long; state <= EXEC;
                    // A code of Zcmp: first a NOP, so that the row is made of registers only and the way from the memory to ir stays short.
                    if (!long && cm_hit) begin ir <= 32'h00000013; more <= 1; step <= 0; cmc <= code; end
                end
            end
            EXEC: begin
                state <= FETCH; pc <= pcn;
                case (op)
                    7'b0110111, 7'b0010111, 7'b0110011, 7'b0010011: ;
                    7'b1101111: begin pc <= pc + imm_j; half_ok <= 0; end
                    7'b1100111: begin pc <= {la[31:1], 1'b0}; half_ok <= 0; end
                    7'b1100011: if (take) begin pc <= pc + imm_b; half_ok <= 0; end
                    7'b0000011: begin                                 // load
                        mem_valid <= 1; mem_addr <= {la[31:2], 2'b00}; mem_wstrb <= 0; lo <= la[1:0];
                        state <= MEM;
                    end
                    7'b0100011: begin                                 // store
                        mem_valid <= 1; mem_addr <= {sa[31:2], 2'b00};
                        mem_wdata <= b << {sa[1:0], 3'b000};
                        mem_wstrb <= (f3 == 0 ? 4'b0001 : f3 == 1 ? 4'b0011 : 4'b1111) << sa[1:0];
                        state <= MEM;
                    end
                    7'b0001111: ;                                     // FENCE: no effect
                    default: begin trap <= 1; state <= HALT; end
                endcase
                if (more) begin
                    pc <= pc;
                    if (op != 7'b0000011 && op != 7'b0100011) next_step;   // after a load or a store: when it is done
                end
                if (waits) begin state <= EXEC; pc <= pc; end
            end
            MEM: if (mem_ready) begin
                mem_valid <= 0; mem_wstrb <= 0; state <= FETCH;
                if (more) next_step;
            end
            default: ;
        endcase
    end
endmodule
