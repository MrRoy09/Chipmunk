// What src/shr.sv promises, for every byte, every order of load, shift and reset, and any length of
// time. "Wire order" is the order in which bits leave: bit 0 first with lsb_first, else bit 7 first.
//   - Sending: after a load and n shifts, dout is bit n of the byte in wire order. With start_bit a 0
//     goes first and the byte follows one shift later.
//   - A load while empty puts eight 1s in, and no 0 first.
//   - Receiving: a bit taken in by a shift is on data_out in that same clock, at the last place in
//     wire order, and moves up one place with each shift. So in the clock of the 8th shift data_out
//     is the whole byte. After 8 shifts (9 with start_bit) the bit is on dout.
//   - A load wins over a shift: din is not taken, and data_out in that clock lacks it.
//   - match compares the register as it is before the clock, under the mask.
//   - After a reset the line is 1 and the register all 1s.
// lsb_first and start_bit stay the same during a run (between two resets).

`default_nettype none

module shr_formal (
    input wire       clk,
    input wire       rst_n,
    input wire       load,
    input wire       shift,
    input wire       din,
    input wire       empty,
    input wire [7:0] data_in,
    input wire [7:0] match_value,
    input wire [7:0] match_mask,
    input wire       follow  // follow the bit taken in this clock
);

  (* anyconst *) reg lsb_first;
  (* anyconst *) reg start_bit;
  wire dout, match;
  wire [7:0] data_out;

  shr dut (
      .clk(clk), .rst_n(rst_n), .lsb_first(lsb_first), .start_bit(start_bit), .load(load),
      .shift(shift), .din(din), .empty(empty), .data_in(data_in), .match_value(match_value),
      .match_mask(match_mask), .dout(dout), .data_out(data_out), .match(match)
  );

  reg ready = 0;
  always @(posedge clk) ready <= 1;
  always @(*) assume (ready || !rst_n);

  // Bit 7 is the first on the wire, whatever the direction. Its own inverse.
  function automatic [7:0] order(input [7:0] b);
    order = lsb_first ? {b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7]} : b;
  endfunction

  // The whole line, in wire order: what was put in, and 8 places back from it.
  wire takes = shift && !load;
  reg [8:0] line;
  always @(posedge clk)
    if (!rst_n)     line <= '1;
    else if (load)  line <= {empty, empty ? 8'hFF : order(data_in)};
    else if (shift) line <= {line[7:0], din};

  // Sending: the byte last loaded, and the shifts since. A reset counts as a load while empty.
  reg [7:0] byte_in;
  reg none;
  reg [3:0] n;
  always @(posedge clk)
    if (!rst_n || load) begin
      byte_in <= data_in;
      none <= !rst_n || empty;
      n <= 0;
    end else if (shift && n != 9) n <= n + 1;
  wire [2:0] index = n - start_bit;
  wire bit_now = lsb_first ? byte_in[index] : byte_in[7-index];

  // Receiving: one bit, and the shifts since, its own included.
  reg heard, following;
  reg [3:0] age;
  always @(posedge clk)
    if (!rst_n || load) following <= 0;
    else if (following && shift) begin
      age <= age + 1;
      following <= age != 9;
    end else if (!following && follow && shift) begin
      following <= 1;
      heard <= din;
      age <= 1;
    end
  wire [3:0] age_out = age + takes;  // on data_out this clock's shift has been done
  wire [2:0] place = lsb_first ? 8 - age_out : age_out - 1;

  // The unit's own registers, joined by name when the design is flattened. Only for the induction.
  (* hierconn *) wire [7:0] \dut.bits ;
  (* hierconn *) wire \dut.lead ;

  always @(*)
    if (ready) begin
      if (n < 8 + start_bit) assert (dout == (none || (n >= start_bit && bit_now)));
      if (following && age_out <= 8) assert (data_out[place] == heard);
      if (following && age == 8 + start_bit) assert (dout == heard);
      if (takes) assert (data_out[lsb_first ? 7 : 0] == din);

      assert (dout == line[start_bit ? 8 : 7]);
      assert (data_out == order(takes ? {line[6:0], din} : line[7:0]));
      assert (match == ((order(line[7:0]) & match_mask) == (match_value & match_mask)));

      // Ties for the induction, proven as well.
      assert (\dut.bits == order(line[7:0]) && \dut.lead == line[8]);
      assert (n <= 9);
      if (following) assert (age >= 1 && age <= 9 && line[age-1] == heard);
      for (integer i = 0; i < 9; i++)
        if (i >= n) assert (line[i] == (i - n == 8 ? none : none || (lsb_first ? byte_in[7-(i-n)] : byte_in[i-n])));
    end

  always @(posedge clk)
    if (ready && rst_n) begin
      cover (n == 8 && start_bit && lsb_first && !none && byte_in == 8'h53);
      cover (following && age == 7 && takes && data_out == 8'h53);
      cover (load && shift && !empty);
      cover (match && match_mask == 8'hFF && match_value == 8'h53 && n == 8);
    end

endmodule
