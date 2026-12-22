// A 10BASE-T receiver on test/ethernet_config.py: it finds the bits from the edges in the
// middle of each, checks both wires, the checksum, the end of the frame and the link pulses.
`default_nettype none
`timescale 1ns / 1ps

module ethernet_tb;
  wire [7:0] pads = 8'hFF;
  `include "bench.svh"
  wire p = pad_oe[0] && pad_out[0], n = pad_oe[1] && pad_out[1];

  reg [7:0] got[2048];
  integer nbits, frames = 0, pulses = 0;
  realtime up;
  reg b, more, edge_seen;
  always @(posedge clk) if (rst_n && p && n) $fatal(1, "both wires high");
  always begin
    wait (p || n);
    if (p) begin  // a link pulse: + for 100 ns. A frame starts with a 1, so - first.
      up = $realtime;
      wait (!p);
      if (n || $realtime - up < 80 || $realtime - up > 125) $fatal(1, "link pulse of %0.0f ns", $realtime - up);
      pulses = pulses + 1;
    end else begin
      nbits = 0; more = 1;
      #25;
      while (more) begin
        b = !p;                             // the first half is the opposite of the bit
        if (p === n) $fatal(1, "bit %0d: no signal", nbits);
        edge_seen = 0;
        fork : middle
          begin wait (p === b); edge_seen = 1; disable middle; end
          begin #45 disable middle; end
        join
        if (edge_seen) begin
          got[nbits/8][nbits%8] = b; nbits = nbits + 1;
          #75;                              // the next first half
        end else if (p) more = 0;           // the end: it stays high
        else $fatal(1, "bit %0d: no edge in the middle", nbits);
      end
      up = $realtime;
      wait (!p);
      if (n || $realtime - up < 100 || $realtime - up > 300) $fatal(1, "end of %0.0f ns", $realtime - up);
      frames = frames + 1;
    end
  end

  function [31:0] crc(input [31:0] c, input [7:0] v);
    integer i;
    begin
      crc = c;
      for (i = 0; i < 8; i = i + 1) crc = (crc >> 1) ^ (crc[0] ^ v[i] ? 32'hEDB88320 : 0);
    end
  endfunction
  reg [7:0] body[2048];
  reg [31:0] c;
  integer r, i, len;
  initial begin
    setup;
    #2000;
    set(10'h20, 8'hDB); set(10'h21, 8'h05);  // CNT 4: 25 us instead of 1 ms, a link pulse every 400 us
    for (r = 0; r < 25; r = r + 1) begin
      len = r == 3 ? 1514 : 60 + $urandom_range(100);
      c = '1;
      for (i = 0; i < 8; i = i + 1) body[i] = i == 7 ? 8'hD5 : 8'h55;
      for (i = 8; i < len + 8; i = i + 1) begin body[i] = r == 0 ? 8'h00 : r == 1 ? 8'hFF : 8'($urandom); c = crc(c, body[i]); end
      for (i = 0; i < 4; i = i + 1) body[len+8+i] = ~c[8*i+:8];
      @(negedge clk);
      for (i = 0; i < len + 12; i = i + 1) begin
        send(0, body[i]);
        if (i == 7) pulse_go(0);
      end
      #9600;
      if (frames != r + 1 || nbits != 8 * (len + 12)) $fatal(1, "frame %0d: %0d frames, %0d bits, want %0d", r, frames, nbits, 8 * (len + 12));
      c = '1;
      for (i = 8; i < len + 12; i = i + 1) c = crc(c, got[i]);
      if (c !== 32'hDEBB20E3) $fatal(1, "frame %0d: checksum", r);
      for (i = 0; i < len + 12; i = i + 1) if (got[i] !== body[i]) $fatal(1, "frame %0d byte %0d: %h, want %h", r, i, got[i], body[i]);
    end
    #2000000 if (pulses < 4) $fatal(1, "%0d link pulses", pulses);
    $display("ethernet: PASS (%0d frames, %0d link pulses)", r, pulses);
    $finish;
  end
endmodule
