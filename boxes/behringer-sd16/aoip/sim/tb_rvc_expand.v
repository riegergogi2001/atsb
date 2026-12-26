// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Expands every 16-bit code that is not the low half of a 32-bit instruction: one line per code in expanded.txt, the code
// and the instruction, compared with a disassembler by tests/cpu/test_rvc_expand.py. ZCB, ZMMUL: the parameters of the expander.
module tb_rvc_expand;
    parameter ZCB = 0, ZMMUL = 0;
    reg [15:0] c;
    wire [31:0] i;
    rvc_expand #(.ZCB(ZCB), .ZMMUL(ZMMUL)) dut (.c(c), .i(i));
    integer f, k;
    initial begin
        f = $fopen("expanded.txt", "w");
        for (k = 0; k < 65536; k = k + 1) if (k % 4 != 3) begin
            c = k; #1 $fwrite(f, "%04x %08x\n", c, i);
        end
        $fclose(f); $finish;
    end
endmodule
