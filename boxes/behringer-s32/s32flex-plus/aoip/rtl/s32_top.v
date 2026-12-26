// Copyright (c) 2026 S32 AoIP port contributors
// Portions from ATSB AoIP (PolyForm Noncommercial 1.0.0, Copyright (c) 2026
// Norman Alié, Rieger Gergő and the OpenStagebox contributors) and S32 hardware facts from
// s32flex-plus (GPL-3.0-only) and OpenAudioFPGA (GPL-3.0): facts only, no code.
//
// S32 ECP5 top: pads, clocks, resets and what is held safe. 32 inputs (AD_DATA0..3), 16 analog outputs (DA_DATA0..1), two Ethernet ports (s32_network.v). The program runs on the GD32F303 and
// reaches the registers over SPI (s32_regs.v). Converters and PHYs stay in reset until it sets the release bits in R_CLKCTL (bit 3 converters, bit 4 PHYs).
//
// PORT_B: 0 keeps the transmitter of port B low, takes nothing from its receiver and tells the program that it has no link, whatever its PHY says. Its pins have never carried a frame
// (docs/port-plan.md).
module top #(
    parameter RXPHASE = 1,
    parameter GATE = 16000000,
    parameter PORT_B = 0
)(
    input fpgaclk,
    input PLL_OUT,
    input PLL_AUX,
    output PLL_IN,
    output PLL_nCS,
    output PLL_CCLK,
    output PLL_CDATA,
    input SPI_nCS,
    input SPI_CLK,
    input SPI_MOSI,
    output SPI_MISO,
    input MCU_PLL_nCS,
    input MCU_PA4,
    input MCU_PA2,
    output AD_MCLK,
    output AD_BCLK,
    output AD_FSYNC,
    input AD_DATA0,
    input AD_DATA1,
    input AD_DATA2,
    input AD_DATA3,
    output AD_nRESET,
    output DA_MCLK,
    output DA_BCLK,
    output DA_FSYNC,
    output DA_DATA0,
    output DA_DATA1,
    output DA_nRESET,
    output P16_A_TXP,
    output P16_A_TXM,
    output P16_B_TXP,
    output P16_B_TXM,
    output AES3_A_TXP,
    output AES3_A_TXM,
    output AES3_B_TXP,
    output AES3_B_TXM,
    output ADAT1_TX,
    output ADAT2_TX,
    output phy_rst_n_out,
    output phy_mdc_out,
    inout phy_mdio,
    output aes50a_rmii_clk_out,
    output aes50a_rmii_tx_en_out,
    output aes50a_rmii_txd_0_out,
    output aes50a_rmii_txd_1_out,
    input aes50a_rmii_crs_dv_in,
    input aes50a_rmii_rxd_0_in,
    input aes50a_rmii_rxd_1_in,
    input aes50a_clk1_rx_in,
    output aes50a_clk1_rx_nen_out,
    output aes50a_clk1_tx_en_out,
    output aes50a_clk1_tx_out,
    input aes50a_clk2_rx_in,
    output aes50a_clk2_rx_nen_out,
    output aes50a_clk2_tx_en_out,
    output aes50a_clk2_tx_out,
    output aes50b_rmii_clk_out,
    output aes50b_rmii_tx_en_out,
    output aes50b_rmii_txd_0_out,
    output aes50b_rmii_txd_1_out,
    input aes50b_rmii_crs_dv_in,
    input aes50b_rmii_rxd_0_in,
    input aes50b_rmii_rxd_1_in,
    input aes50b_clk1_rx_in,
    output aes50b_clk1_rx_nen_out,
    output aes50b_clk1_tx_en_out,
    output aes50b_clk1_tx_out,
    input aes50b_clk2_rx_in,
    output aes50b_clk2_rx_nen_out,
    output aes50b_clk2_tx_en_out,
    output aes50b_clk2_tx_out
`ifdef SIM
    , input sim_clk100, input sim_clk16
`endif
);

    // ---------------------------------------------------------------- clocks
    wire clk100, clk50, clk16, locked;
`ifdef SIM
    assign clk100 = sim_clk100;
    assign clk16 = sim_clk16;
    reg clk50r = 0;
    always @(posedge clk100) clk50r <= ~clk50r;
    assign clk50 = clk50r;
    assign locked = 1'b1;
`else
    s32_pll pll (.clk16(fpgaclk), .clk100(clk100), .clk50(clk50), .locked(locked));
    assign clk16 = fpgaclk;
