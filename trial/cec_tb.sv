// A TV (address 0) on the CEC wire for the chip as sender: it reads the first byte of a message
// and, if the message is for it, pulls the tenth bit of every byte low for 1.5 ms.
`default_nettype none
`timescale 1ns / 1ps

module cec_tb;
  `include "wires.svh"
  realtime fell = 0, low;
  integer nbit = -1, acks = 0, messages = 0;  // nbit -1: waiting for a start bit
  reg [7:0] header;
  reg last;
  always @(negedge pads[0]) if (rst_n) begin
    fell = $realtime;
    if (nbit >= 0) begin
      nbit = nbit + 1;
      if (nbit % 10 == 0 && header[3:0] == 4'h0) begin
        acks = acks + 1;
        ext[0] = 0; ext_oe[0] = 1; #1500000 ext_oe[0] = 0;
      end
    end
  end
  always @(posedge pads[0]) if (rst_n && fell != 0) begin
    low = $realtime - fell;
    if (low > 3500000) begin nbit = 0; header = 0; messages = messages + 1; end
    else if (nbit >= 1 && nbit <= 8) header = {header[6:0], low < 1050000};
    else if (nbit % 10 == 9) last = low < 1050000;
    else if (nbit > 0 && nbit % 10 == 0 && last) nbit = -1;  // the message is over
  end

  integer fd, r, n = 0;
  reg [1023:0] path;
  reg [7:0] b;
  initial begin
    setup;
    if (!$value$plusargs("bytes=%s", path)) $fatal(1, "need +bytes=file");
    fd = $fopen(path, "r");
    while ($fscanf(fd, "%h\n", b) == 1) begin
      @(negedge clk);
      send(0, b);
      n = n + 1;
    end
    while (!tx_empty[0]) @(negedge clk);
    pause(2000000);
    if (messages != 2 || acks != 2 || nbit != -1) $fatal(1, "%0d messages, %0d acknowledged bytes", messages, acks);
    $display("played %0d bytes: 2 messages, the TV acknowledged the 2 bytes of the first", n);
    $finish;
  end
endmodule
