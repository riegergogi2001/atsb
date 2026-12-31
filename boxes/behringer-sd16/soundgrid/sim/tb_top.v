// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
`timescale 1ns/1ps
// Bench of the complete system: the whole gateware runs the real firmware.
// The frames of rx.hex are injected on port A as the PHY would (PORTS: on A or B, see two_ports.v); everything the SD16 sends is written to tx.txt (one
// frame per line, FCS included); the JTAG chain is read at the end and written to jtag.txt (one line of 0 and 1, first
// bit out first).
// Driven by tests/sim/test_top.py, which prepares rx.hex and checks the results.
//
// rx.hex: for each frame, length (2 bytes, least significant first) then the bytes without the FCS; a length of zero
// ends the file. Length FFFE: waits until the sample counter is a multiple of 512, plus the next 2 bytes: a date of the unit,
// which it rounds up to such a multiple, is then always as far away. Length FFFD: order to the audio
// server in the next 2 bytes, 0 stop, 1 go on, 2 leave out one packet; 3 is a restart of the processor: restart.txt, the number of frames that had left. Length FFFF: pause, of the duration given by the next 2 bytes in tenths of a millisecond.
// In a scenario of the two ports (PORTS) length FFFD does something to the cables instead, by the next 2 bytes (two_ports.v).
//
// The MCU is simulated on its register bus (levels of 190 ns): it writes 0x0E as reg_init would (0), then as the read
// of the switch would (position SEL_POS in bits 15:14, model in bit 17), and SEL_LATE (if defined) later, after the
// choice of the mode. SEL_POS = -1: silent MCU.
// At the end, it reads register 0x0F (LEDs), written to r0f.txt.
// The controller also does what the converters and the preamps need (converters.v models the converters): it sets
// them up at start-up and each time bit 31 of 0x0F falls or rises, reading it every ms (100 ms on the board), and
// unmutes the analogue outputs 3 ms after it rises (0.9 s). It sends a preamp word with every 48 V bit set, whatever
// was asked. spi.txt: every frame that reached a converter; dac.txt: every frame that the DAC played; pre.txt:
// what the preamp chain got.
// POS_LATE_NS: the real position comes that much later, after the choice of the mode if it is long.
// SEL_BACK: after SEL_LATE, the position 4 ms later. Then, once everything has been recorded, a 48 V command over JTAG, a
// restart of the processor with the outputs on and another command still unread, and the words of the controller for both: relock.txt, which starts with register 0x70 read on the
// second position and after the return.
// SRV0, SRV1: channels in the first and in the second stream of the audio server (SERVER).
// aes.txt: every change of the wires of the digital outputs, with the time and the cycle of the PLL (tests/sim/aes_lines.py).
// NO_PREAMPS: 1 for the image whose preamps are off for good. pre.txt also gives the digital level of every channel.
// adclink.txt: ADC frames misread up to the first "normal operation" (-1: never reached), and up to the end.
// PHASES: at the end, frames received with each phase of the reception (register 0x74), from the PHY of the data sheet and
// from one that is stable except for 2 ns; then the registers that no firmware of this scenario uses: phases.txt.
// run.txt: each change of "normal operation" (register 0x58): time, value, seats of the converter frame asked for since the
// change before, and the cell where the DAC samples arrive at that moment and from the last seat on.
// LOCK_CELLS: 3 bytes: the 1st, 2nd and 3rd time that "normal operation" is off, 3 ms later, the converter
// frame is put where the DAC samples arrive in that cell, as if the PLL had locked there. tb_adda_seat with NOSEAT gives the
// cells that spoil the samples: 255 and 0 the outputs, 4 (48 kHz) and 8 (96 kHz) the inputs.
// PLL_OFF: the PLL never settles, it runs faster than its reference by this factor. PLL_DEAD: it gives no clock at all.
// mute.txt: each digital level written for an input: time, input from 0, level; time, -1, 0 when the controller has taken a message;
// then, last, the lowest level that input 16 had.
// NET: 0 for the program built with NET=0. Otherwise cycles.txt: for each frame of IPv4 or ARP, its protocol (1, 6, 17; 255 ARP; 256
// sent without a question), its length and the cycles of 16 MHz it took, from the start of the turn of the main loop; the
// longest turns without any as protocol 0. stack.txt: bytes of stack used.
// SERVER: an audio server sends 8 channels to the SD16, with the token and packet size it is configured for. server.txt: time of
// each order, 3 for its first packet after a stop, 4 when it has sent its last packet of the configuration before a date,
// and 5 when the program has made that switch.
// SRV_LATE: every packet of the server comes that many samples later, as through a busy server and a network.
`ifndef INPUTS
`define INPUTS 16                       // 8: an SD8, with one ADC and a preamp chain of 72 bits
`endif
`define CHAIN (9 * `INPUTS)
// BOARD_LINES: the file of boxes/shared/bench for a box that is tested behind the pads of its board: the module `board`, with `top` as `unit` inside, and what is watched at its lines.
// `TOP is where the names of the gateware are found, with a board or without one.
// AS_BUILT: the gateware as it is in the image, with every lock of the board, and without the state for a JTAG adapter where the board leaves it out (NO_JTAG in rtl/top.v). Without
// it the locks are open, and the tests can read that state on every board (SIM_JTAG).
// WIDE_AUDIO: a DL32, 32 inputs and 16 outputs, always on its board; box_dl32.v says what stands around it. FAULT_MUTES, NO_SWITCH: its controller, which sends no word for the
// preamps through the FPGA, mutes with bit 0 of register 0x0F too, and has other bits in 0x0E: 15:14 are 2 here, and the firmware must not care.
`ifdef WIDE_AUDIO
`define W0E(position) 32'h9A048000
`define PREAMP_WORD(word)
`define LEVEL_TOP 21
`define MAIL_WORDS 8
`else
`define W0E(position) ((position) << 14) | 32'h18020000
`define PREAMP_WORD(word) mcu_spi(1, `CHAIN, {`INPUTS{word}})
`define LEVEL_TOP 20
`define MAIL_WORDS 4
`endif
`ifdef LARGE_MEMORY
`define RAM_END 32'h00014000
`elsif FEW_BLOCK_RAMS
`define RAM_END 32'h00012A00
`else
`define RAM_END 32'h00012000
`endif
`ifndef SEL_POS
`define SEL_POS 2
`endif
`ifndef BOOT_NS
`define BOOT_NS 5000000
`endif
`ifndef POS_LATE_NS
`define POS_LATE_NS 0
`endif
`ifndef NO_PREAMPS
`define NO_PREAMPS 0
`ifndef AS_BUILT
`define LOCKS_OPEN
`endif
`endif
`ifndef AS_BUILT
`define SIM_JTAG
`endif
`ifndef PHY_NS
`define PHY_NS 8.3                       // delay of the RMII clock from the FPGA to the PHY
`endif
`ifndef CABLES
`define CABLES 3
`endif
`ifndef PORTW
`define PORTW 26
`endif
`ifndef LOCKW
`define LOCKW 14                        // 1 ms on 17-24 locks until power-off
`endif
`ifndef NET
`define NET 1
`endif
`ifndef SRV0
`define SRV0 8
`endif
`ifndef SRV1
`define SRV1 0
`endif
`ifndef SRV_LATE
`define SRV_LATE 0
`endif
`ifndef TAIL_NS
`define TAIL_NS 30000000
`endif
`ifdef BOARD_LINES
`define TOP dut.unit
`else
`define TOP dut
`endif
`ifdef FPGA_SETS_PLL
`include "clock_chip_model.v"             // boxes/shared/bench
`endif
module tb_top;
    reg clk100 = 0; always #5 clk100 = ~clk100;
    reg clk16 = 0; always #31.25 clk16 = ~clk16;
    reg drck = 0, shift = 0;
    wire tdo;
    wire rclk0, rclk1, txen0, txen1, n_phyrst, mdc, miso;
    wire [1:0] txd0, txd1;
    reg dv = 0; reg [1:0] rxd = 0;
    reg sck = 0, sel0_n = 1, sel1_n = 1, mosi = 0;
    wire mdio; pullup (mdio);
    // Cables of ports A and B: both plugged in at the start if CABLES is not given; two_ports.v pulls them. `to`: ports that get the frame on the wire.
    reg [1:0] cable = `CABLES, to = 2'b01;
    // KSZ_PHYS: a board that must cope with two KSZ8081, which both answer at address 0 at first. The LAN8720A and other addresses: boxes/shared/lattice/sim/mdio_poll_tb.v.
