// SHR: 8-bit shift register, serial <-> parallel.
//
// load takes data_in and wins over shift. Each shift moves one bit out towards
// dout and takes din into the empty end. lsb_first picks the direction.
// start_bit inserts one extra 0 ahead of the byte (UART start bit).

`default_nettype none

module shr (
    input  wire       clk,
    input  wire       rst_n,      // synchronous, active low
    input  wire       lsb_first,
    input  wire       start_bit,
    input  wire       load,
    input  wire       shift,
    input  wire       din,
    input  wire [7:0] data_in,
    output wire       dout,
    output wire [7:0] data_out
);

  reg [7:0] bits;
  reg       lead;  // the extra bit, always at the exit end

  wire exit_bit = lsb_first ? bits[0] : bits[7];

  assign dout     = start_bit ? lead : exit_bit;
  assign data_out = bits;

  // Resets to all 1s so an idle line sits high.
  always_ff @(posedge clk) begin
    if (!rst_n) begin
      bits <= '1;
      lead <= 1'b1;
    end else if (load) begin
      bits <= data_in;
      lead <= 1'b0;
    end else if (shift) begin
      bits <= lsb_first ? {din, bits[7:1]} : {bits[6:0], din};
      lead <= exit_bit;
    end
  end

endmodule
