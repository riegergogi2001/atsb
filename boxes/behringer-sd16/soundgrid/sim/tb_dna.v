// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
`timescale 1ns/1ps
// Bench of the Device DNA reader (rtl/dna.v): the value of the model must be read back as it is, and `done` must never
// rise when the DNA is absent. Prints OK or WRONG.
module tb_dna;
    reg clk = 0; always #31.25 clk = ~clk;
    wire [56:0] d1, d2; wire ok1, ok2;
    dna_read #(.SIM_DNA(57'h1c0ffee12345678)) a (.clk(clk), .dna(d1), .done(ok1));
    dna_read #(.SIM_DNA(57'h1c0ffee12345678), .SIM_ABSENT(1)) b (.clk(clk), .dna(d2), .done(ok2));
    initial begin
        #200000;                         // 200 us: the read takes about 60
        if (ok1 && d1 == 57'h1c0ffee12345678 && !ok2) $display("OK");
        else $display("WRONG: done %b, read %h, absent done %b", ok1, d1, ok2);
        $finish;
    end
endmodule
