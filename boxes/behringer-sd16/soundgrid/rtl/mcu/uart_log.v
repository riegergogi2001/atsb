// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Listens to a serial line (8N1, 38,400 baud by default) and logs its first N bytes.
// A line that is not a serial output (floating, at 0) only gives framing errors, counted in `ferr`, and
// nothing in the log.
module uart_log #(parameter DIV = 417, parameter AW = 8)(
    input clk, input rx,
    output reg [AW:0] ptr = 0, output reg [7:0] ferr = 0,      // bytes stored, stops at 2^AW; framing errors, stops at 255
    input [AW-1:0] ra, output [7:0] rd);

    reg [7:0] mem [0:(1<<AW)-1];
    integer q;
    initial for (q = 0; q < (1<<AW); q = q + 1) mem[q] = 0;
    assign rd = mem[ra];

    reg [2:0] s = 3'b111;
    always @(posedge clk) s <= {s[1:0], rx};
    wire r = s[2];

    reg [9:0] t = 0;
    reg [3:0] n = 0;            // 0: idle; 1: start bit; 2 to 9: data; 10: stop
    reg [7:0] sh = 0;
    reg idle = 0;               // the line has gone back to 1 since the last byte
    reg we = 0;
    always @(posedge clk) begin
        we <= 0;
        if (n == 0) begin
            if (r) idle <= 1;
            else if (idle) begin n <= 1; t <= DIV / 2; idle <= 0; end
        end else if (t != 0) t <= t - 1'b1;
        else begin
            t <= DIV - 1;
            if (n == 1) begin if (r) n <= 0; else n <= 2; end          // false start
            else if (n <= 9) begin sh <= {r, sh[7:1]}; n <= n + 1'b1; end
            else begin
                n <= 0;
                if (r) we <= 1; else if (ferr != 8'hFF) ferr <= ferr + 1'b1;
            end
        end
        if (we && !ptr[AW]) begin mem[ptr[AW-1:0]] <= sh; ptr <= ptr + 1'b1; end
    end
endmodule
