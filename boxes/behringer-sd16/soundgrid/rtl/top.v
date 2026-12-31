// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// SD16 on a SoundGrid network: 16 inputs, 12 outputs, gain and 48 V. This file only connects: pads, clocks, resets, the buses of the
// controller, JTAG. The whole picture: boxes/behringer-sd16/soundgrid/docs/architecture.md.
//
//  - Ethernet: one RMII MAC (eth_rxq, eth_txq) connected to the RV32IC processor (soc.v), which runs the firmware fw/. It uses
//    port A, or port B, the backup, when A has lost its link (port_select.v). Only the port in use ever sends;
//  - register bus of the MCU (mcu_bus.v): same answers as the official gateware, so that the original MCU starts and
//    drives the LEDs; the SPI bus of the peripherals is only listened to;
//  - state, firmware console and MCU console read back over JTAG (USER1, 13,312 bits,
//    tools/diagnostics/sd8_read.py).
//  - audio clock: word clock to the CS2000 PLL (rtl/audio), which the MCU configures through the FPGA; the output of
//    the PLL is measured and clocks the converters.
//  - ADDA board (rtl/audio/adda.v, boxes/behringer-sd8/docs/audio-converters-and-preamps.md): TDM clocks and data
//    of the converters; their control ports and the preamp chain are switched to the peripheral bus of the MCU
//    according to its register 0x0B, like the PLL; gain and 48 V reach the MCU through the auxiliary mailbox of
//    port A, filled by the firmware;
//  - debug registers written over JTAG (USER2, tools/diagnostics/sd8_poke.py): TDM format, local loop, test signal,
//    preamp commands without a controller.
// All the other balls stay inputs.
//
// Outputs 9 to 12 are two AES3 pairs on the balls that lead to the ULTRANET sockets. AES_PINS_OFF (macro, set by AES_PINS=0 of the
// build script) leaves out those four pads and nothing else: the balls are then inputs with a pull-down, like every unused one.
// A macro and not a parameter, because a port that exists is never an unused ball.
// FPGA_SETS_PLL: the clock chip gets its settings and 64 x Fs from the FPGA and hears nothing of the controller (boxes/shared/lattice/rtl/clock_chip.v), for a board on which it gives no clock else.
// PREAMP_WORD_LINE: one line more, ada_word_n, low while a word goes to the preamps; its rise is the latch pulse of boards whose latch rests high (SD8 and SD16 revision B, DL8).
// MCU_PLL: what register 0x0B holds while the controller talks to the PLL, 0 on the SD8 and SD16.
// NO_JTAG: nothing for a JTAG adapter, on a board whose gateware leaves no room for it. FEW_BLOCK_RAMS: soc.v, rtl/audio/audio.v.
// WIDE_AUDIO: a box with 32 inputs and 16 outputs (DL32), rtl/audio/audio.v. The inputs come on four lines, the outputs leave on two, and the converter link is that of the S32
// (boxes/behringer-s32/s32flex-plus/aoip/rtl/adda_s32.v), whose converter board it has. DAC_SINGLE: the converters on those two lines have been set up for 44.1 and 48 kHz by the
// original controller, and no line of the FPGA reaches their registers: at 88.2 and 96 kHz they get zeros (adda_s32.v).
// NO_SWITCH: the box has no OUT switch, and what its controller puts into the two bits of register 0x0E that say its position on an SD16 locks nothing.
// KSZ_PHYS: network chips that may be KSZ8081, at addresses that are looked for: boxes/shared/lattice/rtl/mdio_init.v and mdio_poll.v take the place of mdio_poll.v. FAULT_MUTES: mcu_bus.v.
`ifdef NO_SWITCH
`define ON_17_24 1'b0
`else
`define ON_17_24 r0e[15]
`endif
`ifdef KSZ_PHYS
`define SPEED_AT 0
`else
`define SPEED_AT 2
`endif
`ifdef WIDE_AUDIO
`define TP_ADC 767
`define TP_FAR 191
`define TP_AUD 6
`else
`define TP_ADC 383
`define TP_FAR 95
`define TP_AUD 4
`endif
`ifndef MCU_PLL
`define MCU_PLL 3'd0
`endif
module top #(
    parameter RXPHASE = 1,               // sampling instant of the reception at power-up, of both ports: rtl/eth/rmii_in.v
    parameter PORTW = 26,                // times of the choice of the port, see rtl/eth/port_select.v
    parameter RSTW = 22,                 // length of the reset of the PHYs: 2^RSTW cycles of 100 MHz, 42 ms
    parameter GATE = 16000000,           // measurement gate of the PLL, in cycles of 16 MHz
    parameter DAC_IDLEW = 18,            // quiet time of the controller's bus before the DAC is written (dac_speed)
    parameter LOCKW = 24,                // time on 17-24 that locks the preamps until power-off, 2^LOCKW cycles of 16 MHz: 1 s
    parameter NET = 1,                   // 1: IPv4 and ARP frames reach the processor, for the web page. 0 with a program built with NET=0
    parameter CHAIN = 144,               // bits of the preamp chain, 9 for each input: 144 for an SD16, 72 for an SD8 (fw/box.h)
    parameter NO_PREAMPS = 0)(             // 1: gain relays and 48 V off whatever happens (VARIANT=no-preamps of the build script)
    input fpgaclk,
    output phy0_rclk, output phy0_txen, output [1:0] phy0_txd,
    input phy0_dv, input phy0_err, input [1:0] phy0_rxd,
    output phy1_rclk, output phy1_txen, output [1:0] phy1_txd,
    input phy1_dv, input phy1_err, input [1:0] phy1_rxd,
    output n_phyrst, output phymdc, inout phymdio,
    input spi_clk, input sel0_n, input sel1_n, input spi_mosi, inout spi_miso,
    input u1tx, input u1rx,
    // audio PLL CS2000: word clock supplied, configuration port, recovered clock
    output pll_in, output pll_cs_n, output pll_din, output pll_sck, input pll_out,
    // ADDA board: converters (TDM), control ports and preamp chain (74HCT595)
    output mclk, output bclk, output fsync, input adc_d0, input adc_d1, output dac_d0,
    output ada_sclk, output ada_sdout, output ada_slat, output ada_soen_n,
`ifdef PREAMP_WORD_LINE
    output ada_word_n,
`endif
    output cs_ad_n, output cs_da_n, output adda_rst_n
`ifndef AES_PINS_OFF
    // ULTRANET sockets: pair A carries outputs 9 and 10, pair B 11 and 12 (rtl/audio/aes3_tx.v)
    , output aes_a_p, output aes_a_n, output aes_b_p, output aes_b_n
`endif
`ifdef DAC_CARD
    // the converters of the outputs on a board of their own, with clocks and a reset of their own: bit 27 of register 0x0E, as bit 28 for the others
    , output dac_mclk, output dac_bclk, output dac_fsync, output dac_rst_n
`endif
`ifdef WIDE_AUDIO
    , input adc_d2, input adc_d3, output dac_d1              // inputs 17 to 24 and 25 to 32, outputs 9 to 16
`endif
`ifdef SMI_OFF
    , input smi_off                      // 1: MDC and MDIO stay at 0, as in the original of a board with such a line
`endif
`ifdef STEREO_LINES
    // stereo converters at the outputs, two channels a line (boxes/shared/audio/stereo_out.v)
    , output st_mclk, output st_bclk, output st_lrck, output [`STEREO_LINES-1:0] st_d