`endif

    // Reset of the 16 MHz register block, released a few cycles after lock.
    reg [3:0] rstc = 0;
    always @(posedge clk16) begin
        if (!locked) rstc <= 0;
        else if (!rstc[3]) rstc <= rstc + 1'b1;
    end
    wire resetn16 = rstc[3];

    // ---------------------------------------------------------------- PLL reference / CS2000
    wire [17:0] rate;
    wire [23:0] trim;                    // read by nobody, like cs_done, rounds and led: they go when the gateware changes anyway, as without them the placement is another one
    wire [4:0] clkctl;
    wire [55:0] ref_step;
    wire wclk, tick;
    wire [31:0] st;
    wire [8:0] cyc;
    s32_refclk refclk (.clk100(clk100), .enable(locked), .step16(ref_step), .ref64(PLL_IN));
    wire cs_done;
    s32_cs2000 cs2000 (.clk(clk50), .ready(locked), .cs_n(PLL_nCS),
                       .cclk(PLL_CCLK), .cdata(PLL_CDATA), .done(cs_done));

    wire pll_clk = PLL_OUT;

    // Heartbeat of PLL_OUT in the 16 MHz domain: a stopped PLL drops the
    // converter release, so the converters go back to reset.
    reg [7:0] pdiv = 0;
    always @(posedge pll_clk) pdiv <= pdiv + 1'b1;
    (* async_reg = "true" *) reg [2:0] pb_s = 0;
    reg [9:0] ptime = 0;
    reg pll_ok = 0;
    always @(posedge clk16) begin
        pb_s <= {pb_s[1:0], pdiv[7]};
        if (!locked) begin ptime <= 0; pll_ok <= 0; end
        else if (pb_s[1] != pb_s[2]) begin ptime <= 0; pll_ok <= 1; end
        else if (ptime != 10'h3FF) ptime <= ptime + 1'b1;
        else pll_ok <= 0;
    end

    wire converters_released = clkctl[3] & locked & pll_ok;
    wire phy_release = clkctl[4] & locked;
    assign AD_nRESET = converters_released;
    assign DA_nRESET = converters_released;
    assign phy_rst_n_out = phy_release;

    // ---------------------------------------------------------------- RMII pads and clock
    reg tgl = 0;
    always @(posedge clk100) tgl <= ~tgl;
    reg rclk0 = 0;
    always @(posedge clk100) rclk0 <= ~tgl;
    assign aes50a_rmii_clk_out = rclk0;
    assign aes50b_rmii_clk_out = rclk0;

    // Held safe because nothing here serves them: the clock pairs of AES50 (receivers and transmitters off), P16, ADAT and, below, AES3 (outputs low). They could become features later.
    assign {aes50a_clk1_rx_nen_out, aes50a_clk2_rx_nen_out,
            aes50b_clk1_rx_nen_out, aes50b_clk2_rx_nen_out} = 4'hf;
    assign {aes50a_clk1_tx_en_out, aes50a_clk1_tx_out, aes50a_clk2_tx_en_out, aes50a_clk2_tx_out,
            aes50b_clk1_tx_en_out, aes50b_clk1_tx_out, aes50b_clk2_tx_en_out, aes50b_clk2_tx_out} = 8'd0;
    assign {P16_A_TXP, P16_A_TXM, P16_B_TXP, P16_B_TXM, ADAT1_TX, ADAT2_TX} = 6'd0;

    // Pins that the processor drives and nothing here needs: sampled,
    // so that synthesis keeps them as inputs.
    (* keep *) reg [2:0] unused_in = 0;
    always @(posedge clk16) unused_in <= {MCU_PLL_nCS, MCU_PA4, MCU_PA2};

    // ---------------------------------------------------------------- both Ethernet ports
    wire [3:0] rxphase;
    wire [47:0] mac;
    wire mdns_b, rx_port, rx_pop, tx_we, tx_send, tx_busy, tx_port, tx_on;
    wire [1:0] rx_waits;
    wire [10:0] rx_len, tx_len;
    wire [31:0] rx_ts, rx_data, tx_data, counters, rx_check;
    wire [8:0] rx_tc, rx_addr, tx_addr;
    wire [7:0] rx_twins;
    wire [1:0] link;                     // of each port, 16 MHz; that of B is 0 without PORT_B
    // The audio listens to the frames and has a sender of its own for both ports.
    wire [1:0] f_start, f_stb, f_end, f_ok, us, group, udp;
    wire [23:0] f_at, f_len;
    wire [15:0] f_b;
    wire [31:0] uport;
    wire a_hold, q_idle, a_txen, b_txen;
    wire [1:0] a_txd, b_txd;
    s32_network #(.RXPHASE(RXPHASE), .PORT_B(PORT_B)) network (
        .clk100(clk100), .tgl(tgl), .clk16(clk16),
        .a_dv(aes50a_rmii_crs_dv_in), .a_rxd({aes50a_rmii_rxd_1_in, aes50a_rmii_rxd_0_in}),
        .a_txen(aes50a_rmii_tx_en_out), .a_txd({aes50a_rmii_txd_1_out, aes50a_rmii_txd_0_out}),
        .b_dv(aes50b_rmii_crs_dv_in), .b_rxd({aes50b_rmii_rxd_1_in, aes50b_rmii_rxd_0_in}),
        .b_txen(aes50b_rmii_tx_en_out), .b_txd({aes50b_rmii_txd_1_out, aes50b_rmii_txd_0_out}),
        .rxphase(rxphase), .mac(mac), .mdns_b(mdns_b), .link_b(link[1]), .st(st), .cyc(cyc),
        .rx_port(rx_port), .rx_waits(rx_waits), .rx_len(rx_len), .rx_ts(rx_ts), .rx_tc(rx_tc), .rx_addr(rx_addr), .rx_data(rx_data), .rx_pop(rx_pop),
        .counters(counters), .rx_check(rx_check), .rx_twins(rx_twins),
        .tx_we(tx_we), .tx_addr(tx_addr), .tx_data(tx_data), .tx_send(tx_send), .tx_len(tx_len), .tx_port(tx_port), .tx_busy(tx_busy), .tx_on(tx_on),
        .f_start(f_start), .f_stb(f_stb), .f_at(f_at), .f_b(f_b), .f_end(f_end), .f_ok(f_ok), .f_len(f_len), .us(us), .group(group), .udp(udp), .uport(uport),
        .aud_hold(a_hold), .q_idle(q_idle), .aud_txen({b_txen, a_txen}), .aud_txd({b_txd, a_txd})
    );

    // ---------------------------------------------------------------- MDIO (PHY 0 and 3)
    wire mdo, mdoe, mdi, mdio_mdc;
    wire [255:0] phy_regs;
    wire [7:0] rounds;
    wire [1:0] phy_link;
    wire init_done, init_mdc, init_mdo, init_mdoe;
    wire poll_mdc, poll_mdo, poll_mdoe;
    // First remove KSZ8081 broadcast mode on both PHYs, then poll them.
`ifdef SIM
    localparam integer MDIO_WAIT = 2000;      // short wait in simulation only
