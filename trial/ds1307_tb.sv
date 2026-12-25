// The chip sets the clock's 7 registers, then reads them after a start with no stop before it.
// The clock here does not tick.
`default_nettype none
`timescale 1ns / 1ps
`define DEVICE 7'h68

module ds1307_tb;
  `include "wires.svh"
  `include "i2c_device.svh"
  `include "i2c_bench.svh"
  initial begin
    open;
    part(1); part(0);  // set the time
    if (starts != 1 || stops != 1) $fatal(1, "%0d starts and %0d stops", starts, stops);
    part(1);           // say where to read
    part(1);           // read, after a new start
    if (starts != 3 || stops != 1) $fatal(1, "%0d starts and %0d stops before the read is over", starts, stops);
    part(0);
    if (nheard != 19 || stops != 2) $fatal(1, "%0d bytes heard, %0d stops", nheard, stops);
    for (i = 0; i < 7; i = i + 1)  // what was set (after address and place), what the clock has, what was read
      if (heard[2 + i] !== mem[i] || heard[12 + i] !== mem[i]) $fatal(1, "register %0d: set %h, has %h, read %h", i, heard[2 + i], mem[i], heard[12 + i]);
    $display("the chip set 7 registers and read them back");
    $finish;
  end
endmodule
