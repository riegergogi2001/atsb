// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the complete gateware at its pins: board.c on the processor, the PHY, the controller, the PLL and the converters around it
// (../base/sd16/sim/converters.v). frames.hex goes in through the PHY of port A, frames_b.hex through that of B. Written for test_top.py:
//   sent.txt    frames sent (rmii.v); sent_b.txt those of port B
//   pins.txt    "rx" or "tx", at port B "rx_b" or "tx_b", sample counter and ns since that sample when the first bit after a start delimiter is on the pins
//   dac.txt     sample counter, the 8 outputs and the time in ns, for each frame that the DAC played
//   aes.txt     every change of the wires of the digital outputs: time in ps, A direct and inverted, B direct and inverted, cycle of the PLL
//               (../base/sd16/tests/sim/aes3.py reads it)
//   events.txt  at each change of one of them: time in ns, sample counter, sample rate, AUD_CTL, register 0x03 of the DAC,
//               faults that the converters have seen in their signals so far, frames of the ADC misread
//   preamp.txt  outputs of the preamp chain enabled (1) or not: after a word that comes before the release, then at each step of the OUT switch; last the
//               cycles in which they were on without a release
// With +restart only preamp.txt counts: what the preamps get when the processor alone starts again. With +rates the controller only sets
// the converters up, and the program goes through the sample rates (board.c). With +two port A has no link and port B has one; preamp.txt then has two lines more
// at its end: what the controller reads in register 0x0F, bit 2 "no link at port A", with that, and once no port has a link any more; and one with the choice of
// the port and the sampling phases before and after a restart of the processor.
//
// Nothing may leave through port B unless it has a cable (+two, or a test with SYSTEM that puts one in).
//
// With SYSTEM defined it is the bench of the whole system: the firmware itself runs, and test_system.py is the network around it,
// which hears every frame while the simulation runs and answers it (rmii_live in rmii.v, where the lines between the two are). A cable that is pulled ends what
// comes in at once, in the middle of a frame too, and the link 0.3 ms later. The controller then only does what the firmware
// needs of it: it reports the OUT switch, sends a word to the preamps before they are released, sets the converters up, takes each message for the
// preamps out of the mailbox as the original one does, and sends a word after it. Written for that test, besides dac.txt, aes.txt and events.txt:
//   mail.txt    time in ns and the 15 words of each message for the preamps
//   console.txt what the firmware wrote to its console
//   turns.txt   start and length in ns of each turn of the main loop that took more than 0.2 ms
//   aud.txt     time in ns, number and value of each write of the firmware to a register of the audio block (fw/hal.h)
//   end.txt     bytes of stack used at the deepest, outputs of the preamp chain enabled, cycles in which they were on without a release, words written
//               into a frame that was leaving, longest time in ns from a read of the milliseconds to the counts that settle.c judges with it
//
// BOARD_LINES: the file of boxes/shared/bench for a box that is tested behind the pads of its board: the module `board`, with `top` as `unit` inside, and what is watched at its lines.
// `TOP is where the names of the gateware are found, with a board or without one.
// AS_BUILT: the gateware as it is in the image, with every lock of the board, and without the state for a JTAG adapter where the board leaves it out (NO_JTAG in rtl/top.v). Without
// it the locks are open, and the tests can read that state on every board (SIM_JTAG).
// WIDE_AUDIO: a box with 32 inputs and 16 outputs, always on its board. Its converters are set up by the controller alone, a sample is {input - 1 in 5 bits, frame in 19}, dac.txt has
// 16 outputs, and stereo.txt the same from the lines to stereo converters. FAULT_MUTES: the controller of a DL32 (controller_dl32.v).
// CHAIN: bits of the preamp chain, 144 or 72 (an SD8). NO_PREAMPS: 1 for a board that keeps gain and 48 V off (test_locked.py). AES_PINS_OFF: a gateware without the digital outputs, as for an SD8; aes.txt stays empty.
`ifndef CHAIN
`define CHAIN 144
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
`ifdef BOARD_LINES
`define TOP dut.unit
`else
`define TOP dut
`endif
`ifdef FPGA_SETS_PLL
`include "clock_chip_model.v"             // boxes/shared/bench
`endif
module tb_top;
    localparam WORDS = `CHAIN / 9;       // of 9 bits, one for each input
    reg clk100 = 0; always #5 clk100 = ~clk100;
    reg clk16 = 0; always #31.25 clk16 = ~clk16;
    wire rclk0, txen0, txen1, miso, mdc, n_phyrst; wire [1:0] txd0, txd1;
    reg sck = 0, sel0_n = 1, sel1_n = 1, mosi = 0, drck = 0, shift = 0; wire tdo;
    wire mdio; pullup (mdio);

    // PLL: 512 times the word clock, the average of its period.
    wire pll_in;
    // Each period of its word clock gives HALVES changes of the output. FPGA_SETS_PLL: the ratio that the chip was told, for 64 x Fs, and nothing before it was told; else x 512, taken for granted.
`ifdef FPGA_SETS_PLL
    wire [31:0] chip_ratio; wire chip_on; reg [5:0] ref_n = 0;
    always @(posedge pll_in) ref_n <= ref_n + 1'b1;
    wire pll_heard = ref_n[5]; wire [31:0] halves = chip_on ? chip_ratio >> 13 : 0;
