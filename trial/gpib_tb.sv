// A listener at address 5 for the chip as GPIB controller and talker. It takes part in the
// handshake for every command (ATN low) and, once told to listen, for data. It checks that the
// wires were still for 2 us before DAV fell and while it was low, and what it got.
`default_nettype none
`timescale 1ns / 1ps
`define WIRES 16
`define WATCH {ren, atn, 1'b1, ifc, ins[1], ins[0], dav, eoi, dio}

module gpib_tb;
  wire [6:0] outs;
  wire dav, eoi, atn, ifc, ren;
  wire [7:0] dio;
  `include "wires.svh"
  assign outs = dut.only_out;
  assign dav = pads[0], eoi = pads[1], atn = outs[1], ifc = outs[2], ren = outs[4];
  assign dio = {pads[7], pads[6], outs[3], pads[5], pads[4], pads[3], outs[0], pads[2]};

  // ---- the listener: NRFD is ins[0], NDAC ins[1] ----
  reg listening = 0;
  wire taking = !atn || listening;
  reg [7:0] got[32];
  reg [31:0] got_atn = 0, got_eoi = 0;
  integer count = 0;
  realtime moved = 0;
  always @(dio or eoi or atn) begin
    if (rst_n && !dav) $fatal(1, "a wire moved while DAV was low");
    moved = $realtime;
  end
  always @(taking) #100 if (taking) begin ins[1] = 0; ins[0] = 1; end else ins[1:0] = 2'b11;
  always @(negedge dav) if (rst_n) begin
    if (!taking) $fatal(1, "a byte with nobody listening");
    if (ins[1:0] !== 2'b01) $fatal(1, "DAV fell before the listener was ready");
    if ($realtime - moved < 2000) $fatal(1, "DAV fell %0.0f ns after the wires moved", $realtime - moved);
    #300 ins[0] = 0;  // not ready for more
    #1500 got[count] = ~dio; got_atn[count] = !atn; got_eoi[count] = !eoi; count = count + 1;
    if (!atn && ~dio == 8'h25) listening = 1;
    if (!atn && ~dio == 8'h3F) listening = 0;
    ins[1] = 1;       // taken
    @(posedge dav) #300 ins[1] = 0;
    #1500 if (taking) ins[0] = 1;  // ready again
  end
  initial begin ins[1] = 0; ins[0] = 1; end  // ATN is low before the chip starts

  integer fd, r, n, i, lane, at = 0, batches = 0;
  reg [1023:0] path;
  reg [7:0] b, want, want_atn, want_eoi;
  initial begin
    setup;
    if (ifc !== 1 || ren !== 0 || dav !== 1) $fatal(1, "IFC %b REN %b DAV %b after setup", ifc, ren, dav);
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(20000);
    r = $fscanf(fd, "%h\n", n);
    while (n != 0) begin
      for (lane = 0; lane < 5; lane = lane + 1)
        for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); send(lane, b); end
      repeat (4) @(negedge clk);
      pulse_go(0);
      pause(n * 12000 + 10000);
      for (i = 0; i < n; i = i + 1) begin
        r = $fscanf(fd, "%h\n", want); r = $fscanf(fd, "%h\n", want_atn); r = $fscanf(fd, "%h\n", want_eoi);
        if (at >= count || got[at] !== want || got_atn[at] !== want_atn[0] || got_eoi[at] !== want_eoi[0])
          $fatal(1, "byte %0d of %0d: the listener got %h (ATN %b, EOI %b), want %h (%b, %b)", at, count, got[at], got_atn[at], got_eoi[at], want, want_atn[0], want_eoi[0]);
        at = at + 1;
      end
      if (count != at || !dav || !atn || !eoi || dio !== 8'hFF || !(&tx_empty[4:0])) $fatal(1, "after a batch: %0d bytes, DAV %b ATN %b EOI %b DIO %b", count, dav, atn, eoi, dio);
      batches = batches + 1;
      r = $fscanf(fd, "%h\n", n);
    end
    $display("%0d batches, %0d bytes; the listener got every one, with ATN and EOI as meant", batches, count);
    $finish;
  end
endmodule
