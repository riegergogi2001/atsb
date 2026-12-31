// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Main board of the SD8 and SD16 revision B (LFE5U-25F): the gateware of revision A, module top, at the balls of this board (main_board.lpf.txt, sd_rev_b.lpf.txt).
//
// Gain and 48 V: `preamp_off` (ball D1) low lets the relays and 48 V on. It is high from the first moment, until the program has released the preamps and the first whole word of the controller
// has been latched (soen_q of top.v), and with SoundGrid again while the OUT switch is on 17-24. The level was read from the original image. The owner of an SD8 had gain and 48 V with it low, in a build of their own (public issue 6
// of ATSB). That was not measured with this build, and on no SD16.
// `preamp_latch` (ball E1) rests high, as in the original: it goes low when a word for the preamps begins, and its rise behind the last bit is the latch pulse. Revision A has another one, low at
// rest with a short high pulse behind the word (`ada_slat`).
// That the PLL gives 512 x Fs back for our word clock is taken over from revision A: in the original of this board it runs at 1024 x Fs. A build of these files played at 48 kHz on a real SD8, both
// ways (issue 6), so it fits there. The page of the box shows the rate: 48000 Hz at 48 kHz, or that there is no clock.
// Two frame clocks and three bit clocks: the original drives all three from one flip-flop, a clock of 256 x Fs, and the two from another one, so its image does not tell which
// one is the master clock. At 44.1 and 48 kHz master and bit clock are the same signal. At 88.2 and 96 kHz the master clock is half as fast (adda.v), and
// a wrong ball would get the wrong one: the box offers only the lower two rates (sd_rev_b.mk.txt).
// An SD8 has 8 inputs, so K1 is likely an open line there: what it picks up would count as misread frames and move the meters of inputs 9 to 16 in LV1. The gateware of an SD8 gets a 0 instead.
// CHAIN tells the two boxes apart; nothing else here does.
module board #(parameter CHAIN = 144)(
    input clk16,
    output a_clk, output a_txen, output [1:0] a_txd, input a_dv, input a_err, input [1:0] a_rxd,
    output b_clk, output b_txen, output [1:0] b_txd, input b_dv, input b_err, input [1:0] b_rxd,
    output phy_rst_n, output mdc, inout mdio,
    input spi_clk, input spi_mosi, inout spi_miso, input sel_registers_n, input sel_peripherals_n,
    output pll_word, output pll_cs_n, output pll_sck, output pll_din, input pll_out,
    input [1:0] adc_d, output dac_d, output [1:0] frame, output [2:0] bit_clock,
    output adc_cs_n, output dac_cs_n, output converter_rst_n, output control_sck, output control_sdo,
    output preamp_latch, output preamp_off);

    wire fs, bc;
    assign frame = {2{fs}}, bit_clock = {3{bc}};
    top #(.CHAIN(CHAIN)) unit (.fpgaclk(clk16),
        .phy0_rclk(a_clk), .phy0_txen(a_txen), .phy0_txd(a_txd), .phy0_dv(a_dv), .phy0_err(a_err), .phy0_rxd(a_rxd),
        .phy1_rclk(b_clk), .phy1_txen(b_txen), .phy1_txd(b_txd), .phy1_dv(b_dv), .phy1_err(b_err), .phy1_rxd(b_rxd),
        .n_phyrst(phy_rst_n), .phymdc(mdc), .phymdio(mdio),
        .spi_clk(spi_clk), .sel0_n(sel_registers_n), .sel1_n(sel_peripherals_n), .spi_mosi(spi_mosi), .spi_miso(spi_miso), .u1tx(1'b1), .u1rx(1'b1),
        .pll_in(pll_word), .pll_cs_n(pll_cs_n), .pll_din(pll_din), .pll_sck(pll_sck), .pll_out(pll_out),
        .mclk(), .bclk(bc), .fsync(fs), .adc_d0(adc_d[0]), .adc_d1(CHAIN == 72 ? 1'b0 : adc_d[1]), .dac_d0(dac_d),
        .ada_sclk(control_sck), .ada_sdout(control_sdo), .ada_slat(), .ada_word_n(preamp_latch), .ada_soen_n(preamp_off), .cs_ad_n(adc_cs_n), .cs_da_n(dac_cs_n), .adda_rst_n(converter_rst_n));
endmodule
