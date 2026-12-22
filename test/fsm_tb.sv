// Self-check for fsm, with 16 and with 8 rows: random tables and inputs against a model.
`default_nettype none
`timescale 1ns / 1ps

module fsm_tb;
  reg clk = 0, rst_n = 0;
  reg [16*18-1:0] rows = 0;
  reg [7:0] in = 8'hFF;
  wire [3:0] out, out8;
  reg [2:0] w[16], c[16];
  reg [3:0] y[16], n[16], o[16];
  reg [15:0] seen;
  integer s, s8, t, i, r, all16 = 0;

  always #5 clk = ~clk;

  fsm dut (.*);
  fsm #(.ROWS(8)) dut8 (.clk, .rst_n, .rows(rows[8*18-1:0]), .in, .out(out8));

  initial begin
    repeat (2) @(negedge clk);
    rst_n = 1;
    repeat (20) begin
      @(negedge clk);
      if (out !== 0 || out8 !== 0) $fatal(1, "empty table must stay in state 0");
    end
    for (t = 0; t < 200; t = t + 1) begin
      for (r = 0; r < 16; r = r + 1) begin
        w[r] = 3'($urandom); c[r] = 3'($urandom);
        y[r] = 4'($urandom); n[r] = 4'($urandom); o[r] = 4'($urandom);
        rows[18*r+:18] = {w[r], c[r], y[r], n[r], o[r]};
      end
      rst_n = 0;
      @(negedge clk) rst_n = 1;
      s = 0; s8 = 0; seen = 0;
      for (i = 0; i < 300; i = i + 1) begin
        in = 8'($urandom);
        seen[s] = 1;
        #1 if (out !== o[s]) $fatal(1, "table %0d step %0d state %0d: out=%b want %b", t, i, s, out, o[s]);
        if (out8 !== o[s8]) $fatal(1, "table %0d step %0d, 8 rows, state %0d: out=%b want %b", t, i, s8, out8, o[s8]);
        if (in[w[s8]]) s8 = 32'(in[c[s8]] ? y[s8] : n[s8]) % 8;
        if (in[w[s]]) s = 32'(in[c[s]] ? y[s] : n[s]);
        @(negedge clk);
      end
      if (seen[15:8] != 0) all16 = all16 + 1;
    end
    if (all16 < 100) $fatal(1, "weak test: upper states rarely reached");
    $display("fsm: PASS (200 random tables)");
    $finish;
  end
endmodule
