// A turning shaft on test/quadrature_config.py: both ways, up to 1 million steps a second,
// with bouncing contacts now and then.
`default_nettype none
`timescale 1ns / 1ps

module quadrature_tb;
  reg a = 1, b = 1;
  wire [7:0] pads = {6'h3F, b, a};
  `include "bench.svh"

  integer where = 2, counted = 0, steps = 0, r, i, wait_ns, dir;
  function [1:0] ab(input integer w);  // A leads when w goes up
    case (w & 3) 0: ab = 2'b00; 1: ab = 2'b10; 2: ab = 2'b11; default: ab = 2'b01; endcase
  endfunction
  always @(negedge clk) if (!rx_empty[0] && rst_n && !cfg_we) begin
    counted = counted + (rx_data[0] ? 1 : -1);
    steps = steps + 1;
    rx_pop = 1; @(negedge clk) rx_pop = 0;
  end
  initial begin
    setup;
    #1000;
    if (steps != 0) $fatal(1, "a step without a move");
    for (r = 0; r < 400; r = r + 1) begin
      dir = $urandom_range(1) ? 1 : -1;
      wait_ns = r % 5 ? 1000 : 200 + $urandom_range(20000);
      for (i = $urandom_range(30); i >= 0; i = i - 1) begin
        where = where + dir;
        {a, b} = ab(where);
        if ($urandom_range(9) == 0) begin  // bounce: back and there again
          #300 {a, b} = ab(where - dir);
          #300 {a, b} = ab(where);
        end
        #(wait_ns);
      end
      #400 if (counted != where - 2) $fatal(1, "round %0d: at %0d, want %0d", r, counted, where - 2);
    end
    $display("quadrature: PASS (%0d steps)", steps);
    $finish;
  end
endmodule
