// An I2C controller at 400 kHz on test/i2c_target_config.py: writes, reads, repeated starts,
// other addresses, and an empty queue.
`default_nettype none
`timescale 1ns / 1ps

module i2c_target_tb;
  reg scl = 1, sda = 1;
  wire bus;
  wire [7:0] pads = {5'h1F, bus, scl, 1'b1};
  `include "bench.svh"
  `include "i2c_controller.svh"

  reg [7:0] w[8], q[8], v;
  reg [6:0] other;
  reg ok;
  integer r, i, nw, nr, filled;
  initial begin
    setup;
    #5000;
    for (r = 0; r < 120; r = r + 1) begin
      nw = $urandom_range(6); nr = r % 3 ? 1 + $urandom_range(5) : 0;
      if (r % 4 == 1) begin  // someone else is meant, and gets our address as data
        other = $urandom; if (other == 7'h42) other = 7'h43;
        if (r % 8 == 1) other = 7'h42 ^ (7'd1 << $urandom_range(6));
        start; put({other, 1'($urandom)}, ok);
        if (ok) $fatal(1, "answered to %h", other);
        put(8'h84, ok); put(8'h85, ok);
        if (ok || !rx_empty[0]) $fatal(1, "took a byte for someone else");
        stop;
      end
      filled = r % 7 == 2 ? 0 : nr;
      @(negedge clk);
      for (i = 0; i < nr; i = i + 1) begin q[i] = $urandom; if (i < filled) send(0, q[i]); end
      if (nw || !nr) begin
        start; put(8'h84, ok);
        if (!ok) $fatal(1, "round %0d: no answer to a write", r);
        for (i = 0; i < nw; i = i + 1) begin
          w[i] = $urandom; put(w[i], ok);
          if (!ok) $fatal(1, "round %0d: byte %0d not acknowledged", r, i);
        end
        if ($urandom_range(1) || !nr) stop;  // else a repeated start
      end
      if (nr) begin
        start; put(8'h85, ok);
        if (!ok) $fatal(1, "round %0d: no answer to a read", r);
        for (i = 0; i < nr; i = i + 1) begin
          get(i < nr - 1, v);
          if (i < filled && v !== q[i]) $fatal(1, "round %0d: read %h, want %h", r, v, q[i]);
        end
        stop;
      end
      @(negedge clk);
      for (i = 0; i < nw; i = i + 1) begin take(0, v); if (v !== w[i]) $fatal(1, "round %0d: got %h, want %h", r, v, w[i]); end
      if (!rx_empty[0] || !tx_empty[0]) $fatal(1, "round %0d: something left over", r);
    end
    $display("i2c_target: PASS (%0d rounds)", r);
    $finish;
  end
endmodule