`endif
`ifdef SIM
    , input sim_clk100, input sim_clk16, output [1023:0] sim_dbg,
    input sim_drck, input sim_shift, output sim_tdo
`endif
    );

    localparam MAGIC = 32'h53475630;     // "SGV0"
    localparam HDR = 1024;               // state bits before the logs

    // ---------------------------------------------------------------- clocks
    // clk16: the crystal as it is (processor, MCU bus). clk: 100 MHz from the DCM (Ethernet).
    wire clk, locked, clk16;
`ifdef SIM
    assign clk = sim_clk100;
    assign clk16 = sim_clk16;
    assign locked = 1'b1;
`else
    wire clkfx, c16i;
    IBUFG ib16 (.I(fpgaclk), .O(c16i));
    BUFG bg16 (.I(c16i), .O(clk16));
    DCM_SP #(.CLKIN_PERIOD(62.5), .CLKFX_MULTIPLY(25), .CLKFX_DIVIDE(4),
             .CLK_FEEDBACK("NONE"), .STARTUP_WAIT("FALSE"))
        dcm (.CLKIN(c16i), .CLKFB(1'b0), .RST(1'b0), .PSEN(1'b0), .PSCLK(1'b0),
             .PSINCDEC(1'b0), .DSSEN(1'b0), .CLKFX(clkfx), .LOCKED(locked));
    BUFG bg (.I(clkfx), .O(clk));
`endif

    // tgl toggles at 100 MHz: the RMII clock (50 MHz) is its copy delayed by one cycle.
    reg tgl = 0;
    always @(posedge clk) tgl <= ~tgl;
    // In the flip-flops of the pads: the PHY times both directions from this clock, so its delay must be the same in
    // every build. No KEEP here: it makes MAP leave the flip-flop in the fabric, with a warning only, and the delay
    // then moved by 3 ns from one build to the next. ise/top.xst already keeps equal registers apart.
    (* IOB = "TRUE" *) reg rclk0 = 0;
    (* IOB = "TRUE" *) reg rclk1 = 0;
    always @(posedge clk) begin rclk0 <= ~tgl; rclk1 <= ~tgl; end
    assign phy0_rclk = rclk0;
    assign phy1_rclk = rclk1;

    // Reset of the PHYs: held at 0 for a while after the DCM locks, with the clock present.
    reg [RSTW:0] rstc = 0;
    always @(posedge clk) if (!locked) rstc <= 0; else if (!rstc[RSTW]) rstc <= rstc + 1'b1;
    assign n_phyrst = rstc[RSTW];

    // Reset of the processor: released shortly after the DCM, in the 16 MHz domain.
    reg [7:0] cr = 0;
    reg [1:0] lks = 0;
    always @(posedge clk16) begin
        lks <= {lks[0], locked};
        if (!lks[1]) cr <= 0; else if (!cr[7]) cr <= cr + 1'b1;
    end
    wire resetn = cr[7];

    // ---------------------------------------------------------------- RMII reception
    // Both ports are received all the time, each with its own phase; port_select passes on the one in use.
    wire [3:0] rxphase;                  // 16 MHz domain, nearly static: bits 1:0 port A, 3:2 port B
    wire en_a, en_b, rx_en, other_en, use_b, link_used, port_b, heard_t, tx_any;
    wire [2:0] s_a, s_b, s0, other_s;    // {dv, d}
    wire [3:0] p0, p1;                   // {err, dv, d}
    wire [1:0] link;                     // from the PHYs, brought to 16 MHz below
    rmii_in #(.PHASE(RXPHASE)) ia (.clk(clk), .tgl(tgl), .pad({phy0_err, phy0_dv, phy0_rxd}), .phase(rxphase[1:0]), .en(en_a), .s(s_a), .raw(p0));
    rmii_in #(.PHASE(RXPHASE)) ib (.clk(clk), .tgl(tgl), .pad({phy1_err, phy1_dv, phy1_rxd}), .phase(rxphase[3:2]), .en(en_b), .s(s_b), .raw(p1));
    port_select #(.TW(PORTW)) ps (.c16(clk16), .link(link), .heard_t(heard_t), .use_b(use_b), .link_used(link_used), .clk(clk), .tgl(tgl), .tx_any(tx_any), .port_b(port_b),
                 .en_a(en_a), .s_a(s_a), .en_b(en_b), .s_b(s_b), .rx_en(rx_en), .rx_s(s0), .other_en(other_en), .other_s(other_s));
    sg_listen sl (.clk(clk), .en(other_en), .dv(other_s[2]), .d(other_s[1:0]), .heard_t(heard_t));

    wire [47:0] mac;
    wire [31:0] st;
    wire [15:0] n_good, n_bad, n_lost, n_sent;
    wire f_end, f_ok;                    // end of a received frame, and CRC right
    wire rx_avail, rx_pop, tx_we, tx_send, tx_busy;
    wire [10:0] rx_len, tx_len;
    wire [9:0] tx_stamp;                 // time stamp at departure: {yes, index of the word}
    wire [31:0] mtx; wire mtt;           // master counter (audio block, c16)
    wire [31:0] rx_ts, rx_data, tx_data;
    wire [8:0] rx_addr, tx_addr;
    // Frames up to 1016 bytes: the longest control frame of all captures has 560. The ring of 4 KB holds a
    // burst of 16 usual frames (60 to 100 bytes) with such a long one among them, in 2 block RAMs.
    eth_rxq #(.LW(8), .NET(NET)) rxq (.clk(clk), .en(rx_en), .dv(s0[2]), .d(s0[1:0]), .mac(mac),
                 .n_good(n_good), .n_bad(n_bad), .n_lost(n_lost), .f_end(f_end), .f_ok(f_ok),
                 .cclk(clk16), .st(st), .avail(rx_avail), .len(rx_len), .ts(rx_ts),
                 .raddr(rx_addr), .rdata(rx_data), .pop(rx_pop));

    // For the choice of rxphase (register 0x78): frames whose CRC is right, whatever their address, and frame starts,
    // seen even when the data cannot be read. A start is DV after 16 idle periods: DV may toggle at the end of a frame.
    reg [15:0] n_crc = 0;
    reg [7:0] n_start = 0;
    reg [4:0] idle = 0;
    always @(posedge clk) begin
        if (f_end & f_ok) n_crc <= n_crc + 1'b1;
        if (rx_en) begin
            if (s0[2]) idle <= 0; else if (!idle[4]) idle <= idle + 1'b1;
            if (s0[2] & idle[4]) n_start <= n_start + 1'b1;
        end
    end

    // The error lines only feed counters, which keeps these balls as inputs without pull resistors (they are configuration
    // straps of the PHYs). Frame starts and changes of the data of port B, whatever the port in use.
    reg [7:0] ec0 = 0, ec1 = 0, dc1 = 0, xc1 = 0;
    reg e0 = 0, e1 = 0, d1 = 0;
    reg [1:0] x1 = 0;
    always @(posedge clk) if (tgl) begin
        e0 <= p0[3]; e1 <= p1[3]; d1 <= p1[2]; x1 <= p1[1:0];
        if (p0[3] && !e0) ec0 <= ec0 + 1'b1;
        if (p1[3] && !e1) ec1 <= ec1 + 1'b1;
        if (p1[2] && !d1) dc1 <= dc1 + 1'b1;         // frame starts on port B
        if (p1[1:0] != x1) xc1 <= xc1 + 1'b1;
    end

    // ---------------------------------------------------------------- RMII transmission
    wire a_hold, q_idle, q_txen, a_txen;
    wire [1:0] q_txd, a_txd;
    // The outputs change when tgl is 1, so on the falling edge of the RMII clock: 10 ns of set-up and 10 ns of
    // hold on the PHY side.
