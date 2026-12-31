// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// SD16 as a unit of an audio network with a PTPv1 clock: 16 inputs, 12 outputs, gain and 48 V. This file only connects the parts.
// The same for an SD8, which has the same main board, 8 inputs and 8 outputs: CHAIN = 72, and AES_PINS_OFF defined (ise/stage.py does both). The audio block keeps
// its 16 inputs and 12 outputs there: the program (fw/box.h) uses 8 of each.
//
// In place of ../base/sd16/rtl/top.v, from which the pads, the clocks, the converters and the whole path of the preamps are, with
// its safety, but for the lock by the OUT switch: here the switch only chooses address and sample rate, in the firmware. Other here: one
// receiver a port for the processor and the audio (eth/rx_front.v), and the audio (audio/). The local loop and the test signal of JTAG are gone:
// nothing goes round the audio switch.
//
//  - two ports, two networks (docs/redundancy.md): each has its RMII input, receiver, filter and queue of the processor; the audio takes what comes from
//    both. One transmitter of the processor, whose frame leaves through the port that the program names. Nothing goes from one port to the other;
//  - register bus of the MCU (mcu_bus.v): same answers as the official gateware, so that the original MCU starts;
//  - word clock to the CS2000 PLL, which the MCU configures through the FPGA; the output of the PLL clocks the converters
//    (adda.v). Their control ports and the preamp chain are switched to the peripheral bus of the MCU by its register 0x0B;
//    gain and 48 V reach the MCU through the auxiliary mailbox, filled by the firmware. The MCU knows 44.1 and 48 kHz only: above
//    them dac_speed.v writes the speed of the DAC;
//  - outputs 9 to 12 leave as two AES3 pairs on the balls that lead to the ULTRANET sockets (aes3_tx.v), with the clock of the PLL;
//  - state and consoles read back over JTAG (diag/jtag_port.v), one register written over it: settings of the converters.
//
// Another FPGA or another box: write this file anew, it is the one that knows the board. docs/porting.md goes through it part by part. The parts of Xilinx in it are the
// input buffers and clock buffers (IBUFG, IBUF, BUFG), the clock manager (DCM_SP: 100 MHz from 16), the flip-flops in the pads (IOB) and JTAG (BSCAN_SPARTAN3A).
// FPGA_SETS_PLL: the clock chip gets its settings and 64 x Fs from the FPGA and hears nothing of the controller (boxes/shared/lattice/rtl/clock_chip.v), for a board on which it gives no clock else.
// PREAMP_WORD_LINE: one line more, ada_word_n, low while a word goes to the preamps; its rise is the latch pulse of boards whose latch rests high (SD8 and SD16 revision B, DL8).
// MCU_PLL: what register 0x0B holds while the controller talks to the PLL, 0 on the SD8 and SD16.
`ifndef MCU_PLL
`define MCU_PLL 3'd0
`endif
// WIDE_AUDIO: 32 inputs on four lines and 16 outputs on two, with the audio block of the S32 (boxes/behringer-s32/s32flex-plus/aoip/rtl: audio_s32.v, adda_s32.v and the two rings), whose modules
// have the names of ours. LARGE_MEMORY, FEW_BLOCK_RAMS: soc.v. FAULT_MUTES: mcu_bus.v. NO_JTAG: nothing for a JTAG adapter, on a board whose gateware leaves no room for it.
// NO_AUDIO: a first image for a box whose converters nobody has measured (boxes/shared/first-test): network, processor, PLL and the bus of the controller, nothing else. In the gateware,
// whatever the program does: both converter resets low, no other line of the converter side, the controller told for good that it has to stay muted and that no message with gain or 48 V
// waits for it. The place of the audio block at 0x80 is taken by five words that the program only reads (`look`). init_b: a ball of the old DL32 and S32 that is only looked at over JTAG,
// so that it gets the pull-up of the constraints.
// KSZ_PHYS: network chips that may be KSZ8081, at addresses that are looked for: boxes/shared/lattice/rtl/mdio_init.v and mdio_poll.v take the place of mdio_poll.v.
`ifdef KSZ_PHYS
`define SPEED_AT 0
`else
`define SPEED_AT 2
`endif
module top #(
    parameter RXPHASE = 1,               // sampling instant of the reception at power-up, see ../base/sd16/rtl/eth/rmii_in.v
    parameter RSTW = 22,
    parameter GATE = 16000000,           // measurement gate of the PLL, in cycles of 16 MHz
    parameter DAC_IDLEW = 18,            // quiet time of the controller's bus before the DAC is written (dac_speed)
    parameter CHAIN = 144,               // bits of the preamp chain, 9 for each input: 144 for an SD16, 72 for an SD8 (fw/box.h)
    parameter NO_PREAMPS = 0)(           // 1: gain relays and 48 V off whatever happens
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
`ifdef NO_AUDIO
    output adc_rst_n, output dac_rst_n, input init_b
`else
    // ADDA board: converters (TDM), control ports and preamp chain (74HCT595)
    output mclk, output bclk, output fsync, input adc_d0, input adc_d1, output dac_d0,
    output ada_sclk, output ada_sdout, output ada_slat, output ada_soen_n,
`ifdef PREAMP_WORD_LINE
    output ada_word_n,
`endif
    output cs_ad_n, output cs_da_n, output adda_rst_n
`endif
`ifndef AES_PINS_OFF
    // ULTRANET sockets: pair A carries outputs 9 and 10, pair B 11 and 12 (aes3_tx.v)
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

    // Here the FPGA gives the 50 MHz to the PHYs. On a board where the PHY or an oscillator gives it, make the 100 MHz from that clock, and `tgl` from its edges: what
    // counts is that the outputs change in the middle between two rising edges at the PHY, and that the inputs are taken when the PHY promises them.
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
    // Bit 0, or the lower part of each vector, is port A, the other port B. Both as in the sd16 target (rmii_in.v has the instants and their reasons).
    wire [3:0] rxphase;                  // 16 MHz domain, nearly static
    wire [47:0] mac;                     // of port A
    wire [47:0] mac_b = mac ^ 48'h030000;                // of port B, byte 2 changed: MAC_B_XOR in fw/hal.h, OTHER_XOR in rx_filter.v
    wire mdns_b;                         // port B takes discovery
    reg [1:0] mdns_s = 0;
    always @(posedge clk) mdns_s <= {mdns_s[0], mdns_b};
    wire [7:0] raw;                      // {err, dv, d} of each port
    // The bytes of each frame, what kind of frame it is, and the queues of the processor. The audio listens too.
    wire [1:0] sfd, f_start, f_stb, f_end, f_ok, want, low, for_clock, us, group, udp, twin;
    wire [23:0] f_at, f_len; wire [15:0] f_b; wire [31:0] uport, n_crc; wire [15:0] n_start;
    genvar p;
    generate for (p = 0; p < 2; p = p + 1) begin : port
        wire en; wire [2:0] s;           // {dv, d}
        rmii_in #(.PHASE(RXPHASE)) pads (.clk(clk), .tgl(tgl), .pad(p ? {phy1_err, phy1_dv, phy1_rxd} : {phy0_err, phy0_dv, phy0_rxd}),
            .phase(rxphase[2*p +: 2]), .en(en), .s(s), .raw(raw[4*p +: 4]));
        rx_front #(.SECOND(p)) front (.clk(clk), .en(en), .dv(s[2]), .d(s[1:0]), .mac(p ? mac_b : mac), .mdns_on(p == 0 || mdns_s[1]),
            .sfd(sfd[p]), .start(f_start[p]), .stb(f_stb[p]), .at(f_at[12*p +: 12]), .b(f_b[8*p +: 8]), .f_end(f_end[p]), .f_ok(f_ok[p]), .f_len(f_len[12*p +: 12]),
            .want(want[p]), .low(low[p]), .clock(for_clock[p]), .us(us[p]), .group(group[p]), .udp(udp[p]), .port(uport[16*p +: 16]),
            .twin(twin[p]), .n_crc(n_crc[16*p +: 16]), .n_start(n_start[8*p +: 8]));
    end endgenerate

    wire [31:0] st; wire [8:0] cyc;      // sample counter, cycles since it changed
    wire [31:0] n_good, n_bad, n_lost; wire [15:0] n_sent;
    wire link0, link1;                   // 16 MHz, below
    wire rx_port, rx_pop, tx_send, tx_busy, tx_port;     // rx_port: the port that the processor looks at
    wire [1:0] rx_waits;
    wire [10:0] rx_len, tx_len;
    wire [31:0] rx_ts, rx_data, tx_word;
    wire [8:0] rx_tc, rx_addr, tx_at;
    rx_queues rxq (.clk(clk), .sfd(sfd), .start(f_start), .stb(f_stb), .at(f_at), .b(f_b), .f_end(f_end), .f_ok(f_ok), .f_len(f_len),
                 .want(want), .low(low), .clock(for_clock), .n_good(n_good), .n_bad(n_bad), .n_lost(n_lost),
                 .cclk(clk16), .st(st), .cyc(cyc), .link_b(link1), .port(rx_port), .avail(rx_waits), .len(rx_len), .ts(rx_ts), .tc(rx_tc),
                 .raddr(rx_addr), .rdata(rx_data), .pop(rx_pop));

    reg [7:0] n_twin = 0;                // our own frames, come in at the other port
    always @(posedge clk) n_twin <= n_twin + twin[0] + twin[1];

    // The error lines, and starts and changes on port B, only feed counters read over JTAG. These balls are configuration straps of the PHYs: no
    // pull resistors.
    reg [7:0] ec0 = 0, ec1 = 0, dc1 = 0, xc1 = 0;
    reg e0 = 0, e1 = 0, d1 = 0;
    reg [1:0] x1 = 0;
    always @(posedge clk) if (tgl) begin
        e0 <= raw[3]; e1 <= raw[7]; d1 <= raw[6]; x1 <= raw[5:4];
        if (raw[3] && !e0) ec0 <= ec0 + 1'b1;
        if (raw[7] && !e1) ec1 <= ec1 + 1'b1;
        if (raw[6] && !d1) dc1 <= dc1 + 1'b1;        // frame starts on port B
        if (raw[5:4] != x1) xc1 <= xc1 + 1'b1;
    end

    // ---------------------------------------------------------------- RMII transmission
    wire a_hold, q_idle, q_txen, a_txen, b_txen;         // a_, b_: audio, to port A, to port B
    wire [1:0] q_txd, a_txd, b_txd;
    // The outputs change when tgl is 1, so on the falling edge of the RMII clock: 10 ns of set-up and 10 ns of
    // hold on the PHY side.
    // The frame lies in the RAM of the processor (soc.v): 1 KB, so bit 8 of the word address is not used.
    eth_txq #(.EXT(1)) txq (.cclk(clk16), .we(1'b0), .waddr(9'd0), .wdata(32'd0),
                 .send(tx_send), .len(tx_len), .stamp(10'd0), .busy(tx_busy), .mt(32'd0), .mtt(1'b0),
                 .clk(clk), .en(tgl), .hold(a_hold), .idle(q_idle),
                 .txen(q_txen), .txd(q_txd), .n_sent(n_sent), .raddr(tx_at), .rdata(tx_word));
    // Two senders for the same wires, and no arbiter: `hold` asks the queue of the processor not to begin another frame, `idle` says that it is out.
    // The audio transmitter holds the queue of the processor, waits until it is free, then sends, to both ports at once. Only one of the two sources speaks
    // at a time, whichever port its frame takes: a frame of the processor for one port is a pause on the other.
    // Taken again in the flip-flops of the pads, one RMII period later and on the same edge, to stay aligned with the clock.
    (* IOB = "TRUE" *) reg txen0 = 0;
    (* IOB = "TRUE" *) reg txen1 = 0;
    (* IOB = "TRUE" *) reg [1:0] txd0 = 0;
    (* IOB = "TRUE" *) reg [1:0] txd1 = 0;
    always @(posedge clk) if (tgl) begin
        txen0 <= (q_txen & ~tx_port) | a_txen; txd0 <= (q_txd & {2{~tx_port}}) | a_txd;
        txen1 <= (q_txen & tx_port) | b_txen; txd1 <= (q_txd & {2{tx_port}}) | b_txd;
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
    assign link0 = lk0[1], link1 = lk1[1];
    // Speed of each port, bits 4:2 of register 31, for the web page only: it stands still while there is a link.
    reg [5:0] speed = 0;
    always @(posedge clk16) speed <= {regs[16*15 + `SPEED_AT +: 3], regs[16*7 + `SPEED_AT +: 3]};

    // ---------------------------------------------------------------- MCU bus
    wire [127:0] cdbg;                                   // state words of the firmware
