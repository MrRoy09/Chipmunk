// I2C reads and writes in random order on the fabric, set up by fabric_config.py.
// The sensor sees only the two wires. A checker enforces fast-mode bus timing.
// Not covered: repeated start, clock stretching, slow wire edges.
`default_nettype none
`timescale 1ns / 1ps

module i2c_read_tb;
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
  tri1 [7:0] w;
  for (genvar p = 0; p < 8; p++) begin : g_pad
    assign w[p] = pad_oe[p] ? pad_out[p] : 1'bz;
  end
  fabric dut (.*, .rx_overflow(), .only_in(5'h1F), .only_out(), .pad_in(w));

  wire scl = w[4], sda = w[5];
  reg pull = 0;  // the sensor pulling SDA low
  assign w[5] = pull ? 1'b0 : 1'bz;

  // ---- bus timing (fast mode, ns) ----
  reg on = 0;
  realtime t_rise = 0, t_fall = 0, t_sda = 0, t_start = 0;
  integer starts = 0, stops = 0;
  always @(posedge scl) if (on) begin
    if ($realtime - t_fall < 1300) $fatal(1, "SCL low too short");
    if ($realtime - t_sda < 100) $fatal(1, "SDA not steady before SCL rises");
    t_rise = $realtime;
  end
  always @(negedge scl) if (on) begin
    if ($realtime - t_rise < 600) $fatal(1, "SCL high too short");
    if ($realtime - t_start < 600) $fatal(1, "start too short");
    t_fall = $realtime;
  end

  // ---- the sensor, address 48 ----
  reg active = 0, mine = 0, reading = 0;
  integer nbit = 0, nbyte = 0, accept = 99, hold = 100;
  reg [7:0] sr, wire_bytes[16], reply[8];
  reg [15:0] nacks;  // SDA on each 9th clock
  always @(sda) begin
    t_sda = $realtime;
    if (on && scl === 1'b1) begin
      if ($realtime - t_rise < 600) $fatal(1, "start or stop too soon after SCL rises");
      if (sda === 1'b0) begin
        starts = starts + 1; t_start = $realtime;
        active = 1; mine = 0; reading = 0; nbit = 0; nbyte = 0; nacks = 0;
      end else begin
        stops = stops + 1; active = 0;
      end
    end
  end
  always @(posedge scl) if (active) begin
    if (nbit < 8) sr = {sr[6:0], sda};
    else nacks[nbyte-1] = sda;
    nbit = nbit + 1;
  end
  always @(negedge scl) if (active && nbit > 0) begin
    if (nbit == 8) begin
      wire_bytes[nbyte] = sr;
      if (nbyte == 0) begin mine = sr[7:1] == 7'h48; reading = sr[0]; end
      nbyte = nbyte + 1;
      #hold pull = mine && (nbyte == 1 || (!reading && nbyte - 1 <= accept));
    end else begin
      if (nbit == 9) begin
        nbit = 0;
        if (nacks[nbyte-1]) mine = 0;  // told to stop
      end
      #hold pull = mine && reading && !reply[nbyte-1][7-nbit];
    end
  end

  // ---- the host ----
  task send(input [7:0] v);
    begin
      tx_data = v; tx_push = 6'b000100;
      @(negedge clk) tx_push = 0;
    end
  endtask

  reg [18:0] word;
  reg [1023:0] path;
  reg [7:0] sent[8];
  integer fd, r, j, n, expect_bytes, reads = 0, odd_writes = 0, kind, prev_kind = 0, turns = 0;
  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    while ($fscanf(fd, "%h\n", word) == 1) begin
      {cfg_addr, cfg_data} = word; cfg_we = 1;
      @(negedge clk);
    end
    cfg_we = 0;
    repeat (2000) @(negedge clk);
    on = 1;
    if (!rx_empty[2]) $fatal(1, "idle bus filled the RX FIFO");

    for (r = 0; r < 60; r = r + 1) begin
      kind = $urandom_range(9);  // 0 nobody there (read), 1 refused write, 2-5 write, 6-9 read
      n = kind == 1 ? 4 : 1 + $urandom_range(6);  // bytes after the address
      accept = kind == 1 ? 1 : 99;
      hold = $urandom_range(3) == 0 ? 900 : 100 + $urandom_range(500);
      sent[0] = kind == 0 ? 8'h23 : kind < 6 ? 8'h90 : 8'h91;
      for (j = 1; j <= n; j = j + 1) begin
        sent[j] = sent[0][0] ? 8'hFF : 8'($urandom);
        reply[j-1] = 8'($urandom);
      end
      for (j = 0; j <= n; j = j + 1) send(sent[j]);
      go = 6'b000100;
      @(negedge clk) go = 0;
      expect_bytes = kind == 0 ? 1 : kind == 1 ? 3 : n + 1;
      repeat ((18 * expect_bytes + 8) * 79) @(negedge clk);

      if (starts != r + 1 || stops != r + 1) $fatal(1, "round %0d kind %0d: %0d starts, %0d stops", r, kind, starts, stops);
      if (nbyte != expect_bytes) $fatal(1, "round %0d kind %0d: %0d bytes on the wire, want %0d", r, kind, nbyte, expect_bytes);
      if (scl !== 1'b1 || sda !== 1'b1) $fatal(1, "round %0d: bus not free afterwards", r);
      for (j = 0; j < expect_bytes; j = j + 1) begin
        word[7:0] = kind >= 6 && j > 0 ? reply[j-1] : sent[j];
        if (wire_bytes[j] !== word[7:0]) $fatal(1, "round %0d kind %0d byte %0d: wire had %h, want %h", r, kind, j, wire_bytes[j], word[7:0]);
        if (nacks[j] !== (j == expect_bytes - 1 && (kind < 2 || kind >= 6)))
          $fatal(1, "round %0d kind %0d byte %0d: 9th clock was %b", r, kind, j, nacks[j]);
        if (rx_empty[2] || rx_data[23:16] !== word[7:0])
          $fatal(1, "round %0d kind %0d byte %0d: chip saved %h (empty=%b), want %h", r, kind, j, rx_data[23:16], rx_empty[2], word[7:0]);
        rx_pop = 6'b000100;
        @(negedge clk) rx_pop = 0;
      end
      if (!rx_empty[2]) $fatal(1, "round %0d: too many bytes saved", r);
      if (tx_empty[2] !== (kind > 1)) $fatal(1, "round %0d kind %0d: TX empty=%b", r, kind, tx_empty[2]);
      tx_clear = 6'b000100;
      @(negedge clk) tx_clear = 0;
      if (kind >= 6) reads = reads + 1;
      if (kind >= 2 && kind < 6 && sent[1][0]) odd_writes = odd_writes + 1;
      if (r > 0 && (kind >= 6) != (prev_kind >= 6)) turns = turns + 1;
      prev_kind = kind;
    end
    if (reads < 10 || odd_writes < 5 || turns < 10) $fatal(1, "too little covered");
    $display("i2c read: PASS (%0d transfers: %0d reads, %0d writes with an odd byte, no answer, refused byte)", r, reads, odd_writes);
    $finish;
  end
endmodule