`ifdef FEW_BLOCK_RAMS
    wire [8:0] tx_at; wire [31:0] tx_word;               // the frame lies in the RAM of the processor
`endif
    eth_txq txq (.cclk(clk16), .we(tx_we), .waddr(tx_addr), .wdata(tx_data),
                 .send(tx_send), .len(tx_len), .stamp(tx_stamp), .busy(tx_busy), .mt(mtx), .mtt(mtt),
                 .clk(clk), .en(tgl), .hold(a_hold), .idle(q_idle),
`ifdef FEW_BLOCK_RAMS
                 .raddr(tx_at), .rdata(tx_word),
`endif
                 .txen(q_txen), .txd(q_txd), .n_sent(n_sent));
    // The audio packets leave through the same port: the audio transmitter holds the queue of the processor, waits
    // until it is free, then sends. Only one of the two sources speaks at a time.
    // Taken again in the flip-flops of the pads, one RMII period later and on the same edge, to stay aligned with the clock.
    // Those of the port that is not in use stay at 0; port_b only moves while no frame leaves.
    assign tx_any = q_txen | a_txen;
    (* IOB = "TRUE" *) reg txen0 = 0;
    (* IOB = "TRUE" *) reg txen1 = 0;
    (* IOB = "TRUE" *) reg [1:0] txd0 = 0;
    (* IOB = "TRUE" *) reg [1:0] txd1 = 0;
    always @(posedge clk) if (tgl) begin
        txen0 <= tx_any & ~port_b; txd0 <= (q_txd | a_txd) & {2{~port_b}};
        txen1 <= tx_any & port_b;  txd1 <= (q_txd | a_txd) & {2{port_b}};
    end
    assign phy0_txen = txen0;
    assign phy0_txd = txd0;
    assign phy1_txen = txen1;
    assign phy1_txd = txd1;

    // ---------------------------------------------------------------- MDIO
    wire mdo, mdoe, mdi;
    wire [255:0] regs;
    wire [7:0] rounds;
    wire [1:0] phy_link;
