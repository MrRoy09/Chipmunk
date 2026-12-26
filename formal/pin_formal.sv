// What src/pin.sv promises, for every order of its inputs, for any length of time:
//   - level is the pad as it was two clocks ago. In the first two clocks after a reset it is 1.
//   - rise and fall are high in exactly the clocks where level differs from the clock before, so a
//     wire that is high all along gives no edge after a reset. Never both.
//   - The pad does one clock later what out and oe ask: lets go without oe, drives out with it.
//     In open drain it only ever pulls low, and lets go for a 1.
//   - In open drain pad_out is 0 at all times, so letting go cannot drive a 1 for a moment.
//   - It hears the pad in the same way while it drives.
// Logic only: what a flop does when the pad changes just as it samples is outside a proof like this.

`default_nettype none

module pin_formal (
    input wire clk,
    input wire rst_n,
    input wire open_drain,
    input wire out,
    input wire oe,
    input wire pad_in
);

  wire level, rise, fall, pad_out, pad_oe;

  pin dut (
      .clk(clk), .rst_n(rst_n), .open_drain(open_drain), .out(out), .oe(oe), .level(level),
      .rise(rise), .fall(fall), .pad_in(pad_in), .pad_out(pad_out), .pad_oe(pad_oe)
  );

  reg ready = 0;
  always @(posedge clk) ready <= 1;
  always @(*) assume (ready || !rst_n);

  reg [1:0] since;  // clocks since the reset, up to 2
  reg [1:0] pads;   // the pad one and two clocks ago
  reg was;          // level in the clock before
  always @(posedge clk) begin
    since <= !rst_n ? 0 : since == 2 ? 2 : since + 1;
    pads  <= {pads[0], pad_in};
    was   <= !rst_n || level;
  end

  localparam [1:0] LOW = 0, HIGH = 1, LET_GO = 2;
  reg [1:0] asked;
  reg drain;
  always @(posedge clk) begin
    drain <= rst_n && open_drain;
    if (!rst_n || !oe)   asked <= LET_GO;
    else if (!out)       asked <= LOW;
    else if (open_drain) asked <= LET_GO;
    else                 asked <= HIGH;
  end
  wire [1:0] does = !pad_oe ? LET_GO : pad_out ? HIGH : LOW;

  // The unit's own registers, joined by name when the design is flattened. Only for the induction.
  (* hierconn *) wire \dut.sync1 ;

  always @(*)
    if (ready) begin
      assert (level == (since < 2 || pads[1]));
      assert (rise == (level && !was));
      assert (fall == (!level && was));
      assert (does == asked);
      if (drain) assert (!pad_out);

      // Ties for the induction, proven as well.
      assert (since <= 2 && \dut.sync1 == (since < 1 || pads[0]));
    end

  always @(posedge clk)
    if (ready && rst_n) begin
      cover (rise && does == LOW);
      cover (fall && does == HIGH);
      cover (drain && does == LET_GO && $past(does) == LOW);
    end

endmodule
