// A WS2812 strip on the fabric, wired only by test/ws2812_config.py.
// The strip model checks every pulse against both WS2812B datasheets (original and V5).
`default_nettype none
`timescale 1ns / 1ps

module ws2812_tb;
  localparam realtime CLK = 16.667;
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
  wire line = pad_oe[0] ? pad_out[0] : 1'b0;

  // ---- the strip ----
  realtime up = 0, down = 0, high, low;
  reg bit_now, on = 0;
  reg [7:0] heard[64], sr;
  integer nbits = 0;
  always @(posedge line) if (on) begin
    low = $realtime - down;
    if (nbits > 0) begin  // 700-1000 and 580-1000, or 300-600 and 580-1000
      if (!bit_now && (low < 700 || low > 1000)) $fatal(1, "bit %0d: a 0 was low for %0.0f ns", nbits, low);
      if (bit_now && (low < 580 || low > 600)) $fatal(1, "bit %0d: a 1 was low for %0.0f ns", nbits, low);
    end
    up = $realtime;
  end
  always @(negedge line) if (on) begin
    high = $realtime - up;
    down = $realtime;
    if (high >= 250 && high <= 380) bit_now = 0;       // 250-550 and 220-380
    else if (high >= 650 && high <= 950) bit_now = 1;  // 650-950 and 580-1000
    else $fatal(1, "bit %0d: high for %0.0f ns", nbits, high);
    sr = {sr[6:0], bit_now};
    nbits = nbits + 1;
    if (nbits % 8 == 0) heard[nbits/8-1] = sr;
  end

  // ---- the host ----
  reg [18:0] word;
  reg [1023:0] path;
  reg [7:0] sent[64];
  integer fd, r, n, j, total = 0;
  task send(input [7:0] v);
    begin
      while (tx_full[0]) @(negedge clk);
      tx_data = v; tx_push = 6'b000001;
      @(negedge clk) tx_push = 0;
    end
  endtask
  task pulse_go;
    begin
      go = 6'b000001;
      @(negedge clk) go = 0;
    end
  endtask

  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open config");
    while ($fscanf(fd, "%h\n", word) == 1) begin
      {cfg_addr, cfg_data} = word; cfg_we = 1;
      @(negedge clk);
    end
    cfg_we = 0;
    on = 1;
    repeat (50) @(negedge clk);
    pulse_go;  // nothing queued: nothing may happen
    repeat (3000) @(negedge clk);
    if (nbits != 0 || line !== 1'b0 || !pad_oe[0]) $fatal(1, "not quiet after go with an empty FIFO");

    for (r = 0; r < 24; r = r + 1) begin
      n = r < 8 ? r + 1 : 3 * (1 + $urandom_range(9));  // up to 10 LEDs, more than the FIFO holds
      nbits = 0;
      for (j = 0; j < n; j = j + 1) sent[j] = r == 8 ? 8'h00 : r == 9 ? 8'hFF : 8'($urandom);
      for (j = 0; j < n && j < 8; j = j + 1) send(sent[j]);
      repeat ($urandom_range(100)) @(negedge clk);
      pulse_go;
      for (j = 8; j < n; j = j + 1) send(sent[j]);
      while (!tx_empty[0]) @(negedge clk);
      repeat (8 * 77 + 3100) @(negedge clk);  // the last byte, then 50 us
      if (nbits != 8 * n) $fatal(1, "round %0d: %0d bits, want %0d", r, nbits, 8 * n);
      if (line !== 1'b0 || $realtime - down < 50000) $fatal(1, "round %0d: line not resting", r);
      for (j = 0; j < n; j = j + 1)
        if (heard[j] !== sent[j]) $fatal(1, "round %0d byte %0d: strip got %h, want %h", r, j, heard[j], sent[j]);
      total = total + n;
    end
    $display("ws2812: PASS (24 frames, %0d bytes, every pulse within both datasheets)", total);
    $finish;
  end
endmodule
