// An ARM debug port for the chip as SWD debugger: four registers, IDCODE first. Wires: 0 SWCLK,
// 1 SWDIO. The target drives the wire only when it may; a clash is an error.
`default_nettype none
`timescale 1ns / 1ps

module swd_tb;
  `include "wires.svh"
  wire clock = pads[0], io = pads[1];
  initial ext_oe[0] = 1;  // SWCLK rests low before setup
  always @(posedge clk) if (rst_n && pad_oe[1] && ext_oe[1]) $fatal(1, "both drive the wire");

  reg [31:0] regs[4];
  reg [7:0] req;
  reg [32:0] sr;
  integer resets = 0, n, bad = 0;
  reg bit_now;
  task tick; begin @(posedge clock) bit_now = io; end endtask
  task out(input v); begin #30 ext[1] = v; ext_oe[1] = 1; end endtask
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
          tick;  // turnaround
          out(1); tick; out(0); tick; out(0); tick;  // OK
          if (req[2]) begin
            sr = {^regs[req[4:3]], regs[req[4:3]]};
            for (n = 0; n < 33; n = n + 1) begin out(sr[n]); tick; end
            #30 ext_oe[1] = 0; tick;
          end else begin
            #30 ext_oe[1] = 0; tick;
            for (n = 0; n < 33; n = n + 1) begin tick; sr[n] = bit_now; end
            if (^sr) bad = bad + 1; else regs[req[4:3]] = sr[31:0];
          end
        end else if (resets > 1)  // before that it may be the switch from JTAG
          $fatal(1, "bad request %b", req);
      end
    end
  end

  integer fd, r, i, count, check, parts = 0;
  reg [1023:0] path;
  reg [7:0] d[8], drive[8], got[8], want[4];
  initial begin
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(5000);
    r = $fscanf(fd, "%h\n", count);
    while (count != 0) begin
      r = $fscanf(fd, "%h\n", check);
      for (i = 0; i < count; i = i + 1) r = $fscanf(fd, "%h\n", d[i]);
      for (i = 0; i < count; i = i + 1) r = $fscanf(fd, "%h\n", drive[i]);
      for (i = 0; i < count; i = i + 1) begin send(1, drive[i]); send(0, d[i]); end
      repeat (4) @(negedge clk);  // the host port takes far longer between a byte and go
      pulse_go(0);
      pause(count * 1650 + 1000);
      for (i = 0; i < count; i = i + 1) take(0, got[i]);
      if (check == 1 && got[1][7:5] !== 3'b001) $fatal(1, "part %0d: answer %b", parts, got[1][7:5]);
      if (check == 2) begin
        for (i = 0; i < 4; i = i + 1) r = $fscanf(fd, "%h\n", want[i]);
        if ({got[3], got[2], got[1], got[0]} !== {want[3], want[2], want[1], want[0]} || got[4][0] !== ^{got[3], got[2], got[1], got[0]})
          $fatal(1, "part %0d: the chip read %h%h%h%h", parts, got[3], got[2], got[1], got[0]);
      end
      parts = parts + 1;
      r = $fscanf(fd, "%h\n", count);
    end
    if (resets != 2 || bad || regs[1] !== 32'h50000000 || regs[2] !== 32'hF0) $fatal(1, "%0d resets, %0d bad, registers %h %h", resets, bad, regs[1], regs[2]);
    $display("%0d parts; the target took 2 writes and the chip read 3 registers", parts);
    $finish;
  end
endmodule
