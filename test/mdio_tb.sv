// An Ethernet PHY on test/mdio_config.py, with the slowest answer the standard allows.
`default_nettype none
`timescale 1ns / 1ps

module mdio_tb;
  reg t_out = 1, t_oe = 0;
  wire io;
  wire [7:0] pads = {6'h3F, io, 1'b1};
  `include "bench.svh"
  wire clock = pad_oe[0] && pad_out[0];
  assign io = pad_oe[1] ? pad_out[1] : t_oe ? t_out : 1'b1;
  always @(posedge clk) if (rst_n && pad_oe[1] && t_oe) $fatal(1, "both drive the wire");

  reg [15:0] regs[32], sr;
  reg [13:0] head;
  integer ones = 0, n, late = 300;
  reg b;
  realtime changed = 0, up = 0;
  always @(io) changed = $realtime;
  task tick;
    begin
      @(posedge clock) b = io;
      if ($realtime - up < 399) $fatal(1, "clock too fast");
      up = $realtime;
      if (pad_oe[1] && $realtime - changed < 10) $fatal(1, "setup time");
      #10 if (pad_oe[1] && $realtime - changed < 10) $fatal(1, "hold time");
    end
  endtask
  initial forever begin
    tick;
    if (b) ones = ones + 1;
    else begin
      if (ones < 32) $fatal(1, "preamble of %0d", ones);
      ones = 0;
      head[13] = 0;
      for (n = 12; n >= 0; n = n - 1) begin tick; head[n] = b; end
      if (head[13:12] != 2'b01) $fatal(1, "start");
      if (head[9:5] == 5'd9) begin  // our address
        if (head[11:10] == 2'b10) begin  // read
          tick;
          // high-Z for the first turnaround bit, then 0 and the data
          sr = regs[head[4:0]];
          #(late - 10) t_out = 0; t_oe = 1; tick;
          for (n = 15; n >= 0; n = n - 1) begin #(late - 10) t_out = sr[n]; tick; end
          #(late - 10) t_oe = 0;
        end else begin
          tick; if (b !== 1) $fatal(1, "turnaround"); tick; if (b !== 0) $fatal(1, "turnaround");
          for (n = 15; n >= 0; n = n - 1) begin tick; sr[n] = b; end
          regs[head[4:0]] = sr;
        end
      end else repeat (18) tick;
    end
  end

  task frame(input [63:0] d, input [63:0] drive, output [63:0] got);
    integer i;
    reg [7:0] v;
    begin
      @(negedge clk);
      for (i = 7; i >= 0; i = i - 1) begin send(1, drive[8*i+:8]); send(0, d[8*i+:8]); end
      repeat (4) @(negedge clk);
      pulse_go(0);
      #26500 @(negedge clk);
      for (i = 7; i >= 0; i = i - 1) begin take(0, v); got[8*i+:8] = v; end
    end
  endtask
  reg [63:0] g;
  reg [15:0] want[32], v;
  integer r;
  reg [4:0] a, phy;
  initial begin
    for (r = 0; r < 32; r = r + 1) begin regs[r] = $urandom; want[r] = regs[r]; end
    setup;
    #1000;
    for (r = 0; r < 100; r = r + 1) begin
      a = $urandom; v = $urandom; phy = r % 10 == 7 ? 5'd3 : 5'd9; late = r % 3 ? 300 : 20;
      if (r % 2) begin
        frame({32'hFFFFFFFF, 4'b0101, phy, a, 2'b10, v}, '1, g);
        if (phy == 9) want[a] = v;
        if (regs[a] !== want[a]) $fatal(1, "round %0d: wrote %h, want %h", r, regs[a], want[a]);
      end else begin
        frame({32'hFFFFFFFF, 4'b0110, phy, a, 2'b11, 16'hFFFF}, 64'hFFFFFFFFFFFC0000, g);
        if (g[16:0] !== (phy == 9 ? {1'b0, want[a]} : 17'h1FFFF)) $fatal(1, "round %0d: read %h, want %h", r, g[16:0], want[a]);
      end
    end
    $display("mdio: PASS (%0d frames)", r);
    $finish;
  end
endmodule
