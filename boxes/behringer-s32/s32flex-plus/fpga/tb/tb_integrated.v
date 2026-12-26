// Copyright (c) 2026 xiaoyu and the S32Flex+ contributors
`timescale 1ns/1ps

// Functional models for Lattice ECP5 primitives in Icarus Verilog simulation
module EHXPLLL #(
 parameter integer CLKI_DIV = 1, CLKFB_DIV = 1,
 parameter integer CLKOP_DIV = 1, CLKOS_DIV = 1,
 parameter integer CLKOP_CPHASE = 0, CLKOS_CPHASE = 0,
 parameter integer CLKOP_FPHASE = 0, CLKOS_FPHASE = 0,
 parameter FEEDBK_PATH = "CLKOP",
 parameter CLKOP_ENABLE = "ENABLED", CLKOS_ENABLE = "ENABLED",
 parameter CLKOP_TRIM_POL = "FALLING", CLKOP_TRIM_DELAY = 0,
 parameter CLKOS_TRIM_POL = "FALLING", CLKOS_TRIM_DELAY = 0,
 parameter OUTDIVIDER_MUXA = "DIVA", OUTDIVIDER_MUXB = "DIVB",
 parameter OUTDIVIDER_MUXC = "DIVC", OUTDIVIDER_MUXD = "DIVD",
 parameter PLL_LOCK_MODE = 0,
 parameter PLLRST_ENA = "DISABLED",
 parameter INTFB_WAKE = "DISABLED",
 parameter STDBY_ENABLE = "DISABLED",
 parameter DPHASE_SOURCE = "DISABLED",
 parameter PLUW_ENABLE = "DISABLED"
)(
 input CLKI, input CLKFB, input PHASESEL1, input PHASESEL0, input PHASEDIR,
 input PHASESTEP, input PHASELOADREG, input STDBY, input PLLWAKESYNC,
 input RST, input ENCLKOP, input ENCLKOS, input ENCLKOS2, input ENCLKOS3,
 output reg CLKOP, output reg CLKOS, output CLKOS2, output CLKOS3,
 output reg LOCK, output INTLOCK, output REFCLK, output CLKINTFB
);
 initial begin CLKOP = 0; CLKOS = 0; LOCK = 0; #100 LOCK = 1; end
 always #5  CLKOP = ~CLKOP; // 100 MHz
 always @(posedge CLKOP) CLKOS <= ~CLKOS; // 50 MHz phase-aligned 2:1
 assign CLKOS2 = 0; assign CLKOS3 = 0; assign INTLOCK = LOCK; assign REFCLK = CLKI; assign CLKINTFB = CLKOP;
endmodule

module ODDRX1F(input SCLK, input RST, input D0, input D1, output reg Q);
 initial Q = 0;
 always @(posedge SCLK) Q <= D0;
 always @(negedge SCLK) Q <= D1;
endmodule

module IDDRX1F(input SCLK, input RST, input D, output reg Q0, output reg Q1);
 initial begin Q0 = 0; Q1 = 0; end
 always @(posedge SCLK) Q0 <= D;
 always @(negedge SCLK) Q1 <= D;
endmodule

module tb_integrated;
 `include "regs.h"
 `include "common.h"

 reg fpgaclk = 0;
 reg pll_out = 0;
 reg pll_aux = 1;
 always #31.25 fpgaclk = ~fpgaclk; // 16 MHz
 always #10.1725 pll_out = ~pll_out; // ~49.152 MHz

 wire pll_in, pll_ncs, pll_cclk, pll_cdata;
 reg  spi_ncs = 1, spi_clk = 0, spi_mosi = 0;
 wire spi_miso;
 wire ad_mclk, ad_bclk, ad_fsync, ad_nrst;
 wire da_mclk, da_bclk, da_fsync, da_nrst;
 reg  [3:0] ad_data = 0;
 wire da_data0, da_data1;
 wire p16_ap, p16_am, p16_bp, p16_bm;
 wire aes_ap, aes_am, aes_bp, aes_bm, adat1, adat2;
 wire phy_rst_n, phy_mdc;
 tri1 phy_mdio;
 reg  mdio_drv_en = 0, mdio_drv_val = 0;
 assign phy_mdio = mdio_drv_en ? mdio_drv_val : 1'bz;

 wire a_clk, a_txen, a_txd0, a_txd1;
 wire b_clk, b_txen, b_txd0, b_txd1;
 reg  loop_ab = 0; // 1 = cross-connect Port A TX -> Port B RX and Port B TX -> Port A RX
 reg  loop_aa = 0; // 1 = loop Port A TX -> Port A RX
 reg  loop_bb = 0; // 1 = loop Port B TX -> Port B RX
 reg  inj_a_en = 0; reg [2:0] inj_a = 0;

 wire a_crs = inj_a_en ? inj_a[2] : (loop_aa ? a_txen : (loop_ab ? b_txen : 1'b0));
 wire a_rx0 = inj_a_en ? inj_a[0] : (loop_aa ? a_txd0 : (loop_ab ? b_txd0 : 1'b0));
 wire a_rx1 = inj_a_en ? inj_a[1] : (loop_aa ? a_txd1 : (loop_ab ? b_txd1 : 1'b0));
 wire b_crs = loop_bb ? b_txen : (loop_ab ? a_txen : 1'b0);
 wire b_rx0 = loop_bb ? b_txd0 : (loop_ab ? a_txd0 : 1'b0);
 wire b_rx1 = loop_bb ? b_txd1 : (loop_ab ? a_txd1 : 1'b0);

 wire [11:0] unused_aux;
 top dut(
  .fpgaclk(fpgaclk), .PLL_OUT(pll_out), .PLL_AUX(pll_aux),
  .PLL_IN(pll_in), .PLL_nCS(pll_ncs), .PLL_CCLK(pll_cclk), .PLL_CDATA(pll_cdata),
  .SPI_nCS(spi_ncs), .SPI_CLK(spi_clk), .SPI_MOSI(spi_mosi), .SPI_MISO(spi_miso),
  .MCU_PLL_nCS(1'b1), .MCU_PA4(1'b0), .MCU_PA2(1'b0),
  .AD_MCLK(ad_mclk), .AD_BCLK(ad_bclk), .AD_FSYNC(ad_fsync),
  .AD_DATA0(ad_data[0]), .AD_DATA1(ad_data[1]), .AD_DATA2(ad_data[2]), .AD_DATA3(ad_data[3]),
  .AD_nRESET(ad_nrst),
  .DA_MCLK(da_mclk), .DA_BCLK(da_bclk), .DA_FSYNC(da_fsync),
  .DA_DATA0(da_data0), .DA_DATA1(da_data1), .DA_nRESET(da_nrst),
  .P16_A_TXP(p16_ap), .P16_A_TXM(p16_am), .P16_B_TXP(p16_bp), .P16_B_TXM(p16_bm),
  .AES3_A_TXP(aes_ap), .AES3_A_TXM(aes_am), .AES3_B_TXP(aes_bp), .AES3_B_TXM(aes_bm),
  .ADAT1_TX(adat1), .ADAT2_TX(adat2),
  .phy_rst_n_out(phy_rst_n), .phy_mdc_out(phy_mdc), .phy_mdio(phy_mdio),
  .aes50a_rmii_clk_out(a_clk), .aes50a_rmii_tx_en_out(a_txen), .aes50a_rmii_txd_0_out(a_txd0), .aes50a_rmii_txd_1_out(a_txd1),
  .aes50a_rmii_crs_dv_in(a_crs), .aes50a_rmii_rxd_0_in(a_rx0), .aes50a_rmii_rxd_1_in(a_rx1),
  .aes50a_clk1_rx_in(1'b0), .aes50a_clk1_rx_nen_out(unused_aux[0]), .aes50a_clk1_tx_en_out(unused_aux[1]), .aes50a_clk1_tx_out(unused_aux[2]),
  .aes50a_clk2_rx_in(1'b0), .aes50a_clk2_rx_nen_out(unused_aux[3]), .aes50a_clk2_tx_en_out(unused_aux[4]), .aes50a_clk2_tx_out(unused_aux[5]),
  .aes50b_rmii_clk_out(b_clk), .aes50b_rmii_tx_en_out(b_txen), .aes50b_rmii_txd_0_out(b_txd0), .aes50b_rmii_txd_1_out(b_txd1),
  .aes50b_rmii_crs_dv_in(b_crs), .aes50b_rmii_rxd_0_in(b_rx0), .aes50b_rmii_rxd_1_in(b_rx1),
  .aes50b_clk1_rx_in(1'b0), .aes50b_clk1_rx_nen_out(unused_aux[6]), .aes50b_clk1_tx_en_out(unused_aux[7]), .aes50b_clk1_tx_out(unused_aux[8]),
  .aes50b_clk2_rx_in(1'b0), .aes50b_clk2_rx_nen_out(unused_aux[9]), .aes50b_clk2_tx_en_out(unused_aux[10]), .aes50b_clk2_tx_out(unused_aux[11])
 );

 // Fast-forward CS2000 warm-up counter in simulation and record all 12 SPI commands
 reg [23:0] cs2000_cmds[0:15];
 integer cs2000_cnt = 0;
 reg [23:0] cs2000_sh = 0;
 always @(posedge pll_cclk) if (!pll_ncs) cs2000_sh <= {cs2000_sh[22:0], pll_cdata};
 always @(posedge pll_ncs) begin
  if (cs2000_cnt < 16) begin
   cs2000_cmds[cs2000_cnt] <= cs2000_sh;
   cs2000_cnt <= cs2000_cnt + 1;
  end
 end

 // Realistic 4.5 MHz SPI Mode 0 master (~111 ns half-period)
 task automatic spi_byte(input [7:0] tx_b, output [7:0] rx_b);
  integer k;
  begin
   rx_b = 0;
   for (k = 7; k >= 0; k = k - 1) begin
    spi_mosi = tx_b[k];
    #111;
    spi_clk = 1'b1;
    rx_b[k] = spi_miso;
    #111;
    spi_clk = 1'b0;
   end
  end
 endtask

 task automatic spi_w32(input [14:0] a, input [31:0] v);
  reg [7:0] d;
  begin
   spi_ncs = 1'b0; #150;
   spi_byte({1'b1, a[14:8]}, d);
   spi_byte(a[7:0], d);
   spi_byte(8'h00, d);
   spi_byte(v[31:24], d); spi_byte(v[23:16], d); spi_byte(v[15:8], d); spi_byte(v[7:0], d);
   #150; spi_ncs = 1'b1; #250;
  end
 endtask

 task automatic spi_r32(input [14:0] a, output [31:0] v);
  reg [7:0] d, b3, b2, b1, b0;
  begin
   spi_ncs = 1'b0; #150;
   spi_byte({1'b0, a[14:8]}, d);
   spi_byte(a[7:0], d);
   spi_byte(8'h00, d);
   spi_byte(8'h00, b3); spi_byte(8'h00, b2); spi_byte(8'h00, b1); spi_byte(8'h00, b0);
   v = {b3, b2, b1, b0};
   #150; spi_ncs = 1'b1; #250;
  end
 endtask

 task automatic spi_r64_tick(output [63:0] t);
  reg [7:0] d, b3, b2, b1, b0;
  reg [31:0] lo, hi;
  begin
   // Burst read 2 words starting at REG_TICK_LO (0x0005, 0x0006) in ONE CS!
   spi_ncs = 1'b0; #150;
   spi_byte({1'b0, REG_TICK_LO[14:8]}, d);
   spi_byte(REG_TICK_LO[7:0], d);
   spi_byte(8'h00, d);
   spi_byte(8'h00, b3); spi_byte(8'h00, b2); spi_byte(8'h00, b1); spi_byte(8'h00, b0);
   lo = {b3, b2, b1, b0};
   spi_byte(8'h00, b3); spi_byte(8'h00, b2); spi_byte(8'h00, b1); spi_byte(8'h00, b0);
   hi = {b3, b2, b1, b0};
   #150; spi_ncs = 1'b1; #250;
   t = {hi, lo};
  end
 endtask

 reg [7:0] tx_frame[0:255];
 reg [7:0] rx_frame[0:255];

 task automatic spi_write_ctrl_tx(input integer nbytes);
  integer k; reg [7:0] d;
  begin
   spi_ncs = 1'b0; #150;
   spi_byte({1'b1, REG_TX_WIN_BASE[14:8]}, d);
   spi_byte(REG_TX_WIN_BASE[7:0], d);
   spi_byte(8'h00, d);
   for (k = 0; k < nbytes; k = k + 1) spi_byte(tx_frame[k], d);
   #150; spi_ncs = 1'b1; #250;
  end
 endtask

 task automatic spi_read_ctrl_rx(input integer nbytes);
  integer k; reg [7:0] d;
  begin
   spi_ncs = 1'b0; #150;
   spi_byte({1'b0, REG_RX_WIN_BASE[14:8]}, d);
   spi_byte(REG_RX_WIN_BASE[7:0], d);
   spi_byte(8'h00, d);
   // Through d: Icarus Verilog 13 loses an output that goes straight into a word of an array.
  for (k = 0; k < nbytes; k = k + 1) begin spi_byte(8'h00, d); rx_frame[k] = d; end
   #150; spi_ncs = 1'b1; #250;
  end
 endtask

 // TDM8 ADC behavioral model (CS5368: updates on falling AD_BCLK, 20 ns propagation delay)
 // Note: AD_REVERSED means hardware slot s carries logical channel (line*8 + (7 - s)).
 reg [23:0] adc_val[0:31];
 reg [7:0]  tdm_bit = 0;
 reg        prev_fs = 0;
 reg [23:0] dac_cap[0:15];
 reg [23:0] dac_sr0 = 0, dac_sr1 = 0;
 reg [7:0]  dac_bit = 0;
 reg        prev_dfs = 0;

 always @(posedge ad_bclk) begin
  if (ad_fsync && !prev_fs) tdm_bit <= 0;
  else tdm_bit <= tdm_bit + 8'd1;
  prev_fs <= ad_fsync;
 end
 always @(negedge ad_bclk) begin
  // 18 ns CS5368 t_d + board delay; verifies rising-edge capture at phase[1:0] == 2.
  #18;
  if (tdm_bit[4:0] < 5'd24) begin
   ad_data[0] <= adc_val[0  + (7 - tdm_bit[7:5])][23 - tdm_bit[4:0]];
   ad_data[1] <= adc_val[8  + (7 - tdm_bit[7:5])][23 - tdm_bit[4:0]];
   ad_data[2] <= adc_val[16 + (7 - tdm_bit[7:5])][23 - tdm_bit[4:0]];
   ad_data[3] <= adc_val[24 + (7 - tdm_bit[7:5])][23 - tdm_bit[4:0]];
  end else begin
   ad_data <= 4'b0;
  end
 end

 always @(posedge da_bclk) begin
  if (da_fsync && !prev_dfs) begin
   dac_bit <= 0;
  end else begin
   dac_sr0 <= {dac_sr0[22:0], da_data0};
   dac_sr1 <= {dac_sr1[22:0], da_data1};
   if (dac_bit[4:0] == 5'd23) begin
    dac_cap[dac_bit[7:5]]     <= {dac_sr0[22:0], da_data0};
    dac_cap[8 + dac_bit[7:5]] <= {dac_sr1[22:0], da_data1};
   end
   dac_bit <= dac_bit + 8'd1;
  end
  prev_dfs <= da_fsync;
 end

 // Wire-level biphase-mark decoder on AES3_A_TXP (6.144 MHz half-cell clock = PLL_OUT / 8).
 reg [7:0] aes_sr = 0;
 reg [5:0] aes_hc = 0;
 reg [3:0] aes_sub_a_idx = 0;
 reg       aes_in_sub_a = 0;
 reg       aes_cs_done = 0;
 reg [7:0] aes_cs_byte0 = 0;
 always @(negedge pll_out) if (dut.phase[2:0] == 3'd0) begin
  aes_sr <= {aes_sr[6:0], aes_ap};
  if (!aes_cs_done) begin
   if (aes_in_sub_a) begin
    if (aes_hc == 6'd53) begin
     // Half-cells 52..53 carry body bit 26 (Channel Status C); transition mid-cell => 1.
     aes_cs_byte0[aes_sub_a_idx[2:0]] <= aes_sr[0] ^ aes_ap;
    end
    if (aes_hc == 6'd55) begin
     aes_in_sub_a <= 1'b0;
     if (aes_sub_a_idx == 4'd7) aes_cs_done <= 1'b1;
     else aes_sub_a_idx <= aes_sub_a_idx + 4'd1;
    end else begin
     aes_hc <= aes_hc + 6'd1;
    end
   end else if (aes_sub_a_idx == 4'd0) begin
    // Z-preamble (frame 0, subframe A): 11101000 or complement 00010111
    if ({aes_sr[6:0], aes_ap} == 8'he8 || {aes_sr[6:0], aes_ap} == 8'h17) begin
     aes_in_sub_a <= 1'b1;
     aes_hc <= 6'd0;
    end
   end else begin
    // X-preamble (frames 1..7, subframe A): 11100010 or complement 00011101
    if ({aes_sr[6:0], aes_ap} == 8'he2 || {aes_sr[6:0], aes_ap} == 8'h1d) begin
     aes_in_sub_a <= 1'b1;
     aes_hc <= 6'd0;
    end
   end
  end
 end

 // Helpers
 integer i, errors = 0;
 reg [31:0] r, r2, st0, st1, st_loaded;
 reg [63:0] tk0, tk1, rx_ts;
 reg [31:0] meters[0:67];
 realtime rt0, rt1;

 task automatic check(input cond, input [255:0] msg);
  begin
   if (!cond) begin
    $display("FAIL: %0s", msg);
    errors = errors + 1;
   end
  end
 endtask

 // Two PHYs at the MDIO bus, addresses 1 and 2: register 1 with the link in bit 2, the
 // rest of the bits ones. A PHY changes its bit up to 300 ns after MDC has risen.
 reg phy_on = 0;
 reg [1:0] phy_link = 2'b11;
 integer ones = 0, mbit = 0;
 reg [13:0] mcmd = 0;
 wire phy_hit = (mcmd[13:10] == 4'b0110) && (mcmd[9:5] == 5'd1 || mcmd[9:5] == 5'd2);
 always @(posedge phy_mdc) if (phy_on) begin
  if (mbit == 0) begin
   if (phy_mdio !== 1'b0) ones = ones + 1;
   else if (ones >= 32) begin mbit = 1; mcmd = 0; end
   else ones = 0;
  end else begin
   if (mbit < 14) mcmd = {mcmd[12:0], phy_mdio};
   mbit = mbit + 1;
   // The clock of now had bit `mbit - 1` of the frame behind the preamble; next is bit `mbit`.
   #300;
   if (phy_hit && mbit >= 15 && mbit < 32) begin
    mdio_drv_en  = 1;
    mdio_drv_val = (mbit == 15) ? 1'b0 : (mbit == 29) ? phy_link[mcmd[9:5] - 5'd1] : 1'b1;
   end else mdio_drv_en = 0;
   if (mbit == 32) begin mbit = 0; ones = 0; end
  end
 end

 // Writes a table of three streams and swaps to it. where[0]: stream 1 on port B; where[1]: stream 2 off.
 task automatic streams(input [1:0] where, input [31:0] how);
  integer s;
  begin
   for (s = 0; s < 8; s = s + 1) begin
    spi_w32(REG_TX_TABLE_BASE + s * 16, (s < 3 && !(s == 2 && where[1])) ? ((32'd8 << 4) | ((s == 1 && where[0]) ? 32'd3 : 32'd1)) : 32'd0);
    spi_w32(REG_TX_TABLE_BASE + s * 16 + 1, 32'h0267aabb);
    spi_w32(REG_TX_TABLE_BASE + s * 16 + 2, 32'hccdd0020 + s);
   end
   spi_w32(REG_ACT_CTRL, how);
  end
 endtask

 // Every audio packet that leaves, at either port: its first sample against the last one of its stream.
 reg watch = 0, watched = 0;
 reg [31:0] last_stamp[0:7];
 reg [7:0] known = 0;
 integer holes = 0, sent = 0;
 reg was_a = 0, was_b = 0;
 task automatic packet(input [2:0] s, input [31:0] stamp);
  begin
   sent = sent + 1;
   if (known[s] && stamp != last_stamp[s] + 32'd8) holes = holes + 1;
   last_stamp[s] = stamp; known[s] = 1;
  end
 endtask
 always @(posedge dut.clk) begin
  was_a <= dut.porta.busy; was_b <= dut.portb.busy;
  watched <= watch;
  if (watch && !watched) known = 0;
  if (watch && dut.porta.busy && !was_a && !dut.porta.raw && !dut.porta.beacon) packet(dut.porta.cur_stream, dut.porta.stamp);
  if (watch && dut.portb.busy && !was_b && !dut.portb.raw && !dut.portb.beacon) packet(dut.portb.cur_stream, dut.portb.stamp);
 end

 // Frame injector on Port A with deliberate bad FCS
 task automatic inject_bad_fcs_a();
  integer b, db;
  reg [7:0] cur;
  begin
   inj_a_en = 1; inj_a = 0;
   @(posedge dut.clk);
   // Preamble + SFD
   for (b = 0; b < 7; b = b + 1) for (db = 0; db < 4; db = db + 1) begin
    inj_a = {1'b1, (db[0] ? 2'b01 : 2'b01)}; @(posedge dut.clk);
   end
   for (db = 0; db < 3; db = db + 1) begin inj_a = 3'b101; @(posedge dut.clk); end
   inj_a = 3'b111; @(posedge dut.clk);
   // 64 bytes with bad FCS (all 0xFF dst + garbage)
   for (b = 0; b < 64; b = b + 1) begin
    cur = (b < 6) ? 8'hff : (b == 12 ? 8'h89 : (b == 13 ? 8'h08 : b[7:0]));
    for (db = 0; db < 4; db = db + 1) begin
     inj_a = {1'b1, cur[db*2 +: 2]}; @(posedge dut.clk);
    end
   end
   inj_a = 0; @(posedge dut.clk); @(posedge dut.clk);
   inj_a_en = 0;
  end
 endtask

 initial begin
  for (i = 0; i < 32; i = i + 1) adc_val[i] = 24'h100000 + (i << 12);
  // Skip 20 ms CS2000 warm-up wait in simulation
  #200;
  dut.configure.warm = 20'hffff0;
  wait (dut.done === 1'b1);
  #2000;

  // TEST 1: CS2000 sequence (verify Reg 0x17 = 0x18 ClkOutUnl=1 and Ratio = 16.0)
  check(cs2000_cnt == 12, "CS2000 sent 12 commands");
  check(cs2000_cmds[2] == 24'h9e1718, "CS2000 Reg 0x17 == 0x18 (ClkOutUnl=1)");
  check(cs2000_cmds[6] == 24'h9e0601, "CS2000 Ratio MSB == 0x01 (16.0)");
  $display("PASS [1] CS2000 init verified (0x17=0x18, ratio=16.0)");

  // TEST 2: 100 MHz SPI ID + 64-bit TICK burst read + MDIO bit-bang
  spi_r32(REG_ID, r);
  check(r == REG_ID_MAGIC, "REG_ID == 0x53333203");
  spi_r64_tick(tk0);
  #5000;
  spi_r64_tick(tk1);
  // One 11-byte 4.5 MHz SPI read takes ~20 us + 5 us delay => ~1225 PLL_OUT ticks
  check(tk1 > tk0 && (tk1 - tk0) > 800 && (tk1 - tk0) < 2000, "64-bit PLL_OUT tick monotonic");

  // Atomic 64-bit latch across 32-bit wrap: cur_tick[31:0] wraps during the SPI dummy byte.
  dut.media.cycles = 64'h0000_0001_ffff_ff20;
  spi_r64_tick(tk0);
  spi_r64_tick(tk1);
  check(tk0 >= 64'h0000_0001_ffff_ff20 && tk0 < 64'h0000_0002_0000_0400, "64-bit tick atomic across 32-bit wrap");
  check(tk1 > tk0 && (tk1 - tk0) < 2000, "64-bit tick monotonic after 32-bit wrap");

  // MDIO bit-bang drive 1, drive 0, read external 1/0, and phy_rst_force
  spi_w32(REG_PHY_MDIO, 32'h00000008); // assert reset
  #200; check(phy_rst_n === 1'b0, "phy_rst_n forced low");
  spi_w32(REG_PHY_MDIO, 32'h00000000); // release reset
  #200; check(phy_rst_n === 1'b1, "phy_rst_n released");
  spi_w32(REG_PHY_MDIO, 32'h00000005); // OE=1, OUT=0, MDC=1
  #200; check(phy_mdc === 1'b1 && phy_mdio === 1'b0, "MDIO drives 0 with MDC=1");
  spi_w32(REG_PHY_MDIO, 32'h00000000); // release OE
  mdio_drv_en = 1; mdio_drv_val = 0; #200;
  spi_r32(REG_PHY_MDIO, r);
  check(r[4] == 1'b0 && r[5] == 1'b1, "MDIO reads external 0");
  mdio_drv_val = 1; #200;
  spi_r32(REG_PHY_MDIO, r);
  check(r[4] == 1'b1, "MDIO reads external 1");
  mdio_drv_en = 0;
  $display("PASS [2] 100 MHz SPI, 64-bit tick burst, and MDIO BIDIR verified");

  // TEST 3: ST_LOAD exact phase jam with past tick
  spi_r64_tick(tk0);
  #25000; // ~1.2 samples later
  spi_w32(REG_ST_LOAD_TLO, tk0[31:0]);
  spi_w32(REG_ST_LOAD_THI, tk0[63:32]);
  spi_w32(REG_ST_LOAD_VAL, 32'h12340000);
  #45000; // wait > 2 audio samples
  spi_r32(REG_ST_NOW, st_loaded);
  check(st_loaded >= 32'h12340002 && st_loaded <= 32'h12340008, "ST_LOAD jumped sample_time accurately");
  $display("PASS [3] ST_LOAD phase jam verified (st=0x%08x)", st_loaded);

  // TEST 4: 0x88B5 LAG probe A -> B + 64-bit SFD tick + Port B RX gate blocking
  spi_w32(REG_MAC_HI, 32'h0267aabb);
  spi_w32(REG_MAC_LO, 32'h0000ccdd);
  // Enable Port A TX/RX + Port B RX (ProbeA mode) + codec_nrst
  spi_w32(REG_CTRL, 32'h000000d8);
  loop_ab = 1;
  for (i = 0; i < 60; i = i + 1) tx_frame[i] = 8'h00;
  for (i = 0; i < 6; i = i + 1) tx_frame[i] = 8'hff;
  tx_frame[6]=8'h02; tx_frame[7]=8'h67; tx_frame[8]=8'haa; tx_frame[9]=8'hbb; tx_frame[10]=8'hcc; tx_frame[11]=8'hdd;
  tx_frame[12]=8'h88; tx_frame[13]=8'hb5;
  tx_frame[14]="S"; tx_frame[15]="3"; tx_frame[16]="2"; tx_frame[17]="L"; tx_frame[18]="A"; tx_frame[19]="G";
  tx_frame[20]=8'h78; tx_frame[21]=8'h56; tx_frame[22]=8'h34; tx_frame[23]=8'h12;
  spi_write_ctrl_tx(60);
  spi_r64_tick(tk0);
  spi_w32(REG_TX_CTRL, 32'd60); // Port A, len 60, no patch
  #25000;
  spi_r32(REG_RX_CTRL, r);
  check(r[15:12] == 4'd1 && r[11] == 1'b1 && r[10:0] == 11'd60, "0x88B5 probe received on Port B");
  spi_r32(REG_RX_TS_LO, r); spi_r32(REG_RX_TS_HI, r2);
  rx_ts = {r2, r};
  check(rx_ts > tk0 && (rx_ts - tk0) < 2000, "0x88B5 probe carries valid 64-bit SFD tick");
  spi_read_ctrl_rx(24);
  check(rx_frame[12] == 8'h88 && rx_frame[13] == 8'hb5 && rx_frame[20] == 8'h78, "0x88B5 payload exact");
  spi_w32(REG_RX_CTRL, 32'd1); // pop

  // Now disable Port B RX (SingleA mode) and resend probe -> must NOT enter FIFO!
  spi_w32(REG_CTRL, 32'h00000058); // Port A TX/RX only, Port B RX=0
  spi_w32(REG_TX_CTRL, 32'd60);
  #25000;
  spi_r32(REG_RX_CTRL, r);
  check(r[15:12] == 4'd0, "Port B RX gate blocks looped broadcast probe");
  $display("PASS [4] 0x88B5 probe + 64-bit SFD tick + Port B RX gate verified");

  // TEST 5: sync.03 t3 SFD hardware patch (with live FCS recalculation)
  spi_w32(REG_CTRL, 32'h000000f8); // Dual TX+RX + codec_nrst
  for (i = 0; i < 64; i = i + 1) tx_frame[i] = 8'h00;
  tx_frame[0]=8'h02; tx_frame[1]=8'h67; tx_frame[2]=8'haa; tx_frame[3]=8'hbb; tx_frame[4]=8'hcc; tx_frame[5]=8'hdd;
  tx_frame[6]=8'h02; tx_frame[7]=8'h67; tx_frame[8]=8'haa; tx_frame[9]=8'hbb; tx_frame[10]=8'hcc; tx_frame[11]=8'hdd;
  tx_frame[12]=8'h89; tx_frame[13]=8'h08;
  tx_frame[14]=8'h01; tx_frame[15]=8'h05; // proto 0x0501
  tx_frame[20]=8'h09; tx_frame[22]=8'h09; tx_frame[24]=8'h03; // SVC_SYNC OP_SYNC_03
  spi_write_ctrl_tx(64);
  spi_r32(REG_ST_NOW, st0);
  // Send on Port A with patch_st_en=1 at byte offset 56
  spi_w32(REG_TX_CTRL, (32'd56 << 16) | (32'd1 << 15) | 32'd64);
  #25000;
  spi_r32(REG_RX_CTRL, r);
  check(r[15:12] == 4'd1 && r[10:0] == 11'd64, "Patched sync.03 passed live FCS check on RX");
  spi_read_ctrl_rx(64);
  r2 = {rx_frame[59], rx_frame[58], rx_frame[57], rx_frame[56]};
  check(r2 >= st0 && r2 <= st0 + 32'd4, "Patched sync.03 t3 matches SFD sample_time");
  spi_w32(REG_RX_CTRL, 32'd1); // pop
  $display("PASS [5] sync.03 t3 SFD patch + live FCS verified (st0=0x%08x, t3=0x%08x)", st0, r2);

  // TEST 6: Bad FCS frame dropped with zero playback / control pollution
  loop_ab = 0;
  inject_bad_fcs_a();
  #2000;
  spi_r32(REG_CNT_BAD_A, r);
  spi_r32(REG_RX_CTRL, r2);
  check(r == 32'd1 && r2[15:12] == 4'd0, "Bad FCS counted and blocked from FIFO");
  $display("PASS [6] Bad FCS rejection verified");

  // TEST 7: Beacon on Port B (beacon_port=1) with active_token -> arrives on Port A control FIFO
  loop_ab = 1;
  spi_w32(REG_SHADOW_TOKEN, 32'hcafebabe);
  spi_w32(REG_BEACON_TRANS, 32'd2);
  spi_w32(REG_BEACON_VAL,   32'h12345678);
  spi_w32(REG_ACT_CTRL, 32'd2); // swap immediately to promote shadow_token -> active_token
  #45000;
  spi_r32(REG_ACTIVE_TOKEN, r);
  check(r == 32'hcafebabe, "Immediate bank swap promoted active_token");
  // Fast-forward beat divider to trigger beacon on Port B immediately
  dut.media.div = 13'd4798;
  spi_w32(REG_CTRL, 32'h000000fd); // beacon_en=1, vlan=0, beacon_port=1 (Port B), codec_nrst=1, Dual TX/RX
  #55000;
  spi_w32(REG_CTRL, 32'h000000f8); // turn off beacon_en
  spi_r32(REG_RX_CTRL, r);
  check(r[15:12] == 4'd1 && r[11] == 1'b0 && r[10:0] == 11'd84, "Port B beacon received on Port A control FIFO");
  spi_read_ctrl_rx(84);
  r2 = {rx_frame[67], rx_frame[66], rx_frame[65], rx_frame[64]};
  check(r2 == 32'hcafebabe, "Beacon carries active_token");
  spi_w32(REG_RX_CTRL, 32'd1); // pop
  $display("PASS [7] Selectable Port B hardware beacon verified");

  // TEST 8: ACT_ST bank swap, non-contiguous ch_map across word boundary, Q4.20 gain, and 68-slot meters.
  // Shadow bank TX stream 0 on Port A: fpp=8 (mode 0), 6 channels, ch_map = [0, 7, 15, 31, 0xFF, 3]
  spi_w32(REG_TX_TABLE_BASE + 0, (32'd6 << 4) | 32'd1); // en=1, port=A, fpp=8, ch=6
  spi_w32(REG_TX_TABLE_BASE + 1, 32'h0267aabb);
  spi_w32(REG_TX_TABLE_BASE + 2, 32'hccdd0011); // sid=0x0011
  spi_w32(REG_TX_TABLE_BASE + 4, 32'h1f0f0700); // ch_map[0..3] = [0, 7, 15, 31]
  spi_w32(REG_TX_TABLE_BASE + 5, 32'hffff03ff); // ch_map[4..7] = [0xFF, 3, 0xFF, 0xFF]

  // Shadow bank RX stream 0 (receives from Port B): fpp=8, 6 ch, latency=16, ch_map = [0, 1, 2, 3, 4, 5]
  spi_w32(REG_RX_TABLE_BASE + 0, (32'd16 << 10) | (32'd6 << 4) | 32'd1);
  spi_w32(REG_RX_TABLE_BASE + 1, 32'h0267aabb);
  spi_w32(REG_RX_TABLE_BASE + 2, 32'hccdd0011);
  spi_w32(REG_RX_TABLE_BASE + 4, 32'h03020100);
  spi_w32(REG_RX_TABLE_BASE + 5, 32'hffff0504);

  // Set ch 0 digital gain to +6 dB (~2.0 = 0x200000) with immediate step (delta=0)
  spi_w32(REG_GAIN_TARGET, 32'h00200000);
  spi_w32(REG_GAIN_COMMIT, 32'h00000000);

  // Arm ACT_ST 12 samples in the future with new token 0xdeadbeef
  spi_w32(REG_SHADOW_TOKEN, 32'hdeadbeef);
  spi_r32(REG_ST_NOW, st0);
  spi_w32(REG_ACT_ST, st0 + 32'd12);
  spi_w32(REG_ACT_CTRL, 32'd1); // arm scheduled swap
  spi_r32(REG_ACT_CTRL, r);
  check(r[0] == 1'b1, "ACT_ST swap armed");

  // Wait for ACT_ST swap + several fpp=8 frames + 16 samples playback
  #1200000; // 1.2 ms (~57 audio samples)
  spi_r32(REG_ACTIVE_TOKEN, r);
  check(r == 32'hdeadbeef, "ACT_ST atomic swap activated new token");
  spi_r32(REG_CNT_RX_ACC, r);
  check(r >= 32'd4, "Non-contiguous ch_map TX->RX audio frames accepted");
  spi_r32(REG_RX_FILL, r);
  check(r[31] == 1'b1, "REG_RX_FILL valid flag asserted after RX audio");

  // Snapshot and burst-read all 68 meter slots in ONE SPI transaction!
  spi_w32(REG_METER_CTRL, 32'd1);
  #45000;
  spi_r32(REG_METER_CTRL, r);
  check(r[0] == r[1], "Meter snapshot ack matched");
  spi_ncs = 1'b0; #150;
  begin : burst_meters
   reg [7:0] d, b3, b2, b1, b0;
   spi_byte({1'b0, REG_METER_BASE[14:8]}, d);
   spi_byte(REG_METER_BASE[7:0], d);
   spi_byte(8'h00, d);
   for (i = 0; i < 68; i = i + 1) begin
    spi_byte(8'h00, b3); spi_byte(8'h00, b2); spi_byte(8'h00, b1); spi_byte(8'h00, b0);
    meters[i] = {b3, b2, b1, b0};
   end
  end
  #150; spi_ncs = 1'b1; #250;
  // Ch 0 input had adc_val[0]=0x100000 * 2.0 gain => 0x200000; Ch 32..39 (AES IN) must be 0
  check(meters[0] == 32'h00200000, "Input meter[0] reflects AD_REVERSED + 2.0x Q4.20 gain");
  check(meters[32] == 32'd0 && meters[39] == 32'd0, "AES IN meter slots 32..39 are zero");
  // Output meter[40] (RX phys 0) non-zero; meter[44] (mapped from 0xFF) == 0; meter[45] (ch_map[5]=3) non-zero.
  check(meters[40] > 32'd0, "Output meter[40] non-zero");
  check(meters[44] == 32'd0, "Output meter[44] (mapped from 0xFF) is silent");
  check(meters[45] > 32'd0, "Output meter[45] (cross-word ch_map[5]=3) non-zero");
  $display("PASS [8] ACT_ST swap, non-contiguous ch_map (incl. 0xFF & cross-word), +6dB Q4.20 gain, 68-slot burst meters verified");

  // TEST 9: AES3_A_TXP biphase-mark decoded Channel Status Byte 0 == 0x91 (Pro, PCM, No Emphasis, 48 kHz).
  check(aes_cs_done && aes_cs_byte0 == 8'h91, "AES3_A_TXP BMC-decoded Channel Status Byte 0 == 0x91");
  $display("PASS [9] AES3_A_TXP BMC-decoded Channel Status Byte 0 == 0x%02x verified", aes_cs_byte0);

  // TEST 10: 96 kHz double-rate switch (converter clocks, sample counter, loopback audio).
  // Use a new ADC value so the check proves live 96 kHz ADC capture, not a stale 48 kHz frame.
  adc_val[0] = 24'h080000;
  spi_w32(REG_RATE, 32'd1);
  #200000; // 200 us: phase reset and new clocks settle
  @(posedge ad_bclk); rt0 = $realtime; @(posedge ad_bclk); rt1 = $realtime;
  check((rt1 - rt0) > 39.0 && (rt1 - rt0) < 42.0, "96k AD_BCLK period ~40.7 ns");
  @(posedge da_bclk); rt0 = $realtime; @(posedge da_bclk); rt1 = $realtime;
  check((rt1 - rt0) > 39.0 && (rt1 - rt0) < 42.0, "96k DA_BCLK period ~40.7 ns");
  @(posedge ad_mclk); rt0 = $realtime; @(posedge ad_mclk); rt1 = $realtime;
  check((rt1 - rt0) > 39.0 && (rt1 - rt0) < 42.0, "96k AD_MCLK period ~40.7 ns (24.576 MHz)");
  @(posedge da_mclk); rt0 = $realtime; @(posedge da_mclk); rt1 = $realtime;
  check((rt1 - rt0) > 39.0 && (rt1 - rt0) < 42.0, "96k DA_MCLK period ~40.7 ns (24.576 MHz)");
  @(posedge ad_fsync); rt0 = $realtime; @(posedge ad_fsync); rt1 = $realtime;
  check((rt1 - rt0) > 10200.0 && (rt1 - rt0) < 10650.0, "96k AD_FSYNC period ~10.4 us (96 kHz)");
  @(posedge da_fsync); rt0 = $realtime; @(posedge da_fsync); rt1 = $realtime;
  check((rt1 - rt0) > 10200.0 && (rt1 - rt0) < 10650.0, "96k DA_FSYNC period ~10.4 us (96 kHz)");

  spi_r32(REG_ST_NOW, st0);
  #1000000; // 1 ms
  spi_r32(REG_ST_NOW, st1);
  check((st1 - st0) >= 92 && (st1 - st0) <= 100, "96k sample counter advances ~96 per ms");

  // Existing stream tables stay active: TX sends Port A -> Port B RX at 96 kHz.
  spi_r32(REG_CNT_RX_ACC, r);
  #2500000; // 2.5 ms for packets and jitter buffer
  // Discard the first meter peak window, which still contains the rate-switch edge.
  spi_w32(REG_METER_CTRL, 32'd1);
  #45000;
  spi_r32(REG_METER_CTRL, r);
  #1000000; // 1 ms of stable 96 kHz audio
  spi_w32(REG_METER_CTRL, 32'd1);
  #45000;
  spi_r32(REG_METER_CTRL, r);
  check(r[0] == r[1], "96k meter snapshot ack matched");
  spi_r32(REG_METER_BASE + 32'd0, r2);
  check(r2 == 32'h00100000, "96k input meter[0] tracks live ADC value at +6 dB");
  spi_r32(REG_METER_BASE + 32'd40, st_loaded);
  check(st_loaded >= 32'h000F0000 && st_loaded <= 32'h00110000, "96k output meter[40] carries looped audio");
  spi_r32(REG_CNT_RX_ACC, r2);
  check(r2 > r + 8, "96k SoundGrid RX accepted audio packets");
  check(dac_cap[0] == 24'h100000, "96k DAC output 0 carries live looped audio (0x100000)");
  $display("PASS [10] 96 kHz clocks, sample counter, DAC output and loopback audio verified (st=%0d/ms, out=%0x)", st1 - st0, st_loaded);

  // TEST 11: the link poller, and the processor's bus afterwards.
  phy_on = 1;
  spi_w32(REG_LINK, {21'd0, 1'b1, 5'd2, 5'd1}); // PHY 1 is port A, PHY 2 port B
  #200000;
  spi_r32(REG_LINK, r);
  check(r[2:0] == 3'b111, "both links seen");
  phy_link = 2'b10; #180000;
  spi_r32(REG_LINK, r);
  check(r[2:0] == 3'b110, "link of A gone within 0.18 ms");
  phy_link = 2'b01; #180000;
  spi_r32(REG_LINK, r);
  check(r[2:0] == 3'b101, "link of B gone, A back");
  spi_w32(REG_LINK, 32'd0);
  spi_w32(REG_LINK, {21'd0, 1'b1, 5'd9, 5'd1}); // nobody has address 9: the bus reads all ones
  #200000;
  spi_r32(REG_LINK, r);
  check(r[2:0] == 3'b101, "no answer is no link");
  spi_w32(REG_LINK, 32'd0);
  while (dut.link_busy) begin check(!(dut.link_oe && mdio_drv_en), "never two that drive the bus"); #20; end
  check(!mdio_drv_en, "no PHY drives the bus when the processor gets it");
  phy_on = 0; #1000;
  spi_w32(REG_PHY_MDIO, 32'h00000005); #200;
  check(phy_mdc === 1'b1 && phy_mdio === 1'b0, "the processor has the bus again");
  spi_w32(REG_PHY_MDIO, 32'h00000000);
  $display("PASS [11] link poller: both PHYs, a pulled cable within 0.18 ms, no answer is no link");

  // TEST 12: three streams, of which one changes the port again and again. Each must go on
  // without a hole: every packet begins where the last one of the stream has ended.
  loop_ab = 0;
  spi_w32(REG_CTRL, 32'h000000f8); // both ports send and receive
  streams(2'b00, 32'd2); #300000;
  watch = 1;
  for (i = 0; i < 24; i = i + 1) begin
   streams({1'b0, ~i[0]}, 32'd6);
   #(1000 * i + 20000);
  end
  watch = 0;
  check(holes == 0 && sent > 100, "moving a stream costs no packet");
  $display("PASS [12] 24 moves of a stream between the ports, %0d packets of 3 streams, %0d holes", sent, holes);
  // The same with a swap that empties the queues: the bench must notice it.
  holes = 0; watch = 1;
  for (i = 0; i < 24; i = i + 1) begin
   streams({1'b0, ~i[0]}, 32'd2);
   #(1000 * i + 20000);
  end
  watch = 0;
  check(holes > 0, "a swap that empties the queues is seen as holes");
  // A stream that is switched off while it waits is not sent, and the others go on.
  streams(2'b00, 32'd2); #300000;
  holes = 0; watch = 1; streams(2'b10, 32'd6); #400000; watch = 0;
  check(holes == 0 && !dut.portb.busy, "a refused stream stops, the others go on");
  $display("PASS [13] emptied queues are noticed, a refused stream leaves the others alone");

  // TEST 14: a control frame that waits for a port when that is switched off must not block the other port.
  spi_w32(REG_CTRL, 32'h000000e8); // A sends nothing
  spi_w32(REG_TX_CTRL, 32'd60);    // a frame for A
  #20000;
  spi_r32(REG_TX_CTRL, r);
  check(r[0] == 1'b0, "the frame for the port that is off is dropped");
  known = 0; r2 = dut.sent_b;
  spi_w32(REG_TX_CTRL, 32'd60 | (32'd1 << 11));
  #60000;
  spi_r32(REG_TX_CTRL, r);
  check(r[0] == 1'b0 && dut.sent_b == r2 + 32'd1, "the next one leaves at the other port");
  // Switched off while a control frame is on the wire: it ends whole, then the buffer is free.
  spi_w32(REG_CTRL, 32'h000000f8); streams(2'b00, 32'd2);
  spi_w32(REG_TX_TABLE_BASE, 32'd0); spi_w32(REG_TX_TABLE_BASE + 16, 32'd0); spi_w32(REG_TX_TABLE_BASE + 32, 32'd0);
  spi_w32(REG_ACT_CTRL, 32'd2); #100000;
  r2 = dut.sent_a;
  spi_w32(REG_TX_CTRL, 32'd1518);
  #20000; check(dut.porta.ctrl_busy, "the long frame is on the wire");
  spi_w32(REG_CTRL, 32'h000000e8);
  #20000; check(dut.sending, "and keeps the buffer");
  #120000; check(!dut.sending && dut.sent_a == r2 + 32'd1, "until it has left whole");
  $display("PASS [14] a port that is switched off does not keep the control buffer");

  if (errors == 0) begin
   $display("ALL 14 INTEGRATED FPGA TESTS PASSED");
  end else begin
   $display("INTEGRATED FPGA TESTS FAILED: %0d errors", errors);
   $fatal(1);
  end
  $finish;
 end
endmodule
