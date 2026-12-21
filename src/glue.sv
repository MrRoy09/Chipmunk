// GLUE: any function of 4 bits, with a registered output.
//
// lut[in] is the answer for each input combination. The register is the unit's
// memory (feed y back to an input), breaks combinational loops through the
// crossbar, and costs one clock.

`default_nettype none

module glue (
    input  wire        clk,
    input  wire        rst_n,  // synchronous, active low
    input  wire [15:0] lut,
    input  wire [ 3:0] in,
    output reg         y
);

  always_ff @(posedge clk) begin
    if (!rst_n) y <= 1'b0;
    else        y <= lut[in];
  end

endmodule
