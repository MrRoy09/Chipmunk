// CNT: programmable counter.
//
// Counts 0..period while en is high, so N cycles means period = N-1.
// start loads start_value and wins over en. tick is high for the one enabled
// cycle in which count is at period, so counters chain with tick -> en.

`default_nettype none

module cnt (
    input  wire        clk,
    input  wire        rst_n,        // synchronous, active low
    input  wire [15:0] period,
    input  wire [15:0] start_value,
    input  wire        start,
    input  wire        en,
    output wire        tick
);

  reg [15:0] count;

  wire at_period = count == period;

  // Gated by en: a chained counter waits at period for many clocks but must
  // tick for only one of them.
  assign tick = en && at_period;

  always_ff @(posedge clk) begin
    if (!rst_n)     count <= '0;
    else if (start) count <= start_value;
    else if (en)    count <= at_period ? '0 : count + 1'b1;
  end

endmodule
