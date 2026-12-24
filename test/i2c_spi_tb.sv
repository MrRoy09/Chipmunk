// An I2C controller at 400 kHz and an SPI chip, with test/i2c_spi_config.py between them. Every
// I2C write must arrive as one SPI transfer, and reads must fetch what the SPI chip said.
`default_nettype none
`timescale 1ns / 1ps

module i2c_spi_tb;
  reg scl = 1, sda = 1, miso = 1;
  wire bus;
  wire [7:0] pads = {5'h1F, bus, scl, 1'b1};
  `define INS {2'b11, miso, 2'b11}
  `include "bench.svh"
  `include "i2c_controller.svh"

  // ---- the SPI chip ----
  wire cs = pad_oe[3] ? pad_out[3] : 1'b1, sck = dut.only_out[3], mosi = dut.only_out[4];
  reg [7:0] heard[16], reply[16], sr, out;
  integer transfers = 0, nbit = 0;
  always @(negedge cs) if (rst_n) begin
    if (sck) $fatal(1, "SCK high at the start");
    nbit = 0; out = reply[0]; #15 miso = out[7];
  end
  always @(posedge sck) begin
    if (cs) $fatal(1, "a clock without CS");
    sr = {sr[6:0], mosi}; nbit = nbit + 1;
    if (nbit % 8 == 0) heard[nbit/8-1] = sr;
  end
  always @(negedge sck) begin
    out = nbit % 8 ? out << 1 : reply[nbit/8%16];
    #15 miso = out[7];
  end
  always @(posedge cs) if (rst_n && $time > 20000) begin
    if (nbit % 8 != 0 || sck) $fatal(1, "CS rose inside a byte");
    transfers = transfers + 1;
  end

  reg [7:0] w[16], v;
  reg ok, again;
  integer r, i, n, part, bytes = 0;
  initial begin
    setup;
    #5000;
    if (!cs || transfers != 0) $fatal(1, "not quiet after setup");
    for (r = 0; r < 30; r = r + 1) begin
      if (r % 5 == 1) begin  // someone else's transfer, with our address as data
        start; put(8'h40 | 8'($urandom_range(1)), ok); put(8'h84, ok); stop;
      end
      n = r % 16 == 3 ? 0 : 1 + $urandom_range(15);
      for (i = 0; i < 16; i = i + 1) begin w[i] = $urandom; reply[i] = $urandom; end
      again = $urandom;
      transfers = 0;
      start; put(8'h84, ok);
      if (!ok) $fatal(1, "round %0d: no answer", r);
      for (i = 0; i < n; i = i + 1) begin
        put(w[i], ok);
        if (cs) $fatal(1, "round %0d: CS up after byte %0d", r, i);
      end
      if (!again) begin
        stop;
        if (!cs || transfers != 1) $fatal(1, "round %0d: %0d transfers", r, transfers);
      end
      // fetch the answers in one read or two
      part = n > 1 && r % 3 == 0 ? 1 + $urandom_range(n - 2) : n;
      for (i = 0; i < n; i = i + 1) begin
        if (i == 0 || i == part) begin start; put(8'h85, ok); if (!ok) $fatal(1, "no answer to a read"); end
        get(i != part - 1 && i != n - 1, v);
        if (v !== reply[i]) $fatal(1, "round %0d: read %h as byte %0d, want %h", r, v, i, reply[i]);
        if (!cs) $fatal(1, "CS low in a read");
        if (i == part - 1 || i == n - 1) stop;
      end
      if (n == 0 && again) stop;
      if (transfers != 1 || nbit != 8 * n) $fatal(1, "round %0d: %0d transfers, the last of %0d bits, want %0d bytes", r, transfers, nbit, n);
      for (i = 0; i < n; i = i + 1) if (heard[i] !== w[i]) $fatal(1, "round %0d: SPI got %h, want %h", r, heard[i], w[i]);
      if (tx_empty !== 6'h3F || rx_empty !== 6'h3F) $fatal(1, "round %0d: bytes left over", r);
      bytes = bytes + n;
    end
    $display("i2c spi: PASS (%0d I2C writes, each one SPI transfer; %0d bytes both ways, host silent)", r, bytes);
    $finish;
  end
endmodule
