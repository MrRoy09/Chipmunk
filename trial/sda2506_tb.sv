// An SDA 2506 for trial/lanes.py: CLK pad 0, D pad 1, CE pad 3. A command is clocked in while CE is high;
// CE falling starts it: a write with D low, an erase with D high, and a read when its last bit was 0.
`default_nettype none
`timescale 1ns / 1ps
`define WIRES 16
`define WATCH {8'hFF, pads}

module sda2506_tb;
  `include "wires.svh"
  wire sck = pads[0], d = pads[1], ce = pads[3];
  reg [7:0] cells[128];
  reg [15:0] command;
  reg reading = 0;
  realtime began;
  integer at, writes = 0, erases = 0, reads = 0;
  always @(posedge sck) if (rst_n && ce) command = {d, command[15:1]};
  always @(negedge ce) if (rst_n) begin
    began = $realtime; at = 0; reading = !command[15];
    if (reading) reads = reads + 1;
    else if (d) begin cells[command[14:8]] = 8'hFF; erases = erases + 1; end
    else begin cells[command[14:8]] = cells[command[14:8]] & command[7:0]; writes = writes + 1; end
  end
  always @(negedge sck) if (rst_n && !ce && reading) begin
    #1000 ext[1] = 0; ext_oe[1] = at < 8 && !cells[command[14:8]][at]; at = at + 1;
  end
  always @(posedge ce) if (rst_n) begin
    ext_oe[1] = 0;
    if (!reading && $realtime - began < 15e6) $fatal(1, "only %0.0f ns to write", $realtime - began);
  end
  task done;
    if (erases != 1 || writes != 1 || reads != 1) $fatal(1, "%0d erases, %0d writes, %0d reads", erases, writes, reads);
  endtask
  `include "lanes_host.svh"
endmodule
