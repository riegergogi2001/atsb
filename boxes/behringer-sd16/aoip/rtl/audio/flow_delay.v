// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Of each receive flow, since somebody last took them: its largest delay and its late packets. For the heartbeat, from which a controller draws the latency.
//
// Delay: the network time at which a packet had come, minus that of its first sample, in samples. So it does not depend on the latency chosen, and one that came too late shows by how much.
//
// TWO NETWORKS bring one audio, so only the first copy of a packet counts: what comes behind it, late or not, is no loss and no delay of what is heard. The first is the one whose date is
// ahead of the last one counted. `owner` is the port that this came from: its own packets always count, so a flow on one network alone is counted packet by packet, whatever its dates do.
//  - A packet of another time has no date to compare and no delay: it counts as late if its port is the owner. Port B alone, of another time from the beginning, is so not counted here.
//  - Damaged packets, and those for which port B has no room, are not counted here: audio.v does that for each port.
//  - Dates have 10 bits. When the owner falls silent the other port takes over with its next date; if that port has been silent too, up to 512 samples later.
//
// Everything at 16 MHz, away from the paths of the 100 MHz: a packet of a port is over 6 us or more after the one before it, and what packet_in.v says of it stands still for 3 us;
// it is used 0.5 us after its toggle at the latest. One memory access a cycle: whoever takes, port A, port B.
//
// Another FPGA: a small LUT RAM that is read without a clock, 8 x 35 bits. More flows: the 3 bits of `flow` and `take_flow`.
module flow_delay (
    input c16,
    // Bit 0, or the lower part of each vector, is port A, the other port B: packet_in.v
    input [1:0] told, input [1:0] strange, input [1:0] tardy, input [5:0] flow, input [19:0] date, input [15:0] delay,
    input take, input [2:0] take_flow, output [23:0] taken);         // for that one cycle: {largest delay, late packets} of the flow, which begin anew

    (* ram_style = "distributed" *) reg [34:0] sums [0:7];           // {owner, date last counted, largest delay, late packets}
`ifdef SIM
    integer i; initial for (i = 0; i < 8; i = i + 1) sums[i] = 0;
`endif
    reg [2:0] ta = 0, tb = 0; reg [1:0] waits = 0;
    wire who = !waits[0], one = !take && waits != 0;                 // the port whose packet is looked at
    wire [2:0] a = take ? take_flow : who ? flow[5:3] : flow[2:0];
    wire [9:0] at = who ? date[19:10] : date[9:0];
    wire [7:0] ago = who ? delay[15:8] : delay[7:0];
    wire alien = strange[who], old = tardy[who];
    wire owner; wire [9:0] last; wire [7:0] most; wire [15:0] late;
    assign {owner, last, most, late} = sums[a];
    wire [9:0] ahead = at - last;
    assign taken = {most, late};
    wire counts = owner == who || (!alien && ahead != 0 && !ahead[9]);
    wire [15:0] late1 = late + ((alien || old) && !(&late));         // stops at the end instead of beginning at 0
    wire we = take || (one && counts);
    wire [34:0] d = take ? {owner, last, 24'd0} : alien ? {owner, last, most, late1} : {who, at, ago > most ? ago : most, late1};
    always @(posedge c16) begin
        ta <= {ta[1:0], told[0]}; tb <= {tb[1:0], told[1]};
        waits <= (waits & ~{one && who, one && !who}) | {tb[2] != tb[1], ta[2] != ta[1]};
        if (we) sums[a] <= d;            // one write in one place, or XST makes 280 flip-flops of it
    end
endmodule