`else
    wire pll_heard = pll_in; wire [31:0] halves = 1024;
`endif
    reg pll_out = 0; realtime tp = 0, avg = 0, per = 0; integer nout = 0;
    always @(posedge pll_heard) begin
        if (halves == 0) begin avg = 0; per = 0; end
        else if (tp != 0) begin
            if (avg == 0) begin avg = $realtime - tp; nout = 0; end
            else begin avg = avg + ($realtime - tp - avg) / 32.0; nout = nout - halves; end
            per = avg / halves * (1.0 + nout / 65536.0);
        end
        tp = $realtime;
    end
    always begin if (per > 0) begin #(per) pll_out = ~pll_out; nout = nout + 1; end else #1000; end

    // Converter board: 7 ns to the converters, 6 ns back.
`ifdef WIDE_AUDIO
    localparam OUTPUTS = 16;
    wire mclk, bclk, fsync, adc_rst_n, dac_mclk, dac_bclk, dac_fsync, dac_rst_n, st_mclk, st_bclk, st_lrck, pll_cs_n, pll_sck, pll_din; wire [1:0] dac_d; wire [3:0] sd; wire [7:0] st_d;
`ifdef FPGA_SETS_PLL
    clock_chip_model chip (.cs_n(pll_cs_n), .sck(pll_sck), .din(pll_din), .ratio(chip_ratio), .ready(chip_on));
`endif
    reg mclk_b = 0, bclk_b = 0, fs_b = 0, dmclk_b = 0, dbclk_b = 0, dfs_b = 0; reg [1:0] dac_b = 0; reg [3:0] adc_b = 0; reg [7:0] st_b = 0;
    always @(mclk) mclk_b <= #7 mclk;
    always @(bclk) bclk_b <= #7 bclk;
    always @(fsync) fs_b <= #8 fsync;
    always @(dac_mclk) dmclk_b <= #7 dac_mclk;
    always @(dac_bclk) dbclk_b <= #7 dac_bclk;
    always @(dac_fsync) dfs_b <= #8 dac_fsync;
    always @(dac_d) dac_b <= #8 dac_d;
    always @(st_d) st_b <= #8 st_d;
    always @(sd) adc_b <= #6 adc_rst_n ? sd : 4'd0;
    genvar g;
    generate for (g = 0; g < 4; g = g + 1) begin : line
        adc_model #(.FIRST(8 * g), .ID(5), .BACKWARDS(1), .SET(1)) a (.mclk(mclk_b), .sclk(bclk_b), .fs(fs_b), .sdout(sd[g]));
    end endgenerate
    wire [191:0] low_half, high_half; wire strobe, strobe9, strobe_st; wire [383:0] stereo;
    dac_model #(.SET(1)) da (.rst_n(dac_rst_n), .cs_n(1'b1), .cclk(1'b0), .cdin(1'b0), .mclk(dmclk_b), .sclk(dbclk_b), .fs(dfs_b), .sdin(dac_b[0]), .dout(low_half), .strobe(strobe));
    dac_model #(.SET(1)) da9 (.rst_n(dac_rst_n), .cs_n(1'b1), .cclk(1'b0), .cdin(1'b0), .mclk(dmclk_b), .sclk(dbclk_b), .fs(dfs_b), .sdin(dac_b[1]), .dout(high_half), .strobe(strobe9));
    reg st_bclk_b = 0, st_lrck_b = 0; always @(st_bclk) st_bclk_b <= #7 st_bclk; always @(st_lrck) st_lrck_b <= #8 st_lrck;
    stereo_dac_model #(.LINES(8)) ds (.bclk(st_bclk_b), .lrck(st_lrck_b), .d(st_b), .played(stereo), .strobe(strobe_st));
    reg muted = 1;                       // controller_dl32.v
    wire [383:0] played = muted ? 384'd0 : {high_half, low_half};        // the controller mutes behind the converters
    wire [31:0] faults = line[0].a.errors + line[1].a.errors + line[2].a.errors + line[3].a.errors + da.errors + da9.errors + ds.errors;
    integer fs8, oq; initial fs8 = $fopen("stereo.txt", "w");
    always @(strobe_st) begin for (oq = 0; oq < 16; oq = oq + 1) $fwrite(fs8, "%0d ", muted ? 0 : $signed(stereo[24*oq +: 24])); $fwrite(fs8, "%0d\n", $time); end
`else
    localparam OUTPUTS = 8;
    wire mclk, bclk, fsync, dac_d0, ada_sclk, ada_sdout, ada_slat, ada_soen_n, cs_ad_n, cs_da_n, adda_rst_n, sd0, sd1;
    reg mclk_b = 0, bclk_b = 0, fs_b = 0, dac_b = 0, adc0 = 0, adc1 = 0;
    always @(mclk) mclk_b <= #7 mclk;
    always @(bclk) bclk_b <= #7 bclk;
    always @(fsync) fs_b <= #8 fsync;
    always @(dac_d0) dac_b <= #8 dac_d0;
    always @(sd0) adc0 <= #6 sd0;
    always @(sd1) adc1 <= #6 WORDS > 8 && sd1;           // an SD8 has no second converter: its line reads 0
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
    wire [31:0] st_errors = st.errors;
