// The repository's 1-Wire controller (test/onewire_config.py, pin0), and a device from a script.
// +script= has a list: how many bytes, the bytes the host queues, the bytes that must be on the
// wire (where the host queues 1s the device pulls low for its 0s). Each entry begins with a reset.
// FFFD n waits n microseconds, FFFF ends. What the device heard and what the chip stored must be
// the script's.
`default_nettype none
`timescale 1ns / 1ps

module onewire_script_tb;
  `include "wires.svh"
  wire w = pads[0];
  reg [15:0] sends[1024], want[1024];
  integer n = 0, at = 0, resets = 0;
  reg present = 0, bits = 0;  // bits: after a reset, till the next entry
  realtime fell = 0;
  always @(negedge w) if (rst_n && !present) begin
    fell = $realtime;
    if (bits && at < 8 * n) fork begin : slot
      #1000 if (sends[at / 8][at % 8] && !want[at / 8][at % 8]) begin ext[0] = 0; ext_oe[0] = 1; end
      #29000 if (w !== want[at / 8][at % 8]) $fatal(1, "bit %0d on the wire is %b", at, w);
      ext_oe[0] = 0; at = at + 1;
    end join_none
  end
  always @(posedge w) if (rst_n && !present && !bits && $realtime - fell > 400000 && fell != 0) begin
    present = 1; bits = 1; at = 0; resets = resets + 1;
    #30000 ext[0] = 0; ext_oe[0] = 1;
    #110000 ext_oe[0] = 0;
    #1000 present = 0;
  end

  integer nheard = 0, total = 0;
  reg [7:0] hb;
  always @(negedge clk) if (rst_n && !rx_empty[0]) begin
    take(0, hb);
    if (hb !== want[nheard][7:0]) $fatal(1, "byte %0d: the chip has %h, the wire had %h", nheard, hb, want[nheard]);
    nheard = nheard + 1; total = total + 1;
  end
  integer fd, r, i, us, runs = 0;
  reg [15:0] v;
  reg [1023:0] path;
  initial begin
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(50000);
    r = $fscanf(fd, "%h\n", v);
    while (v != 16'hFFFF) begin
      if (v == 16'hFFFD) begin r = $fscanf(fd, "%h\n", us); pause(us * 1000.0); end
      else begin
        for (i = 0; i < v; i = i + 1) begin r = $fscanf(fd, "%h\n", us); sends[i] = us; end
        for (i = 0; i < v; i = i + 1) begin r = $fscanf(fd, "%h\n", us); want[i] = us; end
        n = v; nheard = 0; at = 0; bits = 0; runs = runs + 1;
        @(negedge clk);
        for (i = 0; i < n; i = i + 1) begin
          if (i == 8) pulse_go(0);
          send(0, sends[i][7:0]);
        end
        if (n <= 8) pulse_go(0);
        while (nheard < n) @(negedge clk);
        pause(200000);
        if (at != 8 * n || resets != runs) $fatal(1, "%0d bits of %0d, %0d resets", at, 8 * n, resets);
      end
      r = $fscanf(fd, "%h\n", v);
    end
    $display("%0d resets, %0d bytes; the device and the chip have every one", resets, total);
    $finish;
  end
endmodule
