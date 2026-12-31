// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// System around the processor: memory, time counters, access to the Ethernet queues, debug console. Everything is
// in the `clk` domain (16 MHz), but for what is said at a port or in the map below.
//
// Memory map (details in fw/hal.h, which must stay in agreement with this file):
//   0x00000000  ROM, 28 KB, program and constants (cpu/prog_rom.v: fw.hex, fw1.hex, fw2.hex and fw3.hex, one word per line,
//               looked for in the build folder)
//   0x00010000  RAM, 8 KB, data and stack (zero at start-up)
//   0x80000000  registers; read from other clocks: 0x78, Ethernet frames heard, and 0x54, frames and cell of the converters
//               (written: seat of the converter frame). 0x74 sampling phase of the reception, 0x7C capture of the ADC data
//   0x80010000  current received frame (read only, 2048 bytes)
//   0x80020000  frame to send (write only, 2048 bytes)
//   0x80030000  auxiliary mailbox of the MCU, 16 words (write only);
//   0x80030040  8 registers written over JTAG (USER2), read only
//   0x80040000  web page, read only: 4 bits in each word, 31:28, from beside the program (cpu/prog_rom.v)
// WIDE_AUDIO (audio/audio.v, for a box with 32 inputs): the registers of the audio block, 128 of them, from 0x80050000 on.
// LARGE_MEMORY, only where the FPGA has the block RAMs: 48 KB of ROM, which is cpu/prog_rom.v of the AoIP firmware with two files more, and 16 KB of RAM.
// FEW_BLOCK_RAMS, 32 inputs where it has not: the ROM of an SD16, and 10.5 KB of RAM with the frame to send behind them at 0x00012A00, 1.5 KB, instead of 0x80020000. Writes there are dropped
// while a frame leaves.
`ifdef WIDE_AUDIO
`define SOC_AUD 6
`define SOC_AT 8
`else
`define SOC_AUD 4
`define SOC_AT 6
`endif
`ifdef LARGE_MEMORY
`define SOC_ROM 15
`define SOC_RAM 13
`define SOC_RA 11
`define SOC_LANE 4095
`else
`define SOC_ROM 14
`define SOC_RAM 12
`define SOC_RA 10
`define SOC_LANE 2047
`endif
module soc #(parameter CLK_HZ = 16000000, parameter RXPHASE = 1)(
    input clk, input resetn, output trap,
    // receive queue
    input rx_avail, input [10:0] rx_len, input [31:0] rx_ts,
    output [8:0] rx_addr, input [31:0] rx_data, output reg rx_pop = 0,
    // transmit queue
    output tx_we, output [8:0] tx_addr, output [31:0] tx_data,
