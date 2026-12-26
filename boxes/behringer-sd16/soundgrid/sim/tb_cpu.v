// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
`timescale 1ns/1ps
// Bench of the processor: runs the program loaded (fw.hex of the current folder) and shows what it writes to the
// console. Stops at a line feed, or when the processor does. The line `fetches` has a 1 for each way of reaching an
// instruction that was met: after another or by a jump, on the lower or upper half of a word, 32-bit or compressed.
module tb_cpu;
    reg clk = 0; always #31.25 clk = ~clk;
    reg resetn = 0;
    wire trap; wire [127:0] dbg; wire [15:0] cc; wire [7:0] crd;
    soc dut (.clk(clk), .resetn(resetn), .trap(trap),
             .rx_avail(1'b0), .rx_len(11'd0), .rx_ts(32'd0), .rx_data(32'd0), .tx_busy(1'b0),
             .link(2'b00), .speed(6'd0), .counters(32'd0), .mcu_r0e(32'd0), .dbg(dbg),
             .con_count(cc), .con_ra(8'd0), .con_rd(crd));
    reg [7:0] met = 0; reg [31:0] next = 0;
    always @(posedge clk) if (dut.cpu.state == dut.cpu.EXEC) begin
        met[{dut.cpu.pc != next, dut.cpu.pc[1], dut.cpu.short}] <= 1;
        next <= dut.cpu.pcn;
    end
    always @(posedge clk) if (dut.con_we) begin
        $write("%c", dut.mem_wdata[7:0]);
        if (dut.mem_wdata[7:0] == 8'h0A) begin $display("fetches %b", met); $finish; end
    end
    always @(posedge clk) if (trap) begin $display("processor stopped, pc=%h ir=%h", dut.cpu.pc, dut.cpu.ir); $display("fetches %b", met); $finish; end
    initial begin #500 resetn = 1; #2000000000; $display("TIME OUT"); $finish; end
endmodule
