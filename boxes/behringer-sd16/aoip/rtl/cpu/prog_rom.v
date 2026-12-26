// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Program memory: 9,728 words of 32 bits, and beside each word 4 bits that hold the web page. As ../../../soundgrid/rtl/cpu/prog_rom.v,
// which explains why the ninth bits of the block RAMs are used and why every part is a module of its own, but larger: here the program
// has the block RAMs that the smaller audio buffers leave free.
//
// Four memories of 2,048 words, 4 block RAMs each, one of 1,024 words with 2 and one of 512 words with 1: 19 block RAMs, 38,912 bytes
// of program and 4,864 bytes of page. The last one is the block that the frame to send had until it moved into the RAM of the
// processor (soc.v). A whole fifth memory would need 34 of the 32 block RAMs of the FPGA together with the ring of outputs 9 to 12
// (audio/audio.v).
module rom_part #(parameter FILE = "fw.hex", parameter AW = 11)(input clk, input [AW-1:0] a, output reg [35:0] q = 0);
    (* rom_style = "block" *) reg [35:0] mem [0:(1<<AW)-1];
    initial $readmemh(FILE, mem);
    always @(posedge clk) q <= mem[a];
endmodule

// `a`: word address. `q`, `page`: what is there, one cycle later. Above 9,727: undefined.
module prog_rom(input clk, input [13:0] a, output [31:0] q, output [3:0] page);
    wire [35:0] q0, q1, q2, q3, q4, q5;
    reg [3:0] part = 0;                  // which memory of 8 KB, and which half of the fifth
    always @(posedge clk) part <= a[13:10];
    (* keep_hierarchy = "yes" *) rom_part #(.FILE("fw.hex")) r0 (.clk(clk), .a(a[10:0]), .q(q0));
    (* keep_hierarchy = "yes" *) rom_part #(.FILE("fw1.hex")) r1 (.clk(clk), .a(a[10:0]), .q(q1));
    (* keep_hierarchy = "yes" *) rom_part #(.FILE("fw2.hex")) r2 (.clk(clk), .a(a[10:0]), .q(q2));
    (* keep_hierarchy = "yes" *) rom_part #(.FILE("fw3.hex")) r3 (.clk(clk), .a(a[10:0]), .q(q3));
    (* keep_hierarchy = "yes" *) rom_part #(.FILE("fw4.hex"), .AW(10)) r4 (.clk(clk), .a(a[9:0]), .q(q4));
    (* keep_hierarchy = "yes" *) rom_part #(.FILE("fw5.hex"), .AW(9)) r5 (.clk(clk), .a(a[8:0]), .q(q5));
    assign {page, q} = part[3] ? (part[0] ? q5 : q4) : part[2] ? (part[1] ? q3 : q2) : part[1] ? q1 : q0;
endmodule