`ifdef WIDE_AUDIO
    wire [767:0] adc_v;                                  // 32 inputs
    wire [383:0] aud_dac;
`else
    wire [383:0] adc_v;                                  // 16 inputs
    wire [191:0] aud_dac;
`endif
    wire adc_new;
    wire [15:0] adda_frames;
    wire adda_seat;
    wire [7:0] dac_cell;
    wire [1:0] adc_cap;
    wire [15:0] adc_spare;
    wire [31:0] j0;                                      // written over JTAG, see jtag_port.v
    wire mcu_run;                                        // written by the firmware (soc, register 0x58)
    // Clock of the converters present: at least one TDM frame every 100 us.
    reg [10:0] aw = 11'h7FF;
    always @(posedge clk16) if (adc_new) aw <= 0; else if (aw != 11'h7FF) aw <= aw + 1'b1;
    wire adda_alive = aw < 11'd1600;
    reg aes_on = 0;                      // clears flip-flops without a clock (aes3_tx.v): a comparator could do so by a glitch
    always @(posedge clk16) aes_on <= adda_alive;
    // Bit 31 of register 0x0F ("normal operation"): the MCU raises MUTEOFF (PB10) 0.9 s after it goes to 1 and
    // sets the converters up again; it mutes the output as soon as it falls. So it is 1 only if the clock of the
    // converters runs and the firmware asks for it.
    // Bits 3:0: LED patterns, written by the firmware (register 0x60); mcu_bus adds a loss of link. It is told the link of either port: the original
    // controller takes no message with gain and 48 V while port A is said to have none, and with only A pulled 48 V must still go off.
    wire [3:0] led;
    wire miso, miso_oe;
    wire [31:0] r0e, r0b, last_addr, last_data, last_raddr, last_rval;
    wire [15:0] r0e_n;
    wire [15:0] wcount, rcount, nframes, nbad, nspi;
    wire mb_we, mb_go, mb_full, slat;
    wire [3:0] mb_a;
    wire [31:0] mb_wd;
    wire [15:0] mb_acks, mb_reads;
    wire rp_act, rp_sclk, rp_sdo;                        // word sent again to the preamps (mcu_bus)
    wire rp_word;                                        // from the first to behind the last bit of such a word
    wire rp_busy, ds_act, ds_cs_n, ds_sclk, ds_sdo;      // the preamp word goes out, or is about to; speed of the DAC (dac_speed)
    wire pre_ok;                                         // preamps released by the firmware (soc, register 0x70)
    // The preamps are driven from the release by the firmware until the processor starts again, whatever the OUT switch does. The program
    // then stands at 48 V off, and what the relays hold is forgotten: `latched` below falls with the key, and mcu_bus.v takes no word that
    // may still come from before.
`ifdef NO_AUDIO
    wire pre_en = 1'b0, run = 1'b0;
    wire [7:0] chain_len;
