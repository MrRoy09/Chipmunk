// NEC infrared frames wired by test/nec_config.py. A receiver module turns the 38 kHz light
// into marks and spaces and measures them. Everything runs 25 times too fast to
// keep this short, after checking the real settings.
`default_nettype none
`timescale 1ns / 1ps

module nec_tb;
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
  wire line = pad_oe[0] ? pad_out[0] : 1'b0;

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

  localparam int FAST = 1350;                   // clocks; the real T is 33750
  localparam realtime T = FAST * CLK;
  // ---- the receiver: light while edges keep coming ----
  reg light = 0, on = 0;
  realtime edge_at = 0, since = 0, up = 0, wave_high = 0;
  integer at = 0, nbits = 0, frames = 0;
  reg [31:0] bits;
  localparam realtime HALF = 32 * CLK;           // clocks; really 789, for 38 kHz
  localparam realtime GAP = 1.2 * HALF;
  task mark_over(input realtime m);
    if (at == 0) begin
      if (m < 15.5 * T || m > 16.5 * T) $fatal(1, "first light lasts %0.2f T", m / T);
      at = 1; nbits = 0;
    end else if (m < 0.35 * T || m > 1.3 * T) $fatal(1, "bit %0d: light for %0.2f T", nbits, m / T);
  endtask
  task space_over(input realtime s);
    if (at == 1) begin
      if (s < 7.5 * T || s > 9 * T) $fatal(1, "first gap lasts %0.2f T", s / T);
      at = 2;
    end else if (at == 2) begin
      if (s > 0.7 * T && s < 1.8 * T) bits[nbits] = 0;
      else if (s > 2.7 * T && s < 3.8 * T) bits[nbits] = 1;
      else $fatal(1, "bit %0d: dark for %0.2f T", nbits, s / T);
      nbits = nbits + 1;
    end
  endtask
  always @(line) if (on) begin
    if (line) begin
      if (light) begin  // the first flash may be short: the 38 kHz never stops
        if ($realtime - up > wave_high) wave_high = $realtime - up;
      end else begin
        if (at != 0) space_over($realtime - since);
        light = 1; since = $realtime;
      end
      up = $realtime;
    end
    edge_at = $realtime;
  end
  always @(negedge clk) if (light && $realtime - edge_at > GAP) begin
    light = 0;
    mark_over(edge_at - since);
    since = edge_at;
  end

  reg [31:0] want;
  integer r;
  initial begin
    setup;
    if (dut.g_block[0].u.g_cnt[0].u.period !== 16'd33749) $fatal(1, "T is not 562.5 us");
    if (dut.g_block[0].u.g_cnt[3].u.period !== 16'd788) $fatal(1, "the light is not 38 kHz");
    set(10'h018, 8'd31); set(10'h019, 8'd0);
    set(10'h000, 8'((FAST - 1) & 255)); set(10'h001, 8'((FAST - 1) >> 8));
    on = 1;
    #(3 * T);
    if (light) $fatal(1, "not dark after setup");
    for (r = 0; r < 8; r = r + 1) begin
      want = r == 0 ? 32'hFF00FF00 : r == 1 ? 32'h00000000 : r == 2 ? 32'hFFFFFFFF : $urandom;
      at = 0;
      send(want[7:0]); send(want[15:8]); send(want[23:16]); send(want[31:24]);
      pulse_go;
      while (!tx_empty[0]) @(negedge clk);
      #(45 * T);
      if (light || nbits != 32) $fatal(1, "frame %0d: %0d bits", r, nbits);
      if (bits !== want) $fatal(1, "frame %0d: got %h, want %h", r, bits, want);
      frames = frames + 1;
    end
    if (wave_high > 2.02 * HALF) $fatal(1, "the light has gaps");
    $display("nec: PASS (%0d frames of 32 bits)", frames);
    $finish;
  end
endmodule
