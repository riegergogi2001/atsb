// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Reads the whole program memory (rtl/cpu/prog_rom.v), forwards and in an order that jumps between its parts, and writes what
// comes out: rom.txt, a line per word, 9 digits like the files it was filled from. tests/sim/prog_rom.py compares.
module tb_prog_rom;
    reg clk = 0; always #31.25 clk = ~clk;
    reg [12:0] a = 0;
    wire [31:0] q; wire [3:0] page;
    prog_rom dut (.clk(clk), .a(a), .q(q), .page(page));
    integer i, f, wrong = 0;
    reg [35:0] seen [0:7167];
    // As the processor may do it: the next address is there already when the word of the last one is taken.
    initial begin
        f = $fopen("rom.txt", "w");
        @(posedge clk);
        for (i = 0; i < 7168; i = i + 1) begin
            #1 a = i + 1; #20 seen[i] = {page, q}; $fwrite(f, "%09x\n", seen[i]); @(posedge clk);
        end
        #1 a = 0; @(posedge clk);
        for (i = 0; i < 7168; i = i + 1) begin           // 2,053 has no factor in common with 7,168
            #1 a = ((i + 1) * 2053) % 7168; #20 if ({page, q} !== seen[(i * 2053) % 7168]) wrong = wrong + 1;
            @(posedge clk);
        end
        $fwrite(f, "%0d\n", wrong); $fclose(f); $finish;
    end
endmodule
