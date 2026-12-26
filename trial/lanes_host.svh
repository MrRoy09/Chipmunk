// The host of trial/lanes.py's players. +script= has for each message: how many groups, a byte for each of
// the +lanes= lanes in every group, the highest lane first, how many us to wait after it, how many cells
// must have been heard, and for each of those the lane, the cell and the level. FFFF ends it.
// +low= is a mask of the pins with a resistor to ground instead of to the supply.
  integer fd, r, n, j, k, us, lane, cell_n, level, checks, checked = 0, lanes = 6, messages = 0, bytes = 0;
  integer count[6];
  reg [7:0] got[6][4096], v;
  reg [1023:0] path;
  reg [7:0] b;
  integer h;
  always @(negedge clk) if (rst_n) for (h = 0; h < 6; h = h + 1) if (!rx_empty[h]) begin
    take(h, v);
    got[h][count[h] % 4096] = v; count[h] = count[h] + 1;
  end
  initial begin
    r = $value$plusargs("low=%h", ext_oe);
    r = $value$plusargs("lanes=%d", lanes);
    for (k = 0; k < 6; k = k + 1) count[k] = 0;
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(20000);
    r = $fscanf(fd, "%h\n", n);
    while (n != 16'hFFFF) begin
      for (k = 0; k < 6; k = k + 1) count[k] = 0;
      for (j = 0; j < n; j = j + 1) begin
        for (k = lanes - 1; k >= 0; k = k - 1) begin r = $fscanf(fd, "%h\n", b); send(k, b); bytes = bytes + 1; end
        if (j == 7 || j == n - 1 && n < 8) pulse_go(0);
      end
      while (!tx_empty[0]) @(negedge clk);
      r = $fscanf(fd, "%h\n", us);
      pause(us * 1000.0);
      r = $fscanf(fd, "%h\n", checks);
      for (j = 0; j < checks; j = j + 1) begin
        r = $fscanf(fd, "%h\n", lane); r = $fscanf(fd, "%h\n", cell_n); r = $fscanf(fd, "%h\n", level);
        if (count[lane] != n + 1) $fatal(1, "message %0d: the chip heard %0d bytes, not %0d", messages, count[lane], n + 1);
        if (got[lane][cell_n / 8 + 1][6 - cell_n % 8] !== level[0]) $fatal(1, "message %0d, lane %0d, cell %0d: the chip did not hear %0d", messages, lane, cell_n, level);
        checked = checked + 1;
      end
      messages = messages + 1;
      r = $fscanf(fd, "%h\n", n);
    end
    done;
    $display("%0d messages, %0d bytes; the chip heard %0d levels as they were", messages, bytes, checked);
    $finish;
  end
