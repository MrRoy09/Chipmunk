// A DHT22 on test/dht22_config.py, at both ends of its datasheet times. The 19 ms request is
// checked in the first round and shortened to 1 ms after that, to save time.
`default_nettype none
`timescale 1ns / 1ps

module dht22_tb;
  reg sensor_low = 0;
  wire bus;
  wire [7:0] pads = {7'h7F, bus};
  `include "bench.svh"
  assign bus = !(pad_oe[0] && !pad_out[0]) && !sensor_low;
  always @(negedge clk) if (pad_oe[0] && pad_out[0]) $fatal(1, "drives the wire high");

  realtime t;
  reg [39:0] v;
  reg [7:0] b;
  integer r, i, slow, late;
  initial begin
    setup;
    #100000 if (!bus) $fatal(1, "not quiet after setup");
    for (r = 0; r < 7; r = r + 1) begin
      @(negedge clk) pulse_go(0);
      wait (!bus) t = $realtime;
      wait (bus) t = ($realtime - t) / 1000;
      if (r == 0 ? (t < 18100 || t > 19900) : (t < 990 || t > 1010)) $fatal(1, "asked for %0.0f us", t);
      if (r == 0) set(10'd24, 8'd0);  // CNT 3
      if (r == 3) begin               // no sensor
        #3000000 if (!rx_empty[0]) $fatal(1, "bytes without a sensor");
      end else begin
        v = r == 1 ? 40'd0 : r == 2 ? '1 : {$urandom, $urandom};
        slow = r % 2; late = r == 1 ? 20 : r == 2 ? 200 : 20 + $urandom_range(180);
        #(late * 1000) sensor_low = 1;
        #(75000 + 10000 * slow) sensor_low = 0;
        #(75000 + 10000 * slow);
        for (i = 39; i >= 0; i = i - 1) begin
          sensor_low = 1; #(48000 + 7000 * slow);
          sensor_low = 0; #(v[i] ? 68000 + 7000 * slow : 22000 + 8000 * slow);
        end
        sensor_low = 1; #50000 sensor_low = 0;
        #100000 @(negedge clk);
        for (i = 4; i >= 0; i = i - 1) begin
          take(0, b);
          if (b !== v[8*i+:8]) $fatal(1, "round %0d byte %0d: %h, want %h", r, 4 - i, b, v[8*i+:8]);
        end
        if (!rx_empty[0]) $fatal(1, "more than 5 bytes");
      end
    end
    $display("dht22: PASS (%0d readings, and one without a sensor)", r - 1);
    $finish;
  end
endmodule
