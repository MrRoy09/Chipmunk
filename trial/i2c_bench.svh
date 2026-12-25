// The host's side for a testbench of trial/i2c_host.py: +bytes= has lists of bytes, each after
// its length. part(1) queues the next list and says go; part(0) only says go, which makes the
// stop. Every byte the chip stores is read at once, as a host must with more than 8, into heard[].
  integer fd, r, n, i, nheard = 0;
  reg [1023:0] path;
  reg [7:0] b, hb, heard[64];
  always @(negedge clk) if (rst_n && !rx_empty[2]) begin take(2, hb); heard[nheard] = hb; nheard = nheard + 1; end
  task part(input integer more);
    begin
      if (more) begin
        r = $fscanf(fd, "%h\n", n);
        for (i = 0; i < n; i = i + 1) begin  // a FIFO holds 8: go, then the rest as it empties
          r = $fscanf(fd, "%h\n", b);
          if (i == 8) pulse_go(2);
          send(2, b);
        end
      end else n = 0;
      if (n <= 8) pulse_go(2);
      pause((n + 2) * 30000);
    end
  endtask
  task open;
    begin
      setup;
      if (!$value$plusargs("bytes=%s", path)) $fatal(1, "need +bytes=file");
      fd = $fopen(path, "r");
      pause(50000);
    end
  endtask
