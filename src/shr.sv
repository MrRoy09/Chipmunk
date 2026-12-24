// SHR: 8-bit shift register, serial <-> parallel.
//
// load takes data_in and wins over shift. Each shift moves one bit out towards
// dout and takes din into the empty end. lsb_first picks the direction.
// start_bit inserts one extra 0 ahead of the byte (UART start bit).
// A load while empty is high finds no byte waiting: it fills the register with 1s and
// inserts no 0, so the line stays idle.
//
// data_out is the byte as it will be after this clock: with a shift, it already holds the bit
// coming in. So the RX FIFO may take the byte in the clock of its last shift.
//
// match is 1 while every bit that match_mask picks equals the same bit of match_value.
// It looks at the register on every clock, so it is only "this byte" at the moment a
// byte is complete, and finds a pattern in a bit stream at any other time. With the
// mask at 0, as after reset, it is always 1.

`default_nettype none

module shr (
    input  wire       clk,
    input  wire       rst_n,      // synchronous, active low
    input  wire       lsb_first,
    input  wire       start_bit,
    input  wire       load,
    input  wire       shift,
    input  wire       din,
    input  wire       empty,      // data_in is not a byte
    input  wire [7:0] data_in,
    input  wire [7:0] match_value,
    input  wire [7:0] match_mask,
    output wire       dout,
    output wire [7:0] data_out,
    output wire       match
);

  reg [7:0] bits;
  reg       lead;  // the extra bit, always at the exit end

  wire exit_bit = lsb_first ? bits[0] : bits[7];
  wire [7:0] shifted = lsb_first ? {din, bits[7:1]} : {bits[6:0], din};

  assign dout     = start_bit ? lead : exit_bit;
  assign data_out = shift && !load ? shifted : bits;
  assign match    = ((bits ^ match_value) & match_mask) == 8'd0;

  // Resets to all 1s so an idle line sits high.
  always_ff @(posedge clk) begin
    if (!rst_n) begin
      bits <= '1;
      lead <= 1'b1;
    end else if (load) begin
      bits <= empty ? 8'hFF : data_in;
      lead <= empty;
    end else if (shift) begin
      bits <= shifted;
      lead <= exit_bit;
    end
  end

endmodule
