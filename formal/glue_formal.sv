// What src/glue.sv promises: y is what the table said, one clock ago, for the four inputs of that
// clock; the first input is the lowest bit of the place in the table. After a reset it is 0.

`default_nettype none

module glue_formal (
    input wire        clk,
    input wire        rst_n,
    input wire [15:0] lut,
    input wire [ 3:0] in
);

  wire y;

  glue dut (.clk(clk), .rst_n(rst_n), .lut(lut), .in(in), .y(y));

  reg ready = 0;
  always @(posedge clk) ready <= 1;
  always @(*) assume (ready || !rst_n);

  reg want;
  integer i;
  always @(posedge clk) begin
    want = 0;
    for (i = 0; i < 16; i = i + 1)
      if (rst_n && lut[i] && in[0] == i % 2 && in[1] == i / 2 % 2 && in[2] == i / 4 % 2 && in[3] == i / 8) want = 1;
  end

  always @(*) if (ready) assert (y == want);

  always @(posedge clk) if (ready && rst_n) cover (y && lut == 16'h8000 && $past(lut) == 16'h8000);

endmodule
