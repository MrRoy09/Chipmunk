// The player and recorder of test/wave_config.py with random waves, 1 us per cell.
`default_nettype none
`timescale 1ns / 1ps

module wave_tb;
  reg wire_in = 1;
  wire [7:0] pads = 8'hFF;
  `define INS {2'b11, wire_in, 2'b11}
  `include "bench.svh"
  wire line = pad_oe[0] && pad_out[0];
  localparam realtime CELL = 60 * CLK;

  // ---- the player: exact cells, no gap between bytes, rest at 0 ----
  reg [7:0] out[16];
  integer r, i, outs = 0;
  initial begin
    setup;
    #(20 * CELL) if (line !== 0) $fatal(1, "not resting");
    for (r = 0; r < 80; r = r + 1) begin
      @(negedge clk);
      out[0] = 8'h80 | $urandom;  // begins with an edge to line up on
      fork
        for (integer k = 1; k < 16; k = k + 1) out[k] = $urandom;
      join
      fork
        for (integer k = 0; k < 16; k = k + 1) send(0, out[k]);
        begin
          @(posedge line);
          for (i = 0; i < 128; i = i + 1) begin
            #20 if (line !== out[i/8][7-i%8]) $fatal(1, "wave %0d cell %0d: wrong at its start", r, i);
            #(CELL - 40) if (line !== out[i/8][7-i%8]) $fatal(1, "wave %0d cell %0d: wrong at its end", r, i);
            #20;
          end
          #(CELL) if (line !== 0) $fatal(1, "no rest");
        end
      join
      outs = outs + 1;
    end
  end

  // ---- the recorder ----
  reg [255:0] cells;
  reg [7:0] v;
  integer q, n, j, k, have;
  real late;
  initial begin
    wait (dut.run != 0); #100000 if (!rx_empty[2]) $fatal(1, "recorded a quiet wire");
    for (q = 0; q < 50; q = q + 1) begin
      n = 1 + $urandom_range(100);
      cells = '1;
      for (j = 0; j < n; j = j + 1) cells[j] = j ? $urandom : 1'b0;
      fork
        for (j = 0; j < 160; j = j + 1) begin  // edges up to 0.35 of a cell late, and at least 60 cells of rest
          late = j ? $urandom_range(350) / 1000.0 : 0.15;
          #(late * CELL) wire_in = cells[j]; #((1 - late) * CELL);
        end
        begin
          have = 0;
          for (k = 0; k < 158 * 60; k = k + 1) begin
            @(posedge clk) #1 if (!rx_empty[2] && !dut.rx_pop[2]) begin
              v = rx_data[23:16];
              for (integer m = 0; m < 8; m = m + 1)
                if (v[7-m] !== cells[have+m]) $fatal(1, "recording %0d cell %0d", q, have + m);
              have = have + 8;
              force dut.rx_pop[2] = 1; @(posedge clk) #1 force dut.rx_pop[2] = 0;
            end
          end
        end
      join
      if (have < n || have > n + 48) $fatal(1, "recording %0d of %0d cells has %0d", q, n, have);
    end
    wait (outs == 80);
    $display("wave: PASS (80 waves out, %0d in)", q);
    $finish;
  end
endmodule
