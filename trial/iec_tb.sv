// A Commodore disk drive, device 8, for the chip as computer. DATA is pad 0, CLK pad 1, ATN pad 2; the drive pulls
// DATA low through ext and the chip hears it on in0. It checks the bus's times (in us, from Commodore's own table):
// a bit is set up 20 before CLK rises and stays 20, a byte is taken within 1000, EOI is 200 of quiet.
`default_nettype none
`timescale 1ns / 1ps

module iec_tb;
  `include "wires.svh"
  wire data = pads[0], clock = pads[1], atn = pads[2];
  always @(*) ins[0] = data;
  integer count = 0, eois = 0, n, base = 0;
  reg [7:0] got[32], sr;
  reg [31:0] under_atn, had_eoi;
  reg listening = 0, eoi;
  realtime moved = 0, t;
  always @(data) moved = $realtime;
  wire taking = !atn || listening;
  task pull; begin ext[0] = 0; ext_oe[0] = 1; end endtask
  task free; ext_oe[0] = 0; endtask
  initial begin
    wait (dut.run != 0); #200000;
    forever begin
      if (!taking) begin free; wait (taking); #100000 pull; end  // here I am; between bytes DATA stays low
      wait (clock && taking || !taking);
      if (taking) begin
        #60000 free; eoi = 0; t = $realtime;  // ready
        while (clock && !eoi) begin #1000 if ($realtime - t > 200000) eoi = 1; end
        if (eoi) begin pull; #60000 free; wait (!clock); end
        for (n = 0; n < 8; n = n + 1) begin
          wait (clock); if ($realtime - moved < 20000) $fatal(1, "a bit came %0.0f ns before CLK", $realtime - moved);
          t = $realtime; #1000 sr = {data, sr[7:1]};
          wait (!clock); if ($realtime - t < 20000) $fatal(1, "a bit stayed %0.0f ns", $realtime - t);
        end
        got[count] = sr; under_atn[count] = !atn; had_eoi[count] = eoi; count = count + 1;
        if (!atn && sr == 8'h28) listening = 1;
        if (!atn && sr == 8'h3F) listening = 0;
        #100000 pull;                      // taken
        #50000;
        wait (!clock || !taking);
      end
    end
  end

  initial #50000000 $fatal(1, "stuck: the drive has %0d bytes", count);
  integer fd, r, i, kind, many, at = 0;
  reg [1023:0] path;
  reg [7:0] b, sent[32];
  initial begin
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(400000);
    r = $fscanf(fd, "%h\n", kind);
    pulse_go(2);  // take the bus: CLK low
    while (kind != 8'hFF) begin
      r = $fscanf(fd, "%h\n", many);
      if (kind == 1) begin pulse_go(1); pause(1000000); end  // ATN low; a drive must answer within 1 ms
      if (data !== 0) $fatal(1, "nobody listens");
      for (i = 0; i < many; i = i + 1) begin r = $fscanf(fd, "%h\n", b); sent[i] = b; end
      for (i = 0; i < many; i = i + 1) send(0, sent[i]);
      while (count < at + many) @(negedge clk);
      pause(400000);
      for (i = 0; i < many; i = i + 1) if (got[at + i] !== sent[i] || under_atn[at + i] !== (kind == 1) || had_eoi[at + i] !== (kind == 0 && i == many - 1))
        $fatal(1, "byte %0d: the drive got %h (ATN %b, EOI %b), want %h", at + i, got[at + i], under_atn[at + i], had_eoi[at + i], sent[i]);
      at = at + many;
      if (kind == 1) begin pulse_go(1); pause(20000); end
      r = $fscanf(fd, "%h\n", kind);
    end
    pulse_go(2);  // let the bus go
    pause(500000);
    if (pads[2:0] !== 3'b111) $fatal(1, "the bus is not free");
    $display("%0d bytes; the drive got every one, and EOI with the last", count);
    $finish;
  end
endmodule
