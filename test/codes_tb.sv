// For test/codes.py. Plays the bytes of +zero= on lane 0, and of +one= on lane 1 if given, and writes
// every change of the first two PINs to +rec=. +display: a TM1637 display listens on them.
// Or, with +replay=, puts such a record on in2, at +speed= times its speed, and prints what lane 2 records.
`default_nettype none
`timescale 1ns / 1ps

module codes_tb;
  reg in2 = 1, dio_low = 0;
  wire [7:0] pads;
  `define INS {2'b11, in2, 2'b11}
  `include "bench.svh"
  // The board: a resistor to the supply, or with +low to ground, holds a wire that nobody drives.
  wire up = !$test$plusargs("low");
  assign pads = {6'h3F, pad_oe[1] ? pad_out[1] & ~dio_low : up & ~dio_low, pad_oe[0] ? pad_out[0] : up};

  // ---- the display, from its data sheet: takes a bit as CLK rises, and pulls DIO low from the end of
  // the 8th clock to the end of the 9th. At least 0.4 us of each level of CLK, 0.1 us of still DIO around its rise.
  wire clk_w = pads[0], dio = pads[1];
  reg listening = 0;
  integer bits = 0;
  reg [7:0] v;
  realtime rose = 0, fell = 0, moved = 0;
  always @(dio) if ($test$plusargs("display") && dut.run != 0) begin
    if (clk_w && $realtime - rose < 100) $fatal(1, "DIO moved too soon after CLK rose");
    if (clk_w && !dio) begin listening = 1; bits = 0; $display("start"); end
    else if (clk_w && listening) begin
      if (bits != 1) $fatal(1, "a stop after %0d bits", bits);  // the clock of the stop itself
      listening = 0; $display("stop");
    end
    moved = $realtime;
  end
  always @(posedge clk_w) if (listening) begin
    if ($realtime - fell < 400 || $realtime - moved < 100) $fatal(1, "CLK rose too soon");
    rose = $realtime; v = {dio, v[7:1]}; bits = bits + 1;
    if (bits == 8) $display("byte %02x", v);
    if (bits == 9 && dio) $fatal(1, "the acknowledge does not get through");
  end
  always @(negedge clk_w) if (listening) begin
    if (bits > 0 && $realtime - rose < 400) $fatal(1, "CLK was high too short");
    fell = $realtime;
    if (bits == 8) #200 dio_low = 1;
    if (bits == 9) begin bits = 0; #200 dio_low = 0; end
  end

  // ---- the record, from the moment the chip runs
  integer fd[2], rec, r, bit_n = 0, idle_us = 0;
  reg [1023:0] path;
  reg [7:0] a, b;
  reg [1:0] w;
  real t, speed;
  realtime t0;
  reg recording = 0;
  always @(pads[1:0]) if (recording) $fdisplay(rec, "%0.3f %b", $realtime - t0, pads[1:0]);

  always @(negedge clk) if (dut.run != 0 && !rx_empty[2] && !rx_pop[2]) begin
    $display("got %0.0f %02x", $realtime, rx_data[23:16]);
    rx_pop[2] = 1; @(negedge clk) rx_pop[2] = 0;
  end

  initial begin
    if ($value$plusargs("replay=%s", path)) begin
      fd[0] = $fopen(path, "r");
      r = $value$plusargs("speed=%f", speed);
      r = $fscanf(fd[0], "%f %b\n", t, w);
      in2 = w[0];
      setup;
      t0 = $realtime;
      while ($fscanf(fd[0], "%f %b\n", t, w) == 2) begin
        #(t0 + t / speed - $realtime) in2 = w[0];
      end
    end else begin
      if (!$value$plusargs("rec=%s", path)) $fatal(1, "need +rec=file or +replay=file");
      rec = $fopen(path, "w");
      fork
        setup;
        begin wait (dut.run != 0); t0 = $realtime; recording = 1; $fdisplay(rec, "0 %b", pads[1:0]); end
      join
      r = $value$plusargs("zero=%s", path); fd[0] = $fopen(path, "r");
      fd[1] = $value$plusargs("one=%s", path) ? $fopen(path, "r") : 0;
      while ($fscanf(fd[0], "%h\n", a) == 1) begin
        send(0, a);
        if (fd[1] != 0) begin r = $fscanf(fd[1], "%h\n", b); send(1, b); end
      end
      while (!tx_empty[0]) @(negedge clk);
    end
    r = $value$plusargs("tail=%d", idle_us);  // the last byte, and the recorder's quiet time
    #(idle_us * 1000.0);
    if (recording) $fdisplay(rec, "%0.3f %b", $realtime - t0, pads[1:0]);
    $display("end");
    $finish;
  end
endmodule
