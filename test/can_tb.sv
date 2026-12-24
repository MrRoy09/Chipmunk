// CAN data frames from the fabric, wired only by test/can_config.py, compared bit by
// bit with frames built here: CRC by long division, then stuffing.
`default_nettype none
`timescale 1ns / 1ps

module can_tb;
  localparam realtime CLK = 16.667;
  localparam int BIT = 60;
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg cfg_we = 0;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0, tx_data = 0;
  reg [5:0] go = 0, tx_push = 0, tx_clear = 0, rx_pop = 0, rx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  fabric dut (.*, .rx_overflow(), .only_in(5'h1F), .only_out(), .pad_in(8'hFF));
  wire line = pad_oe[0] ? pad_out[0] : 1'b1;

  // Outside a frame the bus must stay recessive, also during setup.
  reg quiet = 0;
  always @(negedge clk) if (quiet && line !== 1'b1) $fatal(1, "bus driven outside a frame");

  reg f[128], rest[128], want[160];
  reg [7:0] bytes[16];
  reg [10:0] ident;
  reg [15:0] word_a;
  reg [18:0] word;
  reg [1023:0] path;
  integer fd, r, n, i, j, k, len, m, run, count = 0, stuffed = 0, at_end = 0;
  reg last;

  task set(input [10:0] a, input [7:0] b);
    begin cfg_addr = a; cfg_data = b; cfg_we = 1; @(negedge clk) cfg_we = 0; end
  endtask

  task build;  // f[0:len-1] is known: append the CRC, then stuff into want[0:m-1]
    begin
      for (i = 0; i < 128; i = i + 1) rest[i] = i < len ? f[i] : 1'b0;
      for (i = 0; i < len; i = i + 1)
        if (rest[i]) for (k = 0; k < 16; k = k + 1) rest[i+k] = rest[i+k] ^ 1'(16'hC599 >> (15 - k));
      for (i = 0; i < 15; i = i + 1) f[len+i] = rest[len+i];
      m = 0; run = 0; last = 1'bx;
      for (i = 0; i < len + 15; i = i + 1) begin
        run = f[i] === last ? run + 1 : 1;
        last = f[i];
        want[m] = last; m = m + 1;
        if (run == 5) begin
          last = !last; run = 1; want[m] = last; m = m + 1;
          stuffed = stuffed + 1;
          if (i == len + 14) at_end = at_end + 1;
        end
      end
    end
  endtask

  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    quiet = 1;
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open config");
    while ($fscanf(fd, "%h\n", word) == 1) set(word[18:8], word[7:0]);
    repeat (500) @(negedge clk);

    for (r = 0; r < 250; r = r + 1) begin
      ident = r == 0 ? 11'h000 : r == 1 ? 11'h7FF : $urandom;
      n = r == 0 ? 0 : r == 1 ? 8 : $urandom_range(8);
      word_a = {1'b0, ident, 3'b000, 1'(n >> 3)};
      for (i = 0; i < 16; i = i + 1) f[i] = word_a[15-i];
      for (i = 0; i < 3; i = i + 1) f[16+i] = 1'(n >> (2 - i));
      len = 19 + 8 * n;
      for (i = 0; i < n; i = i + 1) begin
        bytes[i] = r % 4 == 0 ? 8'h00 : r % 4 == 1 ? 8'hFF : $urandom;
        for (j = 0; j < 8; j = j + 1) f[19+8*i+j] = bytes[i][7-j];
      end
      build;
      set(10'h010, len - 1); set(10'h011, 0); set(10'h012, len - 15); set(10'h013, 0);
      fork
        for (int b = 0; b < (len + 7) / 8; b = b + 1) begin
          while (tx_full[0]) @(negedge clk);
          for (int q = 0; q < 8; q = q + 1) tx_data[7-q] = 8 * b + q < len ? f[8*b+q] : 1'b1;
          tx_push = 6'b000001;
          @(negedge clk) tx_push = 0;
        end
        begin
          repeat (20 + $urandom_range(BIT)) @(negedge clk);
          quiet = 0;
          go = 6'b000001;
          @(negedge clk) go = 0;
          repeat (BIT + BIT / 2) @(negedge clk);  // the middle of the first bit
          for (int b = 0; b < m; b = b + 1) begin
            if (line !== want[b]) $fatal(1, "frame %0d, %0d bytes: place %0d of %0d is %b", r, n, b, m, line);
            repeat (BIT) @(negedge clk);
          end
          quiet = 1;
          repeat (14 * BIT) @(negedge clk);
        end
      join
      if (!tx_empty[0]) $fatal(1, "frame %0d left bytes behind", r);
      count = count + 1;
    end
    if (at_end == 0) $fatal(1, "no frame ended in a stuff bit");
    $display("can: PASS (%0d frames, %0d stuff bits, %0d of them after the CRC)", count, stuffed, at_end);
    $finish;
  end
endmodule
