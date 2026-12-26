// Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
// SD16 port: Rieger Gergő
// Audio path, entirely in hardware: the processor only sets it up. Registers and packet format: docs/interfaces.md, fw/hal.h.
//
//   converters -> level.v -> input_ring.v -> audio_tx.v -> network
//   both networks -> audio_rx.v -> output rings -> level.v -> converters, and digital outputs 9 to 12
//
// In place of ../../base/sd16/rtl/audio/audio.v, from which the sequence of a sample and the use of level.v and meter.v are. The network
// side of both directions has files of its own here, no float numbers exist, and the settings of 8 flows each way are in RAM.
//
// Output rings: 12 outputs x 256 dates (block RAM, 27 bits: the sample, bits 9:8 of its date, 1 = filled). The place says the date
// modulo 256, the two bits that it is the right lap. A place is emptied once played. What never came or came too late is
// replaced by the previous output fading to zero, and what comes after it fades in (level.v). Outputs 1 to 8 and 9 to 12 have a
// ring each: XST makes 3 + 2 block RAMs of the two, and 7 of one with 3,072 words.
//
// Switch (AUD_CTL). Closing it silences the outputs at once, by the same fade, whatever the rings hold. Before it opens again
// they are emptied, 0.24 ms at 48 kHz and 1.5 ms at 96: nothing from before the lock, or from before a jump of the time, is ever
// heard. The first packet leaves once the input ring holds 16 samples with their new numbers. The digital outputs have no other mute
// than this one and the level: the converters are muted by the original controller too.
//
// Nothing here knows the sample rate but net_time.v. A sample lasts 166 cycles at 96 kHz, and its sequence takes 152.
//
// Written for XST (Spartan-3A): no write with a variable index into a vector, memories after the block RAM templates.
//
// Another FPGA, or another box:
//  - This file has no part of a maker. What it needs from outside: `tick` once a sample with the sample counter `st`, the inputs in `adc` standing still while `busy`,
//    a place that takes `dac` at each tick, the bytes of eth_rx.v, and a processor or a bus that writes the registers.
//  - Two clocks: `c16`, the slow one, does everything per sample; `clk`, 100 MHz, everything per byte. They may be unrelated.
//  - The sequence of a sample is the budget of the slow clock: 8 cycles for each input, 1 for each output, 1 more to empty its place, and a few to rest: 152 for
//    16 and 12, of the 166 that a sample lasts at 96 kHz with 16 MHz. 32 inputs and 28 outputs need 312: at 48 kHz that just fits into 333, at 96 kHz the
//    slow clock must have 32 MHz or more. The numbers are in `ph` and the ranges p_in, p_out and p_clr.
//  - The three modules around the memories (input_ring.v, output_ring.v) are where a move to another FPGA really has to be thought about. Read their notes first.
module audio (
    input c16,                           // 16 MHz
    input tick, input [31:0] st,         // one sample; local counter
    input [17:0] rate,                   // samples in a second; changes only while the switch is closed
    input reg_we, input reg_re, input [4:0] reg_a, input [31:0] reg_wd, output reg [31:0] reg_rd = 0,
    input [383:0] adc, output reg [191:0] dac = 0,       // converters: 24 signed bits a channel; outputs given at each tick
    output reg [95:0] aes = 0, output reg [1:0] aes_rate = 2'd1,         // outputs 9 to 12, the same way; what they say of the rate (aes3_tx.v)
    output busy,                         // the inputs are being read: adc must not change
    input trims,                         // preamps released: the inputs follow their digital trim
    input link_b,                        // port B has a link
    // network, 100 MHz: eth_rx.v, rx_filter.v, bit 0 or the lower part port A, the other port B; transmitter of the processor and RMII outputs
    input clk,
    input [1:0] rx_start, input [1:0] rx_stb, input [23:0] rx_at, input [15:0] rx_b, input [1:0] rx_end, input [1:0] rx_ok, input [23:0] rx_len,
    input [1:0] rx_us, input [1:0] rx_group, input [1:0] rx_udp, input [31:0] rx_port,
    input tx_en, input txq_idle, output tx_hold, output txen, output [1:0] txd, output txen_b, output [1:0] txd_b);

    // ---------------------------------------------------------------- registers
    localparam CTL = 5'd0, OFF = 5'd1, LATENCY = 5'd2, SEC_POS = 5'd3, SEC = 5'd4, LOOK = 5'd5, OUTPUT = 5'd6, RX_FLOW = 5'd7,
               TX_FLOW = 5'd8, TX_SLOT = 5'd9, TX_HEAD = 5'd10, RX_FLOW_B = 5'd11, TX_HEAD_B = 5'd12, LEVEL = 5'd27, AES_RATE = 5'd28, PEAK_SEL = 5'd29;
    reg [1:0] ctl = 0;                   // {send, receive}
    reg send_b = 0;                      // what is sent leaves on port B too. Beside `ctl`: nothing begins anew when it changes
    reg [31:0] off = 0; reg [7:0] lat = 8'd96; reg [4:0] look = 0; reg looks = 0; reg peak9 = 0;      // look: {delay, port B, flow}
    always @(posedge c16) begin
        looks <= reg_we && reg_a == LOOK;
        if (reg_we) case (reg_a)
            CTL: {send_b, ctl} <= reg_wd[2:0];
            OFF: off <= reg_wd;
            LATENCY: lat <= reg_wd[7:0];
            LOOK: look <= reg_wd[4:0];
            AES_RATE: aes_rate <= reg_wd[1:0];
            PEAK_SEL: peak9 <= reg_wd[0];
            default: ;
        endcase
    end

    // ---------------------------------------------------------------- the sequence of a sample
    // 128 steps for the 16 inputs, one every 8; 12 for the outputs, read from their rings and given at the next tick; 12 to empty the
    // places just played.
    reg t1 = 0;                          // the cycle after the tick: `st` has its new value
    reg [31:0] now = 0; reg now_t = 0;   // sample number of the network
    reg [7:0] ph = 8'd152;               // 152: rest
    wire p_in = !ph[7], p_out = ph[7:4] == 4'd8 && ph[3:2] != 2'd3, p_clr = ph[7:2] == 6'd35 || ph[7:3] == 5'd18, rest = ph[7:3] == 5'd19;
    wire [3:0] o = p_out ? ph[3:0] : ph[3:0] + 4'd4;     // the output of this step: 128 to 139, 140 to 151
    // The latency in use: taken over with `now` only, so that the date played stands still from one tick to the next. The receiver relies on it.
    reg [7:0] lat_now = 8'd96;
    wire [9:0] play = now[9:0] - {2'b00, lat_now};
    assign busy = p_in;
    always @(posedge c16) begin
        t1 <= tick;
        if (t1) begin now <= st + off; lat_now <= lat; now_t <= ~now_t; ph <= 0; end
        else if (!rest) ph <= ph + 1'b1;
    end

    // Opening: 2,048 places emptied, then `rx_on`. 16 samples stored since the pair of net_time.v has caught up, then `tx_on`: what
    // a packet says of its first sample was noted up to 15 samples before it leaves.
    wire timed;                          // the pair has caught up; right from step 5 of a sample on
    reg open = 0;                        // a sample has begun since the switch opened, so `now` has the AUD_OFF of today
    reg [11:0] wiped = 0; reg [4:0] stored = 0;
    wire rx_on = wiped[11], tx_on = stored[4];
    always @(posedge c16) begin
        if (!ctl[0]) wiped <= 0; else if (rest && !t1 && !rx_on) wiped <= wiped + 1'b1;
        if (ctl == 0) open <= 0; else if (t1) open <= 1;
        if (!ctl[1] || (ph == 8'd138 && !timed)) stored <= 0; else if (t1 && !tx_on) stored <= stored + 1'b1;
    end
    reg [1:0] rx_s = 0, tx_s = 0, tb_s = 0;              // for 100 MHz
    always @(posedge clk) begin rx_s <= {rx_s[0], rx_on & timed}; tx_s <= {tx_s[0], tx_on}; tb_s <= {tb_s[0], send_b}; end

    // ---------------------------------------------------------------- reception, output rings
    wire [31:0] sec, first;
    wire [1:0] jwe; wire [10:0] jwa; wire [26:0] jwd;
    wire [1:0] kept, late, bad; wire [15:0] spare; wire [83:0] looked; wire [31:0] looked_ip; wire [23:0] taken; wire early;
    audio_rx rx (.clk(clk), .start(rx_start), .stb(rx_stb), .at(rx_at), .b(rx_b), .f_end(rx_end), .f_ok(rx_ok), .f_len(rx_len),
        .us(rx_us), .group(rx_group), .udp(rx_udp), .port(rx_port), .on(rx_s[1]), .now(now), .now_t(now_t),
        .our_sec(sec), .our_first(first), .rate(rate), .lat(lat_now),
        .c16(c16), .out_we(reg_we && reg_a == OUTPUT), .flow_we({2{reg_we}} & {reg_a == RX_FLOW_B, reg_a == RX_FLOW}), .wd(reg_wd[26:0]),
        .look(look[2:0]), .looked(looked), .looked_ip(looked_ip), .we(jwe), .wa(jwa), .wq(jwd), .kept(kept), .late(late), .bad(bad), .spare(spare),
        .take(looks && look[4]), .taken(taken), .early(early));
    reg [10:0] jra = 0; wire [26:0] jrd1, jrd9; reg jz = 0, jz9 = 0;
    // The place read comes out two cycles after its step (address, then read).
    reg [3:0] c1 = 0, c2 = 0; reg v1 = 0, v2 = 0;
    output_ring #(.AW(11)) jb (.clk(clk), .we(jwe[0]), .wa(jwa), .wd(jwd), .c16(c16), .rd(v1 && !c1[3]), .clr(jz), .a(jra), .q(jrd1));
    output_ring #(.AW(10)) jb9 (.clk(clk), .we(jwe[1]), .wa(jwa[9:0]), .wd(jwd), .c16(c16), .rd(v1 && c1[3]), .clr(jz9), .a(jra[9:0]), .q(jrd9));
    always @(posedge c16) begin
        jra <= rest ? wiped[10:0] : {o[2:0], play[7:0]};
        jz <= (p_clr && !o[3]) || (rest && !rx_on); jz9 <= (p_clr && o[3]) || (rest && !rx_on);
        c1 <= o; v1 <= p_out; c2 <= c1; v2 <= v1;
    end
    wire [26:0] jrd = c2[3] ? jrd9 : jrd1;
    wire empty = !rx_on || !jrd[26] || jrd[25:24] != play[9:8];
    // Samples since the last one that was there, counted down from 255: an output is heard until 0, then it is silent.
    (* ram_style = "distributed" *) reg [7:0] alive [0:15];
    wire [7:0] al = alive[c2];
    always @(posedge c16) if (v2) alive[c2] <= !empty ? 8'd255 : al == 0 ? 8'd0 : al - 1'b1;

    // ---------------------------------------------------------------- levels and meters, both directions
    reg [23:0] adc_c;
    always @* case (ph[6:3])             // written out: XST has made wrong logic of variable shifts of wide vectors
        4'd0: adc_c = adc[23:0];
        4'd1: adc_c = adc[47:24];
        4'd2: adc_c = adc[71:48];
        4'd3: adc_c = adc[95:72];
        4'd4: adc_c = adc[119:96];
        4'd5: adc_c = adc[143:120];
        4'd6: adc_c = adc[167:144];
        4'd7: adc_c = adc[191:168];
        4'd8: adc_c = adc[215:192];
        4'd9: adc_c = adc[239:216];
        4'd10: adc_c = adc[263:240];
        4'd11: adc_c = adc[287:264];
        4'd12: adc_c = adc[311:288];
        4'd13: adc_c = adc[335:312];
        4'd14: adc_c = adc[359:336];
        default: adc_c = adc[383:360];
    endcase
    wire qv; wire [4:0] qch; wire [23:0] qs, qm;         // 3 cycles later; channels 16 to 27: outputs
    level lv (.c16(c16), .we(reg_we && reg_a == LEVEL), .wa(reg_wd[20:16]), .wg(reg_wd[15:0]), .trims(trims),
              .v(v2 || (p_in && ph[2:0] == 0)), .ch(v2 ? {1'b1, c2} : {1'b0, ph[6:3]}), .x(v2 ? jrd[23:0] : adc_c),
              .live(!empty || al != 0), .hole(empty), .qv(qv), .qch(qch), .q(qs), .qm(qm));
    wire [23:0] peak;
    wire [23:0] qabs = qm[23] ? -qm : qm;
    meter pk (.c16(c16), .v(qv), .ch(qch), .x(qabs), .rd(reg_re && (reg_a[4] || reg_a[3])),
              .a({reg_a[4] & reg_a[3], !reg_a[4] | (peak9 & !reg_a[2] & reg_a[3]), reg_a[2:0]}), .q(peak));
    reg [191:0] dacn = 0; reg [95:0] aesn = 0;
    integer q;
    always @(posedge c16) begin
        if (tick) begin dac <= dacn; aes <= aesn; end
        for (q = 0; q < 8; q = q + 1) if (qv && qch[4:3] == 2'b10 && qch[2:0] == q) dacn[24*q +: 24] <= qs;
        for (q = 0; q < 4; q = q + 1) if (qv && qch[4:3] == 2'b11 && qch[1:0] == q) aesn[24*q +: 24] <= qs;
    end

    // ---------------------------------------------------------------- transmission
    wire [16:0] smp;
    net_time nett (.c16(c16), .rate(rate), .load_start(reg_we && reg_a == SEC_POS), .load_sec(reg_we && reg_a == SEC), .wd(reg_wd),
                   .run(open), .step(t1), .now(now), .sec(sec), .first(first), .smp(smp), .ok(timed));
    // A round when the last sample of a packet has been stored; the time of its first one is noted when that is stored.
    reg go = 0; reg [4:0] rdate = 0;
    wire store = ph == 8'd138;
    always @(posedge c16) if (store && tx_on && now[2:0] == 3'd7) begin go <= ~go; rdate <= now[4:0]; end
    // Settings: header bytes, input of each slot, size, at 0, 48 and 56 of each flow.
    wire set_head = reg_a == TX_HEAD, set_slot = reg_a == TX_SLOT, set_flow = reg_a == TX_FLOW;
    wire [8:0] ra; wire [7:0] rh; wire [23:0] rs; wire sent;
    input_ring ring (.c16(c16), .s_we(qv && !qch[4]), .s_a({now[4:0], qch[3:0]}), .s_d(qs),
        .h_we(reg_we && (set_head || set_slot || set_flow)),
        .h_a(set_head ? reg_wd[16:8] : {reg_wd[10:8], set_slot ? {3'b110, reg_wd[7:5]} : 6'd56}),
        .h_d(set_head ? reg_wd[7:0] : {1'b0, reg_wd[6:5] & {2{set_flow}}, reg_wd[4:0]}), .clk(clk), .ra(ra), .h(rh), .s(rs));
    audio_tx tx (.clk(clk), .en(tx_en), .on(tx_s[1]), .on_b(tb_s[1]), .go(go), .date(rdate),
        .c16(c16), .head_we(reg_we && reg_a == TX_HEAD_B), .head_f(reg_wd[16:14]), .head_n(reg_wd[13:8]), .head_d(reg_wd[7:0]), .note(store && now[2:0] == 0), .na(now[4:3]), .when_({sec, smp}),
        .ra(ra), .h(rh), .s(rs), .idle(txq_idle), .hold(tx_hold), .txen(txen), .txd(txd), .txen_b(txen_b), .txd_b(txd_b), .sent(sent));

    // ---------------------------------------------------------------- counters, and what the processor reads
    // Packets of a port are at least 6 us apart, a toggle each: counted here, no number crosses the clocks.
    reg [2:0] ss = 0, es = 0;
    reg [15:0] n_sent = 0, n_gap = 0, n_early = 0;
    wire [31:0] n_kept, n_late, n_bad; wire [15:0] least; wire [1:0] k_new;
    wire read_least = reg_re && reg_a == SEC_POS;
    genvar p;
    generate for (p = 0; p < 2; p = p + 1) begin : count
        reg [2:0] ks = 0, ls = 0, bs = 0; reg [15:0] nk = 0, nl = 0, nb = 0; reg [7:0] few = 8'd255;
        assign k_new[p] = ks[2] != ks[1];
        assign n_kept[16*p +: 16] = nk; assign n_late[16*p +: 16] = nl; assign n_bad[16*p +: 16] = nb; assign least[8*p +: 8] = few;
        always @(posedge c16) begin
            ks <= {ks[1:0], kept[p]}; ls <= {ls[1:0], late[p]}; bs <= {bs[1:0], bad[p]};
            if (k_new[p]) nk <= nk + 1'b1;
            if (ls[2] != ls[1]) nl <= nl + 1'b1;
            if (bs[2] != bs[1]) nb <= nb + 1'b1;
            if (read_least) few <= k_new[p] ? spare[8*p +: 8] : 8'd255;
            else if (k_new[p] && spare[8*p +: 8] < few) few <= spare[8*p +: 8];
        end
    end endgenerate
    reg [73:0] look_q = 0;
    always @(posedge c16) begin
        ss <= {ss[1:0], sent};
        if (ss[2] != ss[1]) n_sent <= n_sent + 1'b1;
        es <= {es[1:0], early};
        if (es[2] != es[1]) n_early <= n_early + 1'b1;
        if (v2 && !empty && al != 0 && al != 8'd255) n_gap <= n_gap + 1'b1;      // it plays again after a hole
        // Taken when it stands still. The delay of a flow only when it is asked for, because that begins it anew.
        if (looks || (k_new[look[3]] && !look[4])) look_q[41:0] <= look[4] ? {18'd0, taken} : look[3] ? looked[83:42] : looked[41:0];
        if (k_new[1] || looks) look_q[73:42] <= looked_ip;
        // Without a link the least time of B reads 0, as all of its counts do in a box that never had a second cable; with one 255: none came.
        if (reg_a[4] || reg_a[3]) reg_rd <= {8'd0, peak};
        else case (reg_a[2:0])
            3'd0: reg_rd <= {n_kept[15:0], n_sent};
            3'd1: reg_rd <= n_bad;
            3'd2: reg_rd <= {n_early, n_gap};
            3'd3: reg_rd <= {link_b ? least[15:8] : 8'd0, least[7:0], n_late[15:0]};
            3'd4: reg_rd <= look_q[31:0];
            3'd5: reg_rd <= {22'd0, look_q[41:32]};
            3'd6: reg_rd <= look_q[73:42];
            default: reg_rd <= {n_late[31:16], n_kept[31:16]};
        endcase
    end
`ifdef SIM
    integer i;
    initial begin for (i = 0; i < 16; i = i + 1) alive[i] = 0; end
`endif
endmodule
