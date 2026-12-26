// Copyright (c) 2026 S32 AoIP port contributors
// Values that another clock changes now and then, brought to `clk` whole: taken over when two looks in a row agree, so never half old and half new. Good for counters and states that stand
// still for some cycles between two changes. All of `d` is one value: what changes all the time does not belong here.
module s32_whole #(parameter W = 32)(input clk, input [W-1:0] d, output reg [W-1:0] q = 0);
    (* async_reg = "true" *) reg [W-1:0] a = 0;
    reg [W-1:0] b = 0;
    always @(posedge clk) begin
        a <= d; b <= a;
        if (a == b) q <= b;
    end
endmodule
