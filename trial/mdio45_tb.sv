// An optical module at port 1, device 1 for the chip as MDIO controller, clause 45. Wires: 0 MDC, 1 MDIO.
// It answers 300 ns after the clock. It gives whatever the script says the frame should read.
`default_nettype none
`timescale 1ns / 1ps

module mdio45_tb;
  `include "wires.svh"
  wire clock = pads[0], io = pads[1];
  initial ext_oe[0] = 1;  // MDC rests low before setup
  reg [15:0] address, answer, sr;
  reg [13:0] head;
  integer ones = 0, n;
  reg b;
  task tick; @(posedge clock) b = io; endtask
  initial begin
    forever begin
      tick;
      if (b) ones = ones + 1;
      else begin
        if (ones < 32) $fatal(1, "preamble of %0d", ones);
        ones = 0;
        head[13] = 0;
        for (n = 12; n >= 0; n = n - 1) begin tick; head[n] = b; end
        if (head[13:12] != 2'b00) $fatal(1, "start");
        if (head[9:0] == {5'd1, 5'd1}) begin
          if (head[11:10] == 2'b11) begin  // read: let the wire go for one bit, then 0 and the data
            tick;
            sr = answer;
            #300 ext[1] = 0; ext_oe[1] = 1; tick;
            for (n = 15; n >= 0; n = n - 1) begin #300 ext[1] = sr[n]; tick; end
            #300 ext_oe[1] = 0;
          end else begin
            tick; if (b !== 1) $fatal(1, "turnaround"); tick; if (b !== 0) $fatal(1, "turnaround");
            for (n = 15; n >= 0; n = n - 1) begin tick; sr[n] = b; end
            address = sr;
          end
        end else repeat (18) tick;
      end
    end
  end
  always @(posedge clk) if (rst_n && pad_oe[1] && ext_oe[1]) $fatal(1, "both drive the wire");

  integer fd, r, i, frames = 0;
  reg [1023:0] path;
  reg [7:0] d[8], drive[8], got[8], is_read, hi, lo;
  initial begin
    setup;
    if (!$value$plusargs("frames=%s", path)) $fatal(1, "need +frames=file");
    fd = $fopen(path, "r");
    pause(5000);
    while ($fscanf(fd, "%h\n", d[0]) == 1) begin
      for (i = 1; i < 8; i = i + 1) r = $fscanf(fd, "%h\n", d[i]);
      for (i = 0; i < 8; i = i + 1) r = $fscanf(fd, "%h\n", drive[i]);
      r = $fscanf(fd, "%h\n", is_read); r = $fscanf(fd, "%h\n", hi); r = $fscanf(fd, "%h\n", lo);
      answer = {hi, lo};
      for (i = 0; i < 8; i = i + 1) begin send(1, drive[i]); send(0, d[i]); end
      pulse_go(0);
      pause(64 * 400 + 3000);
      for (i = 0; i < 8; i = i + 1) take(0, got[i]);
      if (is_read[0] && (got[5][0] || {got[6], got[7]} !== {hi, lo})) $fatal(1, "frame %0d: the chip read %h%h, want %h%h", frames, got[6], got[7], hi, lo);
      if (!is_read[0] && address !== {hi, lo}) $fatal(1, "frame %0d: the module has %h", frames, address);
      frames = frames + 1;
    end
    $display("%0d frames; the module took the addresses and the chip has its answers", frames);
    $finish;
  end
endmodule
