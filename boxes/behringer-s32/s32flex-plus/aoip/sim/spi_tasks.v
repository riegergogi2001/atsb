// Copyright (c) 2026 S32 AoIP port contributors
// The GD32 as the master of SPI, for the benches of the whole gateware: included inside of a module that has spi_ncs, spi_clk, spi_mosi and spi_miso.
    // SPI mode 0 at 12.5 MHz (80 ns period): 16-bit header + 32 data bits (write)
    // or 8 dummy + 32 data (single read). Burst: 16 dummy bits then 32 bits per word.
    reg miso_bit;
    task spi_bit(input bitout);
        begin
            spi_mosi = bitout;
            #20 spi_clk = 1;
            #20 miso_bit = spi_miso;
            #20 spi_clk = 0;
            #20;
        end
    endtask
    reg [31:0] spi_buf [0:511];
    reg [31:0] spi_wbuf [0:511];
    task spi_write_burst(input [13:0] addr, input integer words);
        integer i, w, b;
        begin
            spi_ncs = 0; #100;
            // header: write (0), burst (1), 14-bit address
            spi_bit(1'b0); spi_bit(1'b1);
            for (i = 13; i >= 0; i = i - 1) spi_bit(addr[i]);
            for (w = 0; w < words; w = w + 1)
                for (b = 31; b >= 0; b = b - 1) spi_bit(spi_wbuf[w][b]);
            spi_ncs = 1; #200;
        end
    endtask
    task spi_read_burst(input [13:0] addr, input integer words);
        integer i, w, b;
        begin
            spi_ncs = 0; #100;
            // header: read (1), burst (1), 14-bit address
            spi_bit(1'b1); spi_bit(1'b1);
            for (i = 13; i >= 0; i = i - 1) spi_bit(addr[i]);
            for (i = 0; i < 16; i = i + 1) spi_bit(1'b0);
            for (w = 0; w < words; w = w + 1) begin
                spi_buf[w] = 32'h0;
                for (b = 31; b >= 0; b = b - 1) begin
                    spi_bit(1'b0);
                    spi_buf[w][b] = miso_bit;
                end
            end
            spi_ncs = 1; #200;
        end
    endtask
    task spi_abort_read(input [13:0] addr, input integer bits);
        integer i, b;
        begin
            spi_ncs = 0; #100;
            spi_bit(1'b1); spi_bit(1'b1);
            for (i = 13; i >= 0; i = i - 1) spi_bit(addr[i]);
            for (i = 0; i < 16; i = i + 1) spi_bit(1'b0);
            for (b = 0; b < bits; b = b + 1) spi_bit(1'b0);
            spi_ncs = 1; #200;
        end
    endtask
    task spi_abort_write(input [13:0] addr);
        integer i, b;
        begin
            spi_ncs = 0; #100;
            spi_bit(1'b0); spi_bit(1'b1);
            for (i = 13; i >= 0; i = i - 1) spi_bit(addr[i]);
            for (b = 0; b < 16; b = b + 1) spi_bit(1'b0);
            spi_ncs = 1; #200;
        end
    endtask
    task spi_abort_write_single(input [14:0] addr);
        integer i, b;
        begin
            spi_ncs = 0; #100;
            spi_bit(1'b0);
            for (i = 14; i >= 0; i = i - 1) spi_bit(addr[i]);
            for (b = 0; b < 16; b = b + 1) spi_bit(1'b0);
            spi_ncs = 1; #200;
        end
    endtask
    task spi_wr(input [14:0] addr, input [31:0] data);
        integer i;
        begin
            spi_ncs = 0; #200;
            for (i = 15; i >= 0; i = i - 1) begin if (i == 15) spi_bit(1'b0); else spi_bit(addr[i]); end
            for (i = 31; i >= 0; i = i - 1) spi_bit(data[i]);
            spi_ncs = 1; #300;
        end
    endtask
    reg [31:0] spi_rd;
    task spi_read(input [14:0] addr);
        integer i;
        begin
            spi_rd = 0;
            spi_ncs = 0; #200;
            // header: bit15 = 0 (read), bits14:0 = addr
            spi_bit(1'b1);
            for (i = 14; i >= 0; i = i - 1) spi_bit(addr[i]);
            // 8 dummy clocks
            for (i = 0; i < 8; i = i + 1) spi_bit(1'b0);
            // 32 data bits
            for (i = 31; i >= 0; i = i - 1) begin
                spi_bit(1'b0);
                spi_rd[i] = miso_bit;
            end
            spi_ncs = 1; #300;
        end
    endtask
