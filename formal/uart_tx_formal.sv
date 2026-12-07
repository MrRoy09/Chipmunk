// Formal harness for uart_tx: compares the tx pin against an independent
// reference model of an 8N1 frame, every cycle, for every data value and
// strobe timing. Run at 4 cycles/bit so a frame fits in the BMC depth; the
// RTL is the same file that ships, only the parameter differs.

`default_nettype none

module uart_tx_formal #(
    parameter int CYCLES_PER_BIT = 4
) (
    input wire       clk,
    input wire       clear,
    input wire [7:0] data,
    input wire       data_valid
);

  localparam int FRAME = 10 * CYCLES_PER_BIT;

  wire tx, busy;

  uart_tx #(.CYCLES_PER_BIT(CYCLES_PER_BIT)) dut (
      .clk(clk), .clear(clear), .data(data), .data_valid(data_valid),
      .tx(tx), .busy(busy)
  );

  // Start from reset, then run free.
  reg init_done = 0;
  always @(posedge clk) init_done <= 1;
  always @(*) assume (clear == !init_done);

  // Reference model.
  reg [7:0] captured = 0;
  reg [31:0] cyc = 0;
  reg in_frame = 0;

  always @(posedge clk)
    if (clear) begin
      in_frame <= 0;
      cyc <= 0;
    end else if (in_frame) begin
      in_frame <= cyc != FRAME - 1;
      cyc <= (cyc == FRAME - 1) ? 0 : cyc + 1;
    end else if (data_valid) begin
      in_frame <= 1;
      cyc <= 0;
      captured <= data;
    end

  wire [31:0] bitn = cyc / CYCLES_PER_BIT;
  wire expected = !in_frame ? 1'b1
                : bitn == 0 ? 1'b0
                : bitn <= 8 ? captured[bitn-1]
                : 1'b1;

  always @(posedge clk)
    if (init_done) begin
      assert (tx == expected);       // framing, bit order, bit period
      assert (busy == in_frame);     // busy means exactly "frame in flight"
    end

  always @(posedge clk) cover (init_done && $fell(busy));

endmodule
