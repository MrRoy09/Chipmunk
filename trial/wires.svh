// For the trial's testbenches: the fabric with its 8 PINs on 8 wires, each pulled up.
// The far end drives wire n with ext[n] while ext_oe[n] is set, and the 5 input-only pins with ins.
// trial/judge.py gives `WATCH to sigrok: `WIRES wires, the 8 PINs unless the testbench says otherwise.
  wire [7:0] pads;
  reg [7:0] ext = 0, ext_oe = 0;
  reg [4:0] ins = 5'h1F;
  `define INS ins
  `include "bench.svh"
  for (genvar w = 0; w < 8; w++) begin : g_wire
    assign pads[w] = pad_oe[w] ? pad_out[w] : ext_oe[w] ? ext[w] : 1'b1;
  end
  `ifndef WATCH
    `define WATCH pads
  `endif
  `ifndef WIRES
    `define WIRES 8
  `endif
  wire [`WIRES-1:0] watch = `WATCH;
  `include "record.svh"
  // bench.svh's tasks must begin as the clock falls.
  task pause(input real ns);
    begin #(ns); @(negedge clk); end
  endtask