`else
    wire pre_en = pre_ok & (NO_PREAMPS == 0);
    wire run = mcu_run & adda_alive;
`endif
    mcu_bus #(.CHAIN(CHAIN)) mb (.clk(clk16), .sck(spi_clk), .sel0_n(sel0_n), .sel1_n(sel1_n), .mosi(spi_mosi),
                .miso(miso), .miso_oe(miso_oe), .run(run), .link(link0 | link1),
`ifdef NO_AUDIO
                .led(4'hF),                              // no link at either port, both faulty: never that something is in order here
`else
                .led(led),
`endif
                .r0e(r0e), .r0b(r0b), .r0e_n(r0e_n),
                .last_addr(last_addr), .last_data(last_data), .last_raddr(last_raddr),
                .last_rval(last_rval), .wcount(wcount), .rcount(rcount), .nframes(nframes),
                .nbad(nbad), .nspi(nspi), .minlo(), .minhi(), .fptr(), .wptr(), .sptr(),
                .fra(7'd0), .frd(), .wra(6'd0), .wrd(), .sra(8'd0), .srd(),
`ifdef NO_AUDIO
                .mb_we(mb_we), .mb_a(mb_a), .mb_wd(32'd0), .mb_go(1'b0),                 // never a message, and nothing in it
`else
                .mb_we(mb_we), .mb_a(mb_a), .mb_wd(mb_wd), .mb_go(mb_go),
`endif
                .mb_full(mb_full), .mb_acks(mb_acks), .mb_reads(mb_reads), .pre_ok(pre_en), .restart(~resetn), .ada_busy(ds_act), .rp_busy(rp_busy), .rp_word(rp_word), .slat(slat), .nlat(),