`ifdef FEW_BLOCK_RAMS
    input tx_clk, input [8:0] tx_ra, output [31:0] tx_q,                 // word tx_ra of the frame, one cycle of tx_clk later (100 MHz domain, eth_txq.v)
`endif
    output reg tx_send = 0, output reg [10:0] tx_len = 0, output reg [9:0] tx_stamp = 0, input tx_busy,
    // miscellaneous
    output reg [47:0] mac = 0, output reg [31:0] st = 0,
    input [3:0] link,                    // bit 0 port A, 1 port B; bit 2: B is the port in use; bit 3: link of the port in use
    input [5:0] speed, input [2:0] aes_state, input [31:0] counters,   // aes_state: top.v; both read in the register of the links
    input [31:0] mcu_r0e,
    output reg [127:0] dbg = 0,
    // audio clock: sample rate in Hz, word clock to the PLL, fine adjustment, measurement of the PLL
    output [17:0] rate_o, output wclk, output reg [23:0] trim = 0, output reg [2:0] clkctl = 0, input [31:0] pll_mon,
    // audio block: registers 0x80 to 0xFC (see rtl/audio/audio.v)
    output tick_o, output aud_we, output aud_re, output [`SOC_AUD:0] aud_a, output [31:0] aud_wd,
    input [31:0] aud_rd, output spare_rd, input [31:0] spare,   // 0x4C: time to spare of the received streams, cleared by a read
    // auxiliary mailbox of the MCU (preamps), JTAG registers, converters
    output mb_we, output [3:0] mb_a, output [31:0] mb_wd, output reg mb_go = 0,
    input mb_full, input [15:0] mb_acks, input [255:0] jregs, input [15:0] adda_frames,
    output reg adda_seat = 0, input [7:0] dac_cell,       // converter frame: seat request (toggle), place of the DAC samples (PLL domain)
    output reg [1:0] adc_cap = 0, input [15:0] adc_spare, // capture instant of the ADC data, frames misread
    output reg mcu_run = 0,
    output reg adc_quiet = 1,            // from a change of the sample rate until "normal operation" is reported: the ADCs give anything then
    output reg pre_ok = 0,               // preamps released: gain relays and 48 V may be driven
    input [1:0] pre_state,               // what the gateware makes of it (top.v): locked until power-off, driven
    // Ethernet reception: sampling phase of port A (1:0) and B (3:2), kept when the processor starts again, and the counters of
    // the port in use (100 MHz domain). The processor sees the phase of the port in use and says which port it sets. 5 * RXPHASE: the 2 bits in both halves.
    output reg [3:0] rxphase = 5 * RXPHASE, input [31:0] rx_check,
    // OUT switch (writes of register 0x0E by the MCU), Device DNA, LED patterns
    input [15:0] mcu_r0e_n, input [7:0] chain_len, input [56:0] dna, input dna_done, output reg [3:0] led = 0,
    // console: the last 256 characters, read back over JTAG
    output reg [15:0] con_count = 0, input con_clk, input [7:0] con_ra, output [7:0] con_rd);

    wire mem_valid, mem_instr, mem_ready;
    wire [31:0] mem_addr, mem_wdata;
    wire [3:0] mem_wstrb;
    reg [31:0] mem_rdata;
    rv32i cpu (.clk(clk), .resetn(resetn), .trap(trap), .mem_valid(mem_valid), .mem_instr(mem_instr),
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
    wire sel_reg = mem_addr[31:16] == 16'h8000;
    wire sel_rx  = mem_addr[31:16] == 16'h8001;
    wire sel_tx  = mem_addr[31:16] == 16'h8002;
    wire sel_aux = mem_addr[31:16] == 16'h8003;
    wire sel_page = mem_addr[31:16] == 16'h8004;
    assign mb_we = wr && sel_aux && !mem_addr[6];
    assign mb_a = mem_addr[5:2];
    assign mb_wd = mem_wdata;
    wire [255:0] jsh = jregs >> {mem_addr[4:2], 5'b0};

    // ---------------------------------------------------------------- program ROM
    // In block RAMs. Their content does not compress in the bitstream, so the program sets the size of the image, which has a limit
    // (boxes/behringer-sd8/docs/flash-memory.md).
    wire [31:0] rom_q; wire [3:0] page_q;
    prog_rom rom (.clk(clk), .a(mem_addr[`SOC_ROM:2]), .q(rom_q), .page(page_q));

    // ---------------------------------------------------------------- RAM (4 lanes of one byte)
    // 8 KB: 4 blocks. LARGE_MEMORY: 16 KB. FEW_BLOCK_RAMS: 12 KB, half of them in LUTs (boxes/shared/xilinx/rtl/cpu_ram.v), the last 1.5 the frame to send.
`ifdef FEW_BLOCK_RAMS
    wire [11:0] ra = mem_addr[13:2];
    wire ram_we = wr && sel_ram && !(ra >= 12'd2688 && tx_busy);
    wire [31:0] ram_q;
    cpu_ram #(.MORE(1), .FRAME(384)) ram (.clk(clk), .we({4{ram_we}} & mem_wstrb), .a(ra), .d(mem_wdata), .q(ram_q), .tx_clk(tx_clk), .ta(tx_ra), .tx_q(tx_q));
`else
    reg [7:0] m0 [0:`SOC_LANE];
    reg [7:0] m1 [0:`SOC_LANE];
    reg [7:0] m2 [0:`SOC_LANE];
    reg [7:0] m3 [0:`SOC_LANE];
    wire [`SOC_RA:0] ra = mem_addr[`SOC_RAM:2];
    reg [31:0] ram_q = 0;
    always @(posedge clk) begin
        if (wr && sel_ram && mem_wstrb[0]) m0[ra] <= mem_wdata[7:0];
        if (wr && sel_ram && mem_wstrb[1]) m1[ra] <= mem_wdata[15:8];
        if (wr && sel_ram && mem_wstrb[2]) m2[ra] <= mem_wdata[23:16];
        if (wr && sel_ram && mem_wstrb[3]) m3[ra] <= mem_wdata[31:24];
        ram_q <= {m3[ra], m2[ra], m1[ra], m0[ra]};
    end
`endif

    // ---------------------------------------------------------------- time
    // ms: milliseconds since the reset. st: sample counter at the frequency `rate`.
    reg [31:0] ms = 0; reg [15:0] msdiv = 0;
    reg [31:0] rate = 48000;
    assign rate_o = rate[17:0];
    wire tick;
    sample_clock #(.CLK_HZ(CLK_HZ)) sc (.clk(clk), .rate(rate[17:0]), .trim(trim), .ctl(clkctl[1:0]),
                                        .tick(tick), .wclk(wclk));
    always @(posedge clk) begin
        if (msdiv == CLK_HZ / 1000 - 1) begin msdiv <= 0; ms <= ms + 1'b1; end
        else msdiv <= msdiv + 1'b1;
        if (tick) st <= st + 1'b1;
    end

    assign tick_o = tick;
`ifdef WIDE_AUDIO
    wire sel_aud = mem_addr[31:16] == 16'h8005;
