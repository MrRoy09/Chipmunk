// What src/cnt.sv promises, for every period, start value and order of start, en and reset, for any
// length of time:
//   - tick is high only in a clock with en high;
//   - after a start, the tick comes on the enabled clock number period - start_value + 1;
//   - after a tick, and after a reset, the next one comes on the enabled clock number period + 1;
//   - a start wins over en, and clocks without en change nothing.
// A start value above the period goes round through 65535, so the subtraction is modulo 65536.
//
// The model counts down to the next tick, where the unit counts up. The period stays the same during a
// run; a reset forgets everything, so another period after a reset is covered too.

`default_nettype none

module cnt_formal (
    input wire        clk,
    input wire        rst_n,
    input wire [15:0] start_value,
    input wire        start,
    input wire        en
);

  (* anyconst *) reg [15:0] period;
  wire tick;

  cnt dut (
      .clk(clk), .rst_n(rst_n), .period(period), .start_value(start_value),
      .start(start), .en(en), .tick(tick)
  );

  // The register starts with any value; the first clock is a reset, later ones may come at any time.
  reg ready = 0;
  always @(posedge clk) ready <= 1;
  always @(*) assume (ready || !rst_n);

  reg [15:0] left;  // enabled clocks before the one that ticks

  always @(posedge clk)
    if (!rst_n)     left <= period;
    else if (start) left <= period - start_value;
    else if (en)    left <= left == 0 ? period : left - 1;

  // The unit's own register, joined by name when the design is flattened. Only for the induction.
  (* hierconn *) wire [15:0] \dut.count ;

  always @(*)
    if (ready) begin
      assert (tick == (en && left == 0));

      // Ties for the induction, proven as well.
      assert (\dut.count == period - left);
    end

  // The proof is not empty: these can all happen.
  reg [2:0] ticks = 0;
  always @(posedge clk) if (!rst_n || start) ticks <= 0; else if (tick && ticks != 7) ticks <= ticks + 1;
  always @(posedge clk)
    if (ready && rst_n) begin
      cover (ticks == 3 && period == 2);
      cover (tick && start);
      cover (tick && period == 16'hFFFF);
      cover (tick && period == 0 && ticks == 2);
      cover ($past(start) && $past(start_value) > period && en);
    end

endmodule
