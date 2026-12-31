// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Slave of the register bus of the MCU (STM32 of the SD8 and SD16), oversampled (validated on an SD8 board with MCU
// firmware 3.1).
//
// The three lines of the bus are sampled at 16 MHz (the crystal clock, available as soon as the configuration is
// over, without waiting for the DCM): a bounce on an edge can no longer count as a pulse. With firmware 3.1 each
// level of SCK lasts about 190 ns (3 periods of 16 MHz) and the MCU reads MISO about 400 ns after the falling edge;
// the answer is set at most 200 ns after that edge.
//
// Protocol:
//  - frame = SEL0 at 0, 33 bits, most significant first, valid on the rising edge of SCK;
//    1st bit: 1 = address, 0 = data;
//  - write: address frame (bit 31 at 0) then data frame;
//  - read: address frame with bit 31 at 1, then a "data" frame during which the MCU reads MISO after each of the
//    rising edges 2 to 33.
// "Peripheral" SPI bus (SEL1 at 0, bytes, most significant bit first, rising edge): the MCU uses it to talk to the
// PLL, the converters and the preamps, according to register 0x0B. Here it is only logged.
//
// Logs (first events since the configuration, then stop when they are full). For a test bench or a diagnosis: this target does not
// read them (top.v), so the synthesis leaves them out:
//  - frames: 128 words of 64 bits {type, read, number of edges[5:0], date[23:0], value[31:0]}
//    (date in units of 64 us; value = word received, or word returned for a read frame);
//  - writes: 64 words of 64 bits {address, data};
//  - peripheral SPI: 256 words of 16 bits {start of transaction, r0b[2:0], 0000, byte}.
//
// Auxiliary mailbox of port A (emulated, boxes/behringer-sd8/docs/audio-converters-and-preamps.md): the
// processor puts a message of 16 words at most there (mb_we, mb_a, mb_wd) then declares it full (mb_go). The MCU
// reads the state at 0x43002 (bit 0 = buffer 0 full), the words at 0x42000 + i, and acknowledges by writing 1 at
// 0x43002. Buffer 1 (0x42100) always stays empty.
//
// Preamps: no preamp word ever reaches the 74HCT595 chain on the clock of the MCU. During a SEL1 selection made with 0x0B at
// 1, the bits are stored here (sampled at 16 MHz); if the selection counts exactly CHAIN edges and 0x0B has really
// been written, the FPGA sends these bits itself (rp_sclk, rp_sdo, 1 MHz) then gives the latch pulse `slat` (250 ns).
// The clock line goes back to the converters 125 ns after that pulse, so that no foreign edge comes between the last
// bit and the latch. Any other selection (stray frame at start-up, wrong length, bounce) latches nothing, and what is
// latched is exactly what the FPGA counted. The converter traffic (0x0B = 2, 3) uses the same clock line and leaves
// garbage in the shift registers, never latched.
// The word is kept, not sent, until the preamps may be driven (`pre_ok`, which is `pre_en` of top.v): the last valid one goes out
// then, since the controller sends its first word before the operating mode is known and may not send
// it again. Without it (safe mode, switch on 17-24, or no firmware) the chain is never clocked with a word nor latched.
// When the processor alone starts again (`restart`), the state that it has forgotten must not come back, 48 V included. Its
// message is always all off. So after a release, a restart empties the mailbox and drops the word that waits, and no word is
// taken until the MCU has consumed a message written since then: one that it has read as waiting, not the end of a read that began
// before the restart. top.v keeps the outputs of the 74HCT595 off until a word has been latched after the new release.
// SD16: CHAIN = 144 (16 preamps of 9 bits), measured on one unit; SD8: 72. Any other
// length latches nothing, so gain relays and 48 V stay off; chain_len tells the length really sent.
module mcu_bus #(parameter CHAIN = 144)(
    input clk,                           // 16 MHz
    input sck, input sel0_n, input sel1_n, input mosi,
    output reg miso = 0, output reg miso_oe = 0,
    // register 0x0F: bit 31 "normal operation", bits 3:0 LED patterns (see below)
    input run, input link,               // link of the port in use, A or B
    input [3:0] led,
    output reg [31:0] r0e = 0, output reg [31:0] r0b = 0,
    output reg [15:0] r0e_n = 0,         // writes of register 0x0E since the configuration
    output reg [31:0] last_addr = 0, output reg [31:0] last_data = 0,
    output reg [31:0] last_raddr = 0, output reg [31:0] last_rval = 0,
    output reg [15:0] wcount = 0, output reg [15:0] rcount = 0,
    output reg [15:0] nframes = 0, output reg [15:0] nbad = 0, output reg [15:0] nspi = 0,
    // the counters above, for JTAG: writes, reads, frames, frames without 33 bits, bytes on the peripheral bus
    output reg [3:0] minlo = 4'hF, output reg [3:0] minhi = 4'hF,      // shortest low and high level of SCK, periods of 16 MHz
    output reg [7:0] fptr = 0, output reg [7:0] wptr = 0, output reg [8:0] sptr = 0,   // entries in the logs of frames, writes, bytes
    input [6:0] fra, output [63:0] frd,  // reading of the three logs
    input [5:0] wra, output [63:0] wrd,
    input [7:0] sra, output [15:0] srd,
    input mb_we, input [3:0] mb_a, input [31:0] mb_wd, input mb_go,    // mailbox: a word from the processor; declared full
    output reg mb_full = 0, output reg [15:0] mb_acks = 0, output reg [15:0] mb_reads = 0,
    input pre_ok,                        // preamps may be driven now: released, switch not on 17-24, not locked (`pre_en` in top.v)
    input restart,                       // the processor is in its reset
    input ada_busy,                      // the FPGA is writing to the DAC (dac_speed)
    output rp_busy,                      // a word is being sent, or starts now
    output rp_word,                      // from the start of a word to behind its last bit; it falls when `slat` rises
    output reg slat = 0, output reg [7:0] nlat = 0,
    output reg [7:0] chain_len = 0,      // clock edges of the last preamp selection (0x0B = 1), 255 at most
    output reg rp_act = 0, output reg rp_sclk = 0, output reg rp_sdo = 0);

