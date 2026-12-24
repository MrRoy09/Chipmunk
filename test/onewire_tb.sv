// 1-Wire on the fabric, wired only by test/onewire_config.py. The sensor model takes
// every timing the DS18B20 datasheet allows, and checks the chip's against it.
`default_nettype none
`timescale 1ns / 1ps

module onewire_tb;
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
  reg pull = 0;  // the sensor pulls low
  wire chip_low = pad_oe[0] && !pad_out[0];
  wire bus;
  assign #(2000, 0) bus = !(chip_low || pull);  // the resistor needs 2 us to raise the wire
  fabric dut (.*, .rx_overflow(), .only_in(5'h1F), .only_out(), .pad_in({7'h7F, bus !== 1'b0}));

  reg [18:0] word;
  reg [1023:0] path;
  integer fd;
  task configure;
    begin
      repeat (4) @(negedge clk);
      rst_n = 1;
      if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
      fd = $fopen(path, "r");
      if (fd == 0) $fatal(1, "cannot open config");
      while ($fscanf(fd, "%h\n", word) == 1) begin
        {cfg_addr, cfg_data} = word; cfg_we = 1;
        @(negedge clk) cfg_we = 0;
        repeat (32) @(negedge clk);  // a byte takes the host at least this long
      end
      cfg_we = 0;
      repeat (50) @(negedge clk);
    end
  endtask
  task send(input [7:0] v);
    begin
      while (tx_full[0]) @(negedge clk);
      tx_data = v; tx_push = 6'b000001;
      @(negedge clk) tx_push = 0;
    end
  endtask


  // ---- the sensor ----
  localparam realtime US = 1000;
  reg present = 1;
  realtime t_wait, t_presence, t_sample, t_hold;  // picked per round
  realtime fell = 0, rose = 0;
  reg [7:0] heard[16], memory[9], sr;
  integer nbits = 0, out_bits = -1, resets = 0;  // out_bits >= 0: sending
  reg in_reset = 1;
  always @(posedge clk) if (pad_oe[0] && pad_out[0]) $fatal(1, "chip drives the wire high");

  always @(posedge chip_low) begin
    if (rose > 0 && $realtime - rose < (in_reset ? 480 * US : 1 * US)) $fatal(1, "started %0.0f ns after letting go", $realtime - rose);
    if (!in_reset && $realtime - fell < 60 * US) $fatal(1, "bit of only %0.0f ns", $realtime - fell);
    fell = $realtime;
  end
  always @(negedge chip_low) if (rst_n && fell > 0) begin : let_go
    realtime low;
    low = $realtime - fell;
    rose = $realtime;
    if (low >= 480 * US) begin
      resets = resets + 1;
      in_reset = 1; nbits = 0; out_bits = -1;
    end else begin
      in_reset = 0;
      if (!((low > 1 * US && low < 15 * US) || (low >= 60 * US && low < 120 * US))) $fatal(1, "low for %0.0f ns", low);
    end
  end
  always @(posedge bus) if (present && in_reset && resets > 0 && !pull && $realtime - rose < 5 * US) begin
    #(t_wait) pull = 1;
    #(t_presence) pull = 0;
  end
  always @(negedge bus) if (present && !pull) begin : a_bit
    if (out_bits >= 0) begin
      if (out_bits < 72 && !memory[out_bits/8][out_bits%8]) begin
        pull = 1;
        #(t_hold) pull = 0;
      end
      out_bits = out_bits + 1;
    end else begin
      #(t_sample);
      sr = {bus, sr[7:1]};
      nbits = nbits + 1;
      if (nbits % 8 == 0) begin
        heard[nbits/8-1] = sr;
        if (nbits == 16 && sr == 8'hBE) out_bits = 0;  // read scratchpad
      end
    end
  end

  // ---- the host ----
  reg [7:0] sent[16], want[16];
  integer r, n, j, i, clocks, reads = 0, total = 0;
  task talk;  // send n bytes, check what comes back
    begin
      for (j = 0; j < n && j < 8; j = j + 1) send(sent[j]);
      go = 6'b000001;
      @(negedge clk) go = 0;
      clocks = 0;
      i = 0;
      while (i < n) begin
        if (j < n && !tx_full[0]) begin send(sent[j]); j = j + 1; end
        if (!rx_empty[0]) begin
          if (rx_data[7:0] !== want[i]) $fatal(1, "round %0d byte %0d: got %h, want %h", r, i, rx_data[7:0], want[i]);
          rx_pop = 6'b000001;
          @(negedge clk) rx_pop = 0;
          i = i + 1;
        end else @(negedge clk);
        clocks = clocks + 1;
        if (clocks > 1000000) $fatal(1, "round %0d: stuck after %0d bytes", r, i);
      end
      repeat (6000) @(negedge clk);  // 100 us: nothing more may happen
      if (chip_low || !rx_empty[0] || !tx_empty[0]) $fatal(1, "round %0d: did not end", r);
      total = total + n;
    end
  endtask

  initial begin
    configure;
    if (chip_low) $fatal(1, "pulls low when idle");
    for (r = 0; r < 8; r = r + 1) begin
      t_wait     = r == 0 ? 15 * US : r == 1 || r == 2 ? 60 * US : $urandom_range(60000, 15000);
      t_presence = r == 0 || r == 2 ? 58 * US : r == 1 ? 240 * US : $urandom_range(240000, 58000);
      t_sample   = r == 0 ? 15 * US : r == 1 ? 60 * US : $urandom_range(60000, 15000);
      t_hold     = r == 0 ? 13 * US : r == 1 ? 60 * US : $urandom_range(60000, 13000);  // plus 2 us to rise: 15 at least
      for (j = 0; j < 9; j = j + 1) memory[j] = 8'($urandom);
      sent[0] = 8'hCC;
      if (r == 3) begin  // nobody there
        present = 0;
        sent[1] = 8'h44;
        send(sent[0]); send(sent[1]);
        go = 6'b000001;
        @(negedge clk) go = 0;
        repeat (80000) @(negedge clk);
        if (chip_low || !rx_empty[0] || tx_empty[0] || !in_reset) $fatal(1, "talked to nobody");
        tx_clear = 6'b000001;
        @(negedge clk) tx_clear = 0;
        present = 1;
      end else if (r % 2 == 0) begin  // read: the temperature, or all 9 bytes
        n = r == 4 ? 11 : 4;
        sent[1] = 8'hBE;
        for (j = 2; j < n; j = j + 1) sent[j] = 8'hFF;
        for (j = 0; j < n; j = j + 1) want[j] = j < 2 ? sent[j] : memory[j-2];
        talk;
        reads = reads + 1;
      end else begin  // write scratchpad: 3 bytes
        n = 5;
        sent[1] = 8'h4E;
        for (j = 2; j < n; j = j + 1) sent[j] = 8'($urandom);
        for (j = 0; j < n; j = j + 1) want[j] = sent[j];
        talk;
        if (nbits != 8 * n) $fatal(1, "round %0d: sensor heard %0d bits", r, nbits);
      end
      if (r != 3) for (j = 0; j < (r % 2 ? n : 2); j = j + 1)
        if (heard[j] !== sent[j]) $fatal(1, "round %0d byte %0d: sensor heard %h, want %h", r, j, heard[j], sent[j]);
      if (resets != r + 1) $fatal(1, "round %0d: %0d resets", r, resets);
    end
    $display("onewire: PASS (%0d bytes, %0d reads, fastest and slowest sensor, no sensor)", total, reads);
    $finish;
  end
endmodule
