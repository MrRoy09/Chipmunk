// For the players of trial/lanes.py that only send. The script is explained in lanes_host.svh.
// sigrok gets the PINs as wires 0 to 7 and the OUTs as wires 8 to 14.
`default_nettype none
`timescale 1ns / 1ps
`define WIRES 16
`define WATCH {1'b1, outs, pads}

module lanes_tb;
  wire [6:0] outs;
  `include "wires.svh"
  assign outs = dut.only_out;
  task done; begin end endtask
  `include "lanes_host.svh"
endmodule
