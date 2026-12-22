// The two-wire player of test/pair_config.py with random waves, half a microsecond per cell:
// exact cells, both wires in step, also when one lane is filled much later than the other.
`default_nettype none
`timescale 1ns / 1ps

module pair_tb;
  wire [7:0] pads = 8'hFF;
  `include "bench.svh"
  wire a = pad_oe[0] && pad_out[0], b = pad_oe[1] && pad_out[1];
  localparam realtime CELL = 30 * CLK;
  always @(posedge clk) if (rst_n && pad_oe[0] !== pad_oe[1]) $fatal(1, "not in step");

  reg [7:0] x[24], y[24];
  integer r, i, n;
  initial begin
    setup;
    #(20 * CELL) if (a !== 0 || b !== 0 || !pad_oe[0]) $fatal(1, "not resting");
    for (r = 0; r < 200; r = r + 1) begin
      n = 1 + $urandom_range(23);
      for (i = 0; i < 24; i = i + 1) begin x[i] = $urandom; y[i] = $urandom; end
      x[0] = x[0] | 8'h80;  // an edge to line up on
      @(negedge clk);
      if (r % 2) begin  // one lane alone must not start
        if (r % 4 == 1) send(1, y[0]); else send(0, x[0]);
        #(20 * CELL) if (a !== 0 || b !== 0) $fatal(1, "started with one lane");
        @(negedge clk);
      end
      fork
        for (integer k = 0; k < n; k = k + 1) begin if (k || r % 4 != 3) send(0, x[k]); if (k || r % 4 != 1) send(1, y[k]); end
        begin
          @(posedge a);
          for (i = 0; i < 8 * n; i = i + 1) begin
            #20 if ({a, b} !== {x[i/8][7-i%8], y[i/8][7-i%8]}) $fatal(1, "wave %0d cell %0d: wrong at its start", r, i);
            #(CELL - 40) if ({a, b} !== {x[i/8][7-i%8], y[i/8][7-i%8]}) $fatal(1, "wave %0d cell %0d: wrong at its end", r, i);
            #20;
          end
          #(CELL) if (a !== 0 || b !== 0) $fatal(1, "no rest");
        end
      join
    end
    $display("pair: PASS (%0d waves on two wires)", r);
    $finish;
  end
endmodule
