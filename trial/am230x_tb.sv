// A DHT22 for test/dht22_config.py: after the chip's request it gives the 5 bytes of +readings=,
// twice. The chip must have read the same bytes.
`default_nettype none
`timescale 1ns / 1ps

module am230x_tb;
  `include "wires.svh"
  wire bus = pads[0];
  integer fd, r, i, j;
  reg [1023:0] path;
  reg [7:0] data[5], b;
  task low(input real us);
    begin ext_oe[0] = 1; #(us * 1000) ext_oe[0] = 0; end  // ext[0] is 0: the sensor only pulls low
  endtask
  initial begin
    setup;
    if (!$value$plusargs("readings=%s", path)) $fatal(1, "need +readings=file");
    fd = $fopen(path, "r");
    for (r = 0; r < 2; r = r + 1) begin
      pause(200000);
      pulse_go(0);
      wait (!bus);
      wait (bus);
      #30000 low(80); #80000;
      for (i = 0; i < 5; i = i + 1) begin
        j = $fscanf(fd, "%h\n", data[i]);
        for (j = 7; j >= 0; j = j - 1) begin low(50); #(data[i][j] ? 70000 : 26000); end
      end
      low(50);
      pause(100000);
      for (i = 0; i < 5; i = i + 1) begin
        take(0, b);
        if (b !== data[i]) $fatal(1, "reading %0d byte %0d: the chip has %h, the sensor sent %h", r, i, b, data[i]);
      end
      if (!rx_empty[0]) $fatal(1, "more than 5 bytes");
    end
    $display("the chip read both readings");
    $finish;
  end
endmodule
