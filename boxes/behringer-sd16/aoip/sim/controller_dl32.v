// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The original controller of a DL32 beside the gateware, for tb_top.v, which includes this inside its module in place of what it has for the controller of an SD16. Made from the notes of
// Julian Ruppel (boxes/midas-dl32/docs), a hundred to a thousand times faster than the real one where the bus allows it:
//  - it stops when register 0x10 is not what it wants; the PLL gets its settings while 0x0B holds 2, or with FPGA_SETS_PLL nothing of them;
//  - it drives the preamps itself: one message of type 1 at a time out of the mailbox, only while bit 2 of register 0x0F is 0, and thrown away unless type, length and check are right. Gain
//    steps above 19 count as 19. 48 V goes off at once and on one input after the other;
//  - it mutes the outputs while bit 31 of 0x0F is 0 or bit 0 is 1, and lets them go some time after both are right.
// Bits 15:14 of 0x0E, the OUT switch of an SD16, are 2 here: nobody has said what they are on a DL32, and the firmware must not care.
//   preamps.txt  at each change: time in ns, inputs with 48 V (bit 0 input 1), 32 gain steps, input 1 first
//   mute.txt     time in ns, outputs muted
//   preamp.txt   what the start and, with +restart or +two, the rest of the run has shown
    localparam [31:0] DL32_VERSION = 32'h80010002, DL32_0E = 32'h9A048000;
    reg [31:0] p48 = 0, want48 = 0, value = 0; reg [6:0] step [0:31]; reg [31:0] mail [0:14];
    integer taken = 0, dropped_mail = 0, early48 = 0, fq, fu, good_for = 0, on_wait = 0, i, seen_pll = 0; reg [47:0] pll_bits = 0;
    reg allowed = 0;                     // the firmware has released the preamps
    initial begin fq = $fopen("preamps.txt", "w"); fu = $fopen("mute.txt", "w"); for (i = 0; i < 32; i = i + 1) step[i] = 0; end
    always @(posedge pll_sck) if (!pll_cs_n) begin pll_bits = {pll_bits[46:0], pll_din}; seen_pll = seen_pll + 1; end
    always @(posedge clk16) begin if (dut.unit.pre_ok) allowed <= 1; if (p48 != 0 && !allowed) early48 = early48 + 1; end

    task read_value(input [31:0] a);     // into `value`: taken at the rising edges 2 to 33 of the data frame
        integer n;
        begin
            sel0_n = 0; #400 shift_out(33, {2'b11, a[30:0]}); #200 sel0_n = 1; #400;
            sel0_n = 0; #400;
            for (n = 0; n < 33; n = n + 1) begin mosi = 0; #190 sck = 1; if (n > 0) value = {value[30:0], miso}; #190 sck = 0; end
            #200 sel0_n = 1; #400;
        end
    endtask
    task boot;
        begin
            read_value(32'h10);
            if (value !== DL32_VERSION) begin $display("CONTROLLER: wrong FPGA version %h", value); $finish; end
            write_reg(32'h0E, 0);
            peripheral(0, 24, 24'hFFFFFF); peripheral(2, 48, 48'h9E0181A5C30F);
`ifndef FPGA_SETS_PLL                    // else clock_chip_model.v ends the run at any write that is not the FPGA's
            if (seen_pll != 48 || pll_bits != 48'h9E0181A5C30F) begin $display("CONTROLLER: the PLL got %0d bits, %h", seen_pll, pll_bits); $finish; end
`endif
            if (adc_rst_n !== 0 || dac_rst_n !== 0) begin $display("CONTROLLER: a converter is not in reset at the start"); $finish; end
            write_reg(32'h0E, DL32_0E & ~32'h08000000); #1000 if (adc_rst_n !== 1 || dac_rst_n !== 0) begin $display("CONTROLLER: bit 28 is not the reset of the inputs"); $finish; end
            write_reg(32'h0E, DL32_0E); #1000 if (adc_rst_n !== 1 || dac_rst_n !== 1) begin $display("CONTROLLER: bit 27 is not the reset of the outputs"); $finish; end
            read_value(32'h20098); if (value !== 0) begin $display("CONTROLLER: a rate in the register of AES50"); $finish; end
        end
    endtask
    function [15:0] fold(input [31:0] w); fold = w[31:16] ^ w[15:0]; endfunction
    task note; begin $fwrite(fq, "%0d %h", $time, p48); for (i = 0; i < 32; i = i + 1) $fwrite(fq, " %0d", step[i]); $fwrite(fq, "\n"); end endtask
    // One look at the status, at the mailbox, and at what is still to be done.
    task look;
        reg [15:0] c; reg changed;
        begin
            #45000 read_value(32'h0F);
            if (!value[31] || value[0]) begin good_for = 0; if (!muted) begin muted = 1; $fwrite(fu, "%0d 1\n", $time); end end
            else if (muted) begin good_for = good_for + 1; if (good_for == 6) begin muted = 0; $fwrite(fu, "%0d 0\n", $time); end end
            changed = 0;
            if (!value[2]) begin
                read_value(32'h43002);
                if (value[0]) begin
                    for (i = 0; i < 15; i = i + 1) begin read_value(32'h42000 + i); mail[i] = value; end
                    write_reg(32'h43002, 32'h1);
                    c = fold(mail[1]); for (i = 2; i < 15; i = i + 1) c = c - fold(mail[i]);
                    if (mail[0][7:0] != 1 || mail[0][15:8] != 15 || mail[0][31:16] != ~c) dropped_mail = dropped_mail + 1;
                    else begin
                        taken = taken + 1; changed = 1;
`ifdef SYSTEM
                        $fwrite(fm, "%0d", $time); for (i = 0; i < 15; i = i + 1) $fwrite(fm, " %h", mail[i]); $fwrite(fm, "\n");
`endif
                        for (i = 0; i < 32; i = i + 1) begin
                            step[i] = (mail[2 + i / 4] >> 8 * (i % 4)) & 7'h7F; if (step[i] > 19) step[i] = 19;
                            want48[i] = mail[2 + i / 4] >> (8 * (i % 4) + 7);
                        end
                        p48 = p48 & want48;
                    end
                end
            end
            if (on_wait != 0) on_wait = on_wait - 1;
            else if (want48 & ~p48) begin p48 = p48 | (want48 & ~p48) & (~(want48 & ~p48) + 1); on_wait = 1; changed = 1; end      // the lowest one that waits
            if (changed) note;
        end
    endtask

`ifdef SYSTEM
    initial begin
        fm = $fopen("mail.txt", "w"); fc = $fopen("console.txt", "w"); ft = $fopen("turns.txt", "w"); fa = $fopen("aud.txt", "w");
        #20000 boot;
        while (!over) look;
        fe = $fopen("end.txt", "w");         // as in tb_top.v: `driven` is that a message has been taken, `early` 48 V without a release
        $fwrite(fe, "%0d %b %0d %0d %0d\n", `RAM_END - low, taken != 0, early48, dropped + dropped_mail, $rtoi(stale));
        $finish;
    end
`else
    initial begin
        #20000 boot;
        $fwrite(fr, "boot\n");
        if ($test$plusargs("rates")) begin while (!over) look; #1000000 $finish; end
        // The program has a message in the mailbox: of zeros, so not one that counts.
        if ($test$plusargs("restart")) begin
            #1200000;
            $fwrite(fr, "%b %b\n", dut.unit.pre_ok, dut.unit.mb_full);
            force dut.unit.cr = 0; #10000 $fwrite(fr, "%b %b\n", dut.unit.pre_ok, dut.unit.mb_full);
            release dut.unit.cr; #1200000 look;
            $fwrite(fr, "%b %b %0d %0d %0d\n", dut.unit.pre_ok, dut.unit.mb_full, taken, dropped_mail, early48);
            $finish;
        end
        while (!over) look;                  // with +two the mailbox is looked at only once port B has its link
        $fwrite(fr, "%0d %0d %h\n", taken, dropped_mail, p48);
        #400000;
        if (two) begin
            $fwrite(fr, "0F %b", dut.unit.mb.status[2]);
            force link = 2'b00; #600000 $fwrite(fr, " %b\n", dut.unit.mb.status[2]);
            @(posedge clk16); force dut.unit.cpu.rxphase = 4'b1001; #100 release dut.unit.cpu.rxphase; k = {dut.unit.cpu.mdns_b, dut.unit.cpu.rx_port};
            force dut.unit.cr = 0; #300 $fwrite(fr, "restart %b %b %b\n", k[1:0], {dut.unit.cpu.mdns_b, dut.unit.cpu.rx_port}, dut.unit.cpu.rxphase);
        end
        $finish;
    end
`endif
