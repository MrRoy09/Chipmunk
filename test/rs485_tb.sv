// An RS-485 listener on test/rs485_config.py. It checks that the driver is on for exactly
// the message and that there is no gap in it.
`default_nettype none
`timescale 1ns / 1ps

module rs485_tb;
  wire [7:0] pads = 8'hFF;
  `include "bench.svh"
  localparam realtime BIT = 520 * CLK;
  wire line = !pad_oe[0] || pad_out[0], enable = pad_oe[1] && pad_out[1];

  realtime on_at = 0, off_at = 0;
  always @(posedge enable) begin
    on_at = $realtime;
    #1 if (rst_n && line !== 0) $fatal(1, "enabled before the start bit");
  end
  always @(negedge enable) off_at = $realtime;
  always @(negedge line) if (rst_n) #1 if (!enable) $fatal(1, "data without the driver");

  reg [7:0] heard[64], sent[64], sr;
  integer n = 0, r, j, k, len;
  always begin  // a UART receiver, 2 stop bits
    @(negedge line);
    #(1.5 * BIT);
    for (k = 0; k < 8; k = k + 1) begin sr[k] = line; #BIT; end
    if (line !== 1) $fatal(1, "no first stop bit");
    #(0.9 * BIT) if (line !== 1 || !enable) $fatal(1, "no second stop bit");
    heard[n] = sr; n = n + 1;
  end

  initial begin
    setup;
    pulse_go(0);  // nothing queued: nothing may happen
    #200000 if (n != 0 || enable || line !== 1) $fatal(1, "not quiet after go with an empty FIFO");
    for (r = 0; r < 12; r = r + 1) begin
      len = r < 2 ? r + 1 : 1 + $urandom_range(19);  // more than the FIFO holds
      n = 0;
      for (j = 0; j < len; j = j + 1) sent[j] = r == 0 ? 8'h00 : r == 1 ? 8'hFF : 8'($urandom);
      @(negedge clk);
      for (j = 0; j < len && j < 8; j = j + 1) send(0, sent[j]);
      if (enable) $fatal(1, "started before go");
      pulse_go(0);
      for (j = 8; j < len; j = j + 1) send(0, sent[j]);
      wait (enable);
      @(negedge enable) #(2 * BIT);
      if (n != len || enable) $fatal(1, "message %0d: %0d bytes, want %0d", r, n, len);
      if (off_at - on_at < (11 * len - 0.02) * BIT || off_at - on_at > (11 * len + 0.02) * BIT)
        $fatal(1, "driver on for %0.2f bits, want %0d", (off_at - on_at) / BIT, 11 * len);
      for (j = 0; j < len; j = j + 1) if (heard[j] !== sent[j]) $fatal(1, "byte %0d: %h, want %h", j, heard[j], sent[j]);
    end
    $display("rs485: PASS (%0d messages, driver on for exactly the message)", r);
    $finish;
  end
endmodule
