// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the processor alone, for the comparison with an independent model (tests/cpu/test_model.py): the memory map is that of the
// machine "virt" of QEMU, so that one program runs on both without a change.
//   0x80000000  1 MB of memory, program and data: prog.hex of the current folder, one word a line
//   0x10000000  a byte written here is an output byte: a line of out.txt
//   0x00100000  a write ends the run
// Transactions take two cycles, as in soc.v. A processor that stops writes "trap" and its pc into out.txt.
module tb_cpu_model;
    parameter ZCB = 0, ZCMP = 0, ZMMUL = 0;
    reg clk = 0; always #31.25 clk = ~clk;
    reg resetn = 0;
    wire trap, mem_valid, mem_instr;
    wire [31:0] mem_addr, mem_wdata; wire [3:0] mem_wstrb;
    reg [31:0] mem_rdata = 0; reg ready = 0;
    rv32i #(.RESET_PC(32'h80000000), .ZCB(ZCB), .ZCMP(ZCMP), .ZMMUL(ZMMUL)) cpu (
        .clk(clk), .resetn(resetn), .trap(trap), .mem_valid(mem_valid), .mem_instr(mem_instr),
        .mem_addr(mem_addr), .mem_wdata(mem_wdata), .mem_wstrb(mem_wstrb), .mem_rdata(mem_rdata), .mem_ready(ready));

    reg [31:0] mem [0:262143];
    wire [17:0] a = mem_addr[19:2];
    wire first = mem_valid && !ready, in_mem = mem_addr[31:20] == 12'h800;
    integer f, k;
    initial begin
        for (k = 0; k < 262144; k = k + 1) mem[k] = 0;
        $readmemh("prog.hex", mem);
        f = $fopen("out.txt", "w");
        #500 resetn = 1;
        #4000000000 $fwrite(f, "time out\n"); $finish;
    end
    always @(posedge clk) begin
        ready <= first;
        mem_rdata <= mem[a];
        if (first && in_mem) for (k = 0; k < 4; k = k + 1) if (mem_wstrb[k]) mem[a][8 * k +: 8] <= mem_wdata[8 * k +: 8];
        if (first && mem_wstrb[0] && mem_addr == 32'h10000000) $fwrite(f, "%02x\n", mem_wdata[7:0]);
        if (first && mem_wstrb != 0 && mem_addr == 32'h00100000) $finish;
        if (trap) begin $fwrite(f, "trap %h\n", cpu.pc); $finish; end
    end
endmodule
