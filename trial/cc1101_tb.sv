// A CC1101 radio's SPI port for the chip as controller: status byte first, registers, bursts,
// VERSION = 14. Wires: 0 SCK, 1 MOSI, 2 CS, 3 MISO (in1). The chip must have stored every byte
// the radio gave.
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {4'b1111, ins[1], pads[2:0]}

module cc1101_tb;
  `include "wires.svh"
  wire sck = pads[0], mosi = pads[1], cs = pads[2];
  initial ext_oe[0] = 1;  // SCK rests low before setup
  reg [7:0] regs[0:63];
  reg [7:0] cmd, in, out;
  reg [5:0] addr;
  integer bits, bytes_in;
  function [7:0] value(input [5:0] a, input burst);
    value = !burst || a < 6'h30 ? regs[a] : a == 6'h31 ? 8'h14 : 8'h00;
  endfunction
  realtime fell;
  always @(negedge cs) begin bits = 0; bytes_in = 0; out = 8'h0F; ins[1] = 0; fell = $realtime; end
  always @(posedge cs) ins[1] = 1;
  always @(posedge sck) if (!cs) begin
    if ($realtime - fell < 20) $fatal(1, "the clock rose %0.0f ns after CS fell", $realtime - fell);
    if (bytes_in == 0 && bits == 0) out = mosi ? 8'h00 : 8'h0F;  // a read: 0 bytes in the RX FIFO; else 15 free in the TX FIFO
    in = {in[6:0], mosi}; bits = bits + 1;
    if (bits == 8) begin
      bits = 0;
      if (bytes_in == 0) begin cmd = in; addr = in[5:0]; end
      else begin
        if (!cmd[7]) regs[addr] = in;
        if (cmd[6] && addr != 6'h3F) addr = addr + 1;
      end
      bytes_in = bytes_in + 1;
      out = cmd[7] ? value(addr, cmd[6]) : 8'h0F;
    end
  end
  always @(negedge sck) if (!cs) #20 ins[1] = bits == 0 ? out[7] : out[7 - bits];
  always @(negedge cs) #20 ins[1] = 1'b0;  // ready: then the first status bit
  always @(negedge cs) #25 ins[1] = out[7];

  integer fd, r, n, i, commands = 0;
  reg [1023:0] path;
  reg [7:0] b, got;
  initial begin
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(5000);
    r = $fscanf(fd, "%h\n", n);
    while (n != 0) begin
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); send(0, b); end
      pulse_go(0);
      pause(n * 1400 + 600);
      if (!cs) $fatal(1, "CS still low");
      for (i = 0; i < n; i = i + 1) begin
        r = $fscanf(fd, "%h\n", b); take(0, got);
        if (got !== b) $fatal(1, "command %0d byte %0d: the chip has %h, want %h", commands, i, got, b);
      end
      commands = commands + 1;
      r = $fscanf(fd, "%h\n", n);
    end
    $display("%0d commands; the chip stored every byte the radio gave", commands);
    $finish;
  end
endmodule
