// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// System around the processor: memory, time counters, access to the Ethernet queues, debug console. Everything is
// in the `clk` domain (16 MHz). In place of ../base/sd16/rtl/soc.v, whose memory map it keeps: more program, and time
// stamps with a fraction of a sample for the clock of the network. The processor has instructions beyond RV32IC:
// the parameters of rv32i.v below, which fw/Makefile reads to tell the compiler.
//
// Memory map (details in fw/hal.h, which must stay in agreement with this file):
//   0x00000000  ROM, 38 KB, program and constants (cpu/prog_rom.v: fw.hex, fw1.hex to fw5.hex, one word per line, looked for in
//               the build folder)
//   0x00010000  RAM, 7 KB, data and stack (zero at start-up)
//   0x00011C00  frame to send, 1 KB: the last KB of the block RAMs of the RAM, which the transmitter reads through their second port
//               (0x80020000 and a block RAM of its own up to 0.2.0). Writes are dropped while a frame leaves
//   0xFFFFF800  registers, 256 bytes: the last 2 KB of the addresses, which the processor reaches from x0 without loading an address
//               first (the program is some 240 bytes smaller by it); read from other clocks: 0x78, Ethernet frames heard, 0x54,
//               frames and cell of the converters, 0x4C, bits 15:8, and 0x34, frames received and lost, which is read once only: a
//               number on the page may be wrong for a moment
//   0x80010000  current received frame of the port chosen with register 0x4C (read only, 2048 bytes)
//   0x80030000  auxiliary mailbox of the MCU, 16 words (write only)
//   0x80040000  web page, read only: 4 bits in each word, 31:28, from beside the program (cpu/prog_rom.v)
//
// Another FPGA, or a processor outside: the network needs these registers and nothing else of this file: the queues (0x10 to 0x18, 0x24 to 0x2C) and the port they speak of (0x4C), our address (0x1C, 0x20), the
// sample counter and its rate and trim (0x08, 0x40) and the audio block (0x80 to 0xFC). docs/porting.md has the list. The rest is for the converters, the preamps and
// the original controller of the SD16. The RAM and the program memory are plain arrays; only prog_rom.v uses the parity bits of the block RAMs, for the web page.
module soc #(parameter CLK_HZ = 16000000, parameter RXPHASE = 1)(
    input clk, input resetn, output trap,
    // receive queue of the port chosen with rx_port (register 0x4C), but for rx_waits: a frame waits in the queue of port A, of port B
    input rx_avail, input [10:0] rx_len, input [31:0] rx_ts, input [8:0] rx_tc,
    output reg rx_port = 0, input [1:0] rx_waits,
    output [8:0] rx_addr, input [31:0] rx_data, output reg rx_pop = 0,
    // transmit queue: word tx_ra of the frame on tx_q one cycle of tx_clk later (100 MHz domain, ../base/sd16/rtl/eth/eth_txq.v with EXT)
    input tx_clk, input [7:0] tx_ra, output reg [31:0] tx_q = 0,
    output reg tx_send = 0, output reg [10:0] tx_len = 0, input tx_busy,
    output reg tx_port = 0,              // the frame leaves through port B; stands still from the request to the end of the frame
    input tx_on,                         // a frame of the processor is leaving (100 MHz domain): its start is stamped
    // miscellaneous
    output reg [47:0] mac = 0, output reg [31:0] st = 0, output reg [8:0] cyc = 0,    // sample counter, cycles since it changed
    input [1:0] link, input [5:0] speed, input [31:0] counters, input [31:0] mcu_r0e,
    output reg [127:0] dbg = 0,
    // audio clock: sample rate in Hz, not checked; word clock to the PLL, fine adjustment, measurement of the PLL. clkctl: bit 0 word clock,
    // bit 2 converters in double speed; bit 1, half the word clock, exists in the sd16 target only and stays 0
    output reg [17:0] rate = 18'd48000,
    output wclk, output reg [23:0] trim = 0, output reg [2:0] clkctl = 0, input [31:0] pll_mon,
    // audio block: registers 0x80 to 0xFC (see rtl/audio/audio.v)
    output tick, output aud_we, output aud_re, output [4:0] aud_a, output [31:0] aud_wd,
    input [31:0] aud_rd,
    // auxiliary mailbox of the MCU (preamps), converters
    output mb_we, output [3:0] mb_a, output [31:0] mb_wd, output reg mb_go = 0,
    input mb_full, input [15:0] mb_acks, input [15:0] adda_frames,
    output reg adda_seat = 0, input [7:0] dac_cell,       // converter frame: seat request (toggle), place of the DAC samples
    output reg [1:0] adc_cap = 0, input [15:0] adc_spare, // capture instant of the ADC data, frames misread
    output reg mcu_run = 0,
    output reg pre_ok = 0,               // preamps released: gain relays and 48 V may be driven
    input pre_on,                        // the gateware drives them (top.v)
    // Ethernet reception: sampling phase of port A and, in the upper half, of B, kept when the processor starts again; counters of the chosen port, and frames
    // of ours that came in at the other port (100 MHz domain); port B takes discovery
    output reg [3:0] rxphase = {2{RXPHASE[1:0]}}, input [31:0] rx_check, input [7:0] rx_twins, output reg mdns_b = 0,
    // OUT switch (writes of register 0x0E by the MCU), Device DNA, LED patterns
    input [15:0] mcu_r0e_n, input [56:0] dna, input dna_done, output reg [3:0] led = 0,
    // console: the last 256 characters, read back over JTAG
    output reg [15:0] con_count = 0, input con_clk, input [7:0] con_ra, output [7:0] con_rd);

    wire mem_valid, mem_instr, mem_ready;
    wire [31:0] mem_addr, mem_wdata;
    wire [3:0] mem_wstrb;
    reg [31:0] mem_rdata;
    rv32i #(.ZCB(1), .ZCMP(1), .ZMMUL(1)) cpu (.clk(clk), .resetn(resetn), .trap(trap), .mem_valid(mem_valid), .mem_instr(mem_instr),
               .mem_addr(mem_addr), .mem_wdata(mem_wdata), .mem_wstrb(mem_wstrb),
               .mem_rdata(mem_rdata), .mem_ready(mem_ready));

    // A transaction takes two cycles: the address on the first, the data and mem_ready on the second.
    reg ready = 0;
    always @(posedge clk) ready <= mem_valid && !ready;
    assign mem_ready = ready;
    wire first = mem_valid && !ready;
    wire wr = first && mem_wstrb != 0;

    wire sel_rom = mem_addr[31:16] == 16'h0000;
    wire sel_ram = mem_addr[31:16] == 16'h0001;
    wire sel_reg = mem_addr[31:16] == 16'hFFFF;
    wire sel_rx  = mem_addr[31:16] == 16'h8001;
    wire sel_aux = mem_addr[31:16] == 16'h8003;
    wire sel_page = mem_addr[31:16] == 16'h8004;
    assign mb_we = wr && sel_aux && !mem_addr[6];
    assign mb_a = mem_addr[5:2];
    assign mb_wd = mem_wdata;

    // ---------------------------------------------------------------- program ROM
    wire [31:0] rom_q; wire [3:0] page_q;
    prog_rom rom (.clk(clk), .a(mem_addr[15:2]), .q(rom_q), .page(page_q));

    // ---------------------------------------------------------------- RAM (4 lanes of one byte)
    // 8 KB: 4 blocks. The last KB is the frame to send (fw/hal.h, TX_FRAME): the transmitter reads it through the second port of the
    // blocks, which nothing else uses, and so needs no block of its own. Two rules keep a frame whole:
    //   - a write to that KB while a frame leaves (tx_busy, from the request until the whole frame is out) is dropped, so the program
    //     cannot change a frame on its way, whatever it does;
    //   - the transmitter reaches only that KB (the upper address bits are fixed), so nothing else of the RAM can ever leave.
    reg [7:0] m0 [0:2047];
    reg [7:0] m1 [0:2047];
    reg [7:0] m2 [0:2047];
    reg [7:0] m3 [0:2047];
    wire [10:0] ra = mem_addr[12:2];
    wire ram_we = wr && sel_ram && !(ra[10:8] == 3'b111 && tx_busy);
    reg [31:0] ram_q = 0;
    always @(posedge clk) begin
        if (ram_we && mem_wstrb[0]) m0[ra] <= mem_wdata[7:0];
        if (ram_we && mem_wstrb[1]) m1[ra] <= mem_wdata[15:8];
        if (ram_we && mem_wstrb[2]) m2[ra] <= mem_wdata[23:16];
        if (ram_we && mem_wstrb[3]) m3[ra] <= mem_wdata[31:24];
        ram_q <= {m3[ra], m2[ra], m1[ra], m0[ra]};
    end
    wire [10:0] ta = {3'b111, tx_ra};
    always @(posedge tx_clk) tx_q <= {m3[ta], m2[ta], m1[ta], m0[ta]};

    // ---------------------------------------------------------------- time
    // ms: milliseconds since the reset. st: sample counter; with cyc a position to 62.5 ns.
    reg [31:0] ms = 0; reg [15:0] msdiv = 0;
    sample_clock #(.CLK_HZ(CLK_HZ)) sc (.clk(clk), .rate(rate), .trim(trim), .ctl(clkctl[1:0]),
                                        .tick(tick), .wclk(wclk));
    always @(posedge clk) begin
        if (msdiv == CLK_HZ / 1000 - 1) begin msdiv <= 0; ms <= ms + 1'b1; end
        else msdiv <= msdiv + 1'b1;
        if (tick) begin st <= st + 1'b1; cyc <= 0; end else cyc <= cyc + 1'b1;
    end
    // Departure of the last frame of the processor. The level is long on both sides: no toggle is needed.
    reg [2:0] txn = 0; reg [31:0] tx_ts = 0; reg [8:0] tx_tc = 0;
    always @(posedge clk) begin txn <= {txn[1:0], tx_on}; if (txn[1] && !txn[2]) {tx_ts, tx_tc} <= {st, cyc}; end

    wire sel_aud = sel_reg && mem_addr[7];
    assign aud_we = wr && sel_aud;
    assign aud_re = first && sel_aud && mem_wstrb == 0;
    assign aud_a = mem_addr[6:2];
    assign aud_wd = mem_wdata;

    // ---------------------------------------------------------------- Ethernet queues
    assign rx_addr = mem_addr[10:2];

    // ---------------------------------------------------------------- console
    // Circular, 256 characters in LUTs: only JTAG reads it, that is not worth a block RAM. Read with the JTAG
    // clock (DRCK1); top.v gives the address of the next bit to make up for the cycle.
    (* ram_style = "distributed" *) reg [7:0] con [0:255];
    integer q;
    initial for (q = 0; q < 256; q = q + 1) con[q] = 0;
    reg [7:0] con_q = 0;
    always @(posedge con_clk) con_q <= con[con_ra];
    assign con_rd = con_q;
    wire con_we = wr && sel_reg && mem_addr[7:2] == 6'd0;

    // ---------------------------------------------------------------- registers
    reg [31:0] reg_q = 0;
    reg tx_b = 0;                        // port of the frame asked for
    reg [1:0] lk1 = 0, lk2 = 0;
    always @(posedge clk) begin
        lk1 <= link; lk2 <= lk1;
        rx_pop <= 0; tx_send <= 0; mb_go <= 0;
        if (!resetn) pre_ok <= 0;        // the firmware starts again: the mode is not known any more
        if (tx_send && !tx_busy) tx_port <= tx_b;        // as eth_txq.v takes the length: a request that comes while a frame leaves changes nothing
        if (con_we) begin con[con_count[7:0]] <= mem_wdata[7:0]; con_count <= con_count + 1'b1; end
        if (wr && sel_reg) case (mem_addr[7:2])
            6'd2: rate <= mem_wdata[17:0];
            6'd4: rx_pop <= 1;
            6'd6: begin tx_send <= 1; tx_len <= mem_wdata[10:0]; tx_b <= mem_wdata[16]; end
            6'd7: mac[31:0] <= mem_wdata;
            6'd8: mac[47:32] <= mem_wdata[15:0];
            6'd9: dbg[31:0] <= mem_wdata;
            6'd10: dbg[63:32] <= mem_wdata;
            6'd11: dbg[95:64] <= mem_wdata;
            6'd12: dbg[127:96] <= mem_wdata;
            6'd16: trim <= mem_wdata[23:0];
            6'd17: clkctl <= {mem_wdata[2], 1'b0, mem_wdata[0]};
            6'd19: {mdns_b, rx_port} <= mem_wdata[1:0];
            6'd20: mb_go <= mem_wdata[0];
            6'd21: adda_seat <= ~adda_seat;
            6'd22: mcu_run <= mem_wdata[0];
            6'd24: led <= mem_wdata[3:0];
            // Locked from the configuration of the FPGA on. A full word, so that no stray write releases 48 V.
            6'd28: if (mem_wdata == 32'h50524531) pre_ok <= 1;
            6'd29: if (rx_port) rxphase[3:2] <= mem_wdata[1:0]; else rxphase[1:0] <= mem_wdata[1:0];
            6'd31: adc_cap <= mem_wdata[1:0];
            default: ;
        endcase
        if (!resetn) {mdns_b, rx_port} <= 2'b00;
        case (mem_addr[7:2])
            6'd1: reg_q <= ms;
            6'd2: reg_q <= st;
            6'd3: reg_q <= {10'b0, speed, 5'b0, rx_waits, tx_busy, 6'b0, lk2};
            6'd4: reg_q <= {rx_avail, 20'b0, rx_len};
            6'd5: reg_q <= rx_ts;
            6'd6: reg_q <= {31'b0, tx_busy};
            6'd7: reg_q <= mac[31:0];
            6'd8: reg_q <= {16'b0, mac[47:32]};
            6'd9: reg_q <= {23'b0, rx_tc};
            6'd10: reg_q <= tx_ts;
            6'd11: reg_q <= {23'b0, tx_tc};
            6'd13: reg_q <= counters;
            6'd14: reg_q <= mcu_r0e;
            6'd15: reg_q <= {14'b0, rate};
            6'd16: reg_q <= {{8{trim[23]}}, trim};
            6'd17: reg_q <= {29'b0, clkctl};
            6'd18: reg_q <= pll_mon;
            6'd19: reg_q <= {16'b0, rx_twins, 6'b0, mdns_b, rx_port};
            6'd20: reg_q <= {mb_acks, 15'b0, mb_full};
            6'd21: reg_q <= {8'b0, dac_cell, adda_frames};
            6'd22: reg_q <= {31'b0, mcu_run};
            6'd23: reg_q <= {16'b0, mcu_r0e_n};
            6'd24: reg_q <= {28'b0, led};
            6'd28: reg_q <= {30'b0, pre_on, pre_ok};
            6'd29: reg_q <= {30'b0, rx_port ? rxphase[3:2] : rxphase[1:0]};
            6'd30: reg_q <= rx_check;
            6'd31: reg_q <= {14'b0, adc_cap, adc_spare};
            6'd25: reg_q <= dna[31:0];
            6'd26: reg_q <= {dna_done, 6'b0, dna[56:32]};
            default: reg_q <= 32'h0;
        endcase
    end

    always @* begin
        if (sel_rom) mem_rdata = rom_q;
        else if (sel_ram) mem_rdata = ram_q;
        else if (sel_rx) mem_rdata = rx_data;
        else if (sel_aud) mem_rdata = aud_rd;
        else if (sel_page) mem_rdata = {page_q, 28'b0};
        else mem_rdata = reg_q;
    end
endmodule
