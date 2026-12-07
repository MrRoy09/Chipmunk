// Tiny Tapeout top level.
//
//   ui_in[7:0]   byte to transmit
//   uio_in[0]    start strobe (transmit ui_in while not busy)
//   uo_out[0]    uart tx line (idles high)
//   uo_out[1]    busy
//   uo_out[7:2]  0
//   uio_out/oe   0 (bidirectional pins are inputs)

`default_nettype none

module tt_um_mrroy09_chipmunk #(
    // test/test.py parses these two lines; keep the format.
    parameter int CLOCK_HZ = 60000000,
    parameter int BAUD     = 115200
) (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  localparam int CYCLES_PER_BIT = CLOCK_HZ / BAUD;
  // needs CLOCK_HZ / BAUD >= 2

  wire tx, busy;

  // ena gates the strobe so a deselected design stays quiet.
  uart_tx #(
      .CYCLES_PER_BIT(CYCLES_PER_BIT)
  ) uart (
      .clk       (clk),
      .clear     (!rst_n),
      .data      (ui_in),
      .data_valid(uio_in[0] & ena),
      .tx        (tx),
      .busy      (busy)
  );

  assign uo_out  = {6'b0, busy, tx};
  assign uio_out = 8'b0;
  assign uio_oe  = 8'b0;

  wire _unused = &{uio_in[7:1], 1'b0};

endmodule
