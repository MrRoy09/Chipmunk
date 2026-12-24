// An SPI controller and an I2C sensor, with test/spi_i2c_config.py between them: every SPI transfer
// must become one I2C transfer, and what was on the I2C bus must come back over SPI.
`default_nettype none
`timescale 1ns / 1ps

module spi_i2c_tb;
  localparam realtime HALF = 126.3;  // 4 MHz
  reg [7:0] out[32], back[32], sent[32];
  reg sck = 0, mosi = 0, cs = 1, fetch = 0, pull = 0;
  wire scl, sda;
  wire [7:0] pads = {2'b11, sda, scl, 2'b11, mosi, sck};
  `define INS {3'b111, fetch, cs}
  `include "bench.svh"
  assign scl = !(pad_oe[4] && !pad_out[4]);
  assign sda = !(pad_oe[5] && !pad_out[5]) && !pull;
  always @(posedge clk) if ((pad_oe[4] && pad_out[4]) || (pad_oe[5] && pad_out[5])) $fatal(1, "drove a 1");
  wire miso = pad_oe[2] ? pad_out[2] : 1'bz, busy = dut.only_out[3];

  // ---- the I2C sensor at 48: acknowledges, and gives data[] in a read ----
  reg [7:0] sr, wired[32], data[32];
  reg active = 0, reading = 0, mine = 0;
  integer nbit = 0, nbyte = 0, starts = 0, stops = 0, refuse = 99;  // refuse: which byte it does not acknowledge
  always @(negedge sda) if (scl) begin active = 1; nbit = 0; nbyte = 0; reading = 0; starts = starts + 1; end
  always @(posedge sda) if (scl && active) begin active = 0; stops = stops + 1; end
  always @(posedge scl) if (active) begin
    if (nbit < 8) sr = {sr[6:0], sda};
    else if (reading && nbyte > 1 && sda) reading = 0;  // the last byte
    nbit = nbit + 1;
  end
  always @(negedge scl) if (active) begin
    #300;
    if (nbit == 8) begin
      if (nbyte == 0) mine = sr[7:1] == 7'h48;
      wired[nbyte] = sr; nbyte = nbyte + 1;
      pull = mine && (nbyte == 1 || !reading) && nbyte < refuse;
    end else begin
      if (nbit == 9) begin nbit = 0; if (nbyte == 1) reading = mine && sr[0]; end
      pull = reading && !data[nbyte-1][7-nbit];
    end
  end

  task transfer(input integer n, input f);  // sends out[], receives back[]
    integer i, k;
    begin
      fetch = f; #100 cs = 0; #300;
      for (i = 0; i < n; i = i + 1) for (k = 7; k >= 0; k = k - 1) begin
        mosi = out[i][k];
        #HALF back[i][k] = miso; sck = 1;
        #HALF sck = 0;
      end
      #300 cs = 1; #300;
    end
  endtask
  integer r, i, n, kind, sending, refused = 0, bytes = 0;
  initial begin
    setup;
    #5000;
    if (busy || starts != 0) $fatal(1, "not quiet after setup");
    for (r = 0; r < 120; r = r + 1) begin
      n = 1 + $urandom_range(15);
      kind = r % 4;  // 0: write, 1: write, perhaps refused, 2: read, 3: nobody has this address
      starts = 0; stops = 0; refuse = kind == 1 ? 2 + $urandom_range(12) : 99;
      for (i = 0; i < 16; i = i + 1) begin
        out[i] = kind == 2 ? 8'hFF : $urandom; data[i] = $urandom;
      end
      out[0] = kind == 3 ? 8'h52 : kind == 2 ? 8'h91 : 8'h90;
      for (i = 0; i < 16; i = i + 1) sent[i] = out[i];
      if (kind == 2 && n == 1) n = 2;
      if (r % 7 == 0) begin transfer(0, 0); if (busy) $fatal(1, "an empty transfer started something"); end
      transfer(n, 0);
      if (!busy) $fatal(1, "round %0d: not busy", r);
      fork : until_done
        begin wait (!busy); disable until_done; end
        #800000 $fatal(1, "round %0d, kind %0d: still busy, %0d of %0d bytes, scl %b sda %b", r, kind, nbyte, n, scl, sda);
      join
      #100 if (!scl || !sda || starts != 1 || stops != 1) $fatal(1, "round %0d: %0d starts, %0d stops when done", r, starts, stops);
      sending = kind == 3 ? 1 : kind == 1 && refuse < n ? refuse : n;  // bytes that made it onto the bus
      if (sending < n) refused = refused + 1;
      if (nbyte != sending) $fatal(1, "round %0d: %0d bytes on the bus, want %0d", r, nbyte, sending);
      for (i = 0; i < sending; i = i + 1)
        if (wired[i] !== (kind == 2 && i > 0 ? data[i-1] : sent[i])) $fatal(1, "round %0d: byte %0d on the bus is %h", r, i, wired[i]);
      for (i = 0; i < 16; i = i + 1) out[i] = $urandom;
      transfer(n, 1);
      for (i = 0; i < n; i = i + 1)
        if (back[i] !== (i < sending ? wired[i] : 8'hFF)) $fatal(1, "round %0d: fetched %h as byte %0d", r, back[i], i);
      #3000 if (busy || starts != 1) $fatal(1, "round %0d: fetching started a transfer", r);
      bytes = bytes + sending;
      if (tx_empty !== 6'h3F || rx_empty !== 6'h3F) $fatal(1, "round %0d: bytes left over", r);
    end
    $display("spi i2c: PASS (%0d SPI transfers, each one I2C transfer, %0d of them refused; %0d bytes, all fetched again)", r, refused, bytes);
    $finish;
  end
endmodule
