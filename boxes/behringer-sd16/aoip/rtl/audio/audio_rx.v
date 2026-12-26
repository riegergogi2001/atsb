// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Audio packets from both networks, into the output rings. In place of the receive half of ../../base/sd16/rtl/audio/audio.v.
//
// Each port has its receiver (packet_in.v), which says when it has a good packet and of what date. Here each output that plays from the flow of
// that packet takes its slot out of it. So several outputs may play the same slot. The settings of the outputs are there once: flow f of port A
// and flow f of port B are the same audio, sent twice.
//
// THE TWO COPIES MEET IN THE OUTPUT RINGS, and nobody compares or counts them. The place of a sample follows from its date alone: whichever copy comes first
// fills it, the other writes the same once more, or finds that it has been played and is dropped. So nothing has to be decided when a cable goes,
// and nothing is heard of it, as long as each network alone is in time.
//
// What is still to be played is judged for each sample when it is written, not for the packet when it ends: meanwhile the outputs may have
// gone on, or jumped to another latency. The date that they play is known here 0.1 us after it changes, a write follows its check within
// 0.05 us, and the first place is read 8 us after the change. So no place is ever written while it is read or emptied (output_ring.v).
// Never one that is 256 or more ahead of the output: its place is still taken.
//
// The copy goes date by date, all 12 outputs for one date before the next one, a cycle each: 7.7 us for 64 dates. Before each date it looks who has one:
// PORT A FIRST, ALWAYS. So for A it is as if there were no B, but for one date of B that may be under way when a packet of A ends, 0.12 us.
//
// For port A nothing is ever overwritten: the next packet begins to overwrite the memory 5.9 us after the end of this one, but no faster than a date
// in 0.24 us, and the copy, a date in 0.12 us, stays ahead of it. The shortest frame that can follow ends after 6.7 us: it waits, with what the
// copy will need of it kept apart. One place is enough: what is so short has a few samples only, and its own copy is over long
// before the packet after it ends.
//
// Port B gives way, and never leaves a wrong sample behind. It has the places from 256 on and loses
//  - what it still has to copy, when its next packet would write over it (`hit`): possible only with more than 48 dates in a packet and A busy;
//  - all it has, when a packet of A goes past 256 samples (`kill`), and every packet that comes while A still has such a one;
//  - a packet of its own with more than 256 samples, which goes on at the places of A, when A has anything there or something comes for it. So B alone has all of the
//    memory from the instant on at which A falls silent, and gives it back with the first sample of A. The link of A is not asked: a network switch may let
//    nothing through for seconds after the cable is in again, and B must go on meanwhile.
// A sample goes into the memory 17 cycles after its check here (packet_memory.v): the date that is being copied is over by then, and no other of B has begun.
//
// Another FPGA:
//  - Plain logic but for `outs`, a small LUT RAM that is read without a clock, and the block RAM in packet_memory.v.
//  - It counts on `clk` = 100 MHz with 100 Mbit/s: 24 cycles from sample to sample on the wire, so 24 x N for a date; 12 for the copy of a date, one per
//    output. The copy of A is always faster than its next packet, even at N = 1: all that is said above about the memory and the one place that waits rests on it.
//    With more than 20 outputs, or another clock, that is no longer sure. Then give the memory a second half and change over with each packet (one block RAM more), and
//    work the times out again.
//  - Up to 16 outputs: OUTPUTS, with OWN. A date takes 16 cycles then, 0.16 us, still less than the 0.24 us of the next packet at N = 1, and 64 dates 10.3 us. Of the shortest frames that may
//    follow each other the second one waits and the third ends after 13.4 us. With OWN nothing of A lies in the way of B, so B loses only what its own next packet writes over (`hit`).
//    More than 16: widen `o`, `outs`, `wa` and `we`.
//  - More channels in a packet than 8: the slot in `outs` has 3 bits. The memory holds 512 samples: 8 channels of 64 dates.
//  - `now`, `our_sec`, `our_first` and `lat` come from the slower clock without any synchroniser: only the toggle `now_t` has one, and they stand still for
//    a whole sample after it. That is safe as long as a sample is much longer than 3 cycles of `clk`. Tell the timing tool that these paths are no real ones.
//  - One network only: leave the second packet_in, `kill`, `hit` and `spoil` out; `pick_b` is then 0.
module audio_rx #(
    parameter OUTPUTS = 12,              // 16 at most
    parameter OWN = 0)(                  // a packet memory for each port: needed with more than 12 outputs
    input clk,
    // Bit 0, or the lower part of each vector, is port A, the other port B
    input [1:0] start, input [1:0] stb, input [23:0] at, input [15:0] b, input [1:0] f_end, input [1:0] f_ok, input [23:0] f_len,   // eth_rx.v
    input [1:0] us, input [1:0] group, input [1:0] udp, input [31:0] port,                                 // rx_filter.v
    input on,                            // at 0 nothing is taken, and a copy under way stops
    input [31:0] now, input now_t,       // sample number of the network, and a toggle at each change (16 MHz)
    input [31:0] our_sec, input [31:0] our_first, input [17:0] rate,    // net_time.v: the current second and its first sample number
    input [7:0] lat,                     // the outputs play the sample `now` - `lat`; it changes with `now` only
    // settings, written at 16 MHz: hal.h, aud_output() and, for each port, aud_rx_flow()
    input c16, input out_we, input [1:0] flow_we, input [26:0] wd,
    input [2:0] look, output [83:0] looked,      // of one flow, for each port: {samples in the last packet, port of its sender, packets}
    output [31:0] looked_ip,             // IPv4 address of its sender on port B
    // output rings, bit 0 of `we` outputs 1 to 8, bit 1 outputs 9 to 12: {output, date[7:0]} <= {1, date[9:8], sample}
    output reg [1:0] we = 0, output reg [10:0] wa = 0, output reg [26:0] wq = 0,
    output [1:0] kept, output [1:0] late, output [1:0] bad, output [15:0] spare,         // packet_in.v
    input take, output [23:0] taken,     // of the flow `look`, for one cycle of c16: {largest delay, late packets}, which begin anew (flow_delay.v)
    output reg early = 0);               // toggle, one per packet of either port whose end came more than 255 samples before its time and was dropped

    (* ram_style = "distributed" *) reg [6:0] outs [0:15];       // of each output {on, flow, slot}
