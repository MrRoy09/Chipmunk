// A UART to SPI adapter on the fabric, wired only by test/bridge_config.py.
// After setup the host inputs never move. Bytes go in on the UART, an SPI device
// checks them and replies, and the replies must come out on the UART.
`default_nettype none
`timescale 1ns / 1ps

module bridge_tb;
  localparam realtime CLK = 16.667, BIT = 8680.6;  // 115200 baud
  localparam int N = 60;
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg cfg_we = 0;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0;
  wire [7:0] tx_data = 0;
  wire [5:0] go = 0, tx_push = 0, tx_clear = 0, rx_pop = 0, rx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  reg uart_in = 1, miso = 1, on = 0;
  fabric dut (.*, .rx_overflow(), .only_in({3'b111, miso, uart_in}), .only_out(), .pad_in(8'hFF));
  wire sck = pad_out[0], mosi = pad_out[1];
  wire cs = pad_oe[2] ? pad_out[2] : 1'b1;
  wire uart_out = pad_oe[3] ? pad_out[3] : 1'b1;

  reg [7:0] sent[N], reply[N], heard, out, back;
  integer at_spi = 0, at_uart = 0, b, k, i, j, fd;

  // ---- the SPI device, mode 0 ----
  always @(negedge cs) if (on) begin
    if (at_spi == N) $fatal(1, "one transfer too many");
    out = reply[at_spi];
    miso = out[7];
    for (b = 0; b < 8; b = b + 1) begin
      @(posedge sck) heard = {heard[6:0], mosi};
      @(negedge sck) out = out << 1;
      #15 miso = out[7];
    end
    if (heard !== sent[at_spi]) $fatal(1, "SPI byte %0d: got %h, want %h", at_spi, heard, sent[at_spi]);
    at_spi = at_spi + 1;
  end

  // ---- whoever listens to the UART ----
  always @(negedge uart_out) if (on) begin
    if (at_uart == N) $fatal(1, "one reply too many");
    #(BIT / 2) if (uart_out !== 1'b0) $fatal(1, "reply %0d: start bit too short", at_uart);
    for (k = 0; k < 8; k = k + 1) #BIT back[k] = uart_out;
    #BIT if (uart_out !== 1'b1) $fatal(1, "reply %0d: no stop bit", at_uart);
    if (back !== reply[at_uart]) $fatal(1, "reply %0d: got %h, want %h", at_uart, back, reply[at_uart]);
    at_uart = at_uart + 1;
  end

  reg [18:0] word;
  reg [1023:0] path;
  initial begin
    for (i = 0; i < N; i = i + 1) begin sent[i] = $urandom; reply[i] = $urandom; end
    {sent[0], sent[1], reply[0], reply[1]} = 32'h00FF_FF00;
    repeat (4) @(negedge clk);
    rst_n = 1;
    on = 1;  // setting up must not send anything either
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open config");
    while ($fscanf(fd, "%h\n", word) == 1) begin
      {cfg_addr, cfg_data} = word; cfg_we = 1;
      @(negedge clk);
    end
    cfg_we = 0;
    repeat (2000) @(negedge clk);
    if (!cs || !uart_out) $fatal(1, "not quiet with nothing to do");

    for (i = 0; i < N; i = i + 1) begin  // mostly back to back
      uart_in = 0;
      #BIT for (j = 0; j < 8; j = j + 1) begin uart_in = sent[i][j]; #BIT; end
      uart_in = 1;
      #BIT if (i % 7 == 6) #($urandom_range(40000));
    end
    #(15 * BIT);
    if (at_spi != N || at_uart != N) $fatal(1, "only %0d on SPI and %0d back on the UART", at_spi, at_uart);
    if (tx_empty !== 6'h3F || rx_empty !== 6'h3F) $fatal(1, "bytes left behind: %b %b", tx_empty, rx_empty);
    $display("bridge: PASS (%0d bytes UART to SPI, %0d replies back, host silent)", at_spi, at_uart);
    $finish;
  end
endmodule
