// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Main board of the Midas DL16: the gateware of the SD16, module top, at the balls of this board, with the settings of dl16.mk.txt. AoIP and SoundGrid use the same file, and so do both
// revisions: the old one (XC3S1400A-FT256, dl16.ucf) and the new one (LFE5U-25F, DL16_B defined, ../../lattice/boards/dl16.lpf.txt). Simulated only: no DL16 has run it.
//
// Gain and 48 V: this FPGA does not make them. The controller speaks to the input and output board over a serial line that passes through the FPGA, and the answers come back the same
// way. `serial_*` are these lines, passed on by plain logic as in the original, without a clock, so they work as soon as the FPGA is loaded and whatever else fails. So 48 V is
// as the original controller sets it: it does so when our message asks for it, and we cannot take it away from a controller that switches it on by itself. That it takes the message of the SD16
// is an assumption, no box has shown it.
//
// Old revision: the balls of the headphones, of ADAT, of the AES50 and ULTRANET sockets and five more whose function is open are not in this file: the build leaves them inputs with a pull-down.
//
// New revision: the same functions on other balls, and three things more. The original drives five balls from one flip-flop with 256 x Fs, and which of them is the master or the bit clock
// of which converter cannot be told; so all five get one signal here too, which is right up to 48 kHz only (dl16.mk.txt). Three lines of the bus of the controller leave the FPGA again on
// other balls: passed on as they are, whatever they are for. Headphones and ADAT are held low, among them the reset of the headphone converter (`silent`): the level that the original
// gives them until its controller releases them. The balls of AES50 and ULTRANET, P20, E2 and D1 are not in this file and stay inputs. OUTPUTS_OFF: the data of the output converters has no ball, and the
// outputs are silent (../../lattice/boards/dl16.mk.txt says why).
module board(
    input fpgaclk,
    output phy0_rclk, output phy0_txen, output [1:0] phy0_txd, input phy0_dv, input phy0_err, input [1:0] phy0_rxd,
    output phy1_rclk, output phy1_txen, output [1:0] phy1_txd, input phy1_dv, input phy1_err, input [1:0] phy1_rxd,
    output n_phyrst, output phymdc, inout phymdio,
`ifndef DL16_B
    input smi_off,
`endif
    input spi_clk, input sel0_n, input sel1_n, input spi_mosi, inout spi_miso,
    output pll_in, output pll_cs_n, output pll_din, output pll_sck, input pll_out,
    // input board: two lines of 8 channels; output board: one
    output mclk, output bclk, output fsync, input adc_d0, input adc_d1, output adda_rst_n,
    output dac_mclk, output dac_bclk, output dac_fsync,
`ifndef OUTPUTS_OFF
    output dac_d0,
`endif
    output dac_rst_n,
    // serial line of the controller, to both boards, and their answers: low if one of them is low
    input serial_in, output serial_card_a, output serial_card_b, input answer_card_a, input answer_card_b, output answer_out
`ifdef DL16_B
    , output spi_clk_copy, output sel0_n_copy, output sel1_n_copy, output phone_mclk, output [5:0] silent
`endif
`ifdef SIM
    // The original controller sets the converters up itself here; in the common tests it does so over the lines that an SD16 has for that.
    , output ada_sclk, output ada_sdout, output ada_slat, output ada_soen_n, output cs_ad_n, output cs_da_n,
    input sim_clk100, input sim_clk16, output [1023:0] sim_dbg, input sim_drck, input sim_shift, output sim_tdo
`endif
    );

    assign serial_card_a = serial_in, serial_card_b = serial_in;
    assign answer_out = answer_card_a & answer_card_b;
`ifdef DL16_B
    assign spi_clk_copy = spi_clk, sel0_n_copy = sel0_n, sel1_n_copy = sel1_n;
    assign mclk = bclk, dac_mclk = bclk, dac_bclk = bclk, dac_fsync = fsync, phone_mclk = bclk;
    assign silent = 6'd0;
`endif
`ifdef OUTPUTS_OFF
    wire dac_d0;
`endif

    top unit (.fpgaclk(fpgaclk),
        .phy0_rclk(phy0_rclk), .phy0_txen(phy0_txen), .phy0_txd(phy0_txd), .phy0_dv(phy0_dv), .phy0_err(phy0_err), .phy0_rxd(phy0_rxd),
        .phy1_rclk(phy1_rclk), .phy1_txen(phy1_txen), .phy1_txd(phy1_txd), .phy1_dv(phy1_dv), .phy1_err(phy1_err), .phy1_rxd(phy1_rxd),
        .n_phyrst(n_phyrst), .phymdc(phymdc), .phymdio(phymdio),
`ifndef DL16_B
        .smi_off(smi_off),
`endif
        .spi_clk(spi_clk), .sel0_n(sel0_n), .sel1_n(sel1_n), .spi_mosi(spi_mosi), .spi_miso(spi_miso), .u1tx(1'b1), .u1rx(1'b1),
        .pll_in(pll_in), .pll_cs_n(pll_cs_n), .pll_din(pll_din), .pll_sck(pll_sck), .pll_out(pll_out),
`ifndef DL16_B
        .mclk(mclk), .bclk(bclk), .fsync(fsync), .adc_d0(adc_d0), .adc_d1(adc_d1), .dac_d0(dac_d0), .adda_rst_n(adda_rst_n),
        .dac_mclk(dac_mclk), .dac_bclk(dac_bclk), .dac_fsync(dac_fsync), .dac_rst_n(dac_rst_n),
`else
        .mclk(), .bclk(bclk), .fsync(fsync), .adc_d0(adc_d0), .adc_d1(adc_d1), .dac_d0(dac_d0), .adda_rst_n(adda_rst_n),
        .dac_mclk(), .dac_bclk(), .dac_fsync(), .dac_rst_n(dac_rst_n),
`endif
`ifdef SIM
        .ada_sclk(ada_sclk), .ada_sdout(ada_sdout), .ada_slat(ada_slat), .ada_soen_n(ada_soen_n), .cs_ad_n(cs_ad_n), .cs_da_n(cs_da_n),
        .sim_clk100(sim_clk100), .sim_clk16(sim_clk16), .sim_dbg(sim_dbg), .sim_drck(sim_drck), .sim_shift(sim_shift), .sim_tdo(sim_tdo));
`else
        .ada_sclk(), .ada_sdout(), .ada_slat(), .ada_soen_n(), .cs_ad_n(), .cs_da_n());
`endif
endmodule
