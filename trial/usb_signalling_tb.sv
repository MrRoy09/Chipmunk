// The chip as a low-speed USB device (test/usb_config.py). The computer's port here follows a
// script: 1 = send these bytes as a packet, 2 = queue these bytes in the chip (lane 2, the host
// program's work), 3 = wait so many bit times, 0 = end. D+ is wire 0 and D- wire 1.
`default_nettype none
`timescale 1ns / 1ps

module usb_signalling_tb;
  `include "wires.svh"
  localparam realtime BIT = 666.667;  // 1.5 Mbit/s
  reg k;
  integer ones, fd, r, op, n, i, j;
  reg [1023:0] path;
  reg [7:0] b;

  task wire_bit(input reg now_k);
    begin ext[1:0] = now_k ? 2'b01 : 2'b10; #(BIT); end
  endtask
  task end_of_packet;
    begin
      ext_oe[1:0] = 2'b11; ext[1:0] = 2'b00; #(2 * BIT);
      ext[1:0] = 2'b10; #(BIT);
      ext_oe[1:0] = 2'b01; ext[1:0] = 2'b00;  // the port's resistor keeps D+ low, the device's keeps D- high
    end
  endtask

  initial begin
    ext_oe[1:0] = 2'b01; ext[1:0] = 2'b00;
    setup;
    ext_oe[1:0] = 2'b11; #50000;  // a bus reset, far shorter than a real one
    end_of_packet;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    op = 1;
    while (op != 0) begin
      r = $fscanf(fd, "%h\n", op);
      if (op == 1) begin
        r = $fscanf(fd, "%h\n", n);
        ext_oe[1:0] = 2'b11; k = 0; ones = 0;
        for (i = 0; i < n; i = i + 1) begin
          r = $fscanf(fd, "%h\n", b);
          for (j = 0; j < 8; j = j + 1) begin
            ones = b[j] ? ones + 1 : 0;
            if (!b[j]) k = ~k;
            wire_bit(k);
            if (ones == 6) begin k = ~k; ones = 0; wire_bit(k); end  // a stuffed 0
          end
        end
        end_of_packet;
      end else if (op == 2) begin
        r = $fscanf(fd, "%h\n", n);
        @(negedge clk);
        for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); send(2, b); end
      end else if (op == 3) begin
        r = $fscanf(fd, "%h\n", n);
        #(n * BIT);
      end
    end
    $finish;
  end
endmodule