`ifdef NO_AUDIO
                .chain_len(chain_len),
`else
                .chain_len(),
`endif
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

`ifdef NO_AUDIO
    assign adc_rst_n = 1'b0, dac_rst_n = 1'b0;
    wire adda_rst_n = 1'b0, ada_soen_n = 1'b1;
    assign ds_act = 1'b0;
`else
    // ADDA board: 0x0B = 1 preamp chain, 2 ADC (CS5368), 3 DAC (CS4385). SCLK and SDIN are common to the three;
    // only the selections differ. The latch pulse of the 74HCT595s is given at the end of a selection with 0x0B = 1
    // (mcu_bus). Preamp outputs off until the MCU has set bit 27 of 0x0E (first value sent), converters in reset
    // until it has set bit 28.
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
        // outputs of the 595s on only after a first valid latch since the firmware has released the preamps AND bit 27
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
`endif

    wire wclk, pll_clk;
    wire [23:0] trim;
    wire [2:0] clkctl;                   // bit 2: converters in double speed
    wire [17:0] rate;                    // sample rate, Hz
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
    pll_mon #(.GATE(GATE)) pm (.clk(clk16), .pll_out(pll_clk), .wclk(wclk), .mon(pll_m));
`ifndef NO_AUDIO
    dac_speed #(.IDLEW(DAC_IDLEW)) ds (.clk(clk16), .dbl(clkctl[2]), .run(run), .rst_n(adda_rst_n),
        .sel0_n(sel0_n), .sel1_n(sel1_n), .dest_dac(r0b[2:0] == 3'd3), .rp_busy(rp_busy),
        .act(ds_act), .cs_n(ds_cs_n), .sclk(ds_sclk), .sdo(ds_sdo));
`endif

    // Console of the MCU (T11); R11 is listened to as well, which keeps it as an input without a pull resistor.
    wire drck, shift, tdi, tdo;            // BSCAN, USER1 chain (below)
    wire [7:0] log_a, con_a;             // characters asked for by JTAG
    wire [8:0] u0ptr, u1ptr; wire [7:0] ferr0, ferr1, u0rd, u1rd;
    uart_log ul0 (.clk(clk16), .rx(u1tx), .ptr(u0ptr), .ferr(ferr0), .ra(log_a), .rd(u0rd));
    uart_log ul1 (.clk(clk16), .rx(u1rx), .ptr(u1ptr), .ferr(ferr1), .ra(log_a), .rd(u1rd));

    // ---------------------------------------------------------------- Device DNA
    // Read once at start-up; the firmware takes the MAC address from it (docs/developer/firmware-architecture.md).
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
    wire tick, aud_we, aud_re;
    wire [4:0] aud_a;
    wire [31:0] aud_wd, aud_rd;
    wire trap;
    wire [15:0] con_count;
    wire [7:0] con_rd;
    soc #(.RXPHASE(RXPHASE)) cpu (.clk(clk16), .resetn(resetn), .trap(trap),
             .rx_avail(rx_waits[rx_port]), .rx_waits(rx_waits), .rx_port(rx_port), .rx_len(rx_len), .rx_ts(rx_ts), .rx_tc(rx_tc),
             .rx_addr(rx_addr), .rx_data(rx_data), .rx_pop(rx_pop),
             .tx_clk(clk), .tx_ra(tx_at[7:0]), .tx_q(tx_word),
             .tx_send(tx_send), .tx_len(tx_len), .tx_port(tx_port), .tx_busy(tx_busy), .tx_on(q_txen),
             .mac(mac), .st(st), .cyc(cyc), .link({link1, link0}), .speed(speed), .counters(rx_port ? {n_lost[31:16], n_good[31:16]} : {n_lost[15:0], n_good[15:0]}),
             .rate(rate), .wclk(wclk), .trim(trim), .clkctl(clkctl), .pll_mon(pll_m),
             .tick(tick), .aud_we(aud_we), .aud_re(aud_re), .aud_a(aud_a), .aud_wd(aud_wd), .aud_rd(aud_rd),
             .mb_we(mb_we), .mb_a(mb_a), .mb_wd(mb_wd), .mb_go(mb_go), .mb_full(mb_full),
             .mb_acks(mb_acks), .adda_frames(adda_frames), .adda_seat(adda_seat), .dac_cell(dac_cell),
             .adc_cap(adc_cap), .adc_spare(adc_spare), .mcu_run(mcu_run), .pre_ok(pre_ok), .pre_on(pre_en),
             .mcu_r0e_n(r0e_n), .dna(dna), .dna_done(dna_done), .led(led),
             .rxphase(rxphase), .rx_check(rx_port ? {n_start[15:8], n_bad[23:16], n_crc[31:16]} : {n_start[7:0], n_bad[7:0], n_crc[15:0]}),
             .rx_twins(n_twin), .mdns_b(mdns_b),
             .mcu_r0e(r0e), .dbg(cdbg), .con_count(con_count), .con_clk(drck), .con_ra(con_a), .con_rd(con_rd));

    // ---------------------------------------------------------------- audio