`ifdef KSZ_PHYS
`define PHY_B 3
`define PHY_KIND 2
`else
`define PHY_B 1
`define PHY_KIND 0
`endif
    phy_model #(.ADDR(0), .KIND(`PHY_KIND)) phy_a (.nrst(n_phyrst), .mdc(mdc), .mdio(mdio), .link(cable[0]));
    phy_model #(.ADDR(`PHY_B), .KIND(`PHY_KIND)) phy_b (.nrst(n_phyrst), .mdc(mdc), .mdio(mdio), .link(cable[1]));
`ifdef KSZ_PHYS
    defparam `TOP.mp.QUICK = 1;           // the search takes 0.9 ms, and what these benches ask and measure begins sooner
`endif
    wire [1023:0] dbg;

    // Model of the PLL: 512 times the word clock received.
    wire pll_in, pll_cs_n, pll_din, pll_sck;
    // Each period of its word clock gives HALVES changes of the output. FPGA_SETS_PLL: the ratio that the chip was told, for 64 x Fs, and nothing before it was told; else x 512, taken for granted.
`ifdef FPGA_SETS_PLL
    wire [31:0] chip_ratio; wire chip_on; reg [5:0] ref_n = 0;
    always @(posedge pll_in) ref_n <= ref_n + 1'b1;
    wire pll_heard = ref_n[5]; wire [31:0] halves = chip_on ? chip_ratio >> 13 : 0;
`else
    wire pll_heard = pll_in; wire [31:0] halves = 1024;
`endif
`ifdef FPGA_SETS_PLL
    clock_chip_model chip (.cs_n(pll_cs_n), .sck(pll_sck), .din(pll_din), .ratio(chip_ratio), .ready(chip_on));
`endif
    reg pll_out = 0;
    realtime tp = 0, per = 0;
    // Average of the input period, and a slow correction of the phase, as a real PLL: 512 cycles per period without
    // slipping, and without the 62.5 ns steps of the word clock. The interval in which the word clock starts or changes is
    // cut anywhere: the period is taken from the next one. Else the model wandered for 10 ms, depending on that instant.
    // From 5 % on it is a change, 48 to 44.1 kHz is 8 %. With 10 % here, that one went through the slow average, and the
    // scenario rates showed what a PLL that settles slowly does: the frame, seated while the PLL seemed to stand still, moved on to
    // cells 114 to 128 after the outputs had opened, and nothing seats it again then (outputs_tick() of fw/outputs.c). No scenario
    // shows that now. Whether the real PLL does it is measured on the unit: boxes/behringer-sd16/soundgrid/docs/hardware-checklist.md, step 8.
    realtime avg = 0, p; integer nout = 0; reg cut = 0;
    always @(posedge pll_heard) begin
        p = $realtime - tp;
        if (halves == 0) begin avg = 0; per = 0; cut = 0; end
        else if (tp != 0) begin
            if (cut || p > 1.05 * avg || p < 0.95 * avg) begin cut = !cut; avg = p; nout = 0; end
            else begin avg = avg + (p - avg) / 32.0; nout = nout - halves; end
            per = avg / halves * (1.0 + nout / 65536.0);
`ifdef PLL_DEAD
            per = 0;
`endif
`ifdef PLL_OFF
            per = avg / halves / `PLL_OFF;
