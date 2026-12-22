// A UART talker into test/match_config.py: only bytes that match reach the RX FIFO.
// Then the host changes the value and the mask while it runs.
`default_nettype none
`timescale 1ns / 1ps

module match_tb;
  localparam realtime BIT = 8680.6;  // 115200 baud
  reg rx = 1;
  wire [7:0] pads = 8'hFF;
  `define INS {3'b111, rx}
  `include "bench.svh"

  integer pulses = 0, wanted = 0, n = 0, i;
  always @(posedge clk) if (pad_oe[0] && pad_out[0]) pulses = pulses + 1;

  reg [7:0] got;
  // One byte on the wire, 2% fast, and what must have happened by the end of its stop bit.
  task talk(input [7:0] b, input mine);
    begin
      rx = 0; #(BIT * 0.98);
      for (i = 0; i < 8; i = i + 1) begin rx = b[i]; #(BIT * 0.98); end
      rx = 1; #(BIT * 0.98);
      @(negedge clk);
      n = n + 1;
      if (mine) wanted = wanted + 1;
      if (pulses !== wanted) $fatal(1, "byte %h: %0d pulses, want %0d", b, pulses, wanted);
      if (pad_out[1] !== mine) $fatal(1, "byte %h: the FSM says %b, want %b", b, pad_out[1], mine);
      if (mine) begin
        take(1, got);
        if (got !== b) $fatal(1, "kept %h, sent %h", got, b);
      end
      if (!rx_empty[1]) $fatal(1, "byte %h was kept, or kept twice", b);
    end
  endtask

  initial begin
    setup;
    // The upper half must be 5.
    talk(8'h5A, 1); talk(8'h53, 1); talk(8'hA5, 0); talk(8'h4F, 0); talk(8'h50, 1);
    talk(8'h5F, 1); talk(8'hD0, 0); talk(8'h05, 0); talk(8'hF5, 0); talk(8'h55, 1);
    // The host asks for exactly A5 instead: SHR 1's value and mask are at 06D and 06E.
    set(10'h06D, 8'hA5); set(10'h06E, 8'hFF);
    talk(8'hA5, 1); talk(8'hA4, 0); talk(8'h25, 0); talk(8'h5A, 0); talk(8'hA5, 1);
    // No mask: everything matches.
    set(10'h06E, 8'h00);
    talk(8'h00, 1); talk(8'hFF, 1); talk(8'h3C, 1);
    if (pad_oe !== 8'h03) $fatal(1, "wrong pins driven: %b", pad_oe);
    $display("match: PASS (%0d bytes, %0d kept; value and mask changed while running)", n, wanted);
    $finish;
  end
endmodule
