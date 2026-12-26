// The chip as the I2C controller of trial/i2c_host.py, and a device that works from a script.
// +script= has a list of parts: how many bytes, the bytes the host queues, the bytes that must
// then be on the wire (to a read, the device's own). Each part begins with a start; one of 0
// bytes makes a stop. FFFF ends the list. The device samples the wire itself: what it heard, and
// what the chip stored, must both be the bytes of the script.
`default_nettype none
`timescale 1ns / 1ps

module i2c_script_tb;
  `include "wires.svh"
  wire scl = pads[4], sda = pads[5];
  reg [15:0] sends[8192], want[8192];
  integer nwant = 0;  // bytes the script has for the wire so far

  // ---- the device ----
  reg [7:0] sr, cur;
  reg active = 0, address = 0, reading = 0, sending = 0, acked = 0;
  integer nbit = 0, starts = 0, stops = 0, seen = 0;
  always @(negedge sda) if (scl === 1'b1) begin active = 1; address = 1; nbit = 0; sending = 0; ext_oe[5] = 0; starts = starts + 1; end
  always @(posedge sda) if (scl === 1'b1 && active) begin active = 0; stops = stops + 1; end
  always @(posedge scl) if (active) begin
    if (nbit < 8) sr = {sr[6:0], sda}; else acked = !sda;
    nbit = nbit + 1;
    if (nbit == 8) begin
      if (seen >= nwant || sr !== want[seen][7:0]) $fatal(1, "byte %0d on the wire is %h, the script has %h", seen, sr, want[seen]);
      seen = seen + 1;
      if (address) reading = sr[0];
    end
  end
  always @(negedge scl) if (active) #300 begin
    if (nbit == 8) ext_oe[5] = address || !reading;  // acknowledge
    else if (nbit == 9) begin
      nbit = 0;
      sending = reading && (address || acked);
      address = 0;
      if (sending) cur = want[seen][7:0];
      ext_oe[5] = sending && !cur[7];
    end else ext_oe[5] = sending && !cur[7 - nbit];
  end

  // ---- the host: it reads every byte as it comes ----
  integer nheard = 0;
  reg [7:0] hb;
  always @(negedge clk) if (rst_n && !rx_empty[2]) begin
    take(2, hb);
    if (hb !== want[nheard][7:0]) $fatal(1, "byte %0d: the chip has %h, the wire had %h", nheard, hb, want[nheard]);
    nheard = nheard + 1;
  end
  reg [15:0] v;
  integer fd, r, n, i, parts = 0, halts = 0;
  reg [1023:0] path;
  initial begin
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(50000);
    r = $fscanf(fd, "%h\n", n);
    while (n != 16'hFFFF) begin
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", v); sends[i] = v; end
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", v); want[nwant + i] = v; end
      nwant = nwant + n;
      @(negedge clk);
      for (i = 0; i < n; i = i + 1) begin  // a FIFO holds 8: go, then the rest as it empties
        if (i == 8) pulse_go(2);
        send(2, sends[i][7:0]);
      end
      if (n <= 8) pulse_go(2);
      if (n > 0) parts = parts + 1; else halts = halts + 1;
      if (n > 0) while (nheard < nwant) @(negedge clk);
      pause(30000);
      if (n == 0) pause(100000);  // the bus rests
      if (starts != parts || stops != halts) $fatal(1, "%0d starts and %0d stops, want %0d and %0d", starts, stops, parts, halts);
      r = $fscanf(fd, "%h\n", n);
    end
    if (seen != nwant || active) $fatal(1, "%0d of %0d bytes on the wire", seen, nwant);
    $display("%0d starts, %0d stops, %0d bytes; the device and the chip have every one", starts, stops, seen);
    $finish;
  end
endmodule