`else
    localparam integer MDIO_WAIT = 2000000;   // 20 ms after PHY reset
`endif
    mdio_init #(.WAIT_CYCLES(MDIO_WAIT)) mi (
        .clk(clk100), .run(phy_release), .done(init_done),
        .mdc(init_mdc), .mdo(init_mdo), .mdoe(init_mdoe));
    assign mdio_mdc = init_done ? poll_mdc : init_mdc;
    assign mdo = init_done ? poll_mdo : init_mdo;
    assign mdoe = init_done ? poll_mdoe : init_mdoe;
    assign phy_mdio = (phy_release && mdoe) ? mdo : 1'bz;
    assign mdi = phy_mdio;
    mdio_poll #(.PHY0_ADDR(5'd0), .PHY1_ADDR(5'd3)) mp (
        .clk(clk100), .enable(phy_release & init_done),
        .mdc(poll_mdc), .mdo(poll_mdo), .mdoe(poll_mdoe), .mdi(mdi),
        .regs(phy_regs), .rounds(rounds), .link(phy_link)
    );
    assign phy_mdc_out = mdio_mdc & phy_release;
    // Speed as the PHY says it, of port B too when that is off: so the console shows whether its PHY is there. The links are brought to 16 MHz.
    reg [5:0] speed = 0;
    reg [1:0] lk1 = 0, lk2 = 0;
    always @(posedge clk16) begin
        speed <= {phy_regs[16*15 +: 3], phy_regs[16*7 +: 3]};
        lk1 <= phy_link; lk2 <= lk1;
    end
    assign link = {PORT_B != 0 && lk2[1], lk2[0]};

    // ---------------------------------------------------------------- registers / queues
    wire [767:0] adc_v;
    wire [383:0] aud_dac;
    wire adc_new;
    wire [15:0] adda_frames;
    wire adda_seat;
    wire [7:0] dac_cell;
    wire [15:0] adc_spare;
    wire mcu_run;
    wire [3:0] led;
    wire aud_we, aud_re;
    wire [4:0] aud_a;
    wire [31:0] aud_wd, aud_rd;
    wire aud_busy;
    wire pre_ok;
    wire [31:0] pll_mon_m;

    // Converter frame heartbeat in the 16 MHz domain: at least one TDM
    // frame every 100 us (1600 clk16 cycles). The outputs may only open
    // while R_MCU_RUN is set and the converter frames are alive.
    reg [10:0] aw = 11'h7FF;
    always @(posedge clk16) if (adc_new) aw <= 0; else if (aw != 11'h7FF) aw <= aw + 1'b1;
    wire adda_alive = aw < 11'd1600;
    wire run = mcu_run & adda_alive;

    s32_regs #(.RXPHASE(RXPHASE), .CLK_HZ(16000000)) regs (
        .clk16(clk16), .resetn16(resetn16), .clk_spi(clk100),
        .spi_cs(SPI_nCS), .spi_sck(SPI_CLK), .spi_mosi(SPI_MOSI), .spi_miso(SPI_MISO),
        .rx_port(rx_port), .mdns_b(mdns_b), .rx_waits(rx_waits), .rx_len(rx_len), .rx_ts(rx_ts), .rx_tc(rx_tc),
        .rx_addr(rx_addr), .rx_data(rx_data), .rx_pop(rx_pop), .rx_twins(rx_twins),
        .tx_we(tx_we), .tx_addr(tx_addr), .tx_data(tx_data),
        .tx_send(tx_send), .tx_len(tx_len), .tx_port(tx_port), .tx_busy(tx_busy), .tx_on(tx_on),
        .link(link), .speed(speed), .counters(counters),
        .pll_mon(pll_mon_m),
        .rx_check(rx_check),
        .tick(tick), .st(st), .cyc(cyc),
        .aud_we(aud_we), .aud_re(aud_re), .aud_a(aud_a), .aud_wd(aud_wd), .aud_rd(aud_rd),
        .rate(rate), .trim(trim), .clkctl(clkctl), .wclk(wclk),
        .mcu_run(mcu_run), .led(led), .rxphase(rxphase), .adda_seat(adda_seat),
        .mac(mac),
        .adda_frames(adda_frames), .dac_cell(dac_cell), .adc_spare(adc_spare),
        .pre_ok(pre_ok), .ref_step(ref_step)
    );

    // ---------------------------------------------------------------- audio PLL monitor
    pll_mon #(.GATE(GATE)) pm (.clk(clk16), .pll_out(pll_clk), .wclk(wclk), .mon(pll_mon_m));

    // ---------------------------------------------------------------- converters
    wire ad_mclk, ad_bclk, ad_fs, da_dout, da_dout1;
    wire da_out = converters_released ? da_dout : 1'b0;
    wire da_out1 = converters_released ? da_dout1 : 1'b0;
    assign AD_MCLK = ad_mclk; assign AD_BCLK = ad_bclk; assign AD_FSYNC = ad_fs;
    assign DA_MCLK = ad_mclk; assign DA_BCLK = ad_bclk; assign DA_FSYNC = ad_fs;
    assign DA_DATA0 = da_out;
    assign DA_DATA1 = da_out1;

    reg tick_d = 0;
    always @(posedge clk16) tick_d <= tick;

    adda ad (
        .aclk(pll_clk), .dbl(clkctl[2]), .cfg(8'h0B),
        .mclk(ad_mclk), .bclk(ad_bclk), .fs(ad_fs), .dout(da_dout), .dout1(da_dout1),
        .din(AD_DATA0), .din1(AD_DATA1), .din2(AD_DATA2), .din3(AD_DATA3),
        .c16(clk16), .hold(aud_busy), .adc(adc_v), .adc_new(adc_new),
        .dac(aud_dac), .dac_upd(tick_d), .frames(adda_frames),
        .seat_t(adda_seat), .mute(~run),
        .dac_cell(dac_cell), .spare_n(adc_spare)
    );

    // ---------------------------------------------------------------- audio path
    audio au (
        .c16(clk16), .tick(tick), .st(st), .rate(rate),
        .reg_we(aud_we), .reg_re(aud_re), .reg_a(aud_a), .reg_wd(aud_wd), .reg_rd(aud_rd),
        .adc(adc_v), .dac(aud_dac),
        .busy(aud_busy), .trims(pre_ok), .link_b(link[1]),
        .clk(clk100),
        .rx_start(f_start), .rx_stb(f_stb), .rx_at(f_at), .rx_b(f_b),
        .rx_end(f_end), .rx_ok(f_ok), .rx_len(f_len),
        .rx_us(us), .rx_group(group), .rx_udp(udp), .rx_port(uport),
        .tx_en(tgl), .txq_idle(q_idle), .tx_hold(a_hold),
        .txen(a_txen), .txd(a_txd), .txen_b(b_txen), .txd_b(b_txd)
    );

    assign AES3_A_TXP = 1'b0;
    assign AES3_A_TXM = 1'b0;
    assign AES3_B_TXP = 1'b0;
    assign AES3_B_TXM = 1'b0;

endmodule
