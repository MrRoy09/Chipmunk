// What src/crc.sv promises, for every width from 1 to 16, every polynomial of that width whose lowest
// bit is 1 (all in use are), every message of any length, and pauses anywhere:
//   - The register is the CRC as in the textbook: a register as wide as the CRC, shifted left, with the
//     polynomial added when the bit that falls out differs from the bit coming in.
//   - clear sets it to all 0s or all 1s of that width, and wins over en.
//   - Without send, out is din. With send, out is the CRC, top bit first, one bit per en, inverted if
//     asked; after the last bit the register is empty.
//   - A message followed by its own CRC leaves zero high.
//   - One wrong bit is always noticed: two messages that differ in one bit never both end in zero,
//     whatever comes after that bit, as long as it is the same for both.
// The polynomial stays the same during a run. A polynomial of 0 means the unit is not in use.

`default_nettype none

module crc_formal (
    input wire clk,
    input wire rst_n,
    input wire ones,
    input wire invert,
    input wire clear,
    input wire en,
    input wire send,
    input wire din,
    input wire follow,  // the message ends here: what comes now is compared with its CRC
    input wire damage   // the second message has this bit wrong
);

  (* anyconst *) reg [4:0] width;
  (* anyconst *) reg [15:0] p;  // the polynomial as it is published, without its top bit
  wire [15:0] mask = 16'hFFFF >> (16 - width);
  always @(*) assume (width >= 1 && width <= 16 && p[0] && (p & ~mask) == 0);
  wire [15:0] poly = p << (16 - width);

  wire out, zero, out2, zero2;

  crc dut (
      .clk(clk), .rst_n(rst_n), .poly(poly), .ones(ones), .invert(invert), .clear(clear), .en(en),
      .send(send), .din(din), .out(out), .zero(zero)
  );

  // The same, but for one wrong bit.
  reg comparing, damaged;  // from a clear or reset until a CRC is sent
  wire wrong = damage && comparing && !damaged && en && !send && !clear;
  crc twin (
      .clk(clk), .rst_n(rst_n), .poly(poly), .ones(ones), .invert(invert), .clear(clear), .en(en),
      .send(send), .din(din ^ wrong), .out(out2), .zero(zero2)
  );
  always @(posedge clk)
    if (!rst_n || clear) {comparing, damaged} <= 2'b10;
    else if (en && send) {comparing, damaged} <= 2'b00;
    else if (wrong)      damaged <= 1;

  reg ready = 0;
  always @(posedge clk) ready <= 1;
  always @(*) assume (ready || !rst_n);

  // The textbook register.
  reg [15:0] r;
  wire top = r[width-1];
  always @(posedge clk)
    if (!rst_n)            r <= 0;
    else if (clear)        r <= ones ? mask : 0;
    else if (en && send)   r <= (r << 1) & mask;
    else if (en)           r <= ((r << 1) & mask) ^ (top != din ? p : 0);

  // The CRC at the end of a message, and how many of its bits went by, sent or received.
  reg [15:0] sum;
  reg [4:0] n;
  reg sending, receiving;
  wire next_bit = sum[width-1-n];
  always @(posedge clk)
    if (!rst_n || clear) {sending, receiving} <= 0;
    else if (!sending && !receiving) begin
      if (follow && !en) begin
        sum <= r;
        n <= 0;
        {sending, receiving} <= send ? 2'b10 : 2'b01;
      end
    end else if (sending != send || (receiving && en && n < width && din != next_bit) || (en && n == width))
      {sending, receiving} <= 0;
    else if (en) n <= n + 1;

  // The unit's own registers, joined by name when the design is flattened. Only for the induction.
  (* hierconn *) wire [15:0] \dut.state ;
  (* hierconn *) wire [15:0] \twin.state ;

  always @(*)
    if (ready) begin
      assert (zero == (r == 0));
      assert (out == (send ? top ^ invert : din));
      if (sending && send && n < width) assert (out == next_bit ^ invert);
      if ((sending || receiving) && n == width) assert (zero);
      if (damaged) assert (!zero || !zero2);

      // Ties for the induction, proven as well.
      assert ((r & ~mask) == 0 && \dut.state == r << (16 - width));
      if (sending || receiving) assert (n <= width && (sum & ~mask) == 0 && r == ((sum << n) & mask));
      assert ((\twin.state & ~(mask << (16 - width))) == 0);
      if (comparing) assert (damaged == (\twin.state != \dut.state ));
      else assert (!damaged);
    end

  always @(posedge clk)
    if (ready && rst_n) begin
      cover (receiving && n == width && width == 5 && sum == 5'h13);
      cover (sending && n == width && width == 16 && sum == 16'h31C3);
      cover (damaged && zero);
    end

endmodule
