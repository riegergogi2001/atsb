// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The Midas DL8 (LFE5U-25F): the gateware of the SD8 at the balls of this board (main_board.lpf.txt, dl8.lpf.txt). The main board is that of the SD8 revision B, the converters are not:
// one ADC of 8 channels, and stereo converters at the outputs, on four lines with clocks of their own (../../audio/stereo_out.v). On K1 the SD8 listens and the DL8 sends, so the image of
// the one must never go to the other.
//
// Gain and 48 V: `preamp_off` (ball D1) low lets the relays and 48 V on. It is high from the first moment, until the program has released the preamps and the first whole word of the controller
// has been latched (soen_q of top.v), and with SoundGrid again while the OUT switch is on 17-24. The level was read from the original image. Nobody has measured it on a DL8. A word is latched only if it has exactly
// CHAIN bits: 72 is taken over from the SD8. If a DL8 has another length, gain and 48 V stay off.
// `preamp_latch` (ball D2) rests high, as in the original: it goes low when a word for the preamps begins, and its rise behind the last bit is the latch pulse. Revision A has another one, low at
// rest with a short high pulse behind the word (`ada_slat`).
// `held_low` (ball T1) is low for good, as in the original. What it switches is not known.
// That the PLL gives 512 x Fs back for our word clock is taken over from revision A of the SD8: in the original of this board it runs at 1024 x Fs, and what its controller sets with our image
// nobody has seen. The page of the box shows the rate: 48000 Hz at 48 kHz, or the outputs stay silent.
// The original drives the four clocks of 256 x Fs from one flip-flop, so its image does not tell the master clock from the bit clock of the ADC. At 44.1 and 48 kHz they are the same
// signal, above that not (adda.v): the box offers only the lower two rates (dl8.mk.txt).
module board #(parameter CHAIN = 72)(
    input clk16,
    output a_clk, output a_txen, output [1:0] a_txd, input a_dv, input a_err, input [1:0] a_rxd,
    output b_clk, output b_txen, output [1:0] b_txd, input b_dv, input b_err, input [1:0] b_rxd,
    output phy_rst_n, output mdc, inout mdio,
    input spi_clk, input spi_mosi, inout spi_miso, input sel_registers_n, input sel_peripherals_n,
    output pll_word, output pll_cs_n, output pll_sck, output pll_din, input pll_out,
    input adc_d, output adc_frame, output [3:0] bit_clock,
    output [3:0] dac_d, output dac_frame, output dac_bit_clock,                          // which outputs a line has: STEREO_ORDER, ../../lineup/dl8.h
    output adc_cs_n, output dac_cs_n, output converter_rst_n, output control_sck, output control_sdo,
    output preamp_latch, output preamp_off, output held_low);

    wire bc;
    assign bit_clock = {4{bc}};
    assign held_low = 1'b0;
    top #(.CHAIN(CHAIN)) unit (.fpgaclk(clk16),
        .phy0_rclk(a_clk), .phy0_txen(a_txen), .phy0_txd(a_txd), .phy0_dv(a_dv), .phy0_err(a_err), .phy0_rxd(a_rxd),
        .phy1_rclk(b_clk), .phy1_txen(b_txen), .phy1_txd(b_txd), .phy1_dv(b_dv), .phy1_err(b_err), .phy1_rxd(b_rxd),
        .n_phyrst(phy_rst_n), .phymdc(mdc), .phymdio(mdio),
        .spi_clk(spi_clk), .sel0_n(sel_registers_n), .sel1_n(sel_peripherals_n), .spi_mosi(spi_mosi), .spi_miso(spi_miso), .u1tx(1'b1), .u1rx(1'b1),
        .pll_in(pll_word), .pll_cs_n(pll_cs_n), .pll_din(pll_din), .pll_sck(pll_sck), .pll_out(pll_out),
        .mclk(), .bclk(bc), .fsync(adc_frame), .adc_d0(adc_d), .adc_d1(1'b0), .dac_d0(),
        .st_mclk(), .st_bclk(dac_bit_clock), .st_lrck(dac_frame), .st_d(dac_d),
        .ada_sclk(control_sck), .ada_sdout(control_sdo), .ada_slat(), .ada_word_n(preamp_latch), .ada_soen_n(preamp_off), .cs_ad_n(adc_cs_n), .cs_da_n(dac_cs_n), .adda_rst_n(converter_rst_n));
endmodule
