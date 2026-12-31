// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The board of a DL16, both revisions (../xilinx/boards/dl16.v; DL16_B: the new one), in the benches of the whole box: tb_top.v of either firmware includes this inside its module in the place
// of `top`, and has the converters and the controller around it.
// ../xilinx/sim/dl16_tb.v tests the board as it is built.
//
// Watched all the time: random levels on the serial lines of the controller come out at once; the output board has the clocks of the input board; on the new one three lines of the bus go
// out once more, every fast clock is the same, the fifth one too, and six balls stay low.
`include "board_wrong.v"
    defparam dut.unit.RSTW = 6, dut.unit.GATE = 160000, dut.unit.DAC_IDLEW = 12;
    reg serial_in = 1, answer_card_a = 1, answer_card_b = 1;
    wire serial_card_a, serial_card_b, answer_out, ball_mclk, dac_mclk, dac_bclk, dac_fsync, dac_rst_n;
`ifdef DL16_B
    wire [2:0] copies; wire phone_mclk; wire [5:0] silent;
`endif
    board dut (.fpgaclk(1'b0),
        .phy0_rclk(rclk0), .phy0_txen(txen0), .phy0_txd(txd0), .phy0_dv(dv_a), .phy0_err(1'b0), .phy0_rxd(rxd_a),
        .phy1_rclk(rclk1), .phy1_txen(txen1), .phy1_txd(txd1), .phy1_dv(dv_b), .phy1_err(1'b0), .phy1_rxd(rxd_b),
        .n_phyrst(n_phyrst), .phymdc(mdc), .phymdio(mdio), .spi_clk(sck), .sel0_n(sel0_n), .sel1_n(sel1_n), .spi_mosi(mosi), .spi_miso(miso),
        .pll_in(pll_in), .pll_cs_n(pll_cs_n), .pll_din(pll_din), .pll_sck(pll_sck), .pll_out(pll_out),
        .mclk(ball_mclk), .bclk(bclk), .fsync(fsync), .adc_d0(adc0), .adc_d1(adc1), .adda_rst_n(adda_rst_n),
        .dac_mclk(dac_mclk), .dac_bclk(dac_bclk), .dac_fsync(dac_fsync), .dac_rst_n(dac_rst_n),
`ifndef OUTPUTS_OFF
        .dac_d0(dac_d0),
`endif
        .serial_in(serial_in), .serial_card_a(serial_card_a), .serial_card_b(serial_card_b), .answer_card_a(answer_card_a), .answer_card_b(answer_card_b), .answer_out(answer_out),
`ifdef DL16_B
        .spi_clk_copy(copies[2]), .sel0_n_copy(copies[1]), .sel1_n_copy(copies[0]), .phone_mclk(phone_mclk), .silent(silent),
`else
        .smi_off(1'b0),
`endif
        .ada_sclk(ada_sclk), .ada_sdout(ada_sdout), .ada_slat(ada_slat), .ada_soen_n(ada_soen_n), .cs_ad_n(cs_ad_n), .cs_da_n(cs_da_n),
        .sim_clk100(clk100), .sim_clk16(clk16), .sim_dbg(dbg), .sim_drck(drck), .sim_shift(shift), .sim_tdo(tdo));

    always #8700 begin
        {serial_in, answer_card_a, answer_card_b} = $random;
        #1 if (serial_card_a !== serial_in || serial_card_b !== serial_in || answer_out !== (answer_card_a & answer_card_b)) board_wrong("a serial line is not passed on");
    end
    always @(ball_mclk or bclk or fsync or dac_mclk or dac_bclk or dac_fsync) #0.1
        if ({dac_mclk, dac_bclk, dac_fsync} !== {ball_mclk, bclk, fsync}) board_wrong("the clocks of the two converter boards differ");
`ifdef DL16_B
`ifdef LOCKS_OPEN
    // Every ball with a fast clock has the bit clock, which is the master clock only up to 48 kHz. These tests go higher, so the converters take the master clock from inside.
    assign mclk = dut.unit.mclk;
`else
    assign mclk = ball_mclk;
`endif
    always @(ball_mclk or bclk or phone_mclk) #0.1 if ({ball_mclk, phone_mclk} !== {2{bclk}}) board_wrong("the five fast clocks differ");
    always @(sck or sel0_n or sel1_n or copies) #0.2 if (copies !== {sck, sel0_n, sel1_n}) board_wrong("the bus of the controller is not passed on");
    initial begin #0.001; forever begin if (silent !== 6'd0) board_wrong("a ball that must stay low"); @(silent); end end
`else
    assign mclk = ball_mclk;
`endif
