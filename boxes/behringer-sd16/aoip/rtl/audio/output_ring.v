// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// What a group of outputs is going to play: written by the receiver at 100 MHz, read and emptied by the sequence of a sample at 16 MHz.
// One word a sample, 27 bits: 1 = filled, bits 9:8 of its date, the sample.
//
// A block RAM gives garbage when one port reads a word in the instant when the other writes it, and keeps garbage when both write. Unlike
// input_ring.v nothing here reads twice: audio_rx.v never writes a place that is about to be read or emptied. The simulation behaves as the
// data sheet has it and counts such accesses, so that a bench can ask for none.
//
// It is the jitter buffer: a sample waits here from its arrival to the moment when it is played, AUD_LATENCY samples after it was taken.
//
// Another FPGA:
//  - A TRUE dual port memory of 27 bits: `clk` writes, `c16` reads and empties. On port `c16` the word that was there BEFORE the write must come out ("read first", in other data
//    sheets "read before write"): a sample is read and its place emptied in one access. Check that the synthesis keeps that, and that the block RAM of the other
//    chip can do it at this width (Lattice ECP5: up to 18 bits with two full ports, so two block RAMs side by side).
//  - Or do without the emptying: keep more bits of the date beside the sample and compare them, so that an old sample is known by its date. Then one write and one read port are
//    enough. With n bits beside it an old sample is taken for a new one after 2^n rounds of the ring, so the ring must then be emptied when a stream ends or the time jumps.
//  - 256 dates are 5.3 ms at 48 kHz and 2.7 at 96: that is the most that a latency can be. With more block RAM make it 512 for 5 ms at 96 kHz. The 8 bits of the place are also
//    in audio.v (`play[7:0]`, `wiped`) and in audio_rx.v (`due`, `wa`).
module output_ring #(parameter AW = 11) (
    input clk, input we, input [AW-1:0] wa, input [26:0] wd,
    input c16, input rd, input clr, input [AW-1:0] a,    // the word at `a` is wanted; it is emptied
    output reg [26:0] q = 0);

    reg [26:0] mem [0:(1 << AW) - 1];
    always @(posedge clk) if (we) mem[wa] <= wd;
    always @(posedge c16) if (rd | clr) begin if (clr) mem[a] <= 27'd0; q <= mem[a]; end
`ifdef SIM
    integer i; initial for (i = 0; i < 1 << AW; i = i + 1) mem[i] = 0;
    realtime tw = -100, tr = -100; reg [AW-1:0] w = 0, r = 0; reg emptied = 0; integer hits = 0;     // last access of each side
    always @(posedge clk) if (we) begin
        tw = $realtime; w = wa;
        if ($realtime - tr < 5.0 && r == wa) spoil(emptied);
    end
    always @(posedge c16) if (rd | clr) begin
        tr = $realtime; r = a; emptied = clr;
        if ($realtime - tw < 5.0 && w == a) spoil(clr);
    end
    task spoil(input both); begin
        hits = hits + 1; #1 q = $random; if (both) mem[r] = $random;
    end endtask
`endif
endmodule