`ifdef BUS_VERSION                       // from the description of a box: hexadecimal digits only, which every shell and tool leaves alone
`define MCU_VERSION 32'h`BUS_VERSION
`endif
`ifndef MCU_VERSION
`define MCU_VERSION 32'h80020000         // of SD8 and SD16. The controller of a DL32 wants 32'h80010002
`endif
    localparam VERSION = `MCU_VERSION;   // expected by the MCU in register 0x10

    // Register 0x0F, read by the MCU every 100 ms for its LEDs (fw/led.h): bit 2 = port A without a link, bit 3 = port B without a link, bits 0 and 1 = fault A and B.
    // Bits 3:0 come from the firmware (`led`), with a safety: a real loss of link always sets the "no link" bit of port A.
    // The firmware can add "no link", never hide a loss of link (the MCU only reads the mailbox of port A if bit 2
    // is 0). For the MCU, port A is the port in use, whichever that is: on the backup port gain and 48 V go on working.
`ifdef FAULT_MUTES
    // The controller of a DL32: bit 0 is a fault of the whole box. It mutes the outputs, and sets the converters up again when it goes; so it says the same as bit 31. With bit 2 the controller
    // does not look into the mailbox, where 48 V is switched off too: it is set without any link only, whatever the firmware says.
    // It stands still while the controller reads it, bit 31 first: two bits say the same here, and `run` may change in between.
    reg [31:0] status = 32'h00000005;    // written below, where `sel0` is
`else
    wire [31:0] status = {run, 27'b0, led[3], led[2] | ~link, led[1:0]};
`endif

    reg [63:0] fmem [0:127];
    reg [63:0] wmem [0:63];
    reg [15:0] smem [0:255];
    integer q;
    initial begin
        for (q = 0; q < 128; q = q + 1) fmem[q] = 0;
        for (q = 0; q < 64; q = q + 1) wmem[q] = 0;
        for (q = 0; q < 256; q = q + 1) smem[q] = 0;
    end
    assign frd = fmem[fra];
    assign wrd = wmem[wra];
    assign srd = smem[sra];

    // Synchronisation (2 flip-flops) then edge detection.
    reg [2:0] ck = 3'b111, s0 = 3'b111, s1 = 3'b111;
    reg [1:0] mo = 0;
    always @(posedge clk) begin
        ck <= {ck[1:0], sck}; s0 <= {s0[1:0], sel0_n}; s1 <= {s1[1:0], sel1_n};
        mo <= {mo[0], mosi};
    end
    wire rise = ck[2:1] == 2'b01, fall = ck[2:1] == 2'b10;
    wire sel0 = !s0[1], sel0_end = s0[2:1] == 2'b01;
