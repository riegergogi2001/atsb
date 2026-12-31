// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// What stands around the gateware in a DL32, for tb_top.v, which includes this inside its module in place of what it has for an SD16: four ADC lines, both kinds of
// output board, and a controller that sets converters and preamps up over lines of its own (boxes/midas-dl32/docs). It exists in this box alone. Its board: boxes/shared/bench/dl32_lines.v
//   dac.txt   as for an SD16, with 16 outputs, from the lines to stereo converters
//   tdm.txt   the same from the two lines of 8 channels: time, `double` speed, 16 outputs
// The names inside `dut` have `unit.` in front: the module `top` is one level deeper than in the bench of an SD16.
    wire mclk, bclk, fsync, adc_rst_n, dac_mclk, dac_bclk, dac_fsync, dac_rst_n, st_mclk, st_bclk, st_lrck; wire [1:0] dac_d; wire [3:0] sd; wire [7:0] st_d;
    reg mclk_b = 0, bclk_b = 0, fs_b = 0, dmclk_b = 0, dbclk_b = 0, dfs_b = 0; reg [1:0] dac_b = 0; reg [3:0] adc_b = 0; reg [7:0] st_b = 0;
    always @(mclk) mclk_b <= #7 mclk;
    always @(bclk) bclk_b <= #7 bclk;
    always @(fsync) fs_b <= #8 fsync;
    always @(dac_mclk) dmclk_b <= #7 dac_mclk;
    always @(dac_bclk) dbclk_b <= #7 dac_bclk;
    always @(dac_fsync) dfs_b <= #8 dac_fsync;
    always @(dac_d) dac_b <= #8 dac_d;
    always @(st_d) st_b <= #8 st_d;
    always @(sd) adc_b <= #6 sd;
    // No SET: the ADC must find its speed by itself, from MCLK and the frame clock
    adc_model #(.FIRST(0), .ID(5), .BACKWARDS(1)) a0 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd[0]));
    adc_model #(.FIRST(8), .ID(5), .BACKWARDS(1)) a1 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd[1]));
    adc_model #(.FIRST(16), .ID(5), .BACKWARDS(1)) a2 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd[2]));
    adc_model #(.FIRST(24), .ID(5), .BACKWARDS(1)) a3 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd[3]));
    wire [191:0] low_half, high_half; wire strobe, strobe9, strobe_tdm; wire [383:0] played;
    dac_model #(.SET(1)) da (.rst_n(dac_rst_n), .cs_n(1'b1), .cclk(1'b0), .cdin(1'b0), .mclk(dmclk_b), .sclk(dbclk_b), .fs(dfs_b), .sdin(dac_b[0]), .dout(low_half), .strobe(strobe_tdm));
    dac_model #(.SET(1)) da9 (.rst_n(dac_rst_n), .cs_n(1'b1), .cclk(1'b0), .cdin(1'b0), .mclk(dmclk_b), .sclk(dbclk_b), .fs(dfs_b), .sdin(dac_b[1]), .dout(high_half), .strobe(strobe9));
    reg st_bclk_b = 0, st_lrck_b = 0; always @(st_bclk) st_bclk_b <= #7 st_bclk; always @(st_lrck) st_lrck_b <= #8 st_lrck;
    stereo_dac_model #(.LINES(8)) ds (.bclk(st_bclk_b), .lrck(st_lrck_b), .d(st_b), .played(played), .strobe(strobe));
    localparam OUTPUTS = 16;
    reg unmuted = 0;                     // the outputs, by the controller
    integer errs = 0;
    always @(posedge clk16) begin
        if (unmuted && dut.unit.run) errs = errs + a0.errors + a1.errors + a2.errors + a3.errors + da.errors + da9.errors;
        a0.errors = 0; a1.errors = 0; a2.errors = 0; a3.errors = 0; da.errors = 0; da9.errors = 0;
    end
    integer ftdm, tq; initial ftdm = $fopen("tdm.txt", "w");
    always @(strobe9) begin
        $fwrite(ftdm, "%0d %b", $time, dut.unit.clkctl[2]);
        for (tq = 0; tq < 16; tq = tq + 1) $fwrite(ftdm, " %0d", {high_half, low_half} >> 24 * tq & 24'hFFFFFF);
        $fwrite(ftdm, "\n");
    end
    // This FPGA has no line to the preamps: nothing of what follows ever moves.
    wire ada_soen_n = 1'b1; wire [143:0] relays = 0; integer nslat = 0, non = 0;

    // The controller. It wants its number in register 0x10, and the PLL hears it while 0x0B holds 2, and only then. With FPGA_SETS_PLL it hears the FPGA alone:
    // clock_chip_model.v ends the run at any other write.
    integer pll_n = 0; reg [23:0] pll_bits = 0;
    always @(posedge pll_sck) if (!pll_cs_n) begin pll_n = pll_n + 1; pll_bits = {pll_bits[22:0], pll_din}; end
    reg [31:0] seen;
    task box_boot; begin
        mcu_rd(32'h10, seen); if (seen !== 32'h80010002) begin $display("ERROR: the controller finds version %h", seen); $finish; end
        mcu_spi(0, 24, 24'hFFFFFF); mcu_spi(1, 24, 24'hFFFFFF);
`ifndef FPGA_SETS_PLL
        if (pll_n != 0) begin $display("ERROR: the PLL hears what is not for it"); $finish; end
`endif
        if (adc_rst_n !== 0 || dac_rst_n !== 0) begin $display("ERROR: converters not in reset at the start"); $finish; end
    end endtask
    task mcu_converters; begin
        pll_n = 0; mcu_spi(2, 24, 24'h9E0181);
`ifndef FPGA_SETS_PLL
        if (pll_n != 24 || pll_bits != 24'h9E0181) begin $display("ERROR: PLL got %0d bits, %h", pll_n, pll_bits); $finish; end
`endif
        if (adc_rst_n !== 1 || dac_rst_n !== 1) begin $display("ERROR: resets %b %b", adc_rst_n, dac_rst_n); $finish; end
    end endtask
    // A message is good if type, length and check are: else the real controller drops it without a word.
    function [15:0] fold(input [31:0] w); fold = w[31:16] ^ w[15:0]; endfunction
    reg [31:0] mail [0:14]; reg [255:0] mail_all; integer mi; reg [15:0] mc;
    task take_mail; begin                // into `mail_all`, input 1 first
        for (mi = 0; mi < 15; mi = mi + 1) begin mcu_rd(32'h42000 + mi, seen); mail[mi] = seen; end
        mc = fold(mail[1]); for (mi = 2; mi < 15; mi = mi + 1) mc = mc - fold(mail[mi]);
        if (mail[0] !== {~mc, 16'h0F01} || (mail[10] | mail[11] | mail[12] | mail[13] | mail[14]) != 0) begin $display("ERROR: a message that the controller drops: %h", mail[0]); $finish; end
        for (mi = 2; mi < 10; mi = mi + 1) mail_all = {mail_all[223:0], mail[mi]};
    end endtask
