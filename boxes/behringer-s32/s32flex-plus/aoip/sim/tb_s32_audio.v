`timescale 1ns/1ps
// Copyright (c) 2026 S32 AoIP port contributors
// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// The audio of the whole gateware at its pins, on two networks: converters that send and listen, frames in and out of both ports, and the GD32 on SPI. Knows nothing of the format:
// s32_audio_test.py writes what the GD32 does (cmd.txt) and the frames that come in, and checks what is noted here:
//   sent.txt, sent_b.txt   frames that leave (rmii.v)
//   dac.txt                each frame of the two DAC lines: 16 words of 32 bits, output 1 first
//   read.txt               registers read, in order
// cmd.txt, a line each: kind, register, value. Kind 0 write, 1 read, 2 wait `value` us, 3 wait until the time is `value` us, 4 end.
// The converters send channel c as {c, a count of 18 bits, the same for all 32 in a frame}: input c + 1.
module tb_s32_audio;
    reg clk100 = 0, clk16 = 0;
    always #5 clk100 = ~clk100;
    always #31.25 clk16 = ~clk16;

    // The CS2000: 8 x its reference.
    wire pll_in; reg pll_out = 0; realtime tp = 0, avg = 0, per = 0;
    always @(posedge pll_in) begin
        if (tp != 0) begin if (avg == 0) avg = $realtime - tp; else avg = avg + ($realtime - tp - avg) / 32.0; per = avg / 16.0; end
        tp = $realtime;
    end
    always if (per > 0) begin #(per) pll_out = ~pll_out; end else #100;

    reg spi_ncs = 1, spi_clk = 0, spi_mosi = 0; wire spi_miso;
    wire bclk, fs, da0, da1, ad_nreset, phy_rst, mdc, mdio; reg [3:0] ad = 0;
    pullup(mdio);
    phy_model #(.ADDR(0)) phy0 (.nrst(phy_rst), .mdc(mdc), .mdio(mdio), .link(1'b1));
    phy_model #(.ADDR(3)) phy3 (.nrst(phy_rst), .mdc(mdc), .mdio(mdio), .link(1'b1));

    // Both networks: data of the PHY 13 ns after its clock, as in tb_s32.v.
    wire aclk, bclk_r, atxen, btxen; wire [1:0] atxd, btxd;
    reg pclk = 0, phyc = 0, pen = 0; reg [1:0] dv = 0; reg [3:0] rxd = 0; wire [1:0] pdv; wire [3:0] pd;
    always @(clk100) pclk <= #8.3 clk100;
    always @(aclk) phyc <= #8.3 aclk;
    always @(negedge pclk) pen <= phyc;
    rmii_player src_a (.clk(pclk), .en(pen), .dv(pdv[0]), .d(pd[1:0]), .sfd(), .over());
    rmii_player #(.FILE("frames_b.hex")) src_b (.clk(pclk), .en(pen), .dv(pdv[1]), .d(pd[3:2]), .sfd(), .over());
    always @(pdv or pd) begin dv <= #13 pdv; rxd <= #13 pd; end
    rmii_writer out_a (.clk(aclk), .en(1'b1), .on(1'b1), .txen(atxen), .txd(atxd));
    rmii_writer #(.FILE("sent_b.txt")) out_b (.clk(bclk_r), .en(1'b1), .on(1'b1), .txen(btxen), .txd(btxd));

    top #(.RXPHASE(1), .GATE(16000), .PORT_B(1)) dut (
        .fpgaclk(1'b0), .PLL_OUT(pll_out), .PLL_AUX(1'b0), .PLL_IN(pll_in), .PLL_nCS(), .PLL_CCLK(), .PLL_CDATA(),
        .SPI_nCS(spi_ncs), .SPI_CLK(spi_clk), .SPI_MOSI(spi_mosi), .SPI_MISO(spi_miso), .MCU_PLL_nCS(1'b1), .MCU_PA4(1'b1), .MCU_PA2(1'b1),
        .AD_MCLK(), .AD_BCLK(bclk), .AD_FSYNC(fs), .AD_DATA0(ad[0]), .AD_DATA1(ad[1]), .AD_DATA2(ad[2]), .AD_DATA3(ad[3]), .AD_nRESET(ad_nreset),
        .DA_MCLK(), .DA_BCLK(), .DA_FSYNC(), .DA_DATA0(da0), .DA_DATA1(da1), .DA_nRESET(),
        .P16_A_TXP(), .P16_A_TXM(), .P16_B_TXP(), .P16_B_TXM(), .AES3_A_TXP(), .AES3_A_TXM(), .AES3_B_TXP(), .AES3_B_TXM(), .ADAT1_TX(), .ADAT2_TX(),
        .phy_rst_n_out(phy_rst), .phy_mdc_out(mdc), .phy_mdio(mdio),
        .aes50a_rmii_clk_out(aclk), .aes50a_rmii_tx_en_out(atxen), .aes50a_rmii_txd_0_out(atxd[0]), .aes50a_rmii_txd_1_out(atxd[1]),
        .aes50a_rmii_crs_dv_in(dv[0]), .aes50a_rmii_rxd_0_in(rxd[0]), .aes50a_rmii_rxd_1_in(rxd[1]),
        .aes50a_clk1_rx_in(1'b0), .aes50a_clk1_rx_nen_out(), .aes50a_clk1_tx_en_out(), .aes50a_clk1_tx_out(),
        .aes50a_clk2_rx_in(1'b0), .aes50a_clk2_rx_nen_out(), .aes50a_clk2_tx_en_out(), .aes50a_clk2_tx_out(),
        .aes50b_rmii_clk_out(bclk_r), .aes50b_rmii_tx_en_out(btxen), .aes50b_rmii_txd_0_out(btxd[0]), .aes50b_rmii_txd_1_out(btxd[1]),
        .aes50b_rmii_crs_dv_in(dv[1]), .aes50b_rmii_rxd_0_in(rxd[2]), .aes50b_rmii_rxd_1_in(rxd[3]),
        .aes50b_clk1_rx_in(1'b0), .aes50b_clk1_rx_nen_out(), .aes50b_clk1_tx_en_out(), .aes50b_clk1_tx_out(),
        .aes50b_clk2_rx_in(1'b0), .aes50b_clk2_rx_nen_out(), .aes50b_clk2_tx_en_out(), .aes50b_clk2_tx_out(),
        .sim_clk100(clk100), .sim_clk16(clk16));

    // CS5368: four lines of 8 slots of 32 bits. The first bit comes two clocks after FSYNC has risen, and slot 1 is input 8 of the line: both as adda_s32.v found it on the box. Data
    // change on the falling edge.
    reg [7:0] at = 0, bit_; reg fs1 = 0; reg [17:0] frame = 0; integer l; reg [4:0] c;
    always @(negedge bclk) #1 begin      // FSYNC changes with the same edge: `at` is 0 in the clock in which it rises
        if (fs && !fs1) begin at = 0; frame = frame + 1; end else at = at + 1;
        fs1 = fs; bit_ = at - 8'd2;
        for (l = 0; l < 4; l = l + 1) begin
            c = 8 * l + 7 - (bit_ >> 5);
            ad[l] <= #4 bit_[4:3] == 2'd3 ? 1'b0 : ({1'b0, c, at < 2 ? frame - 18'd1 : frame} >> (23 - bit_[4:0])) & 1'b1;
        end
    end
    // PCM1690: two lines, the first bit one clock after FSYNC has risen, taken on the rising edge.
    integer fd, fr, fc, k; reg [255:0] s0 = 0, s1 = 0; reg fs2 = 0;
    always @(posedge bclk) begin
        fs2 <= fs;
        if (fs && !fs2 && ad_nreset) begin   // cell 0 of a frame: bit 0 of the last word is on the line now
            for (k = 7; k >= 0; k = k - 1) $fwrite(fd, "%08x ", {s0[254:0], da0} >> (32 * k) & 32'hffffffff);
            for (k = 7; k >= 0; k = k - 1) $fwrite(fd, "%08x ", {s1[254:0], da1} >> (32 * k) & 32'hffffffff);
            $fwrite(fd, "\n");
        end
        s0 <= {s0[254:0], da0}; s1 <= {s1[254:0], da1};
    end

`include "spi_tasks.v"

    integer kind, r, n; reg [31:0] v;
    initial begin
        fd = $fopen("dac.txt", "w"); fr = $fopen("read.txt", "w"); fc = $fopen("cmd.txt", "r");
        wait (dut.resetn16 === 1'b1);
        kind = 0;
        while (kind != 4) begin
            n = $fscanf(fc, "%d %d %h\n", kind, r, v);
            if (kind == 0) spi_wr(r, v);
            if (kind == 1) begin spi_read(r); $fwrite(fr, "%0d %08x\n", r, spi_rd); end
            if (kind == 2) #(1000.0 * v);
            if (kind == 3) while ($realtime < 1000.0 * v) #100;
        end
        $fclose(fd); $fclose(fr);
        $display("collisions in the output rings: %0d", dut.au.jb.hits + dut.au.jb9.hits);
        $finish;
    end
endmodule
