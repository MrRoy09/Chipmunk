// The chip as the SPI controller of trial/spi_host.py, and a device that works from a script.
// +script= has a list: how many bytes, the bytes the host queues, the bytes the device gives.
// FFFE turns the level on out0 over, FFFD n waits n microseconds, FFFF ends. The device samples
// the wires itself; what it heard, and what the chip stored, must be the script's.
// +late: the device changes MISO after the edge that takes MOSI, as Microwire parts do.
// +mode= 0 to 3, +cs_high, +skip= bits without a clock, +sdio one data wire, as in spi_host.py.
// Wires: 0 SCK, 1 MOSI, 2 CS, 3 MISO, 4 the level.
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {3'b111, level, ins[1], pads[2:0]}

module spi_script_tb;
  wire level;
  `include "wires.svh"
  assign level = dut.only_out[0];
  integer mode = 0, skip = 0, r, clocked = 0;
  reg cs_high, sdio, late;
  initial begin
    r = $value$plusargs("mode=%d", mode); r = $value$plusargs("skip=%d", skip);
    cs_high = $test$plusargs("cs_high"); sdio = $test$plusargs("sdio"); late = $test$plusargs("late");
    ext_oe[0] = mode < 2; ext_oe[2] = cs_high;  // resistors to ground, for the time before the settings
  end
  wire sck = pads[0] ^ (mode >= 2), cs = pads[2] ^ cs_high;

  // ---- the device ----
  reg [15:0] sends[16384], gives[16384];
  integer n = 0, at = 0, transfers = 0;  // bytes in this transfer; bits so far
  reg gave;
  realtime moved = 0, edged = 0;
  wire bit_now = at < 8 * n ? gives[at / 8][7 - at % 8] : 1'b1;
  task show;
    begin
      gave = at < 8 * n ? gives[at / 8][7 - at % 8] : 1'b1;
      if (sdio) begin ext[1] = 0; ext_oe[1] = !gave; end else ins[1] = gave;
    end
  endtask
  always @(pads[1]) if (!sdio) begin
    moved = $realtime;
    if (rst_n && !cs && $realtime - edged < 15) $fatal(1, "MOSI moved %0.0f ns after the clock edge that takes it", $realtime - edged);
  end
  always @(negedge cs) if (rst_n) begin
    if (sck) $fatal(1, "CS while the clock is not at rest");
    at = skip; edged = 0;
    if (!mode[0] && !late) #10 show;
  end
  task sample;
    begin
      if ($realtime - moved < 15) $fatal(1, "MOSI moved %0.0f ns before the clock edge", $realtime - moved);
      edged = $realtime;
      if (at >= 8 * n) $fatal(1, "more than %0d bits", 8 * n);
      if (pads[1] !== (sends[at / 8][7 - at % 8] & (gives[at / 8][7 - at % 8] | !sdio)))
        $fatal(1, "transfer %0d, bit %0d: the wire has %b", transfers, at, pads[1]);
      at = at + 1; clocked = clocked + 1;
    end
  endtask
  always @(posedge sck) if (rst_n && !cs) if (mode[0]) #10 show; else begin if (late) ins[1] <= #100 bit_now; sample; end
  always @(negedge sck) if (rst_n && !cs) if (mode[0]) sample; else if (!late) #10 show;
  always @(posedge cs) if (rst_n) begin
    if (sck) $fatal(1, "CS ended while the clock was not at rest");
    #10 ins[1] = 1; if (sdio) ext_oe[1] = 0; end

  // ---- the host: it reads every byte as it comes ----
  integer nheard = 0;
  reg [7:0] hb, hw, mask;
  always @(negedge clk) if (rst_n && !rx_empty[0]) begin
    take(0, hb);
    mask = nheard == 0 ? 8'hFF >> skip : 8'hFF;
    hw = gives[nheard][7:0] & (sdio ? sends[nheard][7:0] : 8'hFF);
    if ((hb & mask) !== (hw & mask)) $fatal(1, "transfer %0d, byte %0d: the chip has %h, the device gave %h", transfers, nheard, hb, hw);
    nheard = nheard + 1;
  end
  integer fd, i, w;
  reg [15:0] v;
  reg [1023:0] path;
  initial begin
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(5000);
    r = $fscanf(fd, "%h\n", v);
    while (v != 16'hFFFF) begin
      if (v == 16'hFFFE) begin pulse_go(1); pause(200); end
      else if (v == 16'hFFFD) begin r = $fscanf(fd, "%h\n", w); pause(w * 1000.0); end
      else begin
        n = v; nheard = 0;
        for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", v); sends[i] = v; end
        for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", v); gives[i] = v; end
        @(negedge clk);
        for (i = 0; i < n; i = i + 1) begin
          if (i == 8) pulse_go(0);
          send(0, sends[i][7:0]);
        end
        if (n <= 8) pulse_go(0);
        repeat (4) @(negedge clk);
        while (!cs || nheard < n) @(negedge clk);
        pause(300);
        if (nheard != n || at != 8 * n) $fatal(1, "transfer %0d: %0d of %0d bytes, %0d bits", transfers, nheard, n, at);
        transfers = transfers + 1;
      end
      r = $fscanf(fd, "%h\n", v);
    end
    pause(2000);
    $display("%0d transfers, %0d clocks; the device and the chip have every bit", transfers, clocked);
    $finish;
  end
endmodule