`ifdef NO_AUDIO
    assign adc_new = 1'b0, adda_frames = 16'd0, adc_spare = 16'd0, dac_cell = 8'd0;
    assign a_hold = 1'b0, a_txen = 1'b0, b_txen = 1'b0, a_txd = 2'b00, b_txd = 2'b00;
    // What the test page shows of the board, read only (boxes/shared/first-test/fw/look.h). `chosen`: the values of register 0x0B that the controller has written since the configuration, a bit
    // each for 0 to 7, bit 8 for any other. `last_addr` still names the register one cycle after `wcount` has counted the write.
    reg [8:0] chosen = 0; reg [15:0] wcount_d = 0;
    always @(posedge clk16) begin
        wcount_d <= wcount;
        if (wcount != wcount_d && last_addr[30:0] == 31'h0B) chosen[r0b[31:3] ? 4'd8 : {1'b0, r0b[2:0]}] <= 1'b1;
    end
    // Of each PHY its registers 3 and 2, and slot 6 of mdio_poll. From the 100 MHz domain: they stand still but for the moment of a change, and the program reads them twice.
    reg [31:0] look = 0;
    always @(posedge clk16) case (aud_a)
        5'd0: look <= regs[16*2 +: 32];
        5'd1: look <= {16'd0, regs[16*6 +: 16]};
        5'd2: look <= regs[16*10 +: 32];
        5'd3: look <= {16'd0, regs[16*14 +: 16]};
        5'd4: look <= {15'd0, chosen, chain_len};
        default: look <= 32'd0;
    endcase
    assign aud_rd = look;
`else
    wire aud_busy;
    reg tick_d = 0;                      // the outputs change with the tick
    always @(posedge clk16) tick_d <= tick;