`ifdef SIM
    integer i; initial for (i = 0; i < 16; i = i + 1) outs[i] = 0;
`endif
    always @(posedge c16) if (out_we) outs[wd[11:8]] <= {wd[7:4], wd[2:0]};

    // ---------------------------------------------------------------- our time, of one sample
    reg [2:0] nt = 0;
    reg [31:0] nowc = 0, secc = 0, firstc = 0, back = 0; reg [7:0] latc = 0;
    reg [9:0] play = 0;                  // the date played now
    always @(posedge clk) begin
        nt <= {nt[1:0], now_t};
        if (nt[2] != nt[1]) begin nowc <= now; secc <= our_sec; firstc <= our_first; latc <= lat; end     // these stand still at that moment
        play <= nowc[9:0] - {2'b00, latc};
        back <= firstc - nowc;
    end

    // ---------------------------------------------------------------- the two receivers
    wire [1:0] sw, any, long, waits, lost, run, step; wire [17:0] swa; wire [47:0] swd;
    wire [5:0] flow; wire [7:0] slots; wire [19:0] nw, base, d; wire [11:0] k; wire [63:0] ips;
    reg spoil = 0, drop = 0;             // of port B
    reg more = 0; reg [9:0] base1 = 0, d1 = 0; reg [5:0] k1 = 0;
    wire [1:0] told, strange; wire [5:0] told_flow; wire [19:0] told_date; wire [15:0] delay;
    genvar p;
    generate for (p = 0; p < 2; p = p + 1) begin : in
        packet_in #(.SECOND(p)) pk (.clk(clk), .start(start[p]), .stb(stb[p]), .at(at[12*p +: 12]), .b(b[8*p +: 8]), .f_end(f_end[p]), .f_ok(f_ok[p]),
            .f_len(f_len[12*p +: 12]), .us(us[p]), .group(group[p]), .udp(udp[p]), .port(port[16*p +: 16]), .on(on),
            .our_sec(secc), .our_first(firstc[9:0]), .back(back), .lat(latc), .rate(rate), .c16(c16), .flow_we(flow_we[p]), .wd(wd),
            .look(look), .looked(looked[42*p +: 42]), .looked_ip(ips[32*p +: 32]), .sw(sw[p]), .swa(swa[9*p +: 9]), .swd(swd[24*p +: 24]),
            .any(any[p]), .long(long[p]), .waits(waits[p]), .spoil(p == 1 && spoil), .lost(lost[p]), .drop(p == 1 && drop),
            .run(run[p]), .flow(flow[3*p +: 3]), .slots(slots[4*p +: 4]), .nw(nw[10*p +: 10]), .base(base[10*p +: 10]), .d(d[10*p +: 10]), .k(k[6*p +: 6]),
            .step(step[p]), .more(more), .base1(base1), .d1(d1), .k1(k1),
            .kept(kept[p]), .late(late[p]), .bad(bad[p]), .spare(spare[8*p +: 8]),
            .told(told[p]), .strange(strange[p]), .told_flow(told_flow[3*p +: 3]), .told_date(told_date[10*p +: 10]), .delay(delay[8*p +: 8]));
    end endgenerate
    flow_delay fd (.c16(c16), .told(told), .strange(strange), .tardy({spare[15:8] == 0, spare[7:0] == 0}), .flow(told_flow), .date(told_date), .delay(delay),
        .take(take), .take_flow(look), .taken(taken));
    assign looked_ip = ips[63:32];

    // ---------------------------------------------------------------- the copy
    // A date at a time: whose, the 12 outputs, and meanwhile what the one behind it is.
    reg act = 0, who = 0;                // a date is copied; port B's
    reg [3:0] o = 0;                     // output
    reg [2:0] cflow = 0; reg [3:0] cslots = 0; reg [9:0] cnw = 0, cbase = 0, cd = 0; reg [5:0] ck = 0; reg cpast = 0;
    reg far = 0;                         // the date is 256 to 511 samples ahead: a late one is 768 or more
    wire [9:0] ahead = cd - play;
    localparam [3:0] LAST = OUTPUTS - 1;
    wire free = !act || o == LAST;
    wire pick_b = !run[0];
    assign step = {act && who, act && !who} & {2{o == 4'd3}};
    always @(posedge clk) begin
        o <= free ? 4'd0 : o + 1'b1;
        if (free) begin
            act <= on && run != 0; who <= pick_b;
            {cflow, cslots, cnw, cbase, cd, ck} <= pick_b ? {flow[5:3], slots[7:4], nw[19:10], base[19:10], d[19:10], k[11:6]}
                                                          : {flow[2:0], slots[3:0], nw[9:0], base[9:0], d[9:0], k[5:0]};
            cpast <= long[pick_b];
        end
        // The dates of a packet rise, so its last one says whether any was too far ahead. A date takes 12 cycles: 0.12 us between two changes at least.
        far <= ahead[9:8] == 2'd1;
        if (act && o == 4'd4 && !more && far) early <= ~early;
        base1 <= cbase + {6'd0, cslots}; d1 <= cd + 1'b1; k1 <= ck - 1'b1; more <= base1 < cnw && ck != 0;       // right from step 3 on
    end

    // It is a pipeline of 4 stages, one output a cycle. For each output: does it play from this flow, and which slot? Then its sample is number base + slot.
    // One cycle later each: the setting of the output, the place of its sample, the sample
    reg r1 = 0, w1 = 0, w2 = 0; reg [2:0] f1 = 0; reg [3:0] s1 = 0; reg [9:0] n1 = 0, n2 = 0;
    reg [6:0] m = 0; reg [3:0] o1 = 0, o2 = 0, o3 = 0; reg [9:0] b1 = 0, date1 = 0, date2 = 0, date3 = 0, idx = 0;
    reg due = 0, mine = 0, v3 = 0; wire [23:0] sbq;
    always @(posedge clk) begin
        // 1 to 255 samples ahead of the one being played. The rest is too late, or its place in the ring is still taken.
        r1 <= act; m <= outs[o]; o1 <= o; b1 <= cbase; date1 <= cd; due <= ahead[9:8] == 0 && ahead[7:0] != 0; w1 <= who; f1 <= cflow; s1 <= cslots; n1 <= cnw;
        mine <= r1 && due && m[6] && m[5:3] == f1 && {1'b0, m[2:0]} < s1; idx <= b1 + {7'd0, m[2:0]}; o2 <= o1; date2 <= date1; w2 <= w1; n2 <= n1;
        v3 <= mine && idx < n2; o3 <= o2; date3 <= date2;
        we <= v3 && on ? (o3[3] ? 2'b10 : 2'b01) : 2'b00; wa <= {o3[2:0], date3[7:0]}; wq <= {1'b1, date3[9:8], sbq};
    end

    // ---------------------------------------------------------------- who may write where
    wire a_any = any[0] || (act && !who), a_long = long[0] || (act && !who && cpast);
    wire a_new = sw[0], b_new = sw[1], b_past = swa[17];         // b_past: rank 256 or more
    // A writes where B may be: past 256, or anywhere while B has more than 256.
    wire kill = !OWN && a_new && (swa[8] || long[1]);
    // B writes over what of its own is not copied yet. The date under way is over before the sample is written.
    wire hit = b_new && (waits[1] || (run[1] && {1'b0, swa[17:9]} >= base[19:10]));
    always @(posedge clk) begin
        drop <= kill || hit;
        spoil <= kill || (!OWN && b_new && (a_long || (b_past && (a_any || a_new))));
    end
    // The date under way when `hit` comes, and one that begins before `drop` has arrived, take OUTPUTS cycles and 5 more: a sample is written behind that.
    packet_memory #(.WAIT(OWN ? 22 : 17), .OWN(OWN)) sb (.clk(clk), .a_new(a_new), .a_n(swa[8:0]), .a_d(swd[23:0]), .b_new(b_new), .b_n(swa[17:9]), .b_d(swd[47:24]), .b_not(lost[1]),
        .port(w2), .rn(idx[8:0]), .q(sbq));
endmodule