`else
    wire [31:0] st_errors = 0;
    assign played = da_played, strobe = da_strobe;
`endif
    wire [31:0] faults = a0.errors + a1.errors + da.errors + st_errors;
`endif

    // PHYs: what the data sheet of the LAN8720A promises from the clock at its pin, which comes 8.3 ns after it leaves the FPGA: a
    // new value 14 ns after a rising edge. Both ports have the same clock.
    reg pclk = 0, phyc = 0, pen = 0; wire over; wire [1:0] pdv, t0; wire [3:0] pd; reg [1:0] dv = 0; reg [3:0] rxd = 0;
    always @(clk100) pclk <= #8.3 clk100;
    always @(rclk0) phyc <= #8.3 rclk0;
    always @(negedge pclk) pen <= phyc;
    wire quiet;                          // no frame of the unit is on its way to a listener
    wire [1:0] cable;
    reg [1:0] link = 0;                  // what the PHY says
`ifdef SYSTEM
    rmii_live src (.clk(pclk), .en(pen), .quiet(quiet), .dv(pdv), .d(pd), .sfd(t0), .over(over), .cable(cable));
`else
    wire [1:0] done; assign over = &done;
    reg two; initial two = $test$plusargs("two");
    assign cable = two ? 2'b10 : 2'b01;
    rmii_player src (.clk(pclk), .en(pen), .dv(pdv[0]), .d(pd[1:0]), .sfd(t0[0]), .over(done[0]));
    rmii_player #(.FILE("frames_b.hex")) src_b (.clk(pclk), .en(pen), .dv(pdv[1]), .d(pd[3:2]), .sfd(t0[1]), .over(done[1]));
`endif
    // A cable out: nothing more from this instant on. A cable in: from the next whole frame on.
    reg [1:0] on = 0; integer c, out_for [0:1]; initial begin out_for[0] = 0; out_for[1] = 0; end
    always @(cable or pdv) for (c = 0; c < 2; c = c + 1) if (!cable[c]) on[c] = 0; else if (!pdv[c]) on[c] = 1;
    always @(pdv or pd or on) begin dv <= #13 pdv & on; rxd <= #13 pd & {{2{on[1]}}, {2{on[0]}}}; end
    always @(posedge clk16) for (c = 0; c < 2; c = c + 1) begin
        out_for[c] = cable[c] ? 0 : out_for[c] + 1;
        if (cable[c]) link[c] <= 1; else if (out_for[c] == 4800) link[c] <= 0;
    end

    wire [3:0] aes_w;
    integer fx, fv, npll = 0;
    initial begin fx = $fopen("aes.txt", "w"); fv = $fopen("events.txt", "w"); end
    always @(posedge pll_out) npll = npll + 1;
    always @(aes_w) $fwrite(fx, "%0.0f %b %b %b %b %0d\n", $realtime * 1000.0, aes_w[3], aes_w[2], aes_w[1], aes_w[0], npll);
    always @(`TOP.cpu.rate or `TOP.au.ctl or da.r03)
        $fwrite(fv, "%0d %0d %0d %0d %h %0d %0d\n", $time, `TOP.st, `TOP.cpu.rate, `TOP.au.ctl, da.r03, faults, `TOP.adc_spare);