`ifdef KSZ_PHYS
    wire smi_set, set_mdc, set_mdo, set_mdoe, ask_mdc, ask_mdo, ask_mdoe;
`ifdef SIM
    mdio_init #(.WAIT_CYCLES(2000)) mi (
`else
    mdio_init mi (
`endif
        .clk(clk), .run(n_phyrst), .done(smi_set), .mdc(set_mdc), .mdo(set_mdo), .mdoe(set_mdoe));
    mdio_poll mp (.clk(clk), .enable(smi_set), .mdc(ask_mdc), .mdo(ask_mdo), .mdoe(ask_mdoe), .mdi(mdi),
                  .regs(regs), .rounds(rounds), .link(phy_link));
    assign phymdc = smi_set ? ask_mdc : set_mdc, mdo = smi_set ? ask_mdo : set_mdo, mdoe = smi_set ? ask_mdoe : set_mdoe;
    assign phymdio = mdoe ? mdo : 1'bz;
    assign mdi = phymdio;
`else
`ifdef SMI_OFF
    // Then nobody can ask the PHYs for their link: both cables count as plugged in.
    wire mdc_o; wire [1:0] smi_link;
    assign phymdc = mdc_o & ~smi_off;
    assign phy_link = smi_link | {2{smi_off}};
    assign phymdio = smi_off ? 1'b0 : mdoe ? mdo : 1'bz;
`define SMI_MDC mdc_o
`define SMI_LINK smi_link
`else
    assign phymdio = mdoe ? mdo : 1'bz;
`define SMI_MDC phymdc
`define SMI_LINK phy_link
`endif
    assign mdi = phymdio;
    mdio_poll mp (.clk(clk), .mdc(`SMI_MDC), .mdo(mdo), .mdoe(mdoe), .mdi(mdi),
                  .regs(regs), .rounds(rounds), .link(`SMI_LINK));
