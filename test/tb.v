`default_nettype none
`timescale 1ns / 1ps

/* This testbench just instantiates the module and makes some convenient wires
   that can be driven / tested by the cocotb test.py.
*/
module tb ();

  // Dump the signals to a FST file. You can view it with gtkwave or surfer.
  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end

  // Wire up the inputs and outputs:
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [4:0] ext_in = 5'h1F;  // what partner chips drive on IN 0 to 4
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;

  // The board: every uio pin has a pull-up and may be driven by a partner chip.
  reg [7:0] ext_oe = 8'h00;
  reg [7:0] ext_out = 8'h00;
  tri1 [7:0] uio_in;
  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_pad
      assign uio_in[i] = uio_oe[i] ? uio_out[i] : 1'bz;
      assign uio_in[i] = ext_oe[i] ? ext_out[i] : 1'bz;
    end
  endgenerate
  // Single wires, so cocotb can wait for their edges.
  wire p0 = uio_in[0], p1 = uio_in[1], p2 = uio_in[2], p3 = uio_in[3];
  wire in0 = ext_in[0], in1 = ext_in[1], in2 = ext_in[2], in3 = ext_in[3], in4 = ext_in[4];
  wire out0 = uo_out[1], out1 = uo_out[2], out2 = uo_out[3];
  wire out3 = uo_out[4], out4 = uo_out[5], out5 = uo_out[6], out6 = uo_out[7];
  wire p4 = uio_in[4], p5 = uio_in[5], p6 = uio_in[6], p7 = uio_in[7];

  // Replace tt_um_example with your module name:
  tt_um_mrroy09_chipmunk user_project (
      .ui_in  ({ext_in, ui_in[2:0]}),  // Dedicated inputs
      .uo_out (uo_out),   // Dedicated outputs
      .uio_in (uio_in),   // IOs: Input path
      .uio_out(uio_out),  // IOs: Output path
      .uio_oe (uio_oe),   // IOs: Enable path (active high: 0=input, 1=output)
      .ena    (ena),      // enable - goes high when design is selected
      .clk    (clk),      // clock
      .rst_n  (rst_n)     // not reset
  );

endmodule