`ifdef WIDE_AUDIO
    // The frame clock is one bit long, as the original controller of the box expects it, which sets the converters up. The instant of the capture is that of the S32: no JTAG here.
    adda #(.FS_CELLS(1), .FS_EARLY(1)) ad (.aclk(pll_clk), .dbl(clkctl[2]), .cfg(8'h0B), .mclk(mclk), .bclk(bclk), .fs(fsync), .dout(dac_d0), .dout1(dac_d1),
             .din(adc_d0), .din1(adc_d1), .din2(adc_d2), .din3(adc_d3), .c16(clk16), .hold(aud_busy), .adc(adc_v), .adc_new(adc_new), .dac(aud_dac),
`else
    adda ad (.aclk(pll_clk), .dbl(clkctl[2]), .cfg(j0[7:0]), .cap(adc_cap), .mclk(mclk), .bclk(bclk), .fs(fsync), .dout(dac_d0),
             .din(adc_d0), .din1(adc_d1), .c16(clk16), .hold(aud_busy), .adc(adc_v), .adc_new(adc_new), .dac(aud_dac),
`endif
             .dac_upd(tick_d), .frames(adda_frames), .seat_t(adda_seat), .mute(~run), .dac_cell(dac_cell), .spare_n(adc_spare)
`ifdef DAC_CARD
             , .mclk2(dac_mclk), .bclk2(dac_bclk), .fs2(dac_fsync)
`endif
             );

`ifdef STEREO_LINES
    stereo_out #(.LINES(`STEREO_LINES)) so (.aclk(pll_clk), .c16(clk16), .dac(aud_dac[48*`STEREO_LINES-1:0]), .dac_upd(tick_d), .seat_t(adda_seat), .mute(~run),
             .mclk(st_mclk), .bclk(st_bclk), .lrck(st_lrck), .d(st_d));
