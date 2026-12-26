// Copyright (c) 2026 S32 AoIP port contributors
// The PLL of the ECP5: 100 MHz for the network and SPI, 50 MHz for the set-up of the CS2000, from the 16 MHz of the board. Not in the simulation, which brings its own clocks.
module s32_pll (input clk16, output clk100, output clk50, output locked);
    (* FREQUENCY_PIN_CLKI = "16" *)
    (* FREQUENCY_PIN_CLKOP = "100" *)
    (* FREQUENCY_PIN_CLKOS = "50" *)
    (* ICP_CURRENT = "12" *) (* LPF_RESISTOR = "8" *)
    (* MFG_ENABLE_FILTEROPAMP = "1" *) (* MFG_GMCREF_SEL = "2" *)
    EHXPLLL #(
        .PLLRST_ENA("DISABLED"), .INTFB_WAKE("DISABLED"),
        .STDBY_ENABLE("DISABLED"), .DPHASE_SOURCE("DISABLED"),
        .OUTDIVIDER_MUXA("DIVA"), .OUTDIVIDER_MUXB("DIVB"),
        .OUTDIVIDER_MUXC("DIVC"), .OUTDIVIDER_MUXD("DIVD"),
        .CLKI_DIV(4), .CLKOP_ENABLE("ENABLED"), .CLKOP_DIV(6),
        .CLKOP_CPHASE(2), .CLKOP_FPHASE(0),
        .CLKOS_ENABLE("ENABLED"), .CLKOS_DIV(12),
        .CLKOS_CPHASE(2), .CLKOS_FPHASE(0),
        .FEEDBK_PATH("CLKOP"), .CLKFB_DIV(25)
    ) pll_i (
        .RST(1'b0), .STDBY(1'b0), .CLKI(clk16),
        .CLKOP(clk100), .CLKOS(clk50),
        .CLKOS2(), .CLKOS3(), .CLKFB(clk100), .CLKINTFB(),
        .PHASESEL0(1'b0), .PHASESEL1(1'b0), .PHASEDIR(1'b1),
        .PHASESTEP(1'b1), .PHASELOADREG(1'b1), .PLLWAKESYNC(1'b0),
        .ENCLKOP(1'b0), .LOCK(locked), .ENCLKOS(), .ENCLKOS2(),
        .ENCLKOS3(), .INTLOCK(), .REFCLK()
    );
endmodule