`ifdef BOARD_LINES
    // One name for each line, in both of these benches
    wire dv_a = dv[0], dv_b = dv[1]; wire rclk1; wire [1:0] rxd_a = rxd[1:0], rxd_b = rxd[3:2]; wire [1023:0] dbg;
`ifndef WIDE_AUDIO
    wire pll_cs_n, pll_sck, pll_din;
`endif
`include `BOARD_LINES
`else
    top #(.RSTW(6), .GATE(160000), .DAC_IDLEW(12), .CHAIN(`CHAIN), .NO_PREAMPS(`NO_PREAMPS)) dut (.fpgaclk(1'b0),
        .phy0_rclk(rclk0), .phy0_txen(txen0), .phy0_txd(txd0), .phy0_dv(dv[0]), .phy0_err(1'b0), .phy0_rxd(rxd[1:0]),
        .phy1_rclk(), .phy1_txen(txen1), .phy1_txd(txd1), .phy1_dv(dv[1]), .phy1_err(1'b0), .phy1_rxd(rxd[3:2]),
        .n_phyrst(n_phyrst), .phymdc(mdc), .phymdio(mdio),
        .spi_clk(sck), .sel0_n(sel0_n), .sel1_n(sel1_n), .spi_mosi(mosi), .spi_miso(miso), .u1tx(1'b1), .u1rx(1'b1),
        .pll_in(pll_in), .pll_cs_n(), .pll_din(), .pll_sck(), .pll_out(pll_out), .adc_d0(adc0), .adc_d1(adc1),
        .mclk(mclk), .bclk(bclk), .fsync(fsync), .dac_d0(dac_d0), .ada_sclk(ada_sclk), .ada_sdout(ada_sdout),
        .ada_slat(ada_slat), .ada_soen_n(ada_soen_n), .cs_ad_n(cs_ad_n), .cs_da_n(cs_da_n), .adda_rst_n(adda_rst_n),
`ifndef AES_PINS_OFF
        .aes_a_p(aes_w[3]), .aes_a_n(aes_w[2]), .aes_b_p(aes_w[1]), .aes_b_n(aes_w[0]),
`endif
`ifdef STEREO_LINES
        .st_mclk(), .st_bclk(st_bclk), .st_lrck(st_lrck), .st_d(st_d),
`endif
        .sim_clk100(clk100), .sim_clk16(clk16), .sim_dbg(), .sim_drck(drck), .sim_shift(shift), .sim_tdo(tdo));
`endif
`ifdef LARGE_MEMORY
`define RAM_END 32'h00013C00
`elsif FEW_BLOCK_RAMS
`define RAM_END 32'h00012400
`else
`define RAM_END 32'h00011C00
`endif

    integer fp, fd, fr, q;
    initial begin fp = $fopen("pins.txt", "w"); fd = $fopen("dac.txt", "w"); fr = $fopen("preamp.txt", "w"); end
    realtime ttick = 0; always @(`TOP.st) ttick = $realtime;
    // Received: the toggle comes one period of pclk before the next dibit, which is at the pins 14 ns after its edge.
    always @(t0[0]) if ($time > 0) #24 $fwrite(fp, "rx %0d %0d\n", `TOP.st, $rtoi($realtime - ttick));
    always @(t0[1]) if ($time > 0) #24 $fwrite(fp, "rx_b %0d %0d\n", `TOP.st, $rtoi($realtime - ttick));
    // Sent, by the processor only: the first change after the delimiter; the outputs change on falling edges of the clock.
    reg body = 0, body_b = 0;
    always @(posedge rclk0) if (!txen0) body <= 0;
        else if (!body && txd0 == 2'b11) begin body <= 1; if (!`TOP.a_txen) #10 $fwrite(fp, "tx %0d %0d\n", `TOP.st, $rtoi($realtime - ttick)); end
    always @(posedge rclk0) if (!txen1) body_b <= 0;
        else if (!body_b && txd1 == 2'b11) begin body_b <= 1; if (!`TOP.b_txen) #10 $fwrite(fp, "tx_b %0d %0d\n", `TOP.st, $rtoi($realtime - ttick)); end
`ifdef SYSTEM
    rmii_writer #(.FILE("/dev/stdout")) out (.clk(rclk0), .en(1'b1), .on(cable[0]), .txen(txen0), .txd(txd0));
    rmii_writer #(.FILE("/dev/stdout"), .TAG("B")) out_b (.clk(rclk0), .en(1'b1), .on(cable[1]), .txen(txen1), .txd(txd1));
`else
    rmii_writer out (.clk(rclk0), .en(1'b1), .on(1'b1), .txen(txen0), .txd(txd0));
    rmii_writer #(.FILE("sent_b.txt")) out_b (.clk(rclk0), .en(1'b1), .on(1'b1), .txen(txen1), .txd(txd1));
`endif
    assign quiet = out.quiet > 8 && out_b.quiet > 8;
    always @(strobe) begin
        $fwrite(fd, "%0d", `TOP.st);
        for (q = 0; q < OUTPUTS; q = q + 1) $fwrite(fd, " %0d", $signed(played[24*q +: 24]));
        $fwrite(fd, " %0d\n", $time);
    end
    always @(posedge clk16) if (`TOP.trap) begin $display("the processor has stopped at %h", `TOP.cpu.cpu.pc); $finish; end
    reg had_b = 0; always @(posedge clk100) if (cable[1]) had_b <= 1;
    always @(posedge clk100) if (!had_b && (txen1 || txd1 != 0)) begin $display("something was sent on port B"); $finish; end
    // The management side of the PHYs: the firmware does nothing on a network without a link.
    // KSZ_PHYS: a board that must cope with two KSZ8081, which both answer at address 0 at first. The LAN8720A and other addresses: boxes/shared/lattice/sim/mdio_poll_tb.v.
`ifdef KSZ_PHYS
`define PHY_B 3
`define PHY_KIND 2
`else
`define PHY_B 1
`define PHY_KIND 0
`endif
    phy_model #(.ADDR(0), .KIND(`PHY_KIND)) phy_a (.nrst(n_phyrst), .mdc(mdc), .mdio(mdio), .link(link[0]));
    phy_model #(.ADDR(`PHY_B), .KIND(`PHY_KIND)) phy_b (.nrst(n_phyrst), .mdc(mdc), .mdio(mdio), .link(link[1]));
