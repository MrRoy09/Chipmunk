// Self-check for pin: drive modes, a shared wire with a pull-up, input edges.
`default_nettype none
`timescale 1ns / 1ps

module pin_tb;
  reg clk = 0, rst_n = 0, open_drain = 0, out = 0, oe = 1;
  reg other_low = 0;  // another device pulling the shared wire low
  wire level, rise, fall, pad_out, pad_oe;
  integer i, d, rises, falls;

  tri1 w;  // pull-up resistor
  assign w = pad_oe ? pad_out : 1'bz;
  assign w = other_low ? 1'b0 : 1'bz;

  always #5 clk = ~clk;

  pin dut (.*, .pad_in(w));

  task check(input ok, input [8*20-1:0] what);
    if (ok !== 1'b1)
      $fatal(1, "%0s: i=%0d d=%0d wire=%b pad_out=%b pad_oe=%b level=%b rise=%b fall=%b",
             what, i, d, w, pad_out, pad_oe, level, rise, fall);
  endtask

  // An open-drain pin must never drive a 1. Outputs are registered, so judge
  // them by the setting at the last clock edge.
  reg od_seen = 0;
  always @(posedge clk) od_seen <= open_drain;
  always @(negedge clk)
    if (od_seen && pad_oe && pad_out) $fatal(1, "open drain drove a 1");

  // pad_out must already be 0 when an open-drain pin lets go, or the pad could
  // glitch high while the driver turns off.
  always @(negedge clk)
    if (od_seen && pad_out && rst_n) $fatal(1, "open drain pad_out is 1");

  initial begin
    i = 0; d = 0;
    // Reset lets go even though oe asks to drive.
    repeat (2) @(negedge clk);
    check(!pad_oe && w === 1'b1, "reset lets go");
    oe = 0; rst_n = 1;
    repeat (4) begin
      @(negedge clk);
      check(level && !rise && !fall, "quiet after reset");
    end

    // All output settings: one clock from inputs to pad.
    for (i = 0; i < 8; i = i + 1) begin
      {open_drain, oe, out} = i[2:0];
      @(negedge clk);
      if (!oe) check(!pad_oe && w === 1'b1, "released");
      else if (!out) check(pad_oe && w === 1'b0, "drives 0");
      else if (!open_drain) check(pad_oe && w === 1'b1, "drives 1");
      else check(!pad_oe && w === 1'b1, "open drain 1");
    end

    // Open drain, sending 1: we must see the other device pull the wire low.
    open_drain = 1; oe = 1; out = 1;
    repeat (4) @(negedge clk);
    check(level, "wire idle");

    // The wire moves at any point in the clock cycle: exactly one pulse each
    // way, and level follows on the second clock edge.
    for (d = 0; d < 10; d = d + 1) begin
      for (i = 0; i < 2; i = i + 1) begin
        @(posedge clk);
        #(d) #0.5 other_low = !other_low;
        rises = 0; falls = 0;
        @(posedge clk) #1 check(level === other_low, "one clock: old");
        @(posedge clk) #1 check(level === !other_low, "two clocks: new");
        repeat (4) begin
          rises = rises + 32'(rise);
          falls = falls + 32'(fall);
          @(posedge clk) #1;
        end
        check(rises == (other_low ? 0 : 1) && falls == (other_low ? 1 : 0), "one pulse");
      end
    end
    $display("pin: PASS (drive modes, shared wire, edges)");
    $finish;
  end
endmodule
