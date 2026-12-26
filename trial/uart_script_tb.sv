// The repository's RS-485 sender (pin0, enable on pin1) and UART receiver (in0), at +bit= clocks a
// bit, and a far end that answers from a script. +script= has a list: how many bytes the chip
// sends and the bytes, then how many the far end answers and the bytes. FFFF ends it.
// The far end checks what it hears; the chip must have stored every byte of the answer.
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {5'b11111, ins[0], pads[1:0]}

module uart_script_tb;
  `include "wires.svh"
  integer clocks = 520;
  real BIT;
  integer fd, r, n, m, i, j, k, got, heard = 0, turn = 0, total = 0;
  reg [1023:0] path;
  reg [15:0] v;
  reg [7:0] b, hb, sent[1024], answer[1024];
  always @(negedge pads[0]) if (rst_n && pads[1] === 1'b1) begin : hear
    #(1.5 * BIT);
    for (k = 0; k < 8; k = k + 1) begin hb[k] = pads[0]; #(BIT); end
    if (!pads[0] || hb !== sent[heard]) $fatal(1, "message %0d byte %0d: %h on the wire, want %h", turn, heard, hb, sent[heard]);
    heard = heard + 1;
  end
  always @(negedge clk) if (rst_n && !rx_empty[1]) begin
    take(1, b);
    if (b !== answer[got]) $fatal(1, "message %0d byte %0d: the chip has %h, want %h", turn, got, b, answer[got]);
    got = got + 1;
  end
  initial begin
    setup;
    r = $value$plusargs("bit=%d", clocks); BIT = clocks * CLK;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(30 * BIT);
    r = $fscanf(fd, "%h\n", n);
    while (n != 16'hFFFF) begin
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", v); sent[i] = v; end
      r = $fscanf(fd, "%h\n", m);
      for (i = 0; i < m; i = i + 1) begin r = $fscanf(fd, "%h\n", v); answer[i] = v; end
      heard = 0; got = 0;
      for (i = 0; i < n; i = i + 1) begin
        if (i == 8) pulse_go(0);
        send(0, sent[i]);
      end
      if (n > 0 && n <= 8) pulse_go(0);
      if (n > 0) begin repeat (8) @(negedge clk); wait (!pads[1]); end
      #(20 * BIT);
      for (i = 0; i < m; i = i + 1) begin
        ins[0] = 0; #(BIT);
        for (j = 0; j < 8; j = j + 1) begin ins[0] = answer[i][j]; #(BIT); end
        ins[0] = 1; #(BIT);
      end
      pause(250 * BIT);
      if (heard != n || got != m) $fatal(1, "message %0d: %0d of %0d bytes heard, %0d of %0d stored", turn, heard, n, got, m);
      turn = turn + 1; total = total + n + m;
      r = $fscanf(fd, "%h\n", n);
    end
    $display("%0d messages, %0d bytes; the far end and the chip have every one", turn, total);
    $finish;
  end
endmodule
