// Two of the kit's memory blocks (its functional model) that hold the same at first and are used in the same
// way show the same after a read, for ever. "The same way": the address counts only while a block is enabled, and the
// data only when it is written. isolation.py stands on this.

`default_nettype none

module ram_pair_formal (
    input wire clk,
    input wire men, wen, ren,
    input wire [5:0] addr_one, addr_two,
    input wire [15:0] din_one, din_two
);

  wire [15:0] dout_one, dout_two;
  RM_IHPSG13_1P_64x16_c2 one (.A_CLK(clk), .A_MEN(men), .A_WEN(wen), .A_REN(ren), .A_ADDR(addr_one),
                              .A_DIN(din_one), .A_DLY(1'b1), .A_DOUT(dout_one));
  RM_IHPSG13_1P_64x16_c2 two (.A_CLK(clk), .A_MEN(men), .A_WEN(wen), .A_REN(ren), .A_ADDR(addr_two),
                              .A_DIN(din_two), .A_DLY(1'b1), .A_DOUT(dout_two));

`include "pair_rows.svh"

  reg first = 1, read = 0;
  always @(posedge clk) begin
    first <= 0;
    read  <= read || (men && ren);
  end

  always @(*) begin
    assume (!first || rows_one == rows_two);
    assume (!men || addr_one == addr_two);
    assume (!(men && wen) || din_one == din_two);
    assert (rows_one == rows_two);
    assert (!read || dout_one == dout_two);
    cover (read && dout_one != 0 && addr_one != addr_two);
  end

endmodule
