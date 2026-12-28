// The blind trial's board. The chip, as RTL or as the netlist, is reached through its pins only.
// With IDEAL there is no chip: the test's own model of the near end drives what the chip would.
`default_nettype none
`timescale 1ns / 1ps

module tb;
  real half = 8.334;  // 60 MHz; +half= gives another clock
  reg clk = 0, rst_n = 0;
  reg [2:0] spi = 3'b001;                           // the host: MOSI, SCK, CS_N
  reg [4:0] ext_in = 5'h1F;                         // the far end on IN 0 to 4
  reg [7:0] ext_oe = 0, ext_out = 0, pull = 8'hFF;  // the far end on the PINs, and each wire's resistor
  initial if ($value$plusargs("half=%f", half)) $display("clock: half a period is %0.3f ns", half);
  always #(half) clk = ~clk;

  wire [7:0] uio_in;
`ifdef IDEAL
  reg [7:0] uo_out = 0, uio_out = 0, uio_oe = 0;
`else
  wire [7:0] uo_out, uio_out, uio_oe;
  tt_um_mrroy09_chipmunk chip (.ui_in({ext_in, spi}), .uo_out, .uio_in, .uio_out, .uio_oe, .ena(1'b1), .clk, .rst_n);
`endif
  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_pad
      assign uio_in[i] = uio_oe[i] ? uio_out[i] : ext_oe[i] ? ext_out[i] : pull[i];
    end
  endgenerate

  // Single wires, so cocotb can wait for their edges.
  wire miso = uo_out[0];
  wire p0 = uio_in[0], p1 = uio_in[1], p2 = uio_in[2], p3 = uio_in[3];
  wire p4 = uio_in[4], p5 = uio_in[5], p6 = uio_in[6], p7 = uio_in[7];
  wire in0 = ext_in[0], in1 = ext_in[1], in2 = ext_in[2], in3 = ext_in[3], in4 = ext_in[4];
  wire out0 = uo_out[1], out1 = uo_out[2], out2 = uo_out[3], out3 = uo_out[4];
  wire out4 = uo_out[5], out5 = uo_out[6], out6 = uo_out[7];

  // Every change of the 20 wires goes to the file +rec=: PIN 0 to 7, IN 0 to 4, OUT 0 to 6.
  wire [19:0] watch = {uo_out[7:1], ext_in, uio_in};
  integer rec_fd;
  reg [1023:0] rec_path;
  initial begin
    if (!$value$plusargs("rec=%s", rec_path)) $fatal(1, "need +rec=file");
    rec_fd = $fopen(rec_path, "w");
    $fdisplay(rec_fd, "0 %b", watch);
  end
  always @(watch) $fdisplay(rec_fd, "%0.3f %b", $realtime, watch);
endmodule
