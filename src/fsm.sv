// FSM: steps through a table of states written by the host.
//
// Row s sits at rows[18*s +: 18] and says what to do in state s:
//   {wait_sel[2:0], check_sel[2:0], yes[3:0], no[3:0], out[3:0]}
// Stay until in[wait_sel] is high, then go to yes if in[check_sel] is high,
// otherwise to no. out is driven for as long as the state lasts.
// Reset enters state 0. An all-zero table stays there with out low.

`default_nettype none

module fsm (
    input  wire            clk,
    input  wire            rst_n,  // synchronous, active low
    input  wire [16*18-1:0] rows,
    input  wire [      7:0] in,
    output wire [      3:0] out
);

  reg  [3:0] state;

  wire [2:0] wait_sel, check_sel;
  wire [3:0] yes, no;
  assign {wait_sel, check_sel, yes, no, out} = rows[18*state+:18];

  always_ff @(posedge clk) begin
    if (!rst_n)            state <= '0;
    else if (in[wait_sel]) state <= in[check_sel] ? yes : no;
  end

endmodule
