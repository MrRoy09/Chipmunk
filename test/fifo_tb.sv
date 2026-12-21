// Self-check for fifo: random traffic against a queue.
`default_nettype none
`timescale 1ns / 1ps

module fifo_tb;
  reg clk = 0, rst_n = 0, clear = 0, push = 0, pop = 0;
  reg [7:0] data_in = 0;
  wire [7:0] data_out;
  wire empty, full;
  reg [7:0] q[$];
  integer i, bias, hit_full = 0, hit_empty = 0, both = 0, cleared = 0;

  always #5 clk = ~clk;

  fifo dut (.*);

  initial begin
    repeat (2) @(negedge clk);
    rst_n = 1;
    for (i = 0; i < 20000; i = i + 1) begin
      // Drift between filling and draining so both ends are reached often.
      bias = (i / 50) % 2 ? 80 : 20;
      push = $urandom_range(0, 99) < bias;
      pop = $urandom_range(0, 99) < 100 - bias;
      clear = $urandom_range(0, 99) == 0;
      data_in = 8'($urandom);
      #1;
      if (empty !== (q.size() == 0) || full !== (q.size() == 8))
        $fatal(1, "step %0d: size %0d empty=%b full=%b", i, q.size(), empty, full);
      if (q.size() > 0 && data_out !== q[0]) $fatal(1, "step %0d: got %h want %h", i, data_out, q[0]);
      if (full && push) hit_full = hit_full + 1;
      if (empty && pop) hit_empty = hit_empty + 1;
      if (push && pop && !full && !empty) both = both + 1;
      begin : model
        reg do_push, do_pop;
        do_push = push && q.size() < 8;
        do_pop = pop && q.size() > 0;
        if (do_pop) void'(q.pop_front());
        if (do_push) q.push_back(data_in);
        if (clear) begin
          if (q.size() > 0) cleared = cleared + 1;
          q.delete();
        end
      end
      @(negedge clk);
    end
    if (hit_full < 100 || hit_empty < 100 || both < 100 || cleared < 50)
      $fatal(1, "weak test: %0d %0d %0d %0d", hit_full, hit_empty, both, cleared);
    $display("fifo: PASS (%0d pushes refused when full, %0d pops when empty, %0d clears)", hit_full, hit_empty, cleared);
    $finish;
  end
endmodule