`endif
        end
        tp = $realtime;
    end
    always begin if (per > 0) begin #(per) pll_out = ~pll_out; nout = nout + 1; end else #1000; end

    wire on_a = to[0] && cable[0], on_b = to[1] && cable[1];
`ifdef WIDE_AUDIO
`include "box_dl32.v"
`else
    localparam OUTPUTS = 8;
    // Converter board: 7 ns from the FPGA to the converters, 6 ns back.
    wire mclk, bclk, fsync, dac_d0, ada_sclk, ada_sdout, ada_slat, ada_soen_n, cs_ad_n, cs_da_n, adda_rst_n;
    reg mclk_b = 0, bclk_b = 0, fs_b = 0, dac_b = 0, adc0 = 0, adc1 = 0; wire sd0, sd1;
    always @(mclk) mclk_b <= #7 mclk;
    always @(bclk) bclk_b <= #7 bclk;
    always @(fsync) fs_b <= #8 fsync;
    always @(dac_d0) dac_b <= #8 dac_d0;
    always @(sd0) adc0 <= #6 sd0;
    always @(sd1) if (`INPUTS > 8) adc1 <= #6 sd1;
    adc_model #(.FIRST(0)) a0 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd0));
    adc_model #(.FIRST(8)) a1 (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd1));
    wire [191:0] played, da_played; wire strobe, da_strobe;
    dac_model da (.rst_n(adda_rst_n), .cs_n(cs_da_n), .cclk(ada_sclk), .cdin(ada_sdout), .mclk(mclk_b), .sclk(bclk_b),
                  .fs(fs_b), .sdin(dac_b), .dout(da_played), .strobe(da_strobe));
`ifdef STEREO_LINES
    // A box with stereo converters at its outputs: what they play counts, not the line of 8 channels, which leads nowhere there. The DAC above goes on for its control port.
    wire st_bclk, st_lrck; wire [`STEREO_LINES-1:0] st_d; reg st_bclk_b = 0, st_lrck_b = 0; reg [`STEREO_LINES-1:0] st_d_b = 0;
    always @(st_bclk) st_bclk_b <= #7 st_bclk;
    always @(st_lrck) st_lrck_b <= #8 st_lrck;
    always @(st_d) st_d_b <= #8 st_d;
    stereo_dac_model #(.LINES(`STEREO_LINES)) st (.bclk(st_bclk_b), .lrck(st_lrck_b), .d(st_d_b), .played(played), .strobe(strobe));
    integer st_seen = 0; wire [31:0] st_errors = st.errors - st_seen;
    always @(posedge clk16) st_seen <= st.errors;
`else
    wire [31:0] st_errors = 0;
    assign played = da_played, strobe = da_strobe;
`endif
    reg unmuted = 0;                     // MUTEOFF of the controller
    // Timing errors with the outputs open. Not counted from the moment the firmware withdraws "normal operation":
    // the clocks move then, until the controller mutes (up to 1 ms here, 100 ms on the board).
    integer errs = 0;
    always @(posedge clk16) begin
        if (unmuted && `TOP.run) errs = errs + a0.errors + a1.errors + da.errors + st_errors;
        a0.errors = 0; a1.errors = 0; da.errors = 0;
    end
`endif
    integer fdac, fspi, nbit = 0, q; reg [23:0] sreg = 0;
`ifdef SEL_BACK
    integer fre; initial fre = $fopen("relock.txt", "w");   // before any file is closed: a number would be used again
`endif
`ifdef PHASES
    integer fph; initial fph = $fopen("phases.txt", "w");
`endif
    initial begin fdac = $fopen("dac.txt", "w"); fspi = $fopen("spi.txt", "w"); end
    always @(strobe) begin
        $fwrite(fdac, "%0d %0d %b", $time, `TOP.au.mt, unmuted);
        for (q = 0; q < OUTPUTS; q = q + 1) $fwrite(fdac, " %0d", played[24*q +: 24]);
        $fwrite(fdac, "\n");
    end
`ifndef WIDE_AUDIO
    wire cs_any = cs_ad_n & cs_da_n;
    always @(negedge cs_any) nbit = 0;
    always @(posedge ada_sclk) begin sreg = {sreg[22:0], ada_sdout}; nbit = nbit + 1; end
    reg was_dac = 0; always @(negedge cs_da_n) was_dac = 1; always @(negedge cs_ad_n) was_dac = 0;
    always @(posedge cs_any) if (adda_rst_n) $fwrite(fspi, "%0d %s %0d %06x %b\n", $time, was_dac ? "DAC" : "ADC", nbit, sreg, unmuted);
    // Preamp chain: the shift registers, their latch and their output enable.
    reg [`CHAIN-1:0] chain = 0, relays = 0; integer nslat = 0, non = 0;
    always @(posedge ada_sclk) chain = {chain[`CHAIN-2:0], ada_sdout};
    always @(posedge ada_slat) begin relays = chain; nslat = nslat + 1; end
    always @(negedge ada_soen_n) non = non + 1;
`endif
    integer frun, seats = 0; reg run_d = 0; reg [7:0] clo = 255, chi = 0;
    initial frun = $fopen("run.txt", "w");
    integer fresh = 0;                   // samples since the last seat: the cell read is that of 2 samples before
    always @(`TOP.adda_seat) if ($time > 0) begin seats = seats + 1; fresh = 0; end
    always @(posedge clk16) begin
        if (`TOP.tick) fresh = fresh + 1;
        if (fresh < 4) begin clo = 255; chi = 0; end
        else if (`TOP.tick) begin if (`TOP.dac_cell < clo) clo = `TOP.dac_cell; if (`TOP.dac_cell > chi) chi = `TOP.dac_cell; end
        if (`TOP.mcu_run != run_d) begin
            run_d = `TOP.mcu_run;
            $fwrite(frun, "%0d %b %0d %0d %0d %0d\n", $time, run_d, seats, `TOP.dac_cell, clo, chi); $fflush(frun);
            seats = 0;
        end
    end
`ifdef LOCK_CELLS
    reg [23:0] cells = `LOCK_CELLS; integer lk;
    initial begin
        for (lk = 0; lk < 3; lk = lk + 1) begin
            wait (!`TOP.mcu_run); #3000000 @(negedge pll_out);
            `TOP.ad.n = `TOP.ad.n + cells[23:16] - `TOP.dac_cell; cells = cells << 8;
            wait (`TOP.mcu_run);
        end
    end
`endif
    integer misread = -1;                // converter frames misread up to the first "normal operation"
    always @(posedge `TOP.run) if (misread < 0) misread = `TOP.adc_spare;
    integer back_on = 0;                 // cycles with the outputs on since it was cleared
    always @(posedge clk16) if (!ada_soen_n) back_on = back_on + 1;
    integer unsafe = 0;                  // cycles with the outputs on and the switch on 17-24 (one: the flip-flop of the pad)
    always @(posedge clk16) if (`TOP.r0e[15] && !ada_soen_n) unsafe = unsafe + 1;

    wire [3:0] aes_w;                    // without them, AES_PINS_OFF, aes.txt stays empty
    integer faes, npll = 0; initial faes = $fopen("aes.txt", "w");
    always @(posedge pll_out) npll = npll + 1;
    always @(aes_w) $fwrite(faes, "%0.0f %b %b %b %b %0d\n", $realtime * 1000.0, aes_w[3], aes_w[2], aes_w[1], aes_w[0], npll);

`ifdef BOARD_LINES
    // One name for each line, in both of these benches
    wire dv_a = on_a ? dv : 1'b0, dv_b = on_b ? dv : 1'b0; wire [1:0] rxd_a = on_a ? rxd : 2'b00, rxd_b = on_b ? rxd : 2'b00;
    defparam dut.unit.PORTW = `PORTW, dut.unit.LOCKW = `LOCKW, dut.unit.NET = `NET;
`ifdef RXPHASE
    defparam dut.unit.RXPHASE = `RXPHASE;
`endif
`include `BOARD_LINES
`else
    top #(
`ifdef RXPHASE
        .RXPHASE(`RXPHASE),