`endif

`ifndef WIDE_AUDIO
    wire [95:0] aud_aes; wire [1:0] aes_rate;            // outputs 9 to 12
`endif
    audio au (.c16(clk16), .tick(tick), .st(st), .rate(rate),
              .reg_we(aud_we), .reg_re(aud_re), .reg_a(aud_a), .reg_wd(aud_wd), .reg_rd(aud_rd),
`ifdef WIDE_AUDIO
              .adc(adc_v), .dac(aud_dac), .busy(aud_busy), .trims(pre_en),
`else
              .adc(adc_v), .dac(aud_dac), .aes(aud_aes), .aes_rate(aes_rate), .busy(aud_busy), .trims(pre_en),
`endif
              .clk(clk), .link_b(link1),
              .rx_start(f_start), .rx_stb(f_stb), .rx_at(f_at), .rx_b(f_b), .rx_end(f_end), .rx_ok(f_ok), .rx_len(f_len),
              .rx_us(us), .rx_group(group), .rx_udp(udp), .rx_port(uport),
              .tx_en(tgl), .txq_idle(q_idle), .tx_hold(a_hold), .txen(a_txen), .txd(a_txd), .txen_b(b_txen), .txd_b(b_txd));
`endif

`ifndef AES_PINS_OFF                      // not offered on an SD8, whose ULTRANET sockets nobody has measured: these balls are left alone, and the logic is gone with them
    aes3_tx ax (.aclk(pll_clk), .on(aes_on), .rate(aes_rate), .c16(clk16), .pcm(aud_aes), .upd(tick_d), .mon(),
                .p({aes_b_p, aes_a_p}), .n({aes_b_n, aes_a_n}));
