// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// The audio packets of one port: which flow, of what time, how many samples, and what of the last one is still to be copied into the output rings.
// One of these for each port, both the same but for what SECOND says; audio_rx.v has the memory for the samples, the copy, and the rules
// between the two ports.
//
// A packet is ours if it is UDP to our address and port 14336 + flow, or to port 4321 of the multicast group of a flow, and its
// first byte is 0x02. Its samples wait in the packet memory until the CRC of the frame has been checked. Nobody needs to know how many samples a packet
// has: 64 dates at most are used.
//
// Time: the packet says the second and the sample in it of its first sample. Its second is compared with the one that net_time.v has: the
// same, one more or one less, and its sample number is the start of our second, plus or minus a second, plus that sample. No
// multiplication, so any rate will do. Every other second is another time (its sender follows another clock), and so is a first sample
// more than 255 ago or 16 ahead.
//
// The packet, bytes counted as in rx_filter.v:
//
//   42      02
//   43..46  second of the network clock, high byte first
//   47..50  sample in that second, of the first sample in the packet
//   51..    samples, 24 bits each, high byte first: first all channels of the first date, then all channels of the second one, ...
//           ch1 d0 | ch2 d0 | ... | chN d0 | ch1 d1 | ch2 d1 | ...
//
// N, the channels in a packet, is not in it: the flow was asked for with N, so `flows` knows. The dates in it follow from the UDP length.
//
// The way through the file: 1. collect the samples and find the flow, 2. work out the date of the first sample in ours, 3. at the end of the frame decide,
// 4. keep what the copy needs of this packet and of the next one. 2 runs all the time, so its result is simply there when the frame ends.
//
// Another FPGA:
//  - Plain logic but for three small LUT RAMs that are read without a clock (`flows`, `seen`, `senders`).
//  - One network only: leave the second one of these out in audio_rx.v.
//  - More flows: `flows`, `seen`, `senders`, `sn`, and the 3 bits of the port.
//  - More channels in a packet than 8: `slots` has 4 bits, the slot in `outs` (audio_rx.v) 3.
module packet_in #(parameter SECOND = 0)(        // 1: port B. Its groups may be 239.254.x.y, it notes the address of the sender, and it can lose a packet
    input clk,
    input start, input stb, input [11:0] at, input [7:0] b, input f_end, input f_ok, input [11:0] f_len,   // eth_rx.v
    input us, input group, input udp, input [15:0] port,                                                   // rx_filter.v
    input on,                            // at 0 nothing is taken, and a copy under way stops
    // Our time, of one sample (audio_rx.v): the current second, the last bits of its first sample number, that number - now, the latency
    input [31:0] our_sec, input [9:0] our_first, input [31:0] back, input [7:0] lat, input [17:0] rate,
    // settings, written at 16 MHz: hal.h, aud_rx_flow()
    input c16, input flow_we, input [26:0] wd,
    input [2:0] look, output [41:0] looked,      // of one flow: {samples in the last packet, port of its sender, packets}
    output [31:0] looked_ip,                     // SECOND: IPv4 address of that sender, first byte in the low bits
    // Step 1: a sample, for one cycle; it and its rank stand still until the next one, 24 cycles later at the earliest
    output reg sw = 0, output reg [8:0] swa = 0, output reg [23:0] swd = 0,
    output any, output long,             // of this port something, or something past 256 samples, comes in or is still to be copied
    output reg waits = 0,                // a whole packet waits for the copy of the one before it
    input spoil, output reg lost = 0,    // the packet that comes in loses its place in the memory; has lost it: it is not used
    input drop,                          // so has what is still to be copied
    // Step 4: the packet that is copied. `run`: there is a date that the copy has not begun yet; its first sample is `base`
    output reg run = 0, output reg [2:0] flow = 0, output reg [3:0] slots = 0, output reg [9:0] nw = 0,
    output reg [9:0] base = 0, output reg [9:0] d = 0, output reg [5:0] k = 0,
    input step, input more, input [9:0] base1, input [9:0] d1, input [5:0] k1,           // that date has begun: the one behind it, if there is one
    // toggles, one per packet: used; at least partly too late, or of another time, or `spoil` or `drop`; damaged
    output reg kept = 0, output reg late = 0, output reg bad = 0,
    output reg [7:0] spare = 0,          // of the packet used last: samples until its first one is played, 0 to 254
    // For flow_delay.v: a toggle for each packet used or of another time (`strange`), and what is known of it. It stands still until the next one is under way.
    output reg told = 0, output reg strange = 0, output [2:0] told_flow, output [9:0] told_date, output reg [7:0] delay = 0);

    (* ram_style = "distributed" *) reg [21:0] flows [0:7];      // of each flow {group 239.254, multicast, slots, end of the group address}
    (* ram_style = "distributed" *) reg [41:0] seen [0:7];
