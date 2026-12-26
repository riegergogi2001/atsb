// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Time of the main loop of the firmware in the complete system: a second top module next to sim/tb_top.v, which it only
// watches. In cycles of 16 MHz, one line per event in times.txt, from the first frame received on. The loop ends with the
// last word of status_words() in fw/main.c, the only write to register 0x30. An answer is timed from the arrival of a
// frame in the empty queue to the start of the transmission, in the same turn of the loop.
module loop_time;
    wire clk = tb_top.dut.cpu.clk;
    wire turn = tb_top.dut.cpu.wr && tb_top.dut.cpu.mem_addr == 32'h80000030;
    wire avail = tb_top.dut.cpu.rx_avail, pop = tb_top.dut.cpu.rx_pop, send = tb_top.dut.cpu.tx_send;

    integer now = 0, last = 0, came = 0, f;
    reg avail_d = 0, popped = 0, waiting = 0;
    initial f = $fopen("times.txt", "w");
    always @(posedge clk) begin
        now = now + 1;
        avail_d <= avail;
        if (avail && !avail_d) begin came = now; waiting = 1; end
        if (pop) popped = 1;
        if (send && waiting && popped) begin $fwrite(f, "answer %0d\n", now - came); waiting = 0; end
        if (turn) begin
            if (last != 0) $fwrite(f, "%0s %0d\n", popped ? "turn-with-frame" : "turn", now - last);
            if (popped) waiting = 0;
            if (came != 0) last = now;
            popped = 0;
        end
    end
endmodule