`endif

    // ---------------------------------------------------------------- state read back over JTAG
    wire [1023:0] dbg = {
        pll_m,                                                       // [1023:992]
        trim,                                                        // [991:968]
        xc1, dc1, ec1, ec0,                                          // [967:936]
        ferr1, ferr0,
`ifdef NO_AUDIO
        {6'h0, init_b},
`else
        7'h0,
`endif
        u1ptr, 7'h0, u0ptr,                                          // [935:888]
        nspi, nbad, nframes, rcount, wcount,                         // [887:808]
        last_rval, last_raddr, last_data, last_addr, r0b, r0e,       // [807:616]
        regs,                                                        // [615:360]
        n_sent, n_lost[15:0], n_bad[15:0], n_good[15:0],             // [359:296], of port A
        mac,                                                         // [295:248]
        st,                                                          // [247:216]
        cdbg,                                                        // [215:88]
        con_count,                                                   // [87:72]
        rounds,                                                      // [71:64]
        mb_acks[7:0], adda_frames[7:0], mb_full, adda_rst_n, ada_soen_n, mb_reads[2:0],
        clkctl[1:0], trap, link1, link0, phy1_dv, phy0_dv, n_phyrst, locked, resetn,   // [63:32]
        32'h53475630 };                                              // [31:0], "SGV0": the layout, for sd8_read.py

`ifdef NO_JTAG
    // No room for what JTAG shows, and nothing can be written. The port gives the level of the two serial lines and of the error lines of the PHYs. That is what keeps these four balls inputs:
    // left out they would get a pull-down, and the last two are straps of the PHYs, their addresses.
`ifdef SIM_JTAG
`define JTAG_SHOWN
`endif
`else
`define JTAG_SHOWN
`endif
`ifndef JTAG_SHOWN
    BSCAN_SPARTAN3A bs (.CAPTURE(), .DRCK1(), .DRCK2(), .SEL1(), .SEL2(), .SHIFT(), .TDI(), .UPDATE(), .TDO1(u1tx ^ phy0_err), .TDO2(u1rx ^ phy1_err));
    assign drck = 1'b0, shift = 1'b0, tdi = 1'b0, tdo = 1'b0;
    assign con_a = 8'd0, log_a = 8'd0, j0 = 32'h00000003;
`else
    // The BSCAN and its clocks stay here: the constraints know them by these names.
    wire drck2, upd, sel2, tdo2;
`ifdef SIM
    assign sim_dbg = dbg;
    assign drck = sim_drck; assign shift = sim_shift; assign tdi = 1'b0; assign sim_tdo = tdo;
    assign drck2 = 1'b0; assign upd = 1'b0; assign sel2 = 1'b0;
`else
    BSCAN_SPARTAN3A bs (.CAPTURE(), .DRCK1(drck), .DRCK2(drck2), .SEL1(), .SEL2(sel2),
                        .SHIFT(shift), .TDI(tdi), .UPDATE(upd), .TDO1(tdo), .TDO2(tdo2));
`endif
    jtag_port jt (.dbg(dbg), .drck(drck), .shift(shift), .tdi(tdi), .tdo(tdo), .con_a(con_a), .con_c(con_rd),
                  .log_a(log_a), .log0_c(u0rd), .log1_c(u1rd),
                  .drck2(drck2), .upd(upd), .sel2(sel2), .tdo2(tdo2), .clk(clk16), .cfg(j0));
`endif
endmodule
