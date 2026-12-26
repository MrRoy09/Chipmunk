// A ROM and an address latch on the bus of an 8048, which the chip plays. +rom= has for each fetch the address,
// what is there, and the bytes for lanes 5 to 0; FFFF ends it. The chip must have read every byte.
// D0 to D7 pads 0 to 7, then ALE, PSEN, A8, A9 and A10, A11 on OUTs 0 to 3, 5 and 6.
`default_nettype none
`timescale 1ns / 1ps
`define WIRES 16
`define WATCH {1'b1, dut.only_out, pads}

module mcs48_tb;
  `include "wires.svh"
  wire ale = dut.only_out[0], psen = dut.only_out[1];
  reg [7:0] rom[4096];
  reg [11:0] latched;
  realtime moved = 0;
  always @(pads) moved = $realtime;
  always @(negedge ale) if (rst_n && pad_oe != 0) begin
    if ($realtime - moved < 100) $fatal(1, "the address came %0.0f ns before ALE fell", $realtime - moved);
    latched = {dut.only_out[6:5], dut.only_out[3:2], pads};
    #80 if (pads !== latched[7:0]) $fatal(1, "the address did not stay after ALE");
  end
  always @(negedge psen) if (rst_n && !ale) begin
    if (pad_oe != 0) $fatal(1, "the chip still drives the bus");
    if (latched[11:8] !== {dut.only_out[6:5], dut.only_out[3:2]}) $fatal(1, "the high address moved");
    #200 ext = rom[latched]; ext_oe = 8'hFF;
  end
  always @(posedge psen) #50 ext_oe = 0;
  always @(posedge clk) if (rst_n && |(pad_oe & ext_oe)) $fatal(1, "both drive the bus");

  integer fd, r, n = 0, i, k;
  reg [1023:0] path;
  reg [15:0] a, d, address[64];
  reg [7:0] b[64][6], x, y, z;
  initial begin
    setup;
    if (!$value$plusargs("rom=%s", path)) $fatal(1, "need +rom=file");
    fd = $fopen(path, "r");
    r = $fscanf(fd, "%h\n", a);
    while (a != 16'hFFFF) begin
      r = $fscanf(fd, "%h\n", d); rom[a] = d; address[n] = a;
      for (k = 5; k >= 0; k = k - 1) begin r = $fscanf(fd, "%h\n", x); b[n][k] = x; end
      n = n + 1;
      r = $fscanf(fd, "%h\n", a);
    end
    pause(5000);
    fork
      for (i = 0; i < n; i = i + 1) for (k = 5; k >= 0; k = k - 1) send(k, b[i][k]);
      begin : host
        integer m;
        for (m = 0; m < n; m = m + 1) begin
          while (rx_empty[0] || rx_empty[2] || rx_empty[4]) @(negedge clk);
          take(0, x); take(2, y); take(4, z);
          if ({z[0], z[1], y[0], y[1], y[2], x[0], x[1], x[2]} !== rom[address[m]])
            $fatal(1, "fetch %0d from %h: the chip read %b %b %b, the ROM has %h", m, address[m], x[2:0], y[2:0], z[1:0], rom[address[m]]);
        end
      end
    join
    pause(2000);
    $display("%0d fetches; the chip read what the ROM has", n);
    $finish;
  end
endmodule