`endif

    // Link of each port, brought to 16 MHz.
    reg [1:0] lk0 = 0, lk1 = 0;
    always @(posedge clk16) begin lk0 <= {lk0[0], phy_link[0]}; lk1 <= {lk1[0], phy_link[1]}; end
    wire link0 = lk0[1], link1 = lk1[1];
    // Speed of each port, bits 4:2 of register 31, for the web page only: it stands still while there is a link.
    reg [5:0] speed = 0;
    always @(posedge clk16) speed <= {regs[16*15 + `SPEED_AT +: 3], regs[16*7 + `SPEED_AT +: 3]};
    assign link = {link1, link0};

    // ---------------------------------------------------------------- MCU bus
    wire [127:0] cdbg;                                   // state words of the firmware
    wire [`TP_ADC:0] adc_v;                              // 16 inputs, or 32
    wire [191:0] aud_dac;
    wire adc_new;
    wire [15:0] adda_frames;
    wire adda_seat;
    wire [7:0] dac_cell;
    wire [1:0] adc_cap;
    wire [15:0] adc_spare;
    wire [255:0] jregs;
    wire [31:0] j0 = jregs[31:0];
    wire adc_quiet;                                      // inputs silent since a change of the sample rate (soc)
    wire mcu_run;                                        // written by the firmware (soc, register 0x58)
    // Clock of the converters present: at least one TDM frame every 100 us.
    reg [10:0] aw = 11'h7FF;
    always @(posedge clk16) if (adc_new) aw <= 0; else if (aw != 11'h7FF) aw <= aw + 1'b1;
    wire adda_alive = aw < 11'd1600;
    reg aes_on = 0;                      // clears flip-flops without a clock (aes3_tx.v): a comparator could do so by a glitch
    always @(posedge clk16) aes_on <= adda_alive;
    // Bit 31 of register 0x0F ("normal operation"): the MCU raises MUTEOFF (PB10) 0.9 s after it goes to 1 and
    // sets the converters up again; it mutes the output as soon as it falls. So it is 1 only if the clock of the
    // converters runs and the firmware asks for it (it withdraws it during a change of rate). j0[17] forces it to 1,
    // which opens the analogue outputs but does not release the preamps.
    // Bits 3:0: LED patterns, written by the firmware (register 0x60), with the safety of the "no link" bit in
    // mcu_bus (a loss of link always stays visible to the MCU).
    wire [3:0] led;
    wire miso, miso_oe;
    wire [31:0] r0e, r0b, last_addr, last_data, last_raddr, last_rval;
    wire [15:0] r0e_n;
    wire [15:0] wcount, rcount, nframes, nbad, nspi;
    // mb_: mailbox in which the MCU finds gain and 48 V; rp_: preamp word that the FPGA sends on by itself; ds_: its writes to the
    // DAC; slat, nlat: latch pulse of the relays, and how many.
    wire mb_we, mb_go, mb_full, slat;
    wire [3:0] mb_a;
    wire [31:0] mb_wd;
    wire [15:0] mb_acks, mb_reads;
    wire [7:0] nlat, chain_len;
    wire rp_act, rp_sclk, rp_sdo;                        // word sent again to the preamps (mcu_bus)
    wire rp_word;                                        // from the first to behind the last bit of such a word
    wire rp_busy, pre_ok;                                // preamps released by the firmware (soc, register 0x70)
    wire ds_act, ds_cs_n, ds_sclk, ds_sdo;               // speed of the DAC (dac_speed)
    // SAFETY, gain relays and 48 V. `pre_en`: they may be driven. It needs all of: the key of the firmware (`pre_ok`, never written in safe mode), the OUT
    // switch not on 17-24, no lock (`pre_lock`), NO_PREAMPS = 0. The outputs then open only with bit 27 of 0x0E, a word latched since the key was given (`latched`), and j0[16] = 0 (`soen_q`
    // below), and only a word of exactly CHAIN bits is ever latched (mcu_bus.v). All of it in one place: boxes/behringer-sd16/soundgrid/docs/architecture.md, "48 V and gain".
    // The preamps are driven only while the OUT switch is not on 17-24, as last reported by the controller (bits 15:14 of
    // 0x0E: 2, and 3 which does not exist), whatever the firmware has decided. It decides once, 1 s after the start, and
    // a position reported later than that must still lock: the first write of the controller is a 0, like 1-8.
    // After 1 s there they stay locked until power-off, also if the processor starts again. A shorter report, a bump of the
    // switch or a wrong reading of the controller, must not cost the gain of a whole show: it only mutes them meanwhile, and
    // what the relays hold comes back.
    // A restart of the processor is another matter: the program then stands at 48 V off, and what the relays hold is forgotten.
    // `latched` below falls with the key, and mcu_bus.v takes no word that may still come from before.
    reg pre_lock = 0;
    reg [LOCKW:0] safe_t = 0;
    always @(posedge clk16) begin
        safe_t <= (pre_ok & `ON_17_24) ? safe_t + 1'b1 : {(LOCKW+1){1'b0}};
        if (safe_t[LOCKW]) pre_lock <= 1;
    end
    wire pre_en = pre_ok & ~`ON_17_24 & ~pre_lock & (NO_PREAMPS == 0);
    wire run = (mcu_run & adda_alive) | j0[17];
    mcu_bus #(.CHAIN(CHAIN)) mb (.clk(clk16), .sck(spi_clk), .sel0_n(sel0_n), .sel1_n(sel1_n), .mosi(spi_mosi),
                .miso(miso), .miso_oe(miso_oe), .run(run), .link(link_used),
                .led(led), .r0e(r0e), .r0b(r0b), .r0e_n(r0e_n),
                .last_addr(last_addr), .last_data(last_data), .last_raddr(last_raddr),
                .last_rval(last_rval), .wcount(wcount), .rcount(rcount), .nframes(nframes),
                .nbad(nbad), .nspi(nspi), .minlo(), .minhi(), .fptr(), .wptr(), .sptr(),
                .fra(7'd0), .frd(), .wra(6'd0), .wrd(), .sra(8'd0), .srd(),
                .mb_we(mb_we), .mb_a(mb_a), .mb_wd(mb_wd), .mb_go(mb_go),
                .mb_full(mb_full), .mb_acks(mb_acks), .mb_reads(mb_reads), .pre_ok(pre_en), .restart(~resetn), .ada_busy(ds_act), .rp_busy(rp_busy), .rp_word(rp_word), .slat(slat), .nlat(nlat), .chain_len(chain_len),
                .rp_act(rp_act), .rp_sclk(rp_sclk), .rp_sdo(rp_sdo));
    assign spi_miso = miso_oe ? miso : 1'bz;

    // ---------------------------------------------------------------- audio PLL
    // Configuration port: when the MCU talks on its peripheral bus (SEL1) with register 0x0B at 0, it is talking to
    // the PLL. Its lines are then connected to the PLL as they are; outside a selection, clock and data stay at 0
    // (the PLL does not see the traffic of the register bus).
    wire pll_sel = ~sel1_n & (r0b[2:0] == `MCU_PLL);
`ifndef FPGA_SETS_PLL                    // else clock_chip.v below has these lines
    assign pll_cs_n = ~pll_sel;
    assign pll_sck = pll_sel & spi_clk;
    assign pll_din = pll_sel & spi_mosi;
`endif

    // ADDA board: 0x0B = 1 preamp chain, 2 ADC (CS5368), 3 DAC (CS4385). SCLK and SDIN are common to the three;
    // only the selections differ. The latch pulse of the 74HCT595s is given at the end of a selection with 0x0B = 1
    // (mcu_bus). Preamp outputs off until all the conditions above hold, converters in reset until the MCU has set bit 28 of 0x0E.
    // SCLK and SDIN: the preamp word sent by the FPGA, or its writes to the DAC, else the MCU to a converter.
    wire cnv_sel = ~sel1_n & (r0b[2:0] == 3'd2 || r0b[2:0] == 3'd3);
    assign ada_sclk = rp_act ? rp_sclk : ds_act ? ds_sclk : (cnv_sel & spi_clk);
    assign ada_sdout = rp_act ? rp_sdo : ds_act ? ds_sdo : (cnv_sel & spi_mosi);
    assign cs_ad_n = ~(~sel1_n & (r0b[2:0] == 3'd2));
    assign cs_da_n = ds_act ? ds_cs_n : ~(~sel1_n & (r0b[2:0] == 3'd3));
    reg slat_q = 0, soen_q = 1, arst_q = 0, latched = 0;
    always @(posedge clk16) begin
        slat_q <= slat;
        // Forgotten when the processor starts again: what the relays hold then is the old state, 48 V included.
        if (!pre_ok) latched <= 0; else if (slat) latched <= 1;
        // Ball L2, active low: 1 from the configuration on. Off at once while the switch is on 17-24; for good after 1 s there (pre_lock).
        soen_q <= ~(r0e[27] & latched & pre_en) | j0[16];
        arst_q <= (j0[9:8] == 2'd0) ? r0e[28] : (j0[9:8] == 2'd1);
    end
    assign ada_slat = slat_q;
`ifdef PREAMP_WORD_LINE
    reg word_q = 0;
    always @(posedge clk16) word_q <= rp_word;
    assign ada_word_n = ~word_q;
`endif
    assign ada_soen_n = soen_q;
    assign adda_rst_n = arst_q;
`ifdef DAC_CARD
    reg drst_q = 0;
    always @(posedge clk16) drst_q <= r0e[27];
    assign dac_rst_n = drst_q;
`endif

    wire wclk, pll_clk;
    wire [23:0] trim;
    wire [17:0] rate;                                    // sample rate, Hz
    wire [2:0] clkctl;                                   // bit 2: converters in double speed
    wire [31:0] pll_m;
`ifdef FPGA_SETS_PLL
    clock_chip chip (.clk16(clk16), .clk100(clk), .locked(locked), .on(clkctl[0]), .rate(rate), .trim(trim), .ref64(pll_in), .cs_n(pll_cs_n), .sck(pll_sck), .din(pll_din));
`else
    assign pll_in = wclk;
`endif
`ifdef SIM
    assign pll_clk = pll_out;
`else
    wire pll_i;
    IBUF ibp (.I(pll_out), .O(pll_i));
    BUFG bgp (.I(pll_i), .O(pll_clk));
`endif
    dac_speed #(.IDLEW(DAC_IDLEW)) ds (.clk(clk16), .dbl(clkctl[2]), .run(run), .rst_n(adda_rst_n),
        .sel0_n(sel0_n), .sel1_n(sel1_n), .dest_dac(r0b[2:0] == 3'd3), .rp_busy(rp_busy),
        .act(ds_act), .cs_n(ds_cs_n), .sclk(ds_sclk), .sdo(ds_sdo));
    pll_mon #(.GATE(GATE)) pm (.clk(clk16), .pll_out(pll_clk), .wclk(wclk), .mon(pll_m));

    // Console of the MCU (T11); R11 is listened to as well, which keeps it as an input without a pull resistor.
    wire cap, drck, sel, shift, tdi, tdo;  // BSCAN, USER1 chain (below)
    wire [13:0] x;                       // index of the log bit asked for by JTAG
    wire [13:0] xn = x + 1'b1;          // next bit: address of the console (synchronous read)
    wire [8:0] u0ptr, u1ptr; wire [7:0] ferr0, ferr1, u0rd, u1rd;
    uart_log ul0 (.clk(clk16), .rx(u1tx), .ptr(u0ptr), .ferr(ferr0), .ra(x[10:3]), .rd(u0rd));
    uart_log ul1 (.clk(clk16), .rx(u1rx), .ptr(u1ptr), .ferr(ferr1), .ra(x[10:3]), .rd(u1rd));

    // ---------------------------------------------------------------- Device DNA
    // Read once at start-up; the firmware takes the MAC address from it (https://github.com/normanalie/OpenStagebox/blob/2a363a0091e49d613119c7bcf77ef9aa0b872a49/docs/developer/firmware-architecture.md).
    wire [56:0] dna;
    wire dna_done;
`ifdef SIM
`ifndef SIM_DNA
`define SIM_DNA 57'h0123456789abcde
`endif
`ifndef SIM_DNA_ABSENT
`define SIM_DNA_ABSENT 0
`endif
    dna_read #(.SIM_DNA(`SIM_DNA), .SIM_ABSENT(`SIM_DNA_ABSENT)) dr (.clk(clk16), .dna(dna), .done(dna_done));
`else
    dna_read dr (.clk(clk16), .dna(dna), .done(dna_done));
`endif

    // ---------------------------------------------------------------- processor
`ifndef AES_PINS_OFF
    localparam aes_pins = 1'b1;
`else
    localparam aes_pins = 1'b0;
`endif
    reg [1:0] aes_m1 = 0, aes_m2 = 0;                    // the lines of the digital outputs, see below
    wire tick, aud_we, aud_re;
    wire [`TP_AUD:0] aud_a;
    wire [31:0] aud_wd, aud_rd, spare;
    wire spare_rd;
    wire trap;
    wire [15:0] con_count;
    wire [7:0] con_rd;
    soc #(.RXPHASE(RXPHASE)) cpu (.clk(clk16), .resetn(resetn), .trap(trap),
             .rx_avail(rx_avail), .rx_len(rx_len), .rx_ts(rx_ts),
             .rx_addr(rx_addr), .rx_data(rx_data), .rx_pop(rx_pop),
             .tx_we(tx_we), .tx_addr(tx_addr), .tx_data(tx_data),
`ifdef FEW_BLOCK_RAMS
             .tx_clk(clk), .tx_ra(tx_at), .tx_q(tx_word),
`endif
             .tx_send(tx_send), .tx_len(tx_len), .tx_stamp(tx_stamp), .tx_busy(tx_busy),
             .mac(mac), .st(st), .link({link_used, use_b, link}), .speed(speed), .aes_state({aes_m2, aes_pins}), .counters({n_lost, n_good}),
             .rate_o(rate), .wclk(wclk), .trim(trim), .clkctl(clkctl), .pll_mon(pll_m),
             .tick_o(tick), .aud_we(aud_we), .aud_re(aud_re), .aud_a(aud_a), .aud_wd(aud_wd), .aud_rd(aud_rd),
             .spare_rd(spare_rd), .spare(spare),
             .mb_we(mb_we), .mb_a(mb_a), .mb_wd(mb_wd), .mb_go(mb_go), .mb_full(mb_full),
             .mb_acks(mb_acks), .jregs(jregs), .adda_frames(adda_frames), .adda_seat(adda_seat), .dac_cell(dac_cell),
             .adc_cap(adc_cap), .adc_spare(adc_spare), .mcu_run(mcu_run), .adc_quiet(adc_quiet), .pre_ok(pre_ok), .pre_state({pre_lock, pre_en}),
             .mcu_r0e_n(r0e_n), .chain_len(chain_len), .dna(dna), .dna_done(dna_done), .led(led),
             .rxphase(rxphase), .rx_check({n_start, n_bad[7:0], n_crc}),
             .mcu_r0e(r0e), .dbg(cdbg), .con_count(con_count), .con_clk(drck), .con_ra(xn[10:3]), .con_rd(con_rd));

    // ---------------------------------------------------------------- audio
    // SoundGrid streams received and sent on the port in use, from and to the converters. j0[12]: local loop ADC -> DAC;
    // j0[13]: 1 kHz square wave at -20 dB on the 8 outputs (test without a network), 2 kHz at 96 kHz.
    reg [5:0] sq = 0;
    reg tick_d = 0, adc_new_d = 0;
    wire aud_busy;
    always @(posedge clk16) begin
        tick_d <= tick; adc_new_d <= adc_new;
        if (adc_new) sq <= (sq == 6'd47) ? 6'd0 : sq + 1'b1;
    end
    wire [23:0] sqv = (sq < 6'd24) ? 24'h0CCCCC : 24'hF33334;
`ifdef WIDE_AUDIO
    wire [`TP_FAR:0] aud_aes;                            // outputs 9 and up
    wire [383:0] dac_v = j0[12] ? adc_v[383:0] : j0[13] ? {16{sqv}} : {aud_aes, aud_dac};
    // The frame clock is one bit long, as in the original image of the DL32, whose controller sets the converters up.
    adda #(.FS_CELLS(1), .FS_EARLY(1), .ADC_FINDS_SPEED(1)) ad (.aclk(pll_clk), .dbl(clkctl[2]), .cfg({j0[7:4], 1'b1, j0[2:0]} ^ {5'b0, adc_cap, 1'b0}), .mclk(mclk), .bclk(bclk), .fs(fsync), .dout(dac_d0), .dout1(dac_d1),
             .din(adc_d0), .din1(adc_d1), .din2(adc_d2), .din3(adc_d3), .c16(clk16), .hold(aud_busy), .adc(adc_v), .adc_new(adc_new), .dac(dac_v),
             .dac_upd(j0[12] | j0[13] ? adc_new_d : tick_d), .seat_t(adda_seat), .mute(~run & ~j0[12] & ~j0[13]), .dac_cell(dac_cell), .spare_n(adc_spare), .frames(adda_frames)
`ifdef DAC_CARD
             , .mclk2(dac_mclk), .bclk2(dac_bclk), .fs2(dac_fsync)
`endif
             );
`else
    wire [191:0] dac_v = j0[12] ? adc_v[191:0] : j0[13] ? {8{sqv}} : aud_dac;
    adda ad (.aclk(pll_clk), .dbl(clkctl[2]), .cfg(j0[7:0]), .cap(adc_cap), .mclk(mclk), .bclk(bclk), .fs(fsync), .dout(dac_d0),
             .din(adc_d0), .din1(adc_d1), .c16(clk16), .hold(aud_busy), .adc(adc_v), .adc_new(adc_new), .dac(dac_v),
             .dac_upd(j0[12] ? adc_new_d : j0[13] ? adc_new_d : tick_d), .frames(adda_frames),
             // Muted: "normal operation" withdrawn, and neither the loop nor the test signal of JTAG.
             .seat_t(adda_seat), .mute(~run & ~j0[12] & ~j0[13]), .dac_cell(dac_cell), .spare_n(adc_spare)
`ifdef DAC_CARD
             , .mclk2(dac_mclk), .bclk2(dac_bclk), .fs2(dac_fsync)
`endif
             );
`endif

`ifdef STEREO_LINES
    stereo_out #(.LINES(`STEREO_LINES)) so (.aclk(pll_clk), .c16(clk16), .dac(dac_v[48*`STEREO_LINES-1:0]), .dac_upd(j0[12] | j0[13] ? adc_new_d : tick_d), .seat_t(adda_seat),
             .mute(~run & ~j0[12] & ~j0[13]), .mclk(st_mclk), .bclk(st_bclk), .lrck(st_lrck), .d(st_d));
`endif

`ifndef WIDE_AUDIO
    wire [95:0] aud_aes;
`endif
    wire [1:0] aes_rate;
    audio au (.aes(aud_aes), .aes_rate(aes_rate),
              .c16(clk16), .tick(tick), .st(st),
              .reg_we(aud_we), .reg_re(aud_re), .reg_a(aud_a), .reg_wd(aud_wd), .reg_rd(aud_rd),
              .adc(adc_v), .dac(aud_dac), .busy(aud_busy), .trims(pre_en), .quiet(adc_quiet), .restart(~resetn), .spare_rd(spare_rd), .spare(spare),
              .clk(clk), .rx_en(rx_en), .rx_dv(s0[2]), .rx_d(s0[1:0]), .mac(mac), .rx_end(f_end), .rx_ok(f_ok),
              .tx_en(tgl), .txq_idle(q_idle), .tx_hold(a_hold), .txen(a_txen), .txd(a_txd),
              .mtx(mtx), .mtt(mtt));

    wire [1:0] aes_p, aes_n, aes_mon;
`ifdef WIDE_AUDIO
    assign aes_mon = 2'b00;                              // no digital outputs
`else
    aes3_tx ax (.aclk(pll_clk), .on(aes_on), .rate(aes_rate), .c16(clk16), .pcm(aud_aes), .upd(tick_d),
                .mon(aes_mon), .p(aes_p), .n(aes_n));
`endif
`ifndef AES_PINS_OFF
    assign {aes_b_p, aes_a_p} = aes_p;
    assign {aes_b_n, aes_a_n} = aes_n;
`endif
    // The lines are read by the processor in both images: so the transmitter is the same logic in both, and it can be seen to run.
    always @(posedge clk16) begin aes_m1 <= aes_mon; aes_m2 <= aes_m1; end

    // ---------------------------------------------------------------- state read back over JTAG
    wire [HDR-1:0] dbg = {
        pll_m,                                                       // [1023:992]
        trim,                                                        // [991:968]
        xc1, dc1, ec1, ec0,                                          // [967:936]
        ferr1, ferr0, 7'h0, u1ptr, 7'h0, u0ptr,                      // [935:888]
        nspi, nbad, nframes, rcount, wcount,                         // [887:808]
        last_rval, last_raddr, last_data, last_addr, r0b, r0e,       // [807:616]
        regs,                                                        // [615:360]
        n_sent, n_lost, n_bad, n_good,                               // [359:296]
        mac,                                                         // [295:248]
        st,                                                          // [247:216]
        cdbg,                                                        // [215:88]
        con_count,                                                   // [87:72]
        rounds,                                                      // [71:64]
        mb_acks[7:0], adda_frames[7:0], mb_full, adda_rst_n, ada_soen_n, mb_reads[2:0],
        clkctl[1:0], trap, link1, link0, phy1_dv, phy0_dv, n_phyrst, locked, resetn,   // [63:32]
        MAGIC };                                                     // [31:0]

    // USER1 chain: HDR state bits (snapshot at the capture), then the logs read directly from memory: firmware
    // console (1024 characters), serial lines T11 and R11 (256 characters each). Least significant bit first. The
    // console only has 256 characters here: they come 4 times, so that the chain keeps the layout of the SD8
    // (sd8_read.py recognises the repetition).
`ifdef NO_JTAG
    // No room for all that, and nothing can be written. The port gives the level of the two serial lines and of the error lines of the PHYs. That is what keeps these four balls inputs:
    // left out they would get a pull-down, and the last two are straps of the PHYs, their addresses.
`ifdef SIM_JTAG
`define JTAG_SHOWN
`endif
`else
`define JTAG_SHOWN
`endif
`ifndef JTAG_SHOWN
    BSCAN_SPARTAN3A bs (.CAPTURE(), .DRCK1(), .DRCK2(), .SEL1(), .SEL2(), .SHIFT(), .TDI(), .UPDATE(), .TDO1(u1tx ^ phy0_err), .TDO2(u1rx ^ phy1_err));
    assign cap = 1'b0, drck = 1'b0, sel = 1'b0, shift = 1'b0, tdi = 1'b0, tdo = 1'b0;
    assign x = 14'd0, jregs = {224'h0, 32'h00000003};
`else
    reg [34:0] jsr = 0;                  // USER2 chain, see below
`ifdef SIM
    assign sim_dbg = dbg;
    assign drck = sim_drck; assign shift = sim_shift; assign tdi = 1'b0; assign sim_tdo = tdo;
`else
    wire drck2, sel2, upd;
    BSCAN_SPARTAN3A bs (.CAPTURE(cap), .DRCK1(drck), .DRCK2(drck2), .SEL1(sel), .SEL2(sel2),
                        .SHIFT(shift), .TDI(tdi), .UPDATE(upd), .TDO1(tdo), .TDO2(jsr[0]));
`endif

    // USER2 chain (write): 35 bits {address[2:0], value[31:0]}, least significant bit first; the value is copied
    // into register jregs[address] at the update.
    // Register 0 (j0) is used here and in adda.v: converters, tests, preamps off. 1 and 2 are read by the firmware: preamp command,
    // test signal to the network. All bits: boxes/behringer-sd16/soundgrid/docs/architecture.md, "Registers over JTAG".
    reg [34:0] jhold = 0;
    reg jt = 0;
`ifdef SIM
    wire drck2 = 1'b0, sel2 = 1'b0, upd = 1'b0;
`endif
    always @(posedge drck2) if (shift) jsr <= {tdi, jsr[34:1]};
    always @(posedge upd) if (sel2) begin jhold <= jsr; jt <= ~jt; end
    reg [2:0] jts = 0;
    // only registers 0 to 3 are written, the others stay at 0 (removed by the synthesis)
    reg [255:0] jr = {224'h0, 32'h00000003};
    integer jk;
    always @(posedge clk16) begin
        jts <= {jts[1:0], jt};
        if (jts[2] != jts[1]) for (jk = 0; jk < 4; jk = jk + 1) if (jhold[34:32] == jk) jr[32*jk +: 32] <= jhold[31:0];
    end
    assign jregs = jr;
    reg [HDR-1:0] sr = 0;
    reg [13:0] bc = 0;                   // bits already shifted out
    always @(posedge drck)
        if (!shift) begin sr <= dbg; bc <= 0; end
        else begin sr <= {tdi, sr[HDR-1:1]}; if (bc != 14'h3FFF) bc <= bc + 1'b1; end
    assign x = bc - HDR;
    reg lb;
    always @* casez (x[13:11])
        3'b0??: lb = con_rd[x[2:0]];
        3'b100: lb = u0rd[x[2:0]];
        3'b101: lb = u1rd[x[2:0]];
        default: lb = 1'b0;
    endcase
    assign tdo = (bc < HDR) ? sr[0] : lb;
`endif
endmodule
