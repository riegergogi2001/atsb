// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Program memory: 7,168 words of 32 bits, and beside each word 4 bits that hold most of the web page.
//
// A block RAM of this FPGA has 9 bits for each byte. The program uses 8; the ninth ones, 3,584 bytes in all, are the only
// free memory of the size of a page that is left. The processor reads them 4 at a time (soc.v, 0x80040000).
// tools/firmware/bin2hex.py lays both out: 9 digits a line, that of the page first.
//
// 14 block RAMs: three memories of 2,048 words with 4 each and one of 1,024 with 2. They are modules of their own, no larger than
// that, because XST decides so: a memory of 4,096 words gets blocks of 4 bits, which have no ninth bit, and
// several equal ones in one module become logic.
module rom_part #(parameter AW = 11, parameter FILE = "fw.hex")(input clk, input [AW-1:0] a, output reg [35:0] q = 0);
    (* rom_style = "block" *) reg [35:0] mem [0:(1 << AW) - 1];
    initial $readmemh(FILE, mem);
    always @(posedge clk) q <= mem[a];
endmodule

// `a`: word address. `q`, `page`: what is there, one cycle later.
module prog_rom(input clk, input [12:0] a, output [31:0] q, output [3:0] page);
    wire [35:0] q0, q1, q2, q3;
    reg [1:0] part = 0;
    always @(posedge clk) part <= a[12:11];
    (* keep_hierarchy = "yes" *) rom_part #(.FILE("fw.hex")) r0 (.clk(clk), .a(a[10:0]), .q(q0));
    (* keep_hierarchy = "yes" *) rom_part #(.FILE("fw1.hex")) r1 (.clk(clk), .a(a[10:0]), .q(q1));
    (* keep_hierarchy = "yes" *) rom_part #(.FILE("fw2.hex")) r2 (.clk(clk), .a(a[10:0]), .q(q2));
    (* keep_hierarchy = "yes" *) rom_part #(.AW(10), .FILE("fw3.hex")) r3 (.clk(clk), .a(a[9:0]), .q(q3));
    assign {page, q} = part[1] ? (part[0] ? q3 : q2) : part[0] ? q1 : q0;
endmodule
