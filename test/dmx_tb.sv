// DMX512 packets wired by test/dmx_config.py, heard by a receiver with the limits of E1.11:
// break at least 92 us, mark after it at least 12 us, 8 data bits and 2 stop bits.
`default_nettype none
`timescale 1ns / 1ps

module dmx_tb;
  localparam realtime CLK = 16.667;
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg cfg_we = 0;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0, tx_data = 0;
  reg [5:0] go = 0, tx_push = 0, rx_pop = 0;
  wire [5:0] tx_clear = 0, rx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  fabric dut (.*, .rx_overflow(), .only_in(5'h1F), .only_out(), .pad_in(8'hFF));
  wire line = pad_oe[0] ? pad_out[0] : 1'b1;

  reg [18:0] word;
  reg [1023:0] path;
  integer fd;
  task set(input [10:0] a, input [7:0] b);
    begin cfg_addr = a; cfg_data = b; cfg_we = 1; @(negedge clk) cfg_we = 0; end
  endtask
  task setup;
    begin
      repeat (4) @(negedge clk);
      rst_n = 1;
      if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
      fd = $fopen(path, "r");
      if (fd == 0) $fatal(1, "cannot open config");
      while ($fscanf(fd, "%h\n", word) == 1) set(word[18:8], word[7:0]);
    end
  endtask
  task send(input [7:0] v);
    begin
      @(negedge clk);
      while (tx_full[0]) @(negedge clk);
      tx_data = v; tx_push = 6'b000001;
      @(negedge clk) tx_push = 0;
    end
  endtask
  task pulse_go;
    begin @(negedge clk) go = 6'b000001; @(negedge clk) go = 0; end
  endtask

  // ---- the receiver ----
  localparam realtime BIT = 4000;
  reg [7:0] heard[600], got;
  integer nheard = 0, packets = 0, k;
  realtime fell, rose = 0;
  reg in_packet = 0, on = 0;
  always @(negedge line) if (on) begin
    fell = $realtime;
    if (in_packet && packets > 0 && nheard == 0 && fell - rose < 12000) $fatal(1, "mark after break only %0.0f ns", fell - rose);
    #(BIT / 2);
    for (k = 0; k < 8; k = k + 1) #BIT got[k] = line;
    #BIT;
    if (line) begin  // a byte
      if (!in_packet) $fatal(1, "a byte without a break");
      #BIT if (!line) $fatal(1, "only one stop bit");
      heard[nheard] = got; nheard = nheard + 1;
    end else begin   // too long for a byte: a break
      @(posedge line) rose = $realtime;
      if (rose - fell < 92000) $fatal(1, "break only %0.0f ns", rose - fell);
      in_packet = 1; nheard = 0; packets = packets + 1;
    end
  end

  reg [7:0] sent[600];
  integer r, n, i, bytes = 0;
  initial begin
    setup;
    on = 1;
    repeat (3000) @(negedge clk);
    if (line !== 1'b1 || packets != 0) $fatal(1, "not quiet after setup");
    for (r = 0; r < 12; r = r + 1) begin
      n = r == 0 ? 1 : r == 1 ? 513 : 1 + $urandom_range(40);
      sent[0] = 0;
      for (i = 1; i < n; i = i + 1) sent[i] = i % 5 == 0 ? 8'h00 : i % 5 == 1 ? 8'hFF : $urandom;
      pulse_go;
      for (i = 0; i < n; i = i + 1) begin
        send(sent[i]);
        if (r > 6 && $urandom_range(5) == 0) #($urandom_range(500000));  // a slow host
      end
      while (!tx_empty[0]) @(negedge clk);
      #(12 * BIT);
      if (packets != r + 1 || nheard != n) $fatal(1, "packet %0d: %0d packets, %0d bytes, want %0d", r, packets, nheard, n);
      for (i = 0; i < n; i = i + 1) if (heard[i] !== sent[i]) $fatal(1, "packet %0d byte %0d: %h, want %h", r, i, heard[i], sent[i]);
      bytes = bytes + n;
      #($urandom_range(100000));
    end
    $display("dmx: PASS (%0d packets, %0d bytes, one of them full size)", packets, bytes);
    $finish;
  end
endmodule
