// The CAN listener wired by test/can_listen_config.py, against a sender built here:
// clocks up to 1.2% off, moving edges, with and without an acknowledge, error flags,
// glitches, and a bus that is already busy when the chip is set up.
`default_nettype none
`timescale 1ns / 1ps

`ifndef BENCH
  `define BENCH can_listen_tb  // can_uart_tb.sv uses it too
`endif
module `BENCH;
  localparam realtime CLK = 16.667;
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg cfg_we = 0, line = 1;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0;
  wire [7:0] tx_data = 0;
  reg [5:0] rx_pop = 0, rx_clear = 0;
  wire [5:0] go = 0, tx_push = 0, tx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  fabric dut (.*, .rx_overflow(), .only_in(5'h1F), .only_out(), .pad_in({3'b111, line, 4'hF}));

  reg [7:0] heard[32];
  integer nheard = 0;
`ifdef VIA_UART
  // ---- the computer: 2 Mbaud on pin 6, and the host is silent ----
  wire uart = pad_oe[6] ? pad_out[6] : 1'b1;
  integer b;
  always @(negedge clk) if (pad_oe & 8'hBF) $fatal(1, "drives another pin");
  always @(negedge uart) begin
    #250 if (uart) $fatal(1, "bad start bit");
    for (b = 0; b < 8; b = b + 1) #500 heard[nheard][b] = uart;
    #500 if (!uart) $fatal(1, "bad stop bit");
    nheard = nheard + 1;
  end
`else
  always @(negedge clk) if (pad_oe != 0) $fatal(1, "a listener drives the bus");
  // ---- the host reads bytes as they come ----
  always @(negedge clk) begin
    rx_pop = 0;
    if (!rx_empty[2] && rx_clear == 0) begin
      heard[nheard] = rx_data[23:16]; nheard = nheard + 1; rx_pop = 6'b000100;
    end
  end
`endif

  // ---- the sender ----
  realtime bit_ns = 1000;
  reg sweep = 0;  // steady edges
  integer run = 0, nstuff = 0;
  reg last = 1;
  task raw(input b);  // edges up to 40 ns early or late; the next bit makes up for it
    realtime j;
    begin
      j = sweep ? 0 : $urandom_range(40);
      #j line = b;
      #(bit_ns - j);
    end
  endtask
  task stuffed(input b);
    begin
      raw(b);
      run = b == last ? run + 1 : 1; last = b;
      if (run == 5) begin raw(!b); last = !b; run = 1; nstuff = nstuff + 1; end
    end
  endtask

  reg f[128], rest[128];
  reg [7:0] want[16];
  reg [10:0] ident;
  reg [15:0] head;
  reg [7:0] v;
  integer len, nwant, i, k, r, n, cut, frames = 0, broken = 0, silent = 0, fd;
  reg ack;

  task build(input integer size);
    begin
      n = size;
      ident = sweep || $urandom_range(3) == 0 ? 11'h000 : $urandom;
      head = {1'b0, ident, 3'b000, 1'(n >> 3)};
      for (i = 0; i < 16; i = i + 1) f[i] = head[15-i];
      for (i = 0; i < 3; i = i + 1) f[16+i] = 1'(n >> (2 - i));
      len = 19 + 8 * n;
      for (i = 0; i < n; i = i + 1) begin
        v = r % 4 == 0 ? 8'h00 : r % 4 == 1 ? 8'hFF : $urandom;
        for (k = 0; k < 8; k = k + 1) f[19+8*i+k] = v[7-k];
      end
      for (i = 0; i < 128; i = i + 1) rest[i] = i < len ? f[i] : 1'b0;
      for (i = 0; i < len; i = i + 1)
        if (rest[i]) for (k = 0; k < 16; k = k + 1) rest[i+k] = rest[i+k] ^ 1'(16'hC599 >> (15 - k));
      for (i = 0; i < 15; i = i + 1) f[len+i] = rest[len+i];
      len = len + 15;
      f[len] = 1;  // the CRC delimiter fills the last byte
      nwant = 5 + n;
      for (i = 0; i < nwant; i = i + 1)
        for (k = 0; k < 8; k = k + 1) want[i][7-k] = 8 * i + k < 5 ? 1'b0 : f[8*i+k-5];
    end
  endtask
  task frame;
    begin
      run = 0;
      for (i = 0; i < len; i = i + 1) stuffed(f[i]);
      raw(1); raw(!ack); raw(1);              // CRC delimiter, acknowledge and its delimiter
      repeat (7) raw(1);                      // end of frame
      repeat (3) raw(1);                      // the least there is before the next frame
    end
  endtask
  task check;
    begin
      if (nheard != nwant) $fatal(1, "frame %0d, %0d data bytes: %0d bytes came, want %0d", r, n, nheard, nwant);
      heard[0] = heard[0] & 8'h07;            // the top 5 bits are leftovers
      for (i = 0; i < nwant; i = i + 1)
        if (heard[i] !== want[i]) $fatal(1, "frame %0d, %0d data bytes: byte %0d is %h, want %h", r, n, i, heard[i], want[i]);
      nheard = 0; frames = frames + 1;
      if (!ack) silent = silent + 1;
    end
  endtask

  reg [18:0] word;
  reg [1023:0] path;
  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open config");
    r = 2; ack = 1; build(8);
    fork
      frame;  // already under way while the chip is being set up
      begin
        #20000;
        @(negedge clk);  // or the first write is over before a clock edge sees it
        while ($fscanf(fd, "%h\n", word) == 1) begin
          {cfg_addr, cfg_data} = word; cfg_we = 1;
          @(negedge clk);
        end
        cfg_we = 0;
      end
    join
    if (nheard != 0) $fatal(1, "stored part of a frame that began before setup");

    for (r = 0; r < 400; r = r + 1) begin
      // The first 130 frames, with steady edges, begin half a clock later each time measured
      // against the chip's bit timer, and have four 0s after the start bit: once the timer
      // ticked in the very clock the start bit arrived, and the 0s then counted as six equal bits.
      sweep = r < 130;
      bit_ns = sweep ? 1000.0 : 988.0 + $urandom_range(240) / 10.0;
      ack = $urandom_range(3) != 0;
      build($urandom_range(8));
      frame;
      check;
      if (sweep) #(r * CLK / 2);
      else case ($urandom_range(9))
        0: #($urandom_range(20000));          // a quiet bus
        1: begin                              // a glitch too short to be a start bit
          line = 0; #($urandom_range(500)); line = 1; #12000;
          if (nheard != 0) $fatal(1, "a glitch was stored");
        end
        2: begin                              // a frame broken off by an error flag
          cut = 1 + $urandom_range(len - 2);
          build(n); run = 0;
          for (i = 0; i < cut && i < len; i = i + 1) stuffed(f[i]);
          repeat (6 + $urandom_range(6)) raw(0);
          repeat (11) raw(1);
          // Broken off at the very end, the last byte still fills up, but without the delimiter.
          if (nheard > nwant || (nheard == nwant && heard[nwant-1][0])) $fatal(1, "a broken frame came out whole");
          rx_clear = 6'b000100; @(negedge clk) rx_clear = 0;
          nheard = 0; broken = broken + 1;
        end
        default: ;                            // the next frame at once
      endcase
    end
    if (silent == 0 || broken == 0) $fatal(1, "a case was never tried");
    $display("can listen: PASS (%0d frames, %0d stuff bits, %0d without an acknowledge, %0d broken off)", frames, nstuff, silent, broken);
    $finish;
  end
endmodule
