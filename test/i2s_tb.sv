// I2S audio out on the fabric, wired only by test/i2s_config.py. The listener finds
// the words from WS alone, as an audio chip does.
`default_nettype none
`timescale 1ns / 1ps

module i2s_tb;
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
        @(negedge clk);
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

  wire sck = pad_oe[0] & pad_out[0], sd = pad_oe[1] & pad_out[1], ws = pad_oe[2] & pad_out[2];

  // ---- the audio chip ----  a word ends with the first bit after WS changes
  reg on = 0, ws_was;
  reg [15:0] sr;
  reg [15:0] heard[256];
  integer nbits, nheard, bad_ws;
  realtime t_rise = 0, t_change = 0;
  always @(sd or ws) begin
    t_change = $realtime;
    if (on && sck) $fatal(1, "SD or WS changed while SCK was high");
  end
  always @(posedge sck) if (on) begin
    if ($realtime - t_change < 100) $fatal(1, "SD or WS not steady before SCK rises");
    if (t_rise > 0 && ($realtime - t_rise < 660 || $realtime - t_rise > 673)) $fatal(1, "gap in SCK: %0.0f ns", $realtime - t_rise);
    t_rise = $realtime;
    sr = {sr[14:0], sd};
    nbits = nbits + 1;
    if (ws !== ws_was) begin
      if (nbits != 16) $fatal(1, "word %0d has %0d bits", nheard, nbits);
      if (ws_was !== nheard[0]) bad_ws = bad_ws + 1;
      heard[nheard] = sr;
      nheard = nheard + 1;
      nbits = 0;
      ws_was = ws;
    end
  end

  reg [15:0] sent[256];
  integer r, n, j, total = 0;
  initial begin
    configure;
    for (r = 0; r < 12; r = r + 1) begin
      n = 2 * (1 + (r < 4 ? r : $urandom_range(20)));  // words, left and right
      if (r == 5) n = n + 1;  // stops after a left word; the next stream must still start on the left
      for (j = 0; j < n; j = j + 1) sent[j] = r == 0 ? 16'h8001 : 16'($urandom);
      nbits = 0; nheard = 0; bad_ws = 0; ws_was = 0; t_rise = 0;
      for (j = 0; j < n && j < 4; j = j + 1) begin send(sent[j][15:8]); send(sent[j][7:0]); end
      on = 1;
      go = 6'b000001;
      @(negedge clk) go = 0;
      for (j = 4; j < n; j = j + 1) begin send(sent[j][15:8]); send(sent[j][7:0]); end
      while (!tx_empty[0]) @(negedge clk);
      repeat (16 * 40) @(negedge clk);
      on = 0;
      if (nheard != n || nbits != 0 || bad_ws != 0) $fatal(1, "round %0d: %0d words, want %0d, %0d bits over, %0d on the wrong side", r, nheard, n, nbits, bad_ws);
      for (j = 0; j < n; j = j + 1)
        if (heard[j] !== sent[j]) $fatal(1, "round %0d word %0d: heard %h, want %h", r, j, heard[j], sent[j]);
      total = total + n;
    end
    $display("i2s: PASS (%0d words of 16 bits, left and right, no gaps)", total);
    $finish;
  end
endmodule