`ifdef KSZ_PHYS
    defparam `TOP.mp.QUICK = 1;           // the search takes 0.9 ms, and what these benches ask and measure begins sooner
`endif
`ifdef FPGA_SETS_PLL
    defparam `TOP.chip.QUICK = 1;         // the same for the settings of the clock chip, 2.3 ms on a box
`endif

    // Controller: register bus and peripheral bus (../base/sd16/rtl/mcu/mcu_bus.v).
    task shift_out(input integer n, input [143:0] v);
        integer k;
        for (k = n - 1; k >= 0; k = k - 1) begin mosi = v[k]; #190 sck = 1; #190 sck = 0; end
    endtask
    task write_reg(input [31:0] a, input [31:0] v);
        begin
            sel0_n = 0; #400 shift_out(33, {1'b1, a}); #200 sel0_n = 1; #400;
            sel0_n = 0; #400 shift_out(33, {1'b0, v}); #200 sel0_n = 1; #400;
        end
    endtask
    task peripheral(input [2:0] who, input integer n, input [143:0] v);
        begin write_reg(32'h0B, who); sel1_n = 0; #400 shift_out(n, v); #200 sel1_n = 1; #1600; end
    endtask
`ifndef FAULT_MUTES
    task preamps(input [1:0] switch, input [8:0] word);      // OUT switch, then a word for the chain; what its outputs do
        begin
            write_reg(32'h0E, {16'h1802, switch, 14'd0});
            peripheral(1, `CHAIN, {WORDS{word}});
            #160000 $fwrite(fr, "%0d %b\n", switch, !ada_soen_n);
        end
    endtask
