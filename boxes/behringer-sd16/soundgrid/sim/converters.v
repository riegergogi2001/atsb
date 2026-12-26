// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
`timescale 1ns/1ps
// Models of the converters of the SD16, for tb_adda and tb_top: what their data sheets promise and require
// (CS5368: DS624F5, CS4385: DS671F2), in TDM slave mode. Each counts in `errors` whatever breaks its timing.
//
// Both work out the sample rate from FS and their speed as the real parts do: the ADC from MCLK / FS, the DAC from
// the register that the controller or the FPGA writes. In the wrong speed they give no usable audio.

// Eight channels of ADC. Channel c of frame f carries {FIRST + c, f[19:0]}: a sample that is lost, repeated, late
// or from another channel cannot be mistaken for the right one.
module adc_model #(parameter [3:0] FIRST = 0)(
    input mclk, input sclk, input fs, output reg sdout = 0);

    // When the bit changes, after the edges of SCLK at the pin of the ADC. The data sheet gives no more than 0;
    // 1 and 2 are the two ways a part can keep that promise.
    //  0  valid only from 5 ns before to 5 ns after each rising edge, wrong the rest of the time
    //  1  sent by the rising edge: changes 5 to 13 ns after it (13 is what quad speed leaves, same table)
    //  2  sent by the falling edge: changes 0 to 8 ns after it
    integer eye = 2;
    reg [7:0] spare = 0;                                 // the 8 bits after each sample, zeros in the real part
    integer errors = 0, nmclk = 0, ratio = 0, bitn = 300, c;
    reg [19:0] frame = 0;
    realtime trise = 0, tfs = 0, period = 0, tframe = 0, tf0 = 0;
    // Speed found by itself: 256 MCLK a frame up to 54 kHz, 128 from 54 to 108 kHz.
    wire speed_ok = (ratio == 256 && tframe > 18518) || (ratio == 128 && tframe < 18518 && tframe > 9259);
    reg [255:0] sh = 0;
    always @(posedge mclk) nmclk = nmclk + 1;
    always @(fs) tfs = $realtime;
    reg nx;
    always @(posedge sclk) begin
        if (period != 0 && $realtime - tfs < 20.0) begin
            errors = errors + 1;
            if (errors < 4) $display("ADC: FS %0.1f ns before SCLK rises, 20 wanted (%0t)", $realtime - tfs, $realtime);
        end
        period = $realtime - trise; trise = $realtime;
        if (fs) begin
            // one count of tolerance: MCLK and SCLK may change together
            ratio = (nmclk > 253 && nmclk < 259) ? 256 : (nmclk > 126 && nmclk < 130) ? 128 : nmclk;
            nmclk = 0; tframe = $realtime - tf0; tf0 = $realtime;
            bitn = 0; frame = frame + 1;
            for (c = 0; c < 8; c = c + 1)
                sh[255 - 32*c -: 32] = speed_ok ? {FIRST + c[3:0], frame, spare} : 32'h55555500;
        end else bitn = bitn + 1;
        nx = bitn < 256 ? sh[255 - bitn] : 1'b0;         // read by the receiver on the next rising edge
        if (eye == 0) begin sdout <= #5.0 ~nx; if (period > 12) sdout <= #(period - 5.0) nx; end
        if (eye == 1) begin sdout <= #5.0 ~nx; sdout <= #13.0 nx; end
    end
    always @(negedge sclk) if (eye == 2) begin sdout <= ~nx; sdout <= #8.0 nx; end
endmodule

// The DAC: control port, then the frames it plays (dout, one `strobe` each).
module dac_model(
    input rst_n, input cs_n, input cclk, input cdin,
    input mclk, input sclk, input fs, input sdin,
    output reg [191:0] dout = 0, output reg strobe = 0);

    integer errors = 0, nmclk = 0, ratio = 0, bitn = 300, c, nb = 0, nframes = 0, nwrites = 0;
    reg [7:0] r02 = 8'h01, r03 = 8'h03;
    reg [23:0] spi = 0;
    realtime trise = 0, tfs = 0, tsd = 0, tframe = 0, tf0 = 0, tcs = 0;
    always @(negedge rst_n) begin r02 = 8'h01; r03 = 8'h03; end
    always @(negedge cs_n) begin
        nb = 0;
        if ($realtime - tcs < 1000 && tcs != 0) begin errors = errors + 1; $display("DAC: chip select high for less than 1 us"); end
    end
    always @(posedge cclk) if (!cs_n) begin spi = {spi[22:0], cdin}; nb = nb + 1; end
    always @(posedge cs_n) begin
        tcs = $realtime;
        if (rst_n && nb == 24 && spi[23:16] == 8'h30) begin
            nwrites = nwrites + 1;
            if (spi[15:8] == 8'h02) r02 = spi[7:0];
            if (spi[15:8] == 8'h03) begin
                if (r02[7] && !r02[0]) begin errors = errors + 1; $display("DAC: format written while not powered down"); end
                r03 = spi[7:0];
            end
        end
    end
    // Control port enabled, powered up, TDM; speed field: 0 up to 54 kHz with 256 MCLK a frame at least, 1 for
    // 50 to 108 kHz with 128 at least.
    wire speed_ok = r02 == 8'h80 && ((r03 == 8'hC0 && tframe > 18518 && ratio == 256)
                                  || (r03 == 8'hC1 && tframe < 20000 && tframe > 9259 && ratio == 128));
    always @(posedge mclk) nmclk = nmclk + 1;
    always @(fs) begin
        tfs = $realtime;
        if (nframes > 0 && $realtime - trise < 5.0) begin errors = errors + 1; if (errors < 4) $display("DAC: FS changes %0.1f ns after SCLK rises, 5 wanted", $realtime - trise); end
    end
    always @(sdin) begin
        tsd = $realtime;
        if (nframes > 0 && $realtime - trise < 5.0) begin errors = errors + 1; if (errors < 4) $display("DAC: data held %0.1f ns, 5 wanted", $realtime - trise); end
    end
    reg [255:0] sh = 0;
    always @(posedge sclk) begin
        if (nframes > 0 && ($realtime - tfs < 5.0 || $realtime - tsd < 3.0)) begin
            errors = errors + 1; if (errors < 4) $display("DAC: set up FS %0.1f ns, data %0.1f ns", $realtime - tfs, $realtime - tsd);
        end
        trise = $realtime;
        if (fs) begin
            ratio = (nmclk > 253 && nmclk < 259) ? 256 : (nmclk > 126 && nmclk < 130) ? 128 : nmclk;
            nmclk = 0; tframe = $realtime - tf0; tf0 = $realtime; nframes = nframes + 1;
            if (bitn == 255) begin
                for (c = 0; c < 8; c = c + 1) dout[24*c +: 24] = speed_ok ? sh[255 - 32*c -: 24] : 24'h0;
                strobe = ~strobe;
            end
            bitn = 0;
        end else if (bitn < 255) begin sh[255 - bitn] = sdin; bitn = bitn + 1; end
    end
endmodule
