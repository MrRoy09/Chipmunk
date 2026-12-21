// CRC against the published check values (the CRC of "123456789"), then random
// polynomials and messages of every width against long division.
`default_nettype none
`timescale 1ns / 1ps

module crc_tb;
  reg clk = 0, rst_n = 0;
  always #5 clk = ~clk;
  reg [15:0] poly = 0;
  reg ones = 0, invert = 0, clear = 0, en = 0, send = 0, din = 0;
  wire out, zero;
  crc dut (.*);

  reg [15:0] got, want, p;
  reg m[400];  // the message, then room for the remainder
  reg copy[400];
  integer i, k, r, w, n, damage;

  // One bit, sometimes after a pause in which nothing may change.
  task step(input b);
    begin
      din = b;
      repeat ($urandom_range(2)) @(negedge clk);
      if (!send) begin #1 if (out !== b) $fatal(1, "din does not pass through"); end
      en = 1; @(negedge clk) en = 0;
    end
  endtask
  task start;
    begin send = 0; clear = 1; en = $urandom; din = 1; @(negedge clk) {clear, en} = 0; end
  endtask
  task collect(input integer width);
    begin
      send = 1; got = 0;
      for (i = 0; i < width; i = i + 1) begin #1 got = {got[14:0], out}; step($urandom); end
    end
  endtask

  // want is the CRC in the order it goes over the wire.
  task known(input integer width, input [15:0] pol, input o, x, lsb_first, input [15:0] value);
    reg [71:0] text;
    begin
      text = "123456789"; poly = pol << (16 - width); ones = o; invert = x;
      start;
      for (i = 0; i < 72; i = i + 1) step(lsb_first ? text[8*(8-i/8)+i%8] : text[71-i]);
      collect(width);
      if (got !== value) $fatal(1, "CRC-%0d %h: got %h, want %h", width, pol, got, value);
    end
  endtask

  initial begin
    repeat (2) @(negedge clk);
    rst_n = 1;
    known(15, 16'h4599, 0, 0, 0, 16'h059E);  // CAN
    known(16, 16'h1021, 0, 0, 0, 16'h31C3);  // XMODEM
    known(16, 16'h1021, 1, 0, 0, 16'h29B1);  // CCITT
    known( 8, 16'h0007, 0, 0, 0, 16'h00F4);  // SMBus
    known( 7, 16'h0009, 0, 0, 0, 16'h0075);  // SD card
    // Lowest bit first on the wire, so the published value is reversed.
    known(16, 16'h8005, 1, 1, 1, 16'h132D);  // USB data, B4C8
    known( 5, 16'h0005, 1, 1, 1, 16'h0013);  // USB token, 19
    known( 8, 16'h0031, 0, 0, 1, 16'h0085);  // 1-Wire, A1
    known(16, 16'h8005, 1, 0, 1, 16'hECD2);  // Modbus, 4B37

    invert = 0;
    for (r = 0; r < 600; r = r + 1) begin
      w = 1 + r % 16;
      p = ($urandom & (16'hFFFF >> (16 - w))) | 1;
      n = 1 + $urandom_range(200);
      ones = $urandom;
      poly = p << (16 - w);
      for (i = 0; i < 400; i = i + 1) m[i] = i < n ? $urandom : 0;
      // Starting from 1s is the same as inverting the first w bits (with the room after).
      for (i = 0; i < 400; i = i + 1) copy[i] = m[i] ^ (ones && i < w);
      for (i = 0; i < n; i = i + 1)
        if (copy[i]) for (k = 1; k <= w; k = k + 1) copy[i+k] = copy[i+k] ^ p[w-k];
      want = 0;
      for (i = 0; i < w; i = i + 1) want = {want[14:0], copy[n+i]};
      start;
      for (k = 0; k < n; k = k + 1) step(m[k]);
      collect(w);
      if (got !== want) $fatal(1, "width %0d poly %h, %0d bits: got %h, want %h", w, p, n, got, want);
      if (!zero) $fatal(1, "not empty after sending");
      // Receiving: message and CRC leave zero, one wrong bit does not.
      damage = r % 2 ? $urandom_range(n + w - 1) : -1;
      start;
      for (k = 0; k < n + w; k = k + 1) step((k < n ? m[k] : want[n+w-1-k]) ^ (k == damage));
      if (zero !== (damage < 0)) $fatal(1, "width %0d poly %h: zero is %b, damaged bit %0d", w, p, zero, damage);
    end
    $display("crc: PASS (9 published checksums, 600 random ones of 1 to 16 bits)");
    $finish;
  end
endmodule
