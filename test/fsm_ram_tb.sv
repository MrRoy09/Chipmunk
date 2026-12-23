// Self-check for fsm_ram with the kit's model of the block: random tables and inputs against
// a model, the rules for run and load, and a stop and restart.
`default_nettype none
`timescale 1ns / 1ps

module fsm_ram_tb;
  reg clk = 0, rst_n = 0, run = 0, load = 0;
  reg [5:0] load_addr = 0;
  reg [15:0] load_row = 0;
  reg [7:0] in = 8'hFF;
  wire [3:0] out;
  reg [2:0] w[64], c[64];
  reg [5:0] g[64];
  reg [3:0] o[64];
  reg [63:0] seen;
  integer s, t, i, r, jumps = 0, falls = 0, stays = 0, wraps = 0, far = 0;

  always #8.333 clk = ~clk;

  fsm_ram dut (.*);

  task write_row(input [5:0] a, input [15:0] v);
    begin load_addr = a; load_row = v; load = 1; @(negedge clk) load = 0; end
  endtask

  // Set run, check that out waits one clock for row 0, and leave at the first clock in row 0.
  task start;
    begin
      run = 1;
      #1 if (out !== 0) $fatal(1, "out must stay low until row 0 is read");
      @(negedge clk) s = 0;
    end
  endtask

  // One clock: new inputs, check out against the model, then move the model.
  task step;
    begin
      in = 8'($urandom);
      seen[s] = 1;
      #1 if (out !== o[s]) $fatal(1, "table %0d step %0d row %0d: out=%b want %b", t, i, s, out, o[s]);
      if (!in[w[s]]) stays = stays + 1;
      else if (in[c[s]]) begin s = 32'(g[s]); jumps = jumps + 1; end
      else begin
        if (s == 63) wraps = wraps + 1;
        s = (s + 1) % 64; falls = falls + 1;
      end
      @(negedge clk);
    end
  endtask

  initial begin
    repeat (2) @(negedge clk);
    rst_n = 1;
    for (t = 0; t < 100; t = t + 1) begin
      // Stopped: out is low whatever the block holds, and the host can write every row.
      run = 0;
      @(negedge clk);
      for (r = 0; r < 64; r = r + 1) begin
        w[r] = 3'($urandom); c[r] = 3'($urandom); g[r] = 6'($urandom); o[r] = 4'($urandom);
        // Half the rows do not branch, as in real tables; otherwise the walk rarely gets far.
        if ($urandom % 2 == 0) c[r] = w[r];
        write_row(6'(r), {w[r], c[r], g[r], o[r]});
        if (out !== 0) $fatal(1, "out must be low while stopped");
      end
      seen = 0;
      start;
      for (i = 0; i < 400; i = i + 1) begin
        // A load while running must change nothing: try to spoil the row we are in.
        if (i % 7 == 3) begin load_addr = 6'(s); load_row = ~{w[s], c[s], g[s], o[s]}; load = 1; end
        else load = 0;
        step;
      end
      load = 0;
      // Stop: out drops in the same clock. Start again: back at row 0 with the same table.
      run = 0;
      #1 if (out !== 0) $fatal(1, "out must drop as soon as run is 0");
      @(negedge clk);
      start;
      for (i = 0; i < 100; i = i + 1) step;
      if ($countones(seen) > 16) far = far + 1;
    end
    if (jumps < 1000 || falls < 1000 || stays < 1000 || wraps < 5 || far < 50)
      $fatal(1, "weak test: jumps %0d falls %0d stays %0d wraps %0d far %0d", jumps, falls, stays, wraps, far);
    $display("fsm_ram: PASS (100 random tables; %0d jumps, %0d next-row steps, %0d waits, %0d wraps)",
             jumps, falls, stays, wraps);
    $finish;
  end
endmodule
