// The chip as an S/PDIF sender. This end feeds it like a host and checks the rate: 128 cells a
// frame, so 64 cells are 625 clocks, and no pulse is shorter than 9 clocks or longer than 30.
`default_nettype none
`timescale 1ns / 1ps

module spdif_tb;
  `include "wires.svh"
  initial ext_oe[0] = 1;  // the line rests low until the chip drives it: no edge before the stream
  integer fd, r, n = 0, edges = 0;
  reg [1023:0] path;
  reg [7:0] b;
  realtime last = 0, first = 0, width;
  real off, early = 0, late = 0;
  integer ticks = 0, first_tick;
  always @(posedge clk) ticks = ticks + 1;
  always @(pads[0]) if (rst_n && first != 0 && $realtime != first) begin
    width = ($realtime - last) / CLK;
    if (width < 8.9 || width > 30.1) $fatal(1, "a pulse of %0.1f clocks", width);
    off = (ticks - first_tick) / 9.765625;  // in cells, from the first edge
    off = off - $floor(off + 0.5);
    if (off < early) early = off;
    if (off > late) late = off;
    last = $realtime;
  end
  initial begin
    setup;
    if (!$value$plusargs("bytes=%s", path)) $fatal(1, "need +bytes=file");
    fd = $fopen(path, "r");
    pause(20000);
    while ($fscanf(fd, "%h\n", b) == 1) begin
      @(negedge clk);
      send(0, b);
      n = n + 1;
      if (n == 8) begin pulse_go(0); @(pads[0]); first = $realtime; last = first; first_tick = ticks; end
    end
    while (!tx_empty[0]) @(negedge clk);
    pause(20000);
    // n bytes are n / 7 frames of 1250 clocks; the last byte is still on its way out
    width = ($realtime - first) / CLK / 1250;
    if (width < n / 7 - 2 || width > n / 7 + 2) $fatal(1, "%0d bytes took %0.2f frame times", n, width);
    if (late - early > 0.16) $fatal(1, "edges %0.3f of a cell apart", late - early);
    $display("%0d bytes in %0.2f frame times of 20.833 us; edges from %0.3f to %0.3f of a cell off their places", n, width, early, late);
    $finish;
  end
endmodule
