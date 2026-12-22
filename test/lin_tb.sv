// A LIN bus with one responder on test/lin_config.py. Frames both ways; the responder checks
// the break, and the host must hear everything that was on the bus.
`default_nettype none
`timescale 1ns / 1ps

module lin_tb;
  reg other = 1;  // what the responder sends
  wire bus;
  wire [7:0] pads = 8'hFF;
  `define INS {3'b111, bus}
  `include "bench.svh"
  assign bus = (!pad_oe[0] || pad_out[0]) && other;
  localparam realtime BIT = 3125 * CLK;

  // ---- the responder ----
  reg [7:0] heard[16], answer[9], sr;
  integer n, nanswer = 0, k, j;
  realtime t, header_at;
  task hear;
    begin
      @(negedge bus) #(1.5 * BIT);
      for (k = 0; k < 8; k = k + 1) begin sr[k] = bus; #BIT; end
      if (bus !== 1) $fatal(1, "byte %0d without a stop bit", n);
      heard[n] = sr; n = n + 1;
    end
  endtask
  task say(input [7:0] v);
    begin
      other = 0; #(1.005 * BIT);  // half a percent slow
      for (j = 0; j < 8; j = j + 1) begin other = v[j]; #(1.005 * BIT); end
      other = 1; #(1.5 * BIT);
    end
  endtask
  integer frames = 0, want = 0;
  always begin
    @(negedge bus) t = $realtime;
    @(posedge bus) if (($realtime - t) / BIT < 13 || ($realtime - t) / BIT > 20) $fatal(1, "break of %0.1f bits", ($realtime - t) / BIT);
    header_at = t; t = $realtime;
    n = 0;
    fork @(negedge bus) if ($realtime - t < BIT) $fatal(1, "only %0.1f bits after the break", ($realtime - t) / BIT); hear; join
    hear;
    if ($realtime - header_at > 47.6 * BIT) $fatal(1, "the header took %0.1f bits", ($realtime - header_at) / BIT);
    if (heard[0] !== 8'h55) $fatal(1, "sync byte %h", heard[0]);
    if (nanswer > 0) #BIT for (integer i = 0; i < nanswer; i = i + 1) say(answer[i]);
    else while (n < want) hear;
    frames = frames + 1;
  end

  // ---- the host ----
  integer r, i, len;
  reg [7:0] sent[16], v;
  initial begin
    setup;
    #(12 * BIT) if (bus !== 1 || !rx_empty[1]) $fatal(1, "not quiet after setup");
    for (r = 0; r < 6; r = r + 1) begin
      len = r == 0 ? 9 : r == 1 ? 2 : 2 + $urandom_range(7);  // data and checksum
      nanswer = r % 2 ? len : 0;
      sent[0] = 8'h55;
      for (i = 1; i < 11; i = i + 1) sent[i] = r == 0 && i < 4 ? 8'h00 : 8'($urandom);
      for (i = 0; i < 9; i = i + 1) answer[i] = sent[i+2];
      want = len + 2;
      @(negedge clk) pulse_go(0);
      fork
        for (i = 0; i < (nanswer ? 2 : len + 2); i = i + 1) send(0, sent[i]);
        for (integer m = 0; m < len + 3; m = m + 1) begin
          while (rx_empty[1]) @(negedge clk);
          take(1, v);
          if (v !== (m == 0 ? 8'h00 : sent[m-1])) $fatal(1, "frame %0d: host heard %h as byte %0d, want %h", r, v, m, sent[m-1]);
        end
      join
      #(3 * BIT);
      if (frames != r + 1 || !rx_empty[1]) $fatal(1, "frame %0d: something left over", r);
      if (!nanswer) for (i = 0; i < want; i = i + 1)
        if (heard[i] !== sent[i]) $fatal(1, "frame %0d: responder heard %h, want %h", r, heard[i], sent[i]);
      @(negedge clk);
    end
    $display("lin: PASS (%0d frames, half of them answered)", r);
    $finish;
  end
endmodule