`ifdef FAULT_MUTES
    always @(posedge clk) if (!sel0) status <= {run, 27'b0, led[3], ~link, led[1], ~run};
`endif
    wire sel1 = !s1[1], sel1_beg = s1[2:1] == 2'b10;
    wire m = mo[1];

    reg [23:0] ts = 0;
    reg [9:0] pre = 0;
    always @(posedge clk) begin pre <= pre + 1'b1; if (pre == 0) ts <= ts + 1'b1; end

    reg [5:0] cnt = 0;                   // rising edges since the start of the frame
    reg typ = 0;
    reg [31:0] sh = 0;
    reg [31:0] addr = 0;
    wire [31:0] din = {sh[30:0], m};
    wire rdframe = !typ && addr[31];

    reg [31:0] mbm [0:15];
`ifdef SIM
    initial for (q = 0; q < 16; q = q + 1) mbm[q] = 0;
`endif
    always @(posedge clk) if (mb_we) mbm[mb_a] <= mb_wd;
    wire [31:0] mbq = mbm[addr[3:0]];

    reg [31:0] val;
    always @* begin
        if (addr[30:4] == 27'h4200) val = mbq;
        else case (addr[30:0])
            31'h10: val = VERSION;
            31'h0F: val = status;
            31'h43002: val = {31'b0, mb_full};
            default: val = 32'h0;
        endcase
    end
    wire [5:0] bi = 6'd32 - cnt;

    // Duration of each level of SCK during a frame, in periods of 16 MHz.
    reg [3:0] w = 0;
    reg wv = 0;                          // w measures a complete level (not the first of a frame)

    reg fwe = 0, wwe = 0, swe = 0;
    reg [63:0] fd = 0, wd = 0;
    reg [15:0] sd = 0;
    reg [2:0] sn = 0;
    reg [7:0] ss = 0;
    reg sfirst = 0;
    reg [2:0] lw = 0;
    reg [7:0] pcnt = 0;                  // rising edges in the current SEL1 selection
    reg [CHAIN-1:0] psh = 0, rq = 0;          // bits received from the MCU, bits being sent again
    reg [7:0] rn = 0; reg [3:0] rph = 0;
    reg r0b_set = 0;                     // 0x0B written at least once
    reg rp_pend = 0;                     // rq holds a valid word that has not been sent
    reg released = 0;                    // the preamps have been released since the configuration
    reg again = 0, seen = 0;             // restarted since, no new message consumed yet; the MCU has read that one waits
    assign rp_busy = rp_act | (rp_pend & pre_ok);
    assign rp_word = rp_act && rn != CHAIN;

    always @(posedge clk) begin
        fwe <= 0; wwe <= 0; swe <= 0;

        // ---- register bus
        if (!sel0) begin cnt <= 0; miso_oe <= 0; wv <= 0; end
        else begin
            if (rise || fall) begin
                w <= 0; wv <= 1;
                if (wv && rise && w < minlo) minlo <= w;
                if (wv && fall && w < minhi) minhi <= w;
            end else if (w != 4'hF) w <= w + 1'b1;

            if (rise) begin
                if (cnt != 6'd63) cnt <= cnt + 1'b1;
                if (cnt == 0) typ <= m; else if (cnt <= 6'd32) sh <= din;
                if (cnt == 6'd32) begin                  // 33rd edge: frame complete
                    if (typ) begin
                        addr <= din; last_addr <= din;
                        if (din[31]) begin rcount <= rcount + 1'b1; last_raddr <= din; end
                    end else if (!addr[31]) begin
                        last_data <= din; wcount <= wcount + 1'b1;
                        if (addr[30:0] == 31'h0E) begin r0e <= din; r0e_n <= r0e_n + 1'b1; end
                        if (addr[30:0] == 31'h0B) begin r0b <= din; r0b_set <= 1; end
                        if (addr[30:0] == 31'h43002 && din[0] && (!again || seen)) begin mb_full <= 0; again <= 0; mb_acks <= mb_acks + 1'b1; end
                        wd <= {addr, din}; wwe <= 1;
                    end else begin
                        last_rval <= val;
                        if (addr[30:0] == 31'h43002 && mb_full) seen <= 1;
                        if (addr[30:4] == 27'h4200 && addr[3:0] == 4'd0 && mb_full) mb_reads <= mb_reads + 1'b1;
                    end
                end
            end
            // Falling edge number k + 1 (k rising edges already seen): present bit 32 - k.
            if (fall && rdframe && cnt >= 1 && cnt <= 6'd32) begin
                miso <= val[bi[4:0]]; miso_oe <= 1;
            end
        end
        if (sel0_end && cnt != 0) begin
            nframes <= nframes + 1'b1;
            if (cnt != 6'd33) nbad <= nbad + 1'b1;
            fd <= {typ, rdframe, cnt, ts, rdframe ? val : sh}; fwe <= 1;
        end
        if (fwe && !fptr[7]) begin fmem[fptr[6:0]] <= fd; fptr <= fptr + 1'b1; end
        if (wwe && !wptr[6]) begin wmem[wptr[5:0]] <= wd; wptr <= wptr + 1'b1; end

        if (mb_go) begin mb_full <= 1; seen <= 0; end
        // ---- latch of the preamps: end of a SEL1 selection with 0x0B = 1
        if (sel1_beg) pcnt <= 0;
        else if (sel1 && rise && pcnt != 8'hFF) begin pcnt <= pcnt + 1'b1; psh <= {psh[CHAIN-2:0], m}; end
        if (s1[2:1] == 2'b01 && r0b_set && r0b[2:0] == 3'd1) chain_len <= pcnt;
        // end of a valid selection: the CHAIN bits are sent again, then the latch pulse
        if (s1[2:1] == 2'b01 && r0b_set && r0b[2:0] == 3'd1 && pcnt == CHAIN && !rp_act && !again) begin
            rp_pend <= 1; rq <= psh;
        end else if (rp_pend && pre_ok && !sel1 && !ada_busy) begin
            rp_pend <= 0; rp_act <= 1; rn <= 0; rph <= 0;
        end else if (rp_act && rn == CHAIN) begin
            // The lines stay ours, at 0, until the latch pulse is over at the pad (top.v delays it by one cycle): with
            // 0x0B = 2 or 3 the clock of the controller would shift the word on its way to the relays and 48 V.
            rph <= rph + 1'b1;
            if (rph == 4'd5) rp_act <= 0;                    // slat falls when rph is 3
        end else if (rp_act) begin
            rph <= rph + 1'b1;
            if (rph == 4'd0) rp_sdo <= rq[CHAIN-1];                 // data set, clock low
            if (rph == 4'd8) rp_sclk <= 1;                     // rising edge in the middle
            if (rph == 4'd15) begin
                rp_sclk <= 0; rq <= {rq[CHAIN-2:0], 1'b0}; rn <= rn + 1'b1;
                if (rn == CHAIN-1) begin rp_sdo <= 0; slat <= 1; lw <= 0; nlat <= nlat + 1'b1; end
            end
        end
        if (pre_ok) released <= 1;
        if (restart && released) begin again <= 1; seen <= 0; mb_full <= 0; rp_pend <= 0; end
        if (slat) begin lw <= lw + 1'b1; if (lw == 3'd3) slat <= 0; end
        // ---- peripheral SPI bus (listening only)
        if (!sel1) begin sn <= 0; sfirst <= 1; end
        else if (rise) begin
            ss <= {ss[6:0], m}; sn <= sn + 1'b1;
            if (sn == 3'd7) begin
                sd <= {sfirst, r0b[2:0], 4'h0, ss[6:0], m}; swe <= 1; sfirst <= 0;
                nspi <= nspi + 1'b1;
            end
        end
        if (swe && !sptr[8]) begin smem[sptr[7:0]] <= sd; sptr <= sptr + 1'b1; end
    end
endmodule
