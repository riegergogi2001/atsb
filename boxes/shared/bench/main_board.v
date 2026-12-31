// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// What the boards of SD8, SD16 (revision B) and DL8 have in common in the benches of the whole box, as main_board.lpf.txt has their common balls: included by sd_rev_b_lines.v and dl8_lines.v,
// which have the instance `dut` with its converter lines and the wires `bit_clocks`, `frames`, `preamp_latch` and `preamp_off`.
//
// Gain and 48 V are tested through the balls: the shift registers of the bench take clock and data of the converters' control port and are latched by the rise of `preamp_latch`. Every test that
// needs more than 48 kHz stays with `top` alone, without a BOARD_FILE (../lattice/Makefile): which ball is a master clock is not known.
//
// Watched all the time, from the first ps on: gain and 48 V off at the balls until a word has been latched, and the latch low only around a word of exactly CHAIN bits. The copies of a clock agree at every edge. And no rate above 48 kHz.
`include "board_wrong.v"
    integer word_bits = 0, words = 0; reg latch_pulse = 0;
    initial #0.001 if ({preamp_off, preamp_latch} !== 2'b11) board_wrong("preamp_off or preamp_latch is not high at the start");
    always @(negedge preamp_off) if ($time > 0 && words == 0) board_wrong("gain and 48 V let on before a word was latched");
    always @(negedge preamp_latch) word_bits = 0;
    always @(posedge ada_sclk) if (!preamp_latch) word_bits = word_bits + 1;
    always @(posedge preamp_latch) if ($time > 0) begin
        if (word_bits != `CHAIN) board_wrong("the latch rises behind a word of another length");
        words = words + 1; latch_pulse = 1; #100 latch_pulse = 0;
    end
    always @(bit_clocks) #0.1 if (bit_clocks !== {BIT_CLOCKS{bit_clocks[0]}}) board_wrong("the copies of the bit clock differ");
    always @(frames) #0.1 if (frames !== {FRAMES{frames[0]}}) board_wrong("the copies of the frame clock differ");
    // The balls have the bit clock of `top`. Its master clock has the same 256 x Fs up to 48 kHz, a quarter of a period earlier, and half of that in double speed.
    always @(dut.unit.clkctl[2]) if (dut.unit.clkctl[2] === 1'b1) board_wrong("double speed, for which no ball has a master clock");

    // The converters: any two balls would do.
    assign bclk = bit_clocks[0], mclk = bit_clocks[BIT_CLOCKS - 1], fsync = frames[FRAMES - 1];
    assign ada_slat = latch_pulse, ada_soen_n = preamp_off;
`ifndef AES_PINS_OFF                     // no balls for them either, and none in the image; a bench that has them listens inside
    assign aes_w = {dut.unit.aes_a_p, dut.unit.aes_a_n, dut.unit.aes_b_p, dut.unit.aes_b_n};
`endif
    // The board has no lines for a simulation: clocks and JTAG go to those of `top`.
    assign dut.unit.sim_clk100 = clk100, dut.unit.sim_clk16 = clk16, dut.unit.sim_drck = drck, dut.unit.sim_shift = shift;
    assign tdo = dut.unit.sim_tdo, dbg = dut.unit.sim_dbg;
    defparam dut.unit.RSTW = 6, dut.unit.GATE = 160000, dut.unit.DAC_IDLEW = 12;
