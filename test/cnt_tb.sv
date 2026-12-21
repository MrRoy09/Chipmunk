// Self-check for cnt: two counters chained as in the UART receiver.
// A times bits (520 clocks, first tick after 260); B counts 10 of A's ticks.
`default_nettype none
`timescale 1ns / 1ps

module cnt_tb;
  reg clk = 0, rst_n = 0, start = 0, en = 0;
  wire tick_a, tick_b;
  integer cyc, na = 0, nb = 0;

  always #5 clk = ~clk;

  cnt a (.clk, .rst_n, .period(16'd519), .start_value(16'd260), .start, .en, .tick(tick_a));
  cnt b (.clk, .rst_n, .period(16'd9), .start_value(16'd0), .start, .en(tick_a), .tick(tick_b));

  // One clock: check the ticks mid-cycle, then step.
  task step(input exp_a, input exp_b);
    begin
      #1;
      if (tick_a !== exp_a || tick_b !== exp_b)
        $fatal(1, "cycle %0d: tick_a=%b (want %b) tick_b=%b (want %b)", cyc, tick_a, exp_a, tick_b, exp_b);
      na = na + 32'(tick_a);
      nb = nb + 32'(tick_b);
      @(negedge clk);
    end
  endtask

  initial begin
    cyc = 0;
    repeat (2) @(negedge clk);
    rst_n = 1;

    // Move off zero, then start with en also high: start must win.
    en = 1;
    repeat (100) step(0, 0);
    start = 1;
    step(0, 0);
    start = 0;

    // Two frames; tick number k ends clock 260 + 520k.
    for (cyc = 1; cyc <= 10400; cyc = cyc + 1) begin
      // Pause mid-bit: the count must hold, so no tick moves.
      if (cyc == 1000) begin
        en = 0;
        repeat (700) step(0, 0);
        en = 1;
      end
      step(cyc % 520 == 260, cyc % 5200 == 4940);
    end
    if (na != 20 || nb != 2) $fatal(1, "na=%0d nb=%0d", na, nb);
    $display("cnt: PASS (%0d bit ticks, %0d frame ticks)", na, nb);
    $finish;
  end
endmodule
