// Tiny Tapeout top level.
//
//   ui_in[0]   host CS (active low)     uo_out[0]  host MISO
//   ui_in[1]   host SCK
//   ui_in[2]   host MOSI
//   ui_in[7:3]  the fabric's IN 0 to 4   uo_out[7:1]  its OUT 0 to 6
//   uio[7:0]   its PIN 0 to 7

`default_nettype none

module tt_um_mrroy09_chipmunk (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  // Reset is released on a clock edge, so every flop leaves it together.
  reg [1:0] reset_s;
  always_ff @(posedge clk) reset_s <= {reset_s[0], rst_n};
  wire rst_sync_n = reset_s[1];

  wire        cfg_we;
  wire [10:0] cfg_addr;
  wire [ 7:0] data;
  wire [ 5:0] go, tx_push, tx_clear, tx_empty, tx_full, rx_pop, rx_clear, rx_empty, rx_full, rx_overflow;
  wire [47:0] rx_data;
  wire [ 7:0] pad_oe;
  wire [ 6:0] only_out;
  wire        miso;

  host_port host (
      .clk, .rst_n(rst_sync_n), .cs_n(ui_in[0]), .sck(ui_in[1]), .mosi(ui_in[2]), .miso,
      .cfg_we, .cfg_addr, .data, .go, .tx_push, .tx_clear, .tx_empty, .tx_full,
      .rx_data, .rx_pop, .rx_clear, .rx_empty, .rx_full, .rx_overflow
  );

  fabric fabric (
      .clk, .rst_n(rst_sync_n), .cfg_we, .cfg_addr, .cfg_data(data), .go,
      .tx_data(data), .tx_push, .tx_clear, .tx_empty, .tx_full,
      .rx_data, .rx_pop, .rx_clear, .rx_empty, .rx_full, .rx_overflow,
      .pad_in(uio_in), .pad_out(uio_out), .pad_oe,
      .only_out, .only_in(ui_in[7:3])
  );

  // Let go of the pins as soon as reset is pulled, even without a clock.
  assign uio_oe = pad_oe & {8{rst_n}};
  assign uo_out = {only_out, miso};

  wire _unused = &{ena, 1'b0};

endmodule