`ifdef SIM
    integer i;
    initial for (i = 0; i < 8; i = i + 1) begin flows[i] = 0; seen[i] = 0; end
`endif
    always @(posedge c16) if (flow_we) flows[wd[26:24]] <= {SECOND && wd[21], wd[20:0]};

    // Step 1 of 4.
    // ---------------------------------------------------------------- the packet as it comes
    reg [15:0] from = 0, gr = 0; reg g239 = 0, g254 = 0; // port of the sender; end of the group address, its start right: 239.255, 239.254
    reg [31:0] sec = 0, smp = 0;         // its time
    reg [16:0] stop = 0;                 // rank of the first byte after the samples, as UDP has it
    reg [9:0] n = 0;                     // samples stored
    reg [1:0] three = 0; reg [15:0] w = 0;
    // Which flow: looked for from byte 42 on, long before the samples.
    reg [3:0] sn = 4'd8; reg [2:0] fi = 0; reg fv = 0; reg [21:0] fq = 0;
    reg uni = 0, mul = 0;
    reg known = 0; reg [2:0] rflow = 0; reg [3:0] rslots = 0;
    always @(posedge clk) begin
        sw <= 0;
        if (stb) case (at)
            12'd30: begin g239 <= b == 8'd239; g254 <= b == 8'd239; end
            12'd31: begin if (b != 8'd255) g239 <= 0; if (b != 8'd254) g254 <= 0; end
            12'd32, 12'd33: gr <= {gr[7:0], b};
            12'd34, 12'd35: from <= {from[7:0], b};
            12'd38, 12'd39: stop <= {1'b0, stop[7:0], b};
            12'd40: stop <= stop + 17'd34;
            12'd42: if (udp && b == 8'h02 && on) sn <= 0;
            12'd43, 12'd44, 12'd45, 12'd46: sec <= {sec[23:0], b};
            12'd47, 12'd48, 12'd49, 12'd50: smp <= {smp[23:0], b};
            default: ;
        endcase
        if (!sn[3]) sn <= sn + 1'b1;
        fv <= !sn[3]; fi <= sn[2:0]; fq <= flows[sn[2:0]];
        uni <= us && port[15:3] == 13'd1792; mul <= group && port == 16'd4321;
        if (fv && fq[19:16] != 0 && (fq[20] ? mul && (fq[21] ? g254 : g239) && gr == fq[15:0] : uni && port[2:0] == fi)) begin
            known <= 1; rflow <= fi; rslots <= fq[19:16];
        end

        if (stb && at >= 12'd51 && {5'd0, at} < stop && known && !n[9]) begin
            w <= {w[7:0], b};
            if (three == 2'd2) begin three <= 0; sw <= 1; swa <= n[8:0]; swd <= {w, b}; n <= n + 1'b1; end
            else three <= three + 1'b1;
        end
        if (start) begin known <= 0; n <= 0; three <= 0; end
    end

    // Step 2 of 4. In words: seconds apart = its second - ours; that may be -1, 0 or 1, since both are near a change of second at times. Then
    //   date of its first sample = first sample of OUR second + (-1, 0 or 1) x rate + its sample number,
    //   age = that date - now: negative is the normal case, the sample was taken a moment ago.
    // Everything is modulo 2^32, so the wrap of the sample numbers needs no thought.
    // ---------------------------------------------------------------- its time against ours
    // Worked out anew in every cycle, in steps that all carry the same sample of ours. The last byte of the time comes 56 cycles or more
    // before the end of the frame.
    reg [31:0] ds = 0, sum = 0;                         // seconds between; first sample of the packet - now, before the seconds
    reg [9:0] low = 0, low1 = 0;                         // start of our second + sample
    reg same = 0, after = 0, before = 0, near = 0, near1 = 0;
    wire [31:0] shift = after ? {14'd0, rate} : before ? ~{14'd0, rate} : 32'd0;    // a second, `before` completes the negative one
    reg [31:0] age = 0, age255 = 0;      // first sample - now; the same + 255
    reg [9:0] date = 0;                  // number of the first sample
    reg in_time = 0; reg [9:0] rel = 0;  // first sample - sample played now
    reg [7:0] ago = 0;                   // now - first sample, 0 for one that is ahead of us; right if in_time
    always @(posedge clk) begin
        ds <= sec - our_sec; low <= our_first + smp[9:0];
        same <= ds == 0; after <= ds == 32'd1; before <= &ds; sum <= back + smp; low1 <= low;
        near <= same | after | before; age <= sum + shift + before; date <= low1 + shift[9:0] + before;
        near1 <= near; age255 <= age + 32'd255;
        in_time <= near1 && age255[31:9] == 0 && (!age255[8] || age255[7:4] == 0);
        rel <= age[9:0] + {2'b00, lat}; ago <= age255[8] ? 8'd0 : ~age255[7:0];
    end

    // Step 3 of 4. `late` counts packets of which at least the first sample came too late to be played, or that follow another clock.
    // ---------------------------------------------------------------- its end: is it good, and of our time?
    reg e1 = 0, whole = 0, past = 0;     // past: it has more than 256 samples
    // What the copy needs of it, until the copy before is over and the next packet has come in
    reg wpast = 0; reg [2:0] wflow = 0; reg [3:0] wslots = 0; reg [9:0] wnw = 0, wdate = 0;
    reg cpast = 0;                       // the same of the packet that is copied
    wire load = waits && !run;
    wire good = e1 && f_ok && whole && n != 0;           // f_ok stays until the next end
    wire old = good && (!in_time || rel[9] || rel == 0 || lost || spoil);
    assign looked = seen[look];
    assign told_flow = rflow, told_date = wdate;
    always @(posedge clk) begin
        if (start) lost <= 0; else if (spoil) lost <= 1;
        if (sw && swa[8]) past <= 1;
        if (start || e1 || !on) past <= 0;
        e1 <= f_end && known && on; whole <= {5'd0, f_len} >= stop + 17'd4;
        if (e1 && !f_ok) bad <= ~bad;
        if (load) waits <= 0;
        if (good && (!in_time || (!lost && !spoil))) begin told <= ~told; strange <= !in_time; delay <= ago; end
        if (good && in_time && !lost && !spoil) begin
            kept <= ~kept; waits <= 1;
            spare <= rel[9] ? 8'd0 : rel[8] || rel[7:0] == 8'hFF ? 8'd254 : rel[7:0];
            seen[rflow] <= {n, from, seen[rflow][15:0] + 16'd1};
            wflow <= rflow; wslots <= rslots; wnw <= n; wdate <= date; wpast <= past;
        end

    // Step 4 of 4.
    // ---------------------------------------------------------------- what is still to be copied
        if (load) begin
            run <= 1; flow <= wflow; slots <= wslots; nw <= wnw; d <= wdate; cpast <= wpast;
            base <= 0; k <= 6'd63;
        end
        if (step) begin run <= run && more; base <= base1; d <= d1; k <= k1; end
        if (drop || !on) begin waits <= 0; run <= 0; end
    end
    // A frame of which no sample has come yet has nothing in the memory: `n`, not `known`.
    reg coming = 0;
    always @(posedge clk) if (sw) coming <= 1; else if (start || e1 || !on) coming <= 0;
    assign any = coming || waits || run;
    assign long = past || (waits && wpast) || (run && cpast);

    generate if (SECOND) begin : second
        (* ram_style = "distributed" *) reg [31:0] senders [0:7];
`ifdef SIM
        integer j; initial for (j = 0; j < 8; j = j + 1) senders[j] = 0;
`endif
        reg [31:0] ip = 0;
        always @(posedge clk) begin
            if (stb && at >= 26 && at < 30) ip <= {b, ip[31:8]};
            if (good && in_time && !lost && !spoil) senders[rflow] <= ip;
        end
        assign looked_ip = senders[look];
        // A loss may come in the middle of a packet, right beside the end of another one, and the toggle is counted at 16 MHz: 0.3 us between two changes.
        // What comes closer is counted once.
        reg owed = 0; reg [4:0] calm = 0;
        wire tell = owed && &calm;
        always @(posedge clk) begin
            owed <= old || (drop && (waits || run)) || (owed && !tell);
            calm <= tell ? 5'd0 : calm + !(&calm);
            if (tell) late <= ~late;
        end
    end else begin : first
        assign looked_ip = 32'd0;
        always @(posedge clk) if (old) late <= ~late;
    end endgenerate
endmodule