`endif
        .NET(`NET), .RSTW(6), .GATE(160000), .DAC_IDLEW(12), .PORTW(`PORTW), .LOCKW(`LOCKW), .CHAIN(`CHAIN), .NO_PREAMPS(`NO_PREAMPS)) dut (.fpgaclk(1'b0),
        .phy0_rclk(rclk0), .phy0_txen(txen0), .phy0_txd(txd0), .phy0_dv(on_a ? dv : 1'b0), .phy0_err(1'b0), .phy0_rxd(on_a ? rxd : 2'b00),
        .phy1_rclk(rclk1), .phy1_txen(txen1), .phy1_txd(txd1), .phy1_dv(on_b ? dv : 1'b0), .phy1_err(1'b0), .phy1_rxd(on_b ? rxd : 2'b00),
        .n_phyrst(n_phyrst), .phymdc(mdc), .phymdio(mdio),
        .spi_clk(sck), .sel0_n(sel0_n), .sel1_n(sel1_n), .spi_mosi(mosi), .spi_miso(miso),
        .u1tx(1'b1), .u1rx(1'b1),
        .pll_in(pll_in), .pll_cs_n(pll_cs_n), .pll_din(pll_din), .pll_sck(pll_sck), .pll_out(pll_out), .adc_d0(adc0), .adc_d1(adc1),
        .mclk(mclk), .bclk(bclk), .fsync(fsync), .dac_d0(dac_d0), .ada_sclk(ada_sclk), .ada_sdout(ada_sdout),
        .ada_slat(ada_slat), .ada_soen_n(ada_soen_n), .cs_ad_n(cs_ad_n), .cs_da_n(cs_da_n), .adda_rst_n(adda_rst_n),
`ifndef AES_PINS_OFF
        .aes_a_p(aes_w[3]), .aes_a_n(aes_w[2]), .aes_b_p(aes_w[1]), .aes_b_n(aes_w[0]),
`endif
`ifdef STEREO_LINES
        .st_mclk(), .st_bclk(st_bclk), .st_lrck(st_lrck), .st_d(st_d),
`endif
        .sim_clk100(clk100), .sim_clk16(clk16), .sim_dbg(dbg),
        .sim_drck(drck), .sim_shift(shift), .sim_tdo(tdo));
`endif

    function [31:0] crc8(input [31:0] c, input [7:0] b);
        integer k; reg [31:0] r;
        begin
            r = c ^ b;
            for (k = 0; k < 8; k = k + 1) r = r[0] ? (r >> 1) ^ 32'hEDB88320 : r >> 1;
            crc8 = r;
        end
    endfunction

    // ---------------------------------------------------------------- to the SD16
    // What the data sheet of the PHY (LAN8720A) promises, from the clock at its pin, PHY_NS after it leaves the FPGA: the
    // former value until 3 ns after a rising edge, the new one from 14 ns, unknown in between, except for DV while it does
    // not change: a real one stays at 1 through a frame, so its start is seen with any phase. `ideal`: no delay, the
    // change at 8 ns to within 1 ns.
    reg phyc = 0, ideal = 0;
    always @(rclk0) phyc <= #(`PHY_NS) rclk0;
    task phy(input v, input [1:0] d);
        if (ideal) begin @(posedge rclk0); dv <= #7 1'bx; rxd <= #7 2'bx; dv <= #9 v; rxd <= #9 d; end
        else begin @(posedge phyc); if (dv !== v) dv <= #3 1'bx; rxd <= #3 2'bx; dv <= #14 v; rxd <= #14 d; end
    endtask
    task send_byte(input [7:0] b);
        integer k;
        for (k = 0; k < 4; k = k + 1) phy(1'b1, b >> (2 * k));
    endtask
    reg [7:0] rx [0:65535];
    integer pos = 0, n, i, nsent = 0;
    reg [31:0] c;
    reg wire_busy = 0;                   // one sender at a time: the controller below, or the audio server
    task take_wire; begin while (wire_busy) @(posedge rclk0); wire_busy = 1; end endtask
    task send_frame;
        begin
            take_wire;
`ifdef PORTS
            to = ports.route(rx[pos][0]);
`endif
            c = 32'hFFFFFFFF;
            for (i = 0; i < 7; i = i + 1) send_byte(8'h55);
            send_byte(8'hD5);
            for (i = 0; i < n || i < 60; i = i + 1) begin
                send_byte(i < n ? rx[pos + i] : 8'h00);
                c = crc8(c, i < n ? rx[pos + i] : 8'h00);
            end
            c = ~c;
            for (i = 0; i < 4; i = i + 1) send_byte(c >> (8 * i));
            phy(1'b0, 2'b0);
            nsent = nsent + 1;
            repeat (48) @(posedge rclk0);
            wire_busy = 0;
        end
    endtask

    reg [1:0] server = 1;                                // orders of rx.hex
`ifdef SERVER
    // Audio server: a packet as soon as its last sample is taken, dated on the clock of the SD16, which is the
    // master. Channel c carries {c, date}, so that whatever comes out of the DAC tells where it comes from; from 8 on the
    // sample is negative. It knows nothing of a change of rate before its next configuration: like real devices, it goes on
    // meanwhile. SRV0 and SRV1 channels in the first two streams, each on the slot of the same number.
    function [31:0] tofloat(input [23:0] v);             // v / 2^23, v signed
        integer e; reg [23:0] m;
        begin
            m = v[23] ? -v : v; e = 127;
            while (!m[23]) begin m = m << 1; e = e - 1; end
            tofloat = v == 0 ? 0 : {v[23], e[7:0], m[22:0]};
        end
    endfunction
    integer fsv; initial fsv = $fopen("server.txt", "w");
    // The configuration that it sends: that of the receive set opened last. From the date on that the answer to activate_config names, by the count of the server (`dated`, below), so what the
    // program does at the switch, and when, moves nothing: the last packets of the old one leave after the date, SRV_LATE later still. Without a date, as for a slave, or when the reception
    // was off meanwhile, as at another rate: when the program writes register 0 of the audio block.
    reg sv = 0, opened = 0; wire [31:0] sv0 = `TOP.au.from[{sv, 2'd0}], sv1 = `TOP.au.from[{sv, 2'd1}]; wire [7:0] svlg = sv ? `TOP.au.rlg1 : `TOP.au.rlg0;
    reg on = 0, dated = 0, answer = 0; reg [31:0] sdate = 0;
    always @(posedge clk16) if (`TOP.au.reg_we) begin
        if (`TOP.au.reg_a == 3) opened <= `TOP.au.set;
        if (`TOP.au.reg_a == 0) begin
            if (`TOP.au.reg_wd[0]) begin
                if (on && dated && sv0[31]) $fwrite(fsv, "%0d 5\n", $time); else begin sv = opened; dated = 0; end
            end
            on = `TOP.au.reg_wd[0];
        end
    end
    task heard(input integer rank, input [7:0] b);       // each byte that the box sends
        case (rank)
            12: answer = b == 8'h89;
            13: answer = answer && b == 8'h08;
            24: answer = answer && b == 8'h1c;           // answer to activate_config
            25: answer = answer && b == 8'h82;
            40, 41, 42, 43: if (answer) begin sdate = {b, sdate[31:8]}; dated = rank == 43; end
        endcase
    endtask
    reg stopped = 1, drop;
    reg [7:0] af [0:1513]; reg [31:0] base, adate, ac, w32, rsl; integer ai, al, afpp, as, achn, sl, nch; reg [3:0] ch;
    initial begin
        wait (n_phyrst);
        forever begin
            @(posedge clk16);
            if (server == 0) stopped = 1;
            if (sv0[31] && `TOP.tick && server != 0) begin
                @(posedge clk16); @(posedge clk16);
                base = `TOP.au.mt - `SRV_LATE;
                if (dated && opened != sv && $signed(base - sdate) > 0) begin $fwrite(fsv, "%0d 4\n", $time); sv = opened; dated = 0; end
                afpp = 8 << svlg[1:0];
                drop = server == 2 && (base & (afpp - 1)) == 0;
                if (drop) server = 1;
                else if (stopped && (base & (afpp - 1)) == 0) begin $fwrite(fsv, "%0d 3\n", $time); stopped = 0; end
                if (!drop && !stopped)
                for (sl = 0; sl < 2; sl = sl + 1) begin
                    rsl = sl ? sv1 : sv0; nch = sl ? `SRV1 : `SRV0;
                    afpp = 8 << (sl ? svlg[3:2] : svlg[1:0]);
                    if (rsl[31] && nch != 0 && (base & (afpp - 1)) == 0) begin
                        adate = base - afpp;
                        al = 48 + nch * 4 * afpp;
                        for (ai = 0; ai < 48; ai = ai + 1) af[ai] = 0;
                        for (ai = 0; ai < 6; ai = ai + 1) af[ai] = `TOP.mac >> 8 * ai;
                        af[6] = 8'h0a; af[9] = rsl[7:0]; af[10] = rsl[15:8]; af[11] = rsl[23:16];
                        af[12] = 8'h89; af[13] = 8'h08; af[14] = 1; af[15] = 5; af[16] = 3; af[18] = 1; af[19] = 8'h10; af[20] = 1; af[22] = 1;
                        for (ai = 0; ai < 4; ai = ai + 1) begin af[28 + ai] = (sv ? `TOP.au.token1 : `TOP.au.token0) >> 8 * ai; af[40 + ai] = adate >> 8 * ai; end
                        af[44] = afpp; af[46] = rsl[30:24];
                        for (achn = 0; achn < nch; achn = achn + 1) for (as = 0; as < afpp; as = as + 1) begin
                            ac = adate + as;
                            ch = sl ? achn + `SRV0 : achn; w32 = tofloat({ch, ac[19:0]});
                            for (ai = 0; ai < 4; ai = ai + 1) af[48 + 4 * (achn * afpp + as) + ai] = w32 >> 8 * ai;
                        end
                        take_wire;
`ifdef PORTS
                        to = ports.route(1'b0);
`endif
                        ac = 32'hFFFFFFFF;
                        for (ai = 0; ai < 7; ai = ai + 1) send_byte(8'h55);
                        send_byte(8'hD5);
                        for (ai = 0; ai < al; ai = ai + 1) begin send_byte(af[ai]); ac = crc8(ac, af[ai]); end
                        ac = ~ac;
                        for (ai = 0; ai < 4; ai = ai + 1) send_byte(ac >> 8 * ai);
                        phy(1'b0, 2'b0);
                        repeat (48) @(posedge rclk0);
                        wire_busy = 0;
                    end
                end
            end
        end
    end
`endif

    // ---------------------------------------------------------------- from the SD16
    // The whole firmware console: the gateware only keeps its last 256 characters.
    integer fcon; initial fcon = $fopen("console.txt", "w");
    always @(posedge clk16) if (`TOP.cpu.con_we) $fwrite(fcon, "%c", `TOP.cpu.mem_wdata[7:0]);
    integer ftx, fst, nd = 0, ntx = 0;
    wire txen = txen0 | txen1; wire [1:0] txd = txd0 | txd1;      // the port in use, the other one is silent
    integer nsg = 0; reg web = 0;        // SoundGrid frames only: those of IPv4 come on their own and answer nothing
    reg [7:0] cur = 0; reg started = 0; reg txp = 0;
    always @(posedge rclk0) begin
        txp <= txen;
        if (txen) begin
            if (!started) begin if (txd == 2'b11) begin       // delimiter: master counter at this instant
                started <= 1; nd <= 0; $fwrite(fst, "%08x\n", `TOP.au.mt);
            end end
            else begin
                cur = {txd, cur[7:2]};
                nd <= nd + 1;
                if (nd % 4 == 3) $fwrite(ftx, "%02x", cur);
`ifdef SERVER
                if (nd % 4 == 3) heard(nd / 4, cur);
`endif
                if (nd == 51) web <= cur == 8'h08;
            end
        end else if (txp) begin $fwrite(ftx, "\n"); started <= 0; ntx = ntx + 1; if (!web) nsg = nsg + 1; end
    end
`ifdef PORTS
    two_ports ports ();
`else
    always @(posedge clk100) if (txen1 || txd1 != 0) begin $display("ERROR: something sent on port B"); $finish; end
`endif
    always @(posedge clk16) if (`TOP.trap) begin
        $display("ERROR: processor stopped, pc=%h", `TOP.cpu.cpu.pc); $finish;
    end

    // ---------------------------------------------------------------- time spent on the web page
    // A turn of the main loop starts with the read of register 0x10; the frame is handled first, then released.
    integer fcy = 0, fsp, turn = 0, longest = 0; reg other = 0; reg [31:0] low = `RAM_END;
    wire at = `TOP.cpu.mem_valid && !`TOP.cpu.ready;
    wire [9:0] rb = `TOP.rxq.rbase;
    wire [31:0] rx3 = `TOP.rxq.mem[rb + 10'd3], rx5 = `TOP.rxq.mem[rb + 10'd5];
`ifdef FEW_BLOCK_RAMS                    // where the frame to send lies
`define FRAME_TYPE `TOP.cpu.ram.more.third.mem[3][7:0]
`else
`define FRAME_TYPE `TOP.txq.mem[3][7:0]
`endif
    initial if (`NET) fcy = $fopen("cycles.txt", "w");
    always @(posedge clk16) if (`NET && `TOP.resetn) begin
        turn <= turn + 1;
        if (`TOP.cpu.cpu.x[2] > 32'h00010000 && `TOP.cpu.cpu.x[2] < low) low <= `TOP.cpu.cpu.x[2];
        if (at && `TOP.cpu.mem_addr == 32'h80000010 && `TOP.cpu.mem_wstrb == 0) begin
            if (!other && turn > longest && ntx > 0) begin longest <= turn; $fwrite(fcy, "0 0 %0d\n", turn); end
            turn <= 0; other <= 0;
        end
        if (`TOP.cpu.rx_pop && rx3[7:0] == 8'h08) begin
            other <= 1; $fwrite(fcy, "%0d %0d %0d\n", rx3[15:8] == 8'h06 ? 255 : rx5[31:24], `TOP.cpu.rx_len, turn);
        end
        if (`TOP.cpu.tx_send && `FRAME_TYPE == 8'h08) begin
            if (!(`TOP.cpu.rx_avail && rx3[7:0] == 8'h08)) $fwrite(fcy, "256 %0d %0d\n", `TOP.cpu.tx_len, turn);
            other <= 1;
        end
    end

    // ---------------------------------------------------------------- simulated MCU
    task mcu_frame(input typ, input [31:0] v, output [31:0] rd);
        integer k; reg [32:0] w;
        begin
            w = {typ, v}; rd = 0;
            sel0_n = 0; #400;
            for (k = 32; k >= 0; k = k - 1) begin
                mosi = w[k]; #190 sck = 1; #100 if (k < 32) rd = {rd[30:0], miso}; #90 sck = 0;
            end
            #200 sel0_n = 1; #400;
        end
    endtask
    reg [31:0] mdummy, r0f;
    task mcu_wr(input [31:0] a, input [31:0] d); begin mcu_frame(1, a & 32'h7fffffff, mdummy); mcu_frame(0, d, mdummy); end endtask
    task mcu_rd(input [31:0] a, output [31:0] d); begin mcu_frame(1, a | 32'h80000000, mdummy); mcu_frame(0, 0, d); end endtask
    // Peripheral bus: register 0x0B says who listens, then one selection of `nb` bits.
    task mcu_spi(input [2:0] dest, input integer nb, input [143:0] v);
        integer k;
        begin
            mcu_wr(32'h0B, dest);
            sel1_n = 0; #400;
            for (k = nb - 1; k >= 0; k = k - 1) begin mosi = v[k]; #190 sck = 1; #190 sck = 0; end
            #200 sel1_n = 1; #1600;
        end
    endtask
`ifndef WIDE_AUDIO
    task box_boot; ; endtask
    task mcu_converters; begin
        mcu_spi(2, 24, 24'h9E018B);
        mcu_spi(3, 24, 24'h300281); mcu_spi(3, 24, 24'h3003C0); mcu_spi(3, 24, 24'h300280);
    end endtask
`endif
    integer fr;
    reg mcu_stop = 0, mcu_idle = 0, runs = 0; realtime trun = 0; reg late_done = 0, back_done = 0;
    initial if (`SEL_POS < 0) mcu_idle = 1; else begin
        #500000 box_boot;
        mcu_wr(32'h0E, 32'h0);                           // reg_init
        // Bits 28 and 27: converters out of reset, preamp outputs allowed.
        #(`POS_LATE_NS);
        #500000 mcu_wr(32'h0E, `W0E(`SEL_POS));
        mcu_converters;
        `PREAMP_WORD(9'h101);                   // before the mode is known
        while (!mcu_stop) begin
            #700000 mcu_rd(32'h0F, r0f);
`ifdef FAULT_MUTES
            if (r0f[0] == r0f[31]) begin $display("ERROR: a fault and normal operation do not say the same: %h", r0f); $finish; end
`endif
            if (r0f[31] != runs) begin
                runs = r0f[31]; trun = $realtime;
                if (!runs) unmuted = 0;
                mcu_converters;
            end
            if (runs && $realtime - trun > 3000000) unmuted = 1;
`ifdef PORTS
            ports.controller;
`endif
`ifdef SEL_LATE
            if (!late_done && $time > `BOOT_NS + 3000000) begin
                late_done = 1; mcu_wr(32'h0E, `W0E(`SEL_LATE));
            end
`endif
`ifdef SEL_BACK
            if (!back_done && $time > `BOOT_NS + 7000000) begin
                back_done = 1; mcu_wr(32'h0E, `W0E(`SEL_BACK));
            end
`endif
        end
        mcu_idle = 1;
    end

    // ---------------------------------------------------------------- digital level of the inputs
    integer fmu; reg [15:0] low16 = 16'hFFFF;
    reg full16 = 0;
    reg mu_stop = 0, silent16 = 0;       // over; the last level written for the last input is 0
    initial fmu = $fopen("mute.txt", "w");
    always @(posedge clk16) if (`TOP.resetn && !mu_stop) begin
        if (`TOP.aud_we && `TOP.aud_a == 5'd27 && `TOP.aud_wd[`LEVEL_TOP:16] == `INPUTS - 1) silent16 = `TOP.aud_wd[15:0] == 0;
        if (`TOP.aud_we && `TOP.aud_a == 5'd27 && !`TOP.aud_wd[`LEVEL_TOP]) $fwrite(fmu, "%0d %0d %0d\n", $time, `TOP.aud_wd[`LEVEL_TOP-1:16], `TOP.aud_wd[15:0]);
        // From its first 0 dB after a change of the sample rate, where every input is silent
        if (`TOP.adc_quiet) full16 = 0; else if (`TOP.au.lv.used[`INPUTS-1] == 0) full16 = 1;
        if (full16 && (16'd8192 ^ `TOP.au.lv.used[`INPUTS-1]) < low16) low16 = 16'd8192 ^ `TOP.au.lv.used[`INPUTS-1];
    end

    // Access to a register of soc.v in place of the processor, which waits meanwhile.
    task bus(input [7:0] off, input w, input [31:0] v, output [31:0] r);
        begin
            @(negedge clk16); while (`TOP.cpu.mem_valid) @(negedge clk16);
            force `TOP.cpu.mem_ready = 1'b0; force `TOP.cpu.mem_valid = 1'b1; force `TOP.cpu.mem_addr = {24'h800000, off};
            force `TOP.cpu.mem_wdata = v; force `TOP.cpu.mem_wstrb = {4{w}};
            @(negedge clk16) r = `TOP.cpu.mem_rdata; force `TOP.cpu.mem_valid = 1'b0;
            @(negedge clk16) release `TOP.cpu.mem_ready; release `TOP.cpu.mem_valid; release `TOP.cpu.mem_addr;
            release `TOP.cpu.mem_wdata; release `TOP.cpu.mem_wstrb;
        end
    endtask

`ifdef SEL_BACK
    reg [31:0] pre_there = 0, pre_back = 0;
    initial begin
        wait (late_done); #2500000 bus(8'h70, 0, 0, pre_there);
        wait (back_done); #1000000 bus(8'h70, 0, 0, pre_back);
    end
`endif

    // ---------------------------------------------------------------- sequence
    integer fj, before, t, fp, k2; reg [31:0] mw; real age;
    initial begin
        $readmemh("rx.hex", rx);
        ftx = $fopen("tx.txt", "w"); fst = $fopen("txst.txt", "w");
        #(`BOOT_NS);                     // start of the firmware, choice of the mode
        n = rx[pos] | rx[pos + 1] << 8;
        while (n != 0) begin
            pos = pos + 2;
            if (n == 16'hFFFF) begin     // pause: duration in tenths of a millisecond
                #(100000 * (rx[pos] | rx[pos + 1] << 8));
                pos = pos + 2;
            end else if (n == 16'hFFFE) begin
                // not rx[] in the wait itself: Icarus would watch every byte of it, and takes minutes to work that out
                n = rx[pos] | rx[pos + 1] << 8;
                wait (`TOP.st[8:0] != n[8:0]); wait (`TOP.st[8:0] == n[8:0]);
                pos = pos + 2;
            end else if (n == 16'hFFFD) begin
`ifdef PORTS
                ports.cables({rx[pos + 1], rx[pos]});
`else
                if (rx[pos] == 3) begin
                    fp = $fopen("restart.txt", "w"); $fwrite(fp, "%0d %0d\n", ntx, $time); $fclose(fp);
                    force `TOP.cr = 0; #10000 release `TOP.cr;
                end else server = rx[pos];
`endif
`ifdef SERVER
                $fwrite(fsv, "%0d %0d\n", $time, server);
`endif
                pos = pos + 2;
            end else begin
                before = rx[pos + 12] == 8'h08 ? ntx : nsg;
                send_frame;
                // wait for the reply (6 ms at most), then a dead time
                for (t = 0; t < 600 && (rx[pos + 12] == 8'h08 ? ntx : nsg) == before; t = t + 1) #10000;
                #300000;
                pos = pos + n;
            end
            n = rx[pos] | rx[pos + 1] << 8;
        end
        #(`TAIL_NS);                     // let the periodic work run (clock exchanges)
        mcu_stop = 1; wait (mcu_idle);
        // Mailbox of port A, as the original controller empties it: the first message is the state at start-up,
        // the second one the state after the commands of the scenario. Channels 1 to 16 in preamp.txt.
        fp = $fopen("preamp.txt", "w");
        for (k2 = 0; k2 < 2; k2 = k2 + 1) begin
            mcu_rd(32'h43002, mw);
            if (mw[0]) begin
`ifdef WIDE_AUDIO
                take_mail;
`endif
                for (i = 2; i < 2 + `MAIL_WORDS; i = i + 1) begin mcu_rd(32'h42000 + i, mw); $fwrite(fp, "%08x ", mw); end
                $fwrite(fp, "\n");
                mcu_wr(32'h43002, 32'h1); $fwrite(fmu, "%0d -1 0\n", $time);
                `PREAMP_WORD(9'h180 + k2[8:0]);         // the word that follows: 48 V everywhere
            end
            #3000000;
        end
        $fclose(fp);
        for (t = 0; t < 250 && silent16; t = t + 1) #100000;         // its 48 V: silent until the message is read, and MUTE_MS on
        #1000000;                        // then its ramp, 10.7 ms from silence to 0 dB: the levels below are read at rest
        for (t = 0; t < 150 && `TOP.au.lv.used[`INPUTS-1] != `TOP.au.lv.want[`INPUTS-1]; t = t + 1) #100000;
        mu_stop = 1; $fwrite(fmu, "%0d\n", low16); $fclose(fmu);
        fp = $fopen("adclink.txt", "w"); $fwrite(fp, "%0d %0d\n", misread, `TOP.adc_spare); $fclose(fp);
        fp = $fopen("pre.txt", "w"); $fwrite(fp, "%0d %0d %b %036x %0d\n", nslat, non, ada_soen_n, relays, unsafe);
        for (k2 = 0; k2 < (`INPUTS > 16 ? 48 : 28); k2 = k2 + 1) $fwrite(fp, "%0d ", 16'd8192 ^ (k2 < (`INPUTS > 16 ? 32 : 16) ? `TOP.au.lv.used[k2] : `TOP.au.lv.want[k2]));
        $fwrite(fp, "\n%0d\n", errs); $fclose(fp);
        mcu_rd(32'h0F, r0f);
        fr = $fopen("r0f.txt", "w"); $fwrite(fr, "%08x\n", r0f); $fclose(fr);
        // read of the JTAG chain
        fj = $fopen("jtag.txt", "w");
        shift = 0; #100 drck = 1; #100 drck = 0; shift = 1;
`ifdef AS_BUILT                          // the state itself: there may be no chain. The console: console.txt
        for (i = 0; i < 13312; i = i + 1) $fwrite(fj, "%b", i < 1024 ? `TOP.dbg[i[9:0]] : 1'b0);
`else
        for (i = 0; i < 13312; i = i + 1) begin #50 $fwrite(fj, "%b", tdo); drck = 1; #50 drck = 0; end
`endif
        $fwrite(fj, "\n"); $fclose(fj); $fclose(ftx); $fclose(fst); $fclose(fdac); $fclose(fspi); $fclose(faes);
`ifdef SEL_BACK
        ftx = $fopen("after.txt", "w"); fst = ftx; fdac = ftx; fspi = ftx; faes = ftx;   // no part of the record any more
        $fwrite(fre, "%0d %0d ", pre_there, pre_back);
        `TOP.jr[63:32] = 32'h05030085;                    // command 5: input 4, step 5, 48 V
        for (k2 = 0; k2 < 2; k2 = k2 + 1) begin          // the message that follows, before and after the restart
            #12000000;
            mcu_rd(32'h43002, mw); $fwrite(fre, "%0d ", mw[0]);
            mcu_rd(32'h42002, mw); $fwrite(fre, "%08x ", mw);
            mcu_wr(32'h43002, 32'h1);
            mcu_spi(1, `CHAIN, {`INPUTS{k2 == 0 ? 9'h1A5 : 9'h005}}); #1000000;
            if (k2 == 0) begin
                $fwrite(fre, "%b ", ada_soen_n);
                `TOP.jr[63:32] = 32'h06050085; #5000000;  // command 6, which nobody reads in time: its message waits
                mcu_rd(32'h43002, mw); $fwrite(fre, "%0d ", mw[0]);
                force `TOP.cr = 0; #10000 release `TOP.cr; back_on = 0;
                // the controller was reading it: the end comes after the restart, and the word that follows from it
                #2000000 mcu_wr(32'h43002, 32'h1); mcu_spi(1, `CHAIN, {`INPUTS{9'h1A6}});
                #9000000 $fwrite(fre, "%0d %0d ", `TOP.pre_ok, back_on);
            end
        end
        $fwrite(fre, "%0d %b %0d %0d %036x\n", `TOP.pre_ok, ada_soen_n, nslat, unsafe, relays); $fclose(fre);
`endif
`ifdef PHASES
        // Per line: PHY, phase read back, whether the instant lies in the promised window, right CRCs of 4 frames, starts.
        bus(8'h74, 0, 0, mw); $fwrite(fph, "%0d ", mw);   // at power-up
        bus(8'h74, 1, 2, mw); bus(8'h74, 1, 7, mw);      // port A, which is in use, then port B
        force `TOP.cr = 0; #10000 bus(8'h74, 0, 0, mw); $fwrite(fph, "%0d %0d\n", mw, `TOP.rxphase[3:2]);
        pos = 2; n = rx[0] | rx[1] << 8;                 // the first frame again; the processor stays in reset
        for (k2 = 0; k2 < 8; k2 = k2 + 1) begin
            ideal = k2[2];
            bus(8'h74, 1, {30'b0, ~k2[1:0]}, mw); bus(8'h74, 0, 0, r0f); #1000;
            bus(8'h78, 0, 0, mdummy);
            for (t = 0; t < 4; t = t + 1) send_frame;
            #2000 bus(8'h78, 0, 0, mw);
            age = 40.0 + 5.0 * ((6 - r0f[1:0]) % 4) - `PHY_NS;   // 10, 5, 0, 15 ns, seen from the clock of the PHY
            while (age >= 23.0) age = age - 20.0;
            $fwrite(fph, "%b %0d %b %0d %0d\n", ideal, r0f, ideal || age > 14.0, mw[15:0] - mdummy[15:0], mw[31:24] - mdummy[31:24]);
        end
        // Seat of the converter frame, moved away from where the firmware has put it: place of the DAC samples before, after a request in "normal operation", which is
        // dropped, and after one without.
        @(negedge pll_out) `TOP.ad.n = `TOP.ad.n + 8'd60; #100000;
        bus(8'h54, 0, 0, mw); $fwrite(fph, "%0d ", mw[23:16]);
        for (k2 = 1; k2 >= 0; k2 = k2 - 1) begin
            bus(8'h58, 1, k2, mdummy); #10000 bus(8'h54, 1, 0, mdummy);
            #100000 bus(8'h54, 0, 0, mw); $fwrite(fph, "%0d ", mw[23:16]);
        end
        // Misread frames of the ADC link in 0.5 ms, right then with a spare bit at 1; capture instant.
        for (k2 = 0; k2 < 2; k2 = k2 + 1) begin
            if (`INPUTS > 8) a1.spare = k2; else a0.spare = k2;            // the last converter that the box has
            #100000 bus(8'h7C, 0, 0, mdummy); #500000 bus(8'h7C, 0, 0, mw);
            $fwrite(fph, "%0d ", mw[15:0] - mdummy[15:0]);
        end
        bus(8'h7C, 1, 2, mw); #1000 bus(8'h7C, 0, 0, mw); $fwrite(fph, "%0d %h\n", mw[17:16], `TOP.ad.cf);
        $fclose(fph);
`endif
        if (`NET) begin fsp = $fopen("stack.txt", "w"); $fwrite(fsp, "%0d\n", `RAM_END - low); $fclose(fsp); $fclose(fcy); end
        $display("tb_top: %0d frames given, %0d sent", nsent, ntx);
        $finish;
    end
endmodule
