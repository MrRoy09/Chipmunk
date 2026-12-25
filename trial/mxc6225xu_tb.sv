// The chip sets the sensor up, then reads three registers after a start with no stop before it.
`default_nettype none
`timescale 1ns / 1ps
`define DEVICE 7'h15

module mxc6225xu_tb;
  `include "wires.svh"
  `include "i2c_device.svh"
  `include "i2c_bench.svh"
  initial begin mem[0] = 37; mem[1] = 200; mem[2] = 8'h95; end
  initial begin
    open;
    part(1); part(0);  // write register 3
    if (mem[3] !== 8'h45 || starts != 1 || stops != 1) $fatal(1, "register 3 is %h after %0d starts and %0d stops", mem[3], starts, stops);
    part(1);           // say where to read
    part(1);           // read, after a new start
    if (starts != 3 || stops != 1) $fatal(1, "%0d starts and %0d stops before the read is over", starts, stops);
    part(0);
    if (nheard != 9 || stops != 2) $fatal(1, "%0d bytes heard, %0d stops", nheard, stops);
    for (i = 0; i < 3; i = i + 1) if (heard[6 + i] !== mem[i]) $fatal(1, "read %h, the sensor has %h", heard[6 + i], mem[i]);
    $display("the chip wrote one register and read three");
    $finish;
  end
endmodule
