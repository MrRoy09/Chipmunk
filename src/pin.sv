// PIN: one chip pin, both directions.
//
// Input: two-flop synchroniser, then level and one-cycle rise/fall pulses.
// Always listening, also while driving, so it sees what is really on the wire.
// Output: drives out while oe is high. With open_drain it only ever pulls low;
// a 1 is sent by letting go. Reset lets go.

`default_nettype none

module pin (
    input  wire clk,
    input  wire rst_n,       // synchronous, active low
    input  wire open_drain,
    input  wire out,
    input  wire oe,
    output wire level,
    output wire rise,
    output wire fall,
    input  wire pad_in,      // asynchronous
    output reg  pad_out,
    output reg  pad_oe
);

  reg sync1, sync2, previous;

  assign level = sync2;
  assign rise  = sync2 && !previous;
  assign fall  = !sync2 && previous;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      // 1s match an idle-high wire, so leaving reset is not a falling edge.
      {sync1, sync2, previous} <= '1;
      pad_out <= 1'b1;
      pad_oe  <= 1'b0;
    end else begin
      sync1    <= pad_in;
      sync2    <= sync1;
      previous <= sync2;
      // pad_out stays 0 in open drain, so letting go can never glitch a 1.
      pad_out  <= out && !open_drain;
      pad_oe   <= oe && !(open_drain && out);
    end
  end

endmodule
