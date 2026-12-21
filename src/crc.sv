// CRC: checksum register, 1 to 16 bits wide, one bit per en.
//
// Normally din passes straight through to out while the register takes it in.
// With send high, out is the checksum instead, top bit first, one bit per en.
// So a wire that follows out carries the data and then its CRC.
//
// poly is left-aligned (CRC-15 0x4599 is written as 0x8B32), which keeps every
// width's top bit at state[15]. Its lowest 1 marks the bottom of the CRC.
// zero: after a message and its own CRC came in, it says nothing was damaged
// (for the CRCs that are not sent inverted).

`default_nettype none

module crc (
    input  wire        clk,
    input  wire        rst_n,   // synchronous, active low
    input  wire [15:0] poly,
    input  wire        ones,    // clear to all 1s instead of all 0s
    input  wire        invert,  // send the complement
    input  wire        clear,   // wins over en
    input  wire        en,
    input  wire        send,
    input  wire        din,
    output wire        out,
    output wire        zero
);

  reg [15:0] state;

  // The bits this CRC really has: from the lowest 1 of poly upwards.
  wire [15:0] used = ~((poly & -poly) - 1'b1);
  wire feedback = !send && (state[15] ^ din);

  assign out  = send ? state[15] ^ invert : din;
  assign zero = state == '0;

  always_ff @(posedge clk) begin
    if (!rst_n)     state <= '0;
    else if (clear) state <= ones ? used : '0;
    else if (en)    state <= {state[14:0], 1'b0} ^ (feedback ? poly : '0);
  end

endmodule
