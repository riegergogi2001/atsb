// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Bench of the digital level (rtl/audio/level.v), 24 channels per sample as in audio.v, against a model computed here in
// real numbers: gain, rounding, saturation, ramps (every step, no overshoot, length), lock of the trims, gaps, silence of the inputs.
// Checks every sample of every channel. 166 cycles per sample: 96 kHz, the shortest time there is.
module tb_level;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg we = 0; reg [4:0] wa = 0; reg [15:0] wg = 0;
    reg trims = 1, quiet = 0, v = 0, live = 0, hole = 0; reg [4:0] ch = 0; reg [23:0] x = 0;
    wire qv; wire [4:0] qch; wire [23:0] q, qm;
    level dut (.c16(c16), .we(we), .wa(wa), .wg(wg), .trims(trims), .quiet(quiet), .v(v), .ch(ch), .x(x), .live(live), .hole(hole),
               .qv(qv), .qch(qch), .q(q), .qm(qm));

    integer errors = 0;
    task fail(input [40*8-1:0] what, input integer c, input integer got, input integer want); begin
        errors = errors + 1;
        if (errors < 20) $display("ERROR %0s, channel %0d: %0d, expected %0d", what, c, got, want);
    end endtask

    // ---- model: gain asked and in use, last output and rest of the fade, as integers
    integer mw [0:23], mu [0:23], mp [0:23], mt [0:23];
    integer s [0:23], out [0:23], met [0:23];            // sample of each channel, results
    reg [23:0] in_live = 0, in_hole = 0;
    function integer fade(input integer a);              // 1/16 towards zero, one unit at least
        fade = a > 0 ? (a < 16 ? a - 1 : a - a / 16) : a < 0 ? a + (-a + 15) / 16 : 0;
    endfunction
    function integer model(input integer c);
        real r; integer g, w, st, t, play;
        begin
            g = mu[c]; w = (c < 16 && !trims) ? 8192 : mw[c]; st = c < 16 ? 16 : 64;
            play = c < 16 ? !quiet : (in_live[c] && !in_hole[c]);
            t = c < 16 || !in_live[c] ? 0 : fade(in_hole[c] ? mp[c] : mt[c]);
            r = (play ? $floor(s[c] * (g / 8192.0) + 0.5) : 0.0) + t;
            model = r > 8388607.0 ? 8388607 : r < -8388608.0 ? -8388608 : $rtoi(r);
            mp[c] = model; mt[c] = t;
            mu[c] = !play ? 0 : w - g > st ? g + st : g - w > st ? g - st : w;
        end
    endfunction

    integer i, k, n, want;
    task gain(input integer c, input integer g); begin
        @(posedge c16) #1 we = 1; wa = c; wg = g; mw[c] = g;
        @(posedge c16) #1 we = 0;
    end endtask
    always @(posedge c16) if (qv) begin out[qch] = $signed(q); met[qch] = $signed(qm); n = n + 1; end
    task sample; begin                                   // the 24 channels, one after the other, then the comparison
        n = 0;
        for (i = 0; i < 24; i = i + 1) begin
            @(posedge c16) #1 v = 1; ch = i; x = s[i]; live = in_live[i]; hole = in_hole[i];
        end
        @(posedge c16) #1 v = 0;
        for (i = 0; i < 141; i = i + 1) @(posedge c16);
        if (n != 24) fail("results in one sample", 0, n, 24);
        for (i = 0; i < 24; i = i + 1) begin
            want = model(i);
            if (out[i] !== want) fail("value", i, out[i], want);
            if (i >= 16 && in_live[i] && !in_hole[i]) want = s[i];
            if (met[i] !== want) fail("meter", i, met[i], want);
        end
    end endtask
    task noise(input integer full); for (i = 0; i < 24; i = i + 1)
        s[i] = full ? ($random & 1 ? 8388607 : -8388608) : $random % 4194304;
    endtask
    task run(input integer count); begin : r
        integer j;
        for (j = 0; j < count; j = j + 1) begin noise(j % 7 == 0); sample; end
    end endtask

    integer c, len, last, stepmax;
    initial begin
        for (i = 0; i < 24; i = i + 1) begin mw[i] = 8192; mu[i] = i < 16 ? 8192 : 0; mp[i] = 0; mt[i] = 0; s[i] = 0; end
        #100;
        // As after configuration, nothing written: inputs copied exactly, outputs without a stream silent.
        for (k = 0; k < 24; k = k + 1) s[k] = 8388607 - 700001 * k;
        sample;
        for (c = 0; c < 24; c = c + 1) if (out[c] !== (c < 16 ? s[c] : 0)) fail("start", c, out[c], s[c]);
        run(20);
        // Every channel with a gain of its own, zero and the largest included, on noise and full scale.
        in_live = 24'hFF0000;
        for (c = 0; c < 24; c = c + 1) gain(c, c == 3 ? 0 : c == 4 ? 65535 : c == 17 ? 4096 : 1500 + 2500 * c);
        run(4200);
        for (c = 0; c < 24; c = c + 1) if ((dut.used[c] ^ 16'd8192) !== mw[c]) fail("gain reached", c, dut.used[c] ^ 16'd8192, mw[c]);
        // Changes of target in the middle of a ramp, both ways.
        for (c = 0; c < 60; c = c + 1) begin gain($random & 15, $random & 16'hFFFF); gain(16 + ($random & 7), c & 1 ? 4096 : 8192); run(40); end

        // Ramp of a constant signal: from +0 to +15 dB and back, never past either end, never a step above 0.2 % of
        // full scale, length as documented.
        for (c = 0; c < 24; c = c + 1) begin gain(c, 8192); s[c] = 1000000; end
        for (k = 0; k < 4200; k = k + 1) sample;
        gain(5, 46067); gain(20, 4096); last = 1000000; stepmax = 0; len = 0;
        for (k = 0; k < 2500; k = k + 1) begin
            sample;
            if (out[5] < last) fail("ramp up goes back", 5, out[5], last);
            if (out[5] > 5623535) fail("overshoot", 5, out[5], 5623535);
            if (out[5] - last > stepmax) stepmax = out[5] - last;
            if (out[5] != last) len = len + 1;
            last = out[5];
            if (k == 70 && out[20] !== 500000) fail("+18 dB after 70 samples", 20, out[20], 500000);
        end
        $display("ramp 0 to +15 dB: %0d samples, largest step %0d of 1000000", len, stepmax);
        if (len > 2368 || stepmax > 1954) fail("ramp length and step", 5, len, stepmax);
        gain(5, 8192); last = 5623535;
        for (k = 0; k < 2500; k = k + 1) begin sample; if (out[5] > last || out[5] < 1000000) fail("ramp down", 5, out[5], last); last = out[5]; end
        // -6.02 dB on the outputs is exactly half; back to 0 dB.
        gain(20, 8192); for (k = 0; k < 70; k = k + 1) sample;
        if (out[20] !== 1000000) fail("+24 dB again", 20, out[20], 1000000);

        // Locked: nothing the processor writes to an input has an effect; the outputs still follow.
        trims = 0;
        for (c = 0; c < 24; c = c + 1) gain(c, 30000 + c);
        for (k = 0; k < 400; k = k + 1) begin sample; for (c = 0; c < 16; c = c + 1) if (out[c] !== s[c]) fail("locked", c, out[c], s[c]); end
        trims = 1; run(1500);

        // Gaps of 1 to 200 samples in full-scale signals, constant or slow: no step at either end above 1/16 of full
        // scale plus what the signal does, and full scale is never passed.
        for (c = 0; c < 24; c = c + 1) gain(c, 8192);
        for (c = 16; c < 24; c = c + 1) s[c] = c & 1 ? 8388607 : -8388608;
        for (k = 0; k < 4000; k = k + 1) sample;
        for (c = 1; c < 200; c = c + (c < 20 ? 1 : 30)) begin : g
            integer j, d, m;
            m = 0; last = out[17];
            for (j = 0; j < c + 200; j = j + 1) begin
                in_hole = j < c ? 24'hFF0000 : 0; sample;
                d = out[17] - last; if (d < 0) d = -d; if (d > m) m = d; last = out[17];
                if (j < c && d == 0 && last != 0) fail("fade stands still", 17, last, 0);
            end
            if (m > 524288 + 65536) fail("step at a gap", c, m, 524288);
            if (out[17] !== 8388607 || out[16] !== -8388608) fail("after the gap", c, out[17], 8388607);
        end
        // End of a stream, silence, then a new one: it starts from zero.
        in_live = 0; in_hole = 24'hFF0000; sample; if (out[17] !== 0) fail("end of stream", 17, out[17], 0);
        in_live = 24'hFF0000; in_hole = 0; sample; if (out[17] !== 0) fail("start of stream", 17, out[17], 0);
        sample; if (out[17] !== 65536) fail("second sample of a stream", 17, out[17], 65536);
        for (k = 0; k < 130; k = k + 1) sample; if (out[17] !== 8388607) fail("stream started", 17, out[17], 8388607);
        // Random gaps on random signals, all outputs independent.
        for (k = 0; k < 3000; k = k + 1) begin noise(k % 5 == 0); in_hole = ($random & $random & $random) << 16; if (k % 97 == 0) in_live = $random; sample; end

        // The converter link does not work: the inputs are zero from the next sample on, the outputs go on; then 512 samples back to 0 dB.
        for (c = 0; c < 2; c = c + 1) begin
            trims = c; quiet = 1;
            for (k = 0; k < 20; k = k + 1) begin noise(1); sample; for (i = 0; i < 16; i = i + 1) if (out[i] !== 0) fail("quiet", i, out[i], 0); end
            quiet = 0;
            for (k = 0; k < 520; k = k + 1) begin
                for (i = 0; i < 16; i = i + 1) s[i] = 4096000;
                sample;
                if (out[9] !== (k < 512 ? 8000 * k : 4096000)) fail("back from quiet", 9, out[9], 8000 * k);
            end
            run(300);
        end

        if (errors == 0) $display("OK level: every sample as the model"); else $display("FAILED: %0d errors", errors);
        $finish;
    end
endmodule
