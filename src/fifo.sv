// FIFO: byte queue between the host and a shift register.
//
// data_out always shows the oldest byte; pop moves on to the next one.
// A push while full and a pop while empty are ignored. clear drops everything
// waiting, and wins over push and pop.

`default_nettype none

module fifo #(
    parameter int DEPTH = 8  // power of two
) (
    input  wire       clk,
    input  wire       rst_n,  // synchronous, active low
    input  wire       clear,
    input  wire       push,
    input  wire [7:0] data_in,
    input  wire       pop,
    output wire [7:0] data_out,
    output wire       empty,
    output wire       full
);

  localparam int AW = $clog2(DEPTH);

  reg [7:0] mem[DEPTH];
  // One bit wider than the address, so full and empty look different.
  reg [AW:0] wr, rd;

  assign empty    = wr == rd;
  assign full     = wr == {~rd[AW], rd[AW-1:0]};
  assign data_out = mem[rd[AW-1:0]];

  always_ff @(posedge clk) begin
    if (!rst_n || clear) begin
      wr <= '0;
      rd <= '0;
    end else begin
      if (push && !full) wr <= wr + 1'b1;
      if (pop && !empty) rd <= rd + 1'b1;
    end
  end

  always_ff @(posedge clk) if (push && !full) mem[wr[AW-1:0]] <= data_in;

endmodule