`endif
    task read_reg(input [31:0] a);       // the controller sees the register; its value is not needed here
        begin
            sel0_n = 0; #400 shift_out(33, {2'b11, a[30:0]}); #200 sel0_n = 1; #400;
            sel0_n = 0; #400 shift_out(33, 0); #200 sel0_n = 1; #400;
        end
    endtask
`ifndef FAULT_MUTES
    integer back_on = 0;                 // cycles with the outputs of the preamp chain on since it was cleared
    always @(posedge clk16) if (!ada_soen_n) back_on = back_on + 1;
    // Never before the release, and off one cycle after it is gone.
    integer early = 0; reg released = 0;
    always @(posedge clk16) begin released <= `TOP.pre_ok; if (!ada_soen_n && !released && !`TOP.pre_ok) early = early + 1; end
`endif
    integer k; reg [31:0] magic;
`ifdef SYSTEM
    integer fm, fe, fc, ft, fa; reg [31:0] low = `RAM_END; realtime turn = 0, asked_ms = 0, stale = 0; reg was_ms = 0, again = 0, called = 0;
    reg [1:0] position, turned;          // of the OUT switch: +out=1 9-16, +out=2 17-24; +turned=<position> +at=<ms>: somebody turns it then
    integer at;
    // The program builds every frame where the transmitter reads it. What it writes there while one leaves is dropped (soc.v), so the next
    // frame, or the headers of a flow, would lack it: no turn may do that.
    integer dropped = 0;
    always @(posedge clk16) begin
        if (`TOP.cpu.wr && `TOP.cpu.sel_ram && `TOP.cpu.mem_addr[15:0] >= (`RAM_END & 16'hFFFF) && `TOP.tx_busy) dropped = dropped + 1;
        if (`TOP.aud_we) $fwrite(fa, "%0d %0d %h\n", $time, `TOP.aud_a, `TOP.aud_wd);
        // _start loads the stack pointer in two steps, and the value in between may lie below the end of the RAM: it counts from the first call on, which comes with the whole value.
        if (!`TOP.cr) called <= 0; else if (`TOP.cpu.cpu.x[2] == `RAM_END) called <= 1;
        if (called && `TOP.cpu.cpu.x[2] < low) low <= `TOP.cpu.cpu.x[2];
        if (`TOP.cpu.con_we) $fwrite(fc, "%c", `TOP.cpu.mem_wdata[7:0]);
        // A turn of the main loop begins with a read of the milliseconds, register 0x04, and then of the links, 0x0C. The milliseconds are read a
        // second time after the network's part. settle.c gets the counts of the packets, 0x88 (AUD_LATENCY) the last of them, together with that
        // time: `stale` is the longest between the two. The web page reads the same register in the network's part, before the second time.
        if (`TOP.cpu.first && `TOP.cpu.mem_wstrb == 0 && `TOP.cpu.sel_reg) begin
            if (`TOP.cpu.mem_addr[7:2] == 6'd3 && was_ms) begin
                if (asked_ms - turn > 200000) $fwrite(ft, "%0d %0d\n", $rtoi(turn), $rtoi(asked_ms - turn));
                turn = asked_ms; again = 0;
            end
            was_ms = `TOP.cpu.mem_addr[7:2] == 6'd1;
            if (was_ms) begin again = asked_ms == turn; asked_ms = $realtime; end
            if (`TOP.cpu.mem_addr[7:2] == 6'd34 && again && $realtime - asked_ms > stale) stale = $realtime - asked_ms;
        end
    end
`endif
`ifdef FAULT_MUTES
`include "controller_dl32.v"
`else
`ifdef SYSTEM
    initial begin
        fm = $fopen("mail.txt", "w"); fc = $fopen("console.txt", "w"); ft = $fopen("turns.txt", "w"); fa = $fopen("aud.txt", "w");
        if (!$value$plusargs("out=%d", position)) position = 0;
        if (!$value$plusargs("turned=%d", turned)) turned = position;
        if (!$value$plusargs("at=%d", at)) at = 0;
        #20000 write_reg(32'h0E, {16'h1802, position, 14'd0});
        peripheral(1, `CHAIN, {WORDS{9'h1FF}});
        peripheral(2, 24, 24'h9E018B);
        peripheral(3, 24, 24'h300281); peripheral(3, 24, 24'h3003C0); peripheral(3, 24, 24'h300280);
        while (!over) begin              // the original controller looks every 100 ms
            #100000;
            if (`TOP.mb_full) begin
                $fwrite(fm, "%0d", $time);
                for (k = 0; k < 15; k = k + 1) $fwrite(fm, " %h", `TOP.mb.mbm[k]);
                $fwrite(fm, "\n");
                write_reg(32'h43002, 32'h1);
                peripheral(1, `CHAIN, {WORDS{9'h005}});
            end
            if (turned != position && $time > at * 1000000.0) begin position = turned; write_reg(32'h0E, {16'h1802, position, 14'd0}); end
        end
        fe = $fopen("end.txt", "w");
        $fwrite(fe, "%0d %b %0d %0d %0d\n", `RAM_END - low, !ada_soen_n, early, dropped, $rtoi(stale));
        $finish;
    end
`else
    initial begin
        #20000 write_reg(32'h0E, 32'h18020000);
        peripheral(1, `CHAIN, {WORDS{9'h1FF}});
        $fwrite(fr, "%b %b\n", `TOP.pre_ok, !ada_soen_n);
        wait (`TOP.pre_ok); #2000 wait (!`TOP.rp_busy);         // that word goes out with the release, on the lines that the converters share
        peripheral(2, 24, 24'h9E018B);
        peripheral(3, 24, 24'h300281); peripheral(3, 24, 24'h3003C0); peripheral(3, 24, 24'h300280);
        if ($test$plusargs("rates")) begin
            wait (over); #1000000 $finish;
        end
        #1200000;                        // the program has given the key by now
        if ($test$plusargs("restart")) begin
            // The processor alone starts again with 48 V on and a message unread. Each line: key given, message waiting, cycles
            // with the outputs on since the restart, pulses of the latch since then, outputs on, the word in the registers.
            preamps(0, 9'h1A5);
            force `TOP.cr = 0; #10000 release `TOP.cr; back_on = 0; k = `TOP.mb.nlat;
            #1200000 write_reg(32'h43002, 32'h1);        // the end of a read that began before: with the word of then
            peripheral(1, `CHAIN, {WORDS{9'h1A6}}); #160000;
            $fwrite(fr, "%b %b %0d %0d %b\n", `TOP.pre_ok, `TOP.mb_full, back_on, `TOP.mb.nlat - k, !ada_soen_n);
            read_reg(32'h43002); write_reg(32'h43002, 32'h1);
            peripheral(1, `CHAIN, {WORDS{9'h005}}); #160000;
            $fwrite(fr, "%b %b %0d %b %h\n", `TOP.pre_ok, `TOP.mb_full, `TOP.mb.nlat - k, !ada_soen_n, `TOP.mb.psh);
            $fwrite(fr, "%0d\n", early);
            $finish;
        end
        for (k = 0; k < 4; k = k + 1) preamps(k, 9'h101);    // whatever the switch says; 3 does not exist
        preamps(0, 9'h101);
        $fwrite(fr, "%0d\n", early);
        wait (over); #400000;
        #100 drck = 1; #100 drck = 0; shift = 1;
        for (k = 0; k < 32; k = k + 1) begin #50 magic[k] = tdo; drck = 1; #50 drck = 0; end
        $fwrite(fr, "jtag %h\n", magic);
        if (two) begin                   // register 0x0F as the controller would read it now, and without any cable
            $fwrite(fr, "0F %b", `TOP.mb.status[2]);
            force link = 2'b00; #600000 $fwrite(fr, " %b\n", `TOP.mb.status[2]);
            // The processor starts again: it looks at port A, and the sampling phase of B stays.
            @(posedge clk16); force `TOP.cpu.rxphase = 4'b1001; #100 release `TOP.cpu.rxphase; k = {`TOP.cpu.mdns_b, `TOP.cpu.rx_port};
            force `TOP.cr = 0; #300 $fwrite(fr, "restart %b %b %b\n", k[1:0], {`TOP.cpu.mdns_b, `TOP.cpu.rx_port}, `TOP.cpu.rxphase);
        end
        $finish;
    end
`endif
`endif
endmodule
