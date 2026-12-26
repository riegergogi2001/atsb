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
// CHAIN: bits of the preamp chain, 144 or 72 (an SD8). AES_PINS_OFF: a gateware without the digital outputs, as for an SD8; aes.txt stays empty.
`ifndef CHAIN
`define CHAIN 144
`endif
module tb_top;
    localparam WORDS = `CHAIN / 9;       // of 9 bits, one for each input
    reg clk100 = 0; always #5 clk100 = ~clk100;
    reg clk16 = 0; always #31.25 clk16 = ~clk16;
    wire rclk0, txen0, txen1, miso, mdc, n_phyrst; wire [1:0] txd0, txd1;
    reg sck = 0, sel0_n = 1, sel1_n = 1, mosi = 0, drck = 0, shift = 0; wire tdo;
    wire mdio; pullup (mdio);

    // PLL: 512 times the word clock, the average of its period.
    wire pll_in; reg pll_out = 0; realtime tp = 0, avg = 0, per = 0; integer nout = 0;
    always @(posedge pll_in) begin
        if (tp != 0) begin
            if (avg == 0) begin avg = $realtime - tp; nout = 0; end
            else begin avg = avg + ($realtime - tp - avg) / 32.0; nout = nout - 1024; end
            per = avg / 1024.0 * (1.0 + nout / 65536.0);
        end
        tp = $realtime;
    end
    always begin if (per > 0) begin #(per) pll_out = ~pll_out; nout = nout + 1; end else #1000; end

    // Converter board: 7 ns to the converters, 6 ns back.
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
    wire [191:0] played; wire strobe;
    dac_model da (.rst_n(adda_rst_n), .cs_n(cs_da_n), .cclk(ada_sclk), .cdin(ada_sdout), .mclk(mclk_b), .sclk(bclk_b),
                  .fs(fs_b), .sdin(dac_b), .dout(played), .strobe(strobe));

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
    always @(dut.cpu.rate or dut.au.ctl or da.r03)
        $fwrite(fv, "%0d %0d %0d %0d %h %0d %0d\n", $time, dut.st, dut.cpu.rate, dut.au.ctl, da.r03, a0.errors + a1.errors + da.errors, dut.adc_spare);

    top #(.RSTW(6), .GATE(160000), .DAC_IDLEW(12), .CHAIN(`CHAIN)) dut (.fpgaclk(1'b0),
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
        .sim_clk100(clk100), .sim_clk16(clk16), .sim_dbg(), .sim_drck(drck), .sim_shift(shift), .sim_tdo(tdo));

    integer fp, fd, fr, q;
    initial begin fp = $fopen("pins.txt", "w"); fd = $fopen("dac.txt", "w"); fr = $fopen("preamp.txt", "w"); end
    realtime ttick = 0; always @(dut.st) ttick = $realtime;
    // Received: the toggle comes one period of pclk before the next dibit, which is at the pins 14 ns after its edge.
    always @(t0[0]) if ($time > 0) #24 $fwrite(fp, "rx %0d %0d\n", dut.st, $rtoi($realtime - ttick));
    always @(t0[1]) if ($time > 0) #24 $fwrite(fp, "rx_b %0d %0d\n", dut.st, $rtoi($realtime - ttick));
    // Sent, by the processor only: the first change after the delimiter; the outputs change on falling edges of the clock.
    reg body = 0, body_b = 0;
    always @(posedge rclk0) if (!txen0) body <= 0;
        else if (!body && txd0 == 2'b11) begin body <= 1; if (!dut.a_txen) #10 $fwrite(fp, "tx %0d %0d\n", dut.st, $rtoi($realtime - ttick)); end
    always @(posedge rclk0) if (!txen1) body_b <= 0;
        else if (!body_b && txd1 == 2'b11) begin body_b <= 1; if (!dut.b_txen) #10 $fwrite(fp, "tx_b %0d %0d\n", dut.st, $rtoi($realtime - ttick)); end
`ifdef SYSTEM
    rmii_writer #(.FILE("/dev/stdout")) out (.clk(rclk0), .en(1'b1), .on(cable[0]), .txen(txen0), .txd(txd0));
    rmii_writer #(.FILE("/dev/stdout"), .TAG("B")) out_b (.clk(rclk0), .en(1'b1), .on(cable[1]), .txen(txen1), .txd(txd1));
`else
    rmii_writer out (.clk(rclk0), .en(1'b1), .on(1'b1), .txen(txen0), .txd(txd0));
    rmii_writer #(.FILE("sent_b.txt")) out_b (.clk(rclk0), .en(1'b1), .on(1'b1), .txen(txen1), .txd(txd1));
`endif
    assign quiet = out.quiet > 8 && out_b.quiet > 8;
    always @(strobe) begin
        $fwrite(fd, "%0d", dut.st);
        for (q = 0; q < 8; q = q + 1) $fwrite(fd, " %0d", $signed(played[24*q +: 24]));
        $fwrite(fd, " %0d\n", $time);
    end
    always @(posedge clk16) if (dut.trap) begin $display("the processor has stopped at %h", dut.cpu.cpu.pc); $finish; end
    reg had_b = 0; always @(posedge clk100) if (cable[1]) had_b <= 1;
    always @(posedge clk100) if (!had_b && (txen1 || txd1 != 0)) begin $display("something was sent on port B"); $finish; end
    // The management side of the PHYs: the firmware does nothing on a network without a link.
    phy_model #(.ADDR(0)) phy_a (.nrst(n_phyrst), .mdc(mdc), .mdio(mdio), .link(link[0]));
    phy_model #(.ADDR(1)) phy_b (.nrst(n_phyrst), .mdc(mdc), .mdio(mdio), .link(link[1]));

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
    task preamps(input [1:0] switch, input [8:0] word);      // OUT switch, then a word for the chain; what its outputs do
        begin
            write_reg(32'h0E, {16'h1802, switch, 14'd0});
            peripheral(1, `CHAIN, {WORDS{word}});
            #160000 $fwrite(fr, "%0d %b\n", switch, !ada_soen_n);
        end
    endtask
    task read_reg(input [31:0] a);       // the controller sees the register; its value is not needed here
        begin
            sel0_n = 0; #400 shift_out(33, {2'b11, a[30:0]}); #200 sel0_n = 1; #400;
            sel0_n = 0; #400 shift_out(33, 0); #200 sel0_n = 1; #400;
        end
    endtask
    integer back_on = 0;                 // cycles with the outputs of the preamp chain on since it was cleared
    always @(posedge clk16) if (!ada_soen_n) back_on = back_on + 1;
    // Never before the release, and off one cycle after it is gone.
    integer early = 0; reg released = 0;
    always @(posedge clk16) begin released <= dut.pre_ok; if (!ada_soen_n && !released && !dut.pre_ok) early = early + 1; end
    integer k; reg [31:0] magic;
`ifdef SYSTEM
    integer fm, fe, fc, ft, fa; reg [31:0] low = 32'h00011C00; realtime turn = 0, asked_ms = 0, stale = 0; reg was_ms = 0, again = 0;
    reg [1:0] position, turned;          // of the OUT switch: +out=1 9-16, +out=2 17-24; +turned=<position> +at=<ms>: somebody turns it then
    integer at;
    // The program builds every frame where the transmitter reads it. What it writes there while one leaves is dropped (soc.v), so the next
    // frame, or the headers of a flow, would lack it: no turn may do that.
    integer dropped = 0;
    always @(posedge clk16) begin
        if (dut.cpu.wr && dut.cpu.sel_ram && dut.cpu.ra[10:8] == 3'b111 && dut.tx_busy) dropped = dropped + 1;
        if (dut.aud_we) $fwrite(fa, "%0d %0d %h\n", $time, dut.aud_a, dut.aud_wd);
        if (dut.cpu.cpu.x[2] > 32'h00010000 && dut.cpu.cpu.x[2] < low) low <= dut.cpu.cpu.x[2];
        if (dut.cpu.con_we) $fwrite(fc, "%c", dut.cpu.mem_wdata[7:0]);
        // A turn of the main loop begins with a read of the milliseconds, register 0x04, and then of the links, 0x0C. The milliseconds are read a
        // second time after the network's part. settle.c gets the counts of the packets, 0x88 (AUD_LATENCY) the last of them, together with that
        // time: `stale` is the longest between the two. The web page reads the same register in the network's part, before the second time.
        if (dut.cpu.first && dut.cpu.mem_wstrb == 0 && dut.cpu.sel_reg) begin
            if (dut.cpu.mem_addr[7:2] == 6'd3 && was_ms) begin
                if (asked_ms - turn > 200000) $fwrite(ft, "%0d %0d\n", $rtoi(turn), $rtoi(asked_ms - turn));
                turn = asked_ms; again = 0;
            end
            was_ms = dut.cpu.mem_addr[7:2] == 6'd1;
            if (was_ms) begin again = asked_ms == turn; asked_ms = $realtime; end
            if (dut.cpu.mem_addr[7:2] == 6'd34 && again && $realtime - asked_ms > stale) stale = $realtime - asked_ms;
        end
    end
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
            if (dut.mb_full) begin
                $fwrite(fm, "%0d", $time);
                for (k = 0; k < 15; k = k + 1) $fwrite(fm, " %h", dut.mb.mbm[k]);
                $fwrite(fm, "\n");
                write_reg(32'h43002, 32'h1);
                peripheral(1, `CHAIN, {WORDS{9'h005}});
            end
            if (turned != position && $time > at * 1000000.0) begin position = turned; write_reg(32'h0E, {16'h1802, position, 14'd0}); end
        end
        fe = $fopen("end.txt", "w");
        $fwrite(fe, "%0d %b %0d %0d %0d\n", 32'h00011C00 - low, !ada_soen_n, early, dropped, $rtoi(stale));
        $finish;
    end
`else
    initial begin
        #20000 write_reg(32'h0E, 32'h18020000);
        peripheral(1, `CHAIN, {WORDS{9'h1FF}});
        $fwrite(fr, "%b %b\n", dut.pre_ok, !ada_soen_n);
        wait (dut.pre_ok); #2000 wait (!dut.rp_busy);         // that word goes out with the release, on the lines that the converters share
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
            force dut.cr = 0; #10000 release dut.cr; back_on = 0; k = dut.mb.nlat;
            #1200000 write_reg(32'h43002, 32'h1);        // the end of a read that began before: with the word of then
            peripheral(1, `CHAIN, {WORDS{9'h1A6}}); #160000;
            $fwrite(fr, "%b %b %0d %0d %b\n", dut.pre_ok, dut.mb_full, back_on, dut.mb.nlat - k, !ada_soen_n);
            read_reg(32'h43002); write_reg(32'h43002, 32'h1);
            peripheral(1, `CHAIN, {WORDS{9'h005}}); #160000;
            $fwrite(fr, "%b %b %0d %b %h\n", dut.pre_ok, dut.mb_full, dut.mb.nlat - k, !ada_soen_n, dut.mb.psh);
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
            $fwrite(fr, "0F %b", dut.mb.status[2]);
            force link = 2'b00; #600000 $fwrite(fr, " %b\n", dut.mb.status[2]);
            // The processor starts again: it looks at port A, and the sampling phase of B stays.
            @(posedge clk16); force dut.cpu.rxphase = 4'b1001; #100 release dut.cpu.rxphase; k = {dut.cpu.mdns_b, dut.cpu.rx_port};
            force dut.cr = 0; #300 $fwrite(fr, "restart %b %b %b\n", k[1:0], {dut.cpu.mdns_b, dut.cpu.rx_port}, dut.cpu.rxphase);
        end
        $finish;
    end
`endif
endmodule