`else
    wire sel_aud = sel_reg && mem_addr[7];
`endif
    assign aud_we = wr && sel_aud;
    assign aud_re = first && sel_aud && mem_wstrb == 0;
    assign aud_a = mem_addr[`SOC_AT:2];
    assign spare_rd = first && sel_reg && mem_wstrb == 0 && mem_addr[7:2] == 6'd19;
    assign aud_wd = mem_wdata;

    // ---------------------------------------------------------------- Ethernet queues
    assign rx_addr = mem_addr[10:2];
    assign tx_we = wr && sel_tx;
    assign tx_addr = mem_addr[10:2];
    assign tx_data = mem_wdata;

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
    reg [3:0] lk1 = 0, lk2 = 0;
    always @(posedge clk) begin
        lk1 <= link; lk2 <= lk1;
        rx_pop <= 0; tx_send <= 0; mb_go <= 0;
        if (!resetn) pre_ok <= 0;        // the firmware starts again: the mode is not known any more
        if (con_we) begin con[con_count[7:0]] <= mem_wdata[7:0]; con_count <= con_count + 1'b1; end
        if (wr && sel_reg) case (mem_addr[7:2])
            6'd2: begin rate <= mem_wdata; if (mem_wdata != rate) adc_quiet <= 1; end
            6'd4: rx_pop <= 1;
            6'd6: begin tx_send <= 1; tx_len <= mem_wdata[10:0]; tx_stamp <= {mem_wdata[31], mem_wdata[24:16]}; end
            6'd7: mac[31:0] <= mem_wdata;
            6'd8: mac[47:32] <= mem_wdata[15:0];
            6'd9: dbg[31:0] <= mem_wdata;
            6'd10: dbg[63:32] <= mem_wdata;
            6'd11: dbg[95:64] <= mem_wdata;
            6'd12: dbg[127:96] <= mem_wdata;
            6'd16: trim <= mem_wdata[23:0];
            6'd17: clkctl <= mem_wdata[2:0];
            6'd20: mb_go <= mem_wdata[0];
            6'd21: adda_seat <= ~adda_seat;
            6'd22: begin mcu_run <= mem_wdata[0]; if (mem_wdata[0]) adc_quiet <= 0; end
            6'd24: led <= mem_wdata[3:0];
            // PRE_KEY of fw/hal.h, "PRE1". Locked from the configuration of the FPGA on. A full word, so that no stray write releases 48 V.
            6'd28: if (mem_wdata == 32'h50524531) pre_ok <= 1;
            6'd29: if (mem_wdata[2]) rxphase[3:2] <= mem_wdata[1:0]; else rxphase[1:0] <= mem_wdata[1:0];
            6'd31: adc_cap <= mem_wdata[1:0];
            default: ;
        endcase
        case (mem_addr[7:2])
            6'd1: reg_q <= ms;
            6'd2: reg_q <= st;
            6'd3: reg_q <= {10'b0, speed, 3'b0, aes_state, rx_avail, tx_busy, 4'b0, lk2};
            6'd4: reg_q <= {rx_avail, 20'b0, rx_len};
            6'd5: reg_q <= rx_ts;
            6'd6: reg_q <= {31'b0, tx_busy};
            6'd7: reg_q <= mac[31:0];
            6'd8: reg_q <= {16'b0, mac[47:32]};
            6'd13: reg_q <= counters;
            6'd14: reg_q <= mcu_r0e;
            6'd15: reg_q <= rate;
            6'd16: reg_q <= {{8{trim[23]}}, trim};
            6'd17: reg_q <= {29'b0, clkctl};
            6'd18: reg_q <= pll_mon;
            6'd19: reg_q <= spare;
            6'd20: reg_q <= {mb_acks, 15'b0, mb_full};
            6'd21: reg_q <= {8'b0, dac_cell, adda_frames};
            6'd22: reg_q <= {31'b0, mcu_run};
            6'd23: reg_q <= {16'b0, mcu_r0e_n};
            6'd24: reg_q <= {28'b0, led};
            6'd27: reg_q <= {24'b0, chain_len};
            6'd28: reg_q <= {29'b0, pre_state, pre_ok};
            6'd29: reg_q <= {30'b0, lk2[2] ? rxphase[3:2] : rxphase[1:0]};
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
        else if (sel_aux) mem_rdata = jsh[31:0];
        else if (sel_page) mem_rdata = {page_q, 28'b0};
        else mem_rdata = reg_q;
    end
endmodule
