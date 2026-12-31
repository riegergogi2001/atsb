// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// The old DL16 board as it is built, with the program of either image running: what the pads do from the first moment, before any clock runs, and what the original
// controller finds on its bus. The numbers it is compared with are written here a second time on purpose. `make test-board`; ends with OK or with the first thing that is wrong.
// Both revisions; DL16_B: the new one, with the three copies of the controller bus, the fifth clock and the balls that are held low.
module dl16_tb;
`ifdef DL16_B
    localparam REVISION = "new";
`else
    localparam REVISION = "old";
`endif
`include "controller_bus.v"

    reg smi_off = 0;
    reg serial_in = 1, answer_a = 1, answer_b = 1;
    wire card_a, card_b, answer, dac_d;
    assign quiet = dac_d === 1'b0;
`ifdef OUTPUTS_OFF
    assign dac_d = dut.dac_d0;                       // no ball: what would be on it
`endif
`ifdef DL16_B
    wire sck_c, sel0_c, sel1_c, phone_mclk; wire [5:0] silent;
    always @(posedge clk16) must(phone_mclk === mclk && bclk === mclk, "the five fast clocks differ");
    always #97 must(silent === 6'd0, "headphones or ADAT are not low");
    always @(sck or sel0_n or sel1_n) #0.2 must({sck_c, sel0_c, sel1_c} === {sck, sel0_n, sel1_n}, "the bus of the controller is not passed on");
`endif
    phy_line pa (.mdc(mdc), .mdio(mdio));

    board dut (.fpgaclk(1'b0), .phy0_rclk(), .phy0_txen(txen0), .phy0_txd(), .phy0_dv(1'b0), .phy0_err(1'b0), .phy0_rxd(2'b00),
        .phy1_rclk(), .phy1_txen(txen1), .phy1_txd(), .phy1_dv(1'b0), .phy1_err(1'b0), .phy1_rxd(2'b00),
        .n_phyrst(phyrst), .phymdc(mdc), .phymdio(mdio),
`ifndef DL16_B
        .smi_off(smi_off),
`else
        .spi_clk_copy(sck_c), .sel0_n_copy(sel0_c), .sel1_n_copy(sel1_c), .phone_mclk(phone_mclk), .silent(silent),
`endif
        .spi_clk(sck), .sel0_n(sel0_n), .sel1_n(sel1_n), .spi_mosi(mosi), .spi_miso(miso),
        .pll_in(pll_in), .pll_cs_n(pll_cs_n), .pll_din(pll_din), .pll_sck(pll_sck), .pll_out(pll_out),
        .mclk(mclk), .bclk(bclk), .fsync(fsync), .adc_d0(1'b1), .adc_d1(1'b1), .adda_rst_n(adc_rst_n),
        .dac_mclk(dac_mclk), .dac_bclk(dac_bclk), .dac_fsync(dac_fsync),
`ifndef OUTPUTS_OFF
        .dac_d0(dac_d),
`endif
        .dac_rst_n(dac_rst_n),
        .serial_in(serial_in), .serial_card_a(card_a), .serial_card_b(card_b), .answer_card_a(answer_a), .answer_card_b(answer_b), .answer_out(answer),
        .ada_sclk(), .ada_sdout(), .ada_slat(), .ada_soen_n(), .cs_ad_n(), .cs_da_n(),
        .sim_clk100(clk100), .sim_clk16(clk16), .sim_dbg(), .sim_drck(1'b0), .sim_shift(1'b0), .sim_tdo());
    defparam dut.unit.GATE = 160000;

    // ---------------------------------------------------------------- all the time
    integer passed = 0;
    always #3331 begin
        {serial_in, answer_a, answer_b} = $random;
        #1 must(card_a === serial_in && card_b === serial_in, "the serial line to the boards is not passed on");
        must(answer === (answer_a & answer_b), "the answers of the boards are not passed on");
        passed = passed + 1;
    end

    initial begin
        before_the_clock; must(passed > 25, "serial lines at the start");
        first_reads(32'h80030002);
        resets_and_pll;
        // The management of the PHYs, and its lock.
        n = pa.edges; #200000 must(pa.edges > n + 100, "MDC stands still");
        must({dut.unit.link1, dut.unit.link0} === 2'b00, "a link that no PHY has told of");
`ifndef DL16_B
        smi_off = 1; #100 n = pa.edges; for (i = 0; i < 100; i = i + 1) #2000 must(mdc === 1'b0 && mdio === 1'b0, "MDC and MDIO do not stay low");
        must(pa.edges == n, "MDC moves"); must({dut.unit.link1, dut.unit.link0} === 2'b11, "no network without the management line"); smi_off = 0;
`endif
        // The first message of the program: 48 V off on all 16 inputs, no gain above step 1 (0 dB), nothing for inputs that the box does not have.
        first_message;
        for (i = 2; i < 6; i = i + 1) begin read_reg(32'h42000 + i); must((got & 32'hFEFEFEFE) === 32'd0, "the program asks for gain or 48 V at the start"); end
        for (i = 6; i < 15; i = i + 1) begin read_reg(32'h42000 + i); must(got === 32'd0, "something for inputs that this box does not have"); end
        // What the program asks for later reaches the controller as it was written: 48 V and a gain step of input 1.
        @(negedge clk16) force dut.unit.mb_we = 1; force dut.unit.mb_a = 4'd2; force dut.unit.mb_wd = 32'h00000085;
        @(negedge clk16) release dut.unit.mb_we; release dut.unit.mb_a; release dut.unit.mb_wd;
        read_reg(32'h42002); must(got === 32'h00000085, "gain and 48 V do not get into a message");
        goes_on;
        $display("OK DL16 board, %s revision: safe levels before the first clock, %0d changes of the serial lines passed on, version, resets and PLL as the original, no gain and no 48 V until asked for, no sound", REVISION, passed);
        $finish;
    end
endmodule

// Counts the clock of the management line, and says nothing on it.
module phy_line(input mdc, input mdio);
    integer edges = 0;
    always @(posedge mdc) edges = edges + 1;
endmodule
