// An ARM debug port on test/swd_config.py, with registers, a wrong-parity check and a WAIT
// answer. It drives the wire only when it may, and any clash is an error.
`default_nettype none
`timescale 1ns / 1ps

module swd_tb;
  reg t_out = 1, t_oe = 0;
  wire io;
  wire [7:0] pads = {6'h3F, io, 1'b1};
  `include "bench.svh"
  wire clock = pad_oe[0] && pad_out[0];
  assign io = pad_oe[1] ? pad_out[1] : t_oe ? t_out : 1'b1;
  always @(posedge clk) if (rst_n && pad_oe[1] && t_oe) $fatal(1, "both drive the wire");

  // ---- the target ----
  reg [31:0] regs[4];
  reg [7:0] req;
  reg [32:0] sr;
  reg [2:0] answer;
  integer resets = 0, n, bad = 0, wait_next = 0;
  reg bit_now;
  realtime changed = 0, up = 0;
  always @(io) changed = $realtime;
  always @(posedge clock) begin
    if ($realtime - up < 195) $fatal(1, "clock too fast");
    up = $realtime;
    if (!t_oe && pad_oe[1] && $realtime - changed < 40) $fatal(1, "setup time %0.0f ns", $realtime - changed);
  end
  task tick; begin @(posedge clock) bit_now = io; end endtask
  task out(input v); begin #30 t_out = v; t_oe = 1; end endtask
  initial begin
    regs[0] = 32'h2BA01477; regs[1] = 0; regs[2] = 0; regs[3] = 0;
    forever begin
      tick;
      if (bit_now) begin  // a start bit, or part of a line reset
        req[0] = 1;
        for (n = 1; n < 8; n = n + 1) begin tick; req[n] = bit_now; end
        if (&req) begin  // line reset: wait for its end
          while (bit_now) tick;
          resets = resets + 1;
        end else if (req[7:6] == 2'b10 && req[5] == ^req[4:1]) begin
          answer = wait_next ? 3'b010 : 3'b001;
          tick;  // turnaround
          for (n = 0; n < 3; n = n + 1) begin out(answer[n]); tick; end
          if (wait_next) begin #30 t_oe = 0; wait_next = 0; tick; end
          else if (req[2]) begin
            sr = {^regs[req[4:3]], regs[req[4:3]]};
            for (n = 0; n < 33; n = n + 1) begin out(sr[n]); tick; end
            #30 t_oe = 0; tick;
          end else begin
            #30 t_oe = 0; tick;
            for (n = 0; n < 33; n = n + 1) begin tick; sr[n] = bit_now; end
            if (^sr) bad = bad + 1; else regs[req[4:3]] = sr[31:0];
          end
        end else if (resets > 1)  // before that it may be the switch from JTAG
          $fatal(1, "bad request %b", req);
      end
    end
  end

  // ---- the host ----
  task part(input integer count, input [55:0] d, input [55:0] drive, output [55:0] got);
    integer i;
    reg [7:0] v;
    begin
      @(negedge clk);
      for (i = 0; i < count; i = i + 1) begin send(1, drive[8*i+:8]); send(0, d[8*i+:8]); end
      repeat (4) @(negedge clk);
      pulse_go(0);
      #(count * 1650 + 400) @(negedge clk);
      for (i = 0; i < count; i = i + 1) begin take(0, v); got[8*i+:8] = v; end
      if (!rx_empty[0]) $fatal(1, "too many bytes");
    end
  endtask
  reg [55:0] g;
  reg [31:0] v, want[4];
  integer r;
  reg [1:0] a;
  reg rd, stall;
  task transfer;
    begin
      part(2, {8'hF, 1'b1, 1'b0, rd ^ a[0] ^ a[1], a, rd, 1'b0, 1'b1, 4'h0} | 56'h0, 56'h0FFF, g);
      if (g[15:13] !== (stall ? 3'b010 : 3'b001)) $fatal(1, "round %0d: answer %b", r, g[15:13]);
    end
  endtask
  initial begin
    setup;
    #1000 part(7, '1, '1, g);  // 56 ones
    part(2, 56'hE79E, 56'hFFFF, g);
    part(7, '1, '1, g);
    part(1, 0, 8'hFF, g);
    want[0] = 32'h2BA01477; want[1] = 0; want[2] = 0; want[3] = 0;
    for (r = 0; r < 200; r = r + 1) begin
      a = r == 0 ? 0 : $urandom; rd = r == 0 || $urandom_range(1) || a == 0; stall = r % 9 == 5; v = $urandom;
      wait_next = stall;
      transfer;
      if (stall) part(1, 0, 8'hFE, g);  // turnaround, then idle
      else if (rd) begin
        part(5, 40'h03FFFFFFFF, 40'hFC00000000, g);
        if (g[31:0] !== want[a] || g[32] !== ^want[a]) $fatal(1, "round %0d: read %h, want %h", r, g[31:0], want[a]);
      end else begin
        part(5, {6'd0, ^v, v, 1'b1}, 40'hFFFFFFFFFE, g);
        want[a] = v;
        if (regs[a] !== v || bad) $fatal(1, "round %0d: wrote %h, want %h", r, regs[a], v);
      end
    end
    $display("swd: PASS (%0d transfers)", r);
    $finish;
  end
endmodule
