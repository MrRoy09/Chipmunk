// An I2C memory at `DEVICE (7 bits) on wires 4 (SCL) and 5 (SDA), for a testbench that includes
// wires.svh: the first byte written is the place, the next ones are stored from there, and a
// read gives what is there. It only ever pulls SDA low.
  wire scl = pads[4], sda = pads[5];
  reg [7:0] mem[64];
  reg [5:0] at = 0;
  reg [7:0] sr, cur;
  reg active = 0, address = 0, mine = 0, reading = 0, first = 0, sending = 0, acked = 0;
  integer nbit = 0, starts = 0, stops = 0;
  always @(negedge sda) if (scl === 1'b1) begin active = 1; address = 1; nbit = 0; sending = 0; starts = starts + 1; end
  always @(posedge sda) if (scl === 1'b1 && active) begin active = 0; stops = stops + 1; end
  always @(posedge scl) if (active) begin
    if (nbit < 8) sr = {sr[6:0], sda}; else acked = !sda;
    nbit = nbit + 1;
  end
  always @(negedge scl) if (active) #300 begin
    if (nbit == 8) begin  // the 9th clock: who answers
      if (address) begin mine = sr[7:1] == `DEVICE; reading = sr[0]; first = 1; ext_oe[5] = mine; end
      else if (mine && !reading) begin
        if (first) at = sr[5:0]; else begin mem[at] = sr; at = at + 1; end
        first = 0; ext_oe[5] = 1;
      end else ext_oe[5] = 0;
    end else if (nbit == 9) begin
      nbit = 0;
      sending = mine && reading && (address || acked);
      address = 0;
      if (sending) begin cur = mem[at]; at = at + 1; end
      ext_oe[5] = sending && !cur[7];
    end else ext_oe[5] = sending && !cur[7 - nbit];
  end
