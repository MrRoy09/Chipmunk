// SPI target on the fabric, wired only by test/spi_target_config.py. The controller's
// clock is unrelated to the chip's, and it also talks to another target on the same bus.
`default_nettype none
`timescale 1ns / 1ps

module spi_target_tb;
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
  reg cs = 1, sck = 0, mosi = 0;
  fabric dut (.*, .rx_overflow(), .only_in({4'hF, cs}), .only_out(), .pad_in({6'h3F, mosi, sck}));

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

  wire miso = pad_oe[2] ? pad_out[2] : 1'bz;
  realtime half;
  reg [7:0] sent[8], reply[8], got;
  integer r, n, j, i, speed, total = 0;

  task transfer(input integer bits);  // mode 0: both sides change on SCK falling
    begin
      cs = 0;
      mosi = sent[0][7];
      #(half > 200 ? half : 200);
      for (i = 0; i < bits; i = i + 1) begin
        got = {got[6:0], miso};
        sck = 1;
        #half sck = 0;
        if (i % 8 == 7 && got !== reply[i/8])
          $fatal(1, "round %0d byte %0d at %0.0f ns: controller read %h, want %h", r, i / 8, half, got, reply[i/8]);
        mosi = i + 1 < bits ? sent[(i+1)/8][7-(i+1)%8] : 1'($urandom);
        #half;
      end
      cs = 1;
      #200;
      if (miso !== 1'bz) $fatal(1, "round %0d: still driving MISO after CS rose", r);
    end
  endtask

  initial begin
    configure;
    if (pad_oe !== 0) $fatal(1, "driving a pin while not selected");
    for (r = 0; r < 200; r = r + 1) begin
      speed = r % 4;
      half = speed == 0 ? 501.3 : speed == 1 ? 253.7 : speed == 2 ? 167.1 : 125.3;  // 1 to 4 MHz
      #($urandom_range(40));  // land anywhere in the chip's clock
      if (r % 5 == 4) begin  // the other target's traffic: ignore it
        repeat (13) begin
          mosi = 1'($urandom);
          #half sck = 1;
          #half sck = 0;
          if (miso !== 1'bz) $fatal(1, "round %0d: drove MISO while not selected", r);
        end
      end
      if (r % 7 == 6) begin  // CS rises in the middle of a byte
        sent[0] = 8'($urandom); reply[0] = 8'h00;
        transfer(5);
        if (!rx_empty[0]) $fatal(1, "round %0d: saved a part of a byte", r);
      end
      n = 1 + $urandom_range(7);
      @(negedge clk);
      for (j = 0; j < n; j = j + 1) begin
        sent[j] = 8'($urandom); reply[j] = 8'($urandom);
        send(reply[j]);
      end
      transfer(8 * n);
      @(negedge clk);
      for (j = 0; j < n; j = j + 1) begin
        if (rx_empty[0] || rx_data[7:0] !== sent[j])
          $fatal(1, "round %0d byte %0d at %0.0f ns: chip got %h (empty=%b), want %h", r, j, half, rx_data[7:0], rx_empty[0], sent[j]);
        rx_pop = 6'b000001;
        @(negedge clk) rx_pop = 0;
      end
      if (!rx_empty[0] || !tx_empty[0]) $fatal(1, "round %0d: bytes left over", r);
      total = total + n;
    end
    $display("spi target: PASS (%0d bytes both ways at 1, 2, 3 and 4 MHz, shared bus, broken-off bytes)", total);
    $finish;
  end
endmodule
