// The whole fabric, wired only by register writes (test/fabric_config.py):
// SPI controller, I2C writer, UART send and UART receive, all at the same time.
// Each partner is a model that sees nothing but its own pins.
`default_nettype none
`timescale 1ns / 1ps

module fabric_tb;
  localparam realtime CLK = 16.667;
  localparam realtime BIT = 520 * CLK;
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg cfg_we = 0;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0, tx_data = 0;
  reg [5:0] go = 0, tx_push = 0, tx_clear = 0, rx_pop = 0, rx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;

  reg rx = 1;  // the UART talker
  reg miso = 1'bz;
  tri1 [7:0] w;
  for (genvar p = 0; p < 8; p++) begin : g_pad
    assign w[p] = pad_oe[p] ? pad_out[p] : 1'bz;
  end
  fabric dut (.*, .rx_overflow(), .only_in({3'b111, miso, rx}), .only_out(), .pad_in(w));

  // ---- SPI sensor: pins 0 SCK, 1 MOSI, 2 CS, IN 1 MISO ----
  wire sck = w[0], mosi = w[1], cs = w[2];
  reg [63:0] spi_send, spi_reply = 0, spi_heard;
  integer spi_bits = 0, spi_done = 0;
  always @(negedge cs) begin
    spi_bits = 0; miso = 1'bx;
    #20 miso = spi_reply[63];
  end
  always @(posedge sck) if (cs === 1'b0) begin
    spi_heard[63-spi_bits] = mosi;
    spi_bits = spi_bits + 1;
  end
  always @(negedge sck) if (cs === 1'b0) begin
    miso = 1'bx;
    #20 miso = spi_bits < 64 ? spi_reply[63-spi_bits] : 1'b0;
  end
  always @(posedge cs) if (rst_n) begin spi_done = spi_done + 1; miso = 1'bz; end

  // ---- I2C sensor at 48: pins 4 SCL, 5 SDA ----
  wire scl = w[4], sda = w[5];
  reg pull = 0, active = 0;
  assign w[5] = pull ? 1'b0 : 1'bz;
  reg [7:0] sr, i2c_got[8];
  integer nbit = 0, nbyte = 0, stops = 0;
  always @(negedge sda) if (scl === 1'b1) begin active = 1; nbit = 0; nbyte = 0; end
  always @(posedge sda) if (scl === 1'b1 && active) begin active = 0; stops = stops + 1; end
  always @(posedge scl) if (active) begin
    if (nbit < 8) sr = {sr[6:0], sda};
    nbit = nbit + 1;
  end
  always @(negedge scl) if (active) begin
    if (nbit == 8) begin
      if (nbyte > 0 || sr == 8'h90) #500 pull = 1;
      i2c_got[nbyte] = sr;
      nbyte = nbyte + 1;
    end else if (nbit == 9) begin
      #100 pull = 0;
      nbit = 0;
    end
  end

  // ---- UART listener on pin 3 ----
  reg [7:0] heard;
  integer nheard = 0, b;
  reg listening = 0;
  always @(negedge w[3]) if (listening) begin
    #(BIT / 2) if (w[3] !== 1'b0) $fatal(1, "uart send: bad start bit");
    for (b = 0; b < 8; b = b + 1) #BIT heard[b] = w[3];
    #BIT if (w[3] !== 1'b1) $fatal(1, "uart send: bad stop bit");
    nheard = nheard + 1;
  end

  // ---- UART talker on IN 0, 2% fast, never pausing for the others ----

  integer t, u, ntalk = 0;
  reg stop_talking = 0;
  function [7:0] talk(input integer n);
    talk = 8'(n * 37 + 11);
  endfunction
  initial begin
    wait (listening);
    while (!stop_talking) begin
      rx = 0; #(BIT * 0.98);
      for (u = 0; u < 8; u = u + 1) begin rx = talk(ntalk) >> u; #(BIT * 0.98); end
      rx = 1; #(BIT * 0.98);
      ntalk = ntalk + 1;
    end
  end

  // ---- host ----
  task push(input integer lane, input [7:0] v);
    begin
      tx_data = v; tx_push = 6'd1 << lane;
      @(negedge clk) tx_push = 0;
    end
  endtask
  task expect_rx(input integer lane, input [7:0] v);
    begin
      if (rx_empty[lane] || rx_data[8*lane+:8] !== v)
        $fatal(1, "lane %0d: read %h (empty=%b), want %h", lane, rx_data[8*lane+:8], rx_empty[lane], v);
      rx_pop = 6'd1 << lane;
      @(negedge clk) rx_pop = 0;
    end
  endtask

  reg [18:0] word;
  reg [1023:0] path;
  integer fd, r, j, ns, ni, nread = 0, writes = 0;
  reg [7:0] i2c_msg[8], uart_msg;
  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    repeat (10) @(negedge clk);
    if (pad_oe !== 0) $fatal(1, "an unconfigured chip must not drive any pin");

    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open config");
    while ($fscanf(fd, "%h\n", word) == 1) begin
      {cfg_addr, cfg_data} = word; cfg_we = 1;
      @(negedge clk);
      writes = writes + 1;
    end
    cfg_we = 0;
    repeat (200) @(negedge clk);
    if (spi_done != 0 || stops != 0 || cs !== 1'b1 || w[3] !== 1'b1) 
      $fatal(1, "not quiet after setup: spi_done=%0d stops=%0d cs=%b tx=%b", spi_done, stops, cs, w[3]);
    listening = 1;

    for (r = 0; r < 24; r = r + 1) begin
      ns = 1 + r % 8; ni = 2 + r % 3;
      spi_send = {$urandom, $urandom}; spi_reply = {$urandom, $urandom};
      uart_msg = 8'($urandom);
      for (j = 0; j < ns; j = j + 1) push(0, spi_send[63-8*j-:8]);
      i2c_msg[0] = 8'h90;
      for (j = 1; j < ni; j = j + 1) i2c_msg[j] = 8'($urandom);
      for (j = 0; j < ni; j = j + 1) push(2, i2c_msg[j]);
      push(3, uart_msg);
      go = 6'b001101;  // SPI, I2C and UART send start on the same clock
      @(negedge clk) go = 0;
      repeat (6500) begin
        @(negedge clk);
        if (!rx_empty[1]) begin expect_rx(1, talk(nread)); nread = nread + 1; end
      end

      if (spi_done != r + 1 || spi_bits != 8 * ns) $fatal(1, "round %0d: SPI %0d transfers, %0d bits", r, spi_done, spi_bits);
      for (j = 0; j < ns; j = j + 1) begin
        if (spi_heard[63-8*j-:8] !== spi_send[63-8*j-:8]) $fatal(1, "round %0d: SPI byte %0d wrong", r, j);
        expect_rx(0, spi_reply[63-8*j-:8]);
      end
      if (stops != r + 1 || nbyte != ni) $fatal(1, "round %0d: I2C %0d stops, %0d bytes", r, stops, nbyte);
      for (j = 0; j < ni; j = j + 1)
        if (i2c_got[j] !== i2c_msg[j]) $fatal(1, "round %0d: I2C byte %0d wrong", r, j);
      if (nheard != r + 1 || heard !== uart_msg) $fatal(1, "round %0d: UART sent %h, want %h", r, heard, uart_msg);
    end
    stop_talking = 1;
    if (nread < 24 || nread < ntalk - 1) $fatal(1, "UART received %0d of %0d", nread, ntalk);
    $display("fabric: PASS (%0d register writes, then 24 rounds of SPI + I2C + UART both ways at once)", writes);
    $finish;
  end
endmodule
