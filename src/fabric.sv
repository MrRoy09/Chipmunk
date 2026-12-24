// Three blocks (src/block.sv), the CROSS wires and FIFO links between them, and one CRC.
//
//            FSM  PIN    OUT    IN     lanes (SHR and its FIFOs, go)
//   block 0   2   0-2    0-2    0-1    0-1
//   block 1   2   3-5    3-4    2-3    2-3
//   block 2   1   6-7    5-6    4      4-5
//
// The host sees:
//   000 + 100b             block b's page, see src/block.sv
//   300                    run, bit b for block b
//   308                    CRC: 0-1 poly, 2 {invert, ones}, 3 clear, 4 en, 5 send, 6 din
//   400 + 100b + 80f + 2r  row r of FSM f in block b, high byte first. The row is written when
//                          its low byte arrives, and only while the block's run is 0.
//
// CROSS: each block sends 3 wires, a clock late, and hears those of both other blocks, the
// lower block's first.
// Links: with link set, TX FIFO s takes its bytes from RX FIFO link_from, one per clock while
// there is a byte and room. Any lane can feed any lane, but only one link per RX FIFO.
// The CRC listens to block 0 and stops with it; all blocks hear it.
// Everything resets to 0: all blocks stopped, every PIN let go and every OUT low.

`default_nettype none

module fabric (
    input  wire        clk,
    input  wire        rst_n,  // synchronous, active low

    input  wire        cfg_we,
    input  wire [10:0] cfg_addr,
    input  wire [ 7:0] cfg_data,

    input  wire [ 5:0] go,
    input  wire [ 7:0] tx_data,
    input  wire [ 5:0] tx_push,
    input  wire [ 5:0] tx_clear,
    output wire [ 5:0] tx_empty,
    output wire [ 5:0] tx_full,
    output wire [47:0] rx_data,
    input  wire [ 5:0] rx_pop,
    input  wire [ 5:0] rx_clear,
    output wire [ 5:0] rx_empty,
    output wire [ 5:0] rx_full,
    output wire [ 5:0] rx_overflow,

    input  wire [ 7:0] pad_in,    // PIN
    output wire [ 7:0] pad_out,
    output wire [ 7:0] pad_oe,
    output wire [ 6:0] only_out,  // OUT
    input  wire [ 4:0] only_in    // IN
);

  // ---- registers outside the blocks ----
  reg  [ 2:0] run;
  reg  [15:0] poly;
  reg         ones, invert;
  reg  [23:0] crc_sel;  // {din, send, en, clear}
  reg  [ 7:0] row_hi;   // a row's first byte waits here for the second
  always_ff @(posedge clk) begin
    if (!rst_n) begin
      run            <= '0;
      poly           <= '0;
      {invert, ones} <= '0;
      crc_sel        <= '0;
      row_hi         <= '0;
    end else if (cfg_we) begin
      case (cfg_addr)
        11'h300: run            <= cfg_data[2:0];
        11'h308: poly[7:0]      <= cfg_data;
        11'h309: poly[15:8]     <= cfg_data;
        11'h30A: {invert, ones} <= cfg_data[1:0];
        11'h30B: crc_sel[5:0]   <= cfg_data[5:0];
        11'h30C: crc_sel[11:6]  <= cfg_data[5:0];
        11'h30D: crc_sel[17:12] <= cfg_data[5:0];
        11'h30E: crc_sel[23:18] <= cfg_data[5:0];
        default: ;
      endcase
      if (cfg_addr[10] && !cfg_addr[0]) row_hi <= cfg_data;
    end
  end
  wire row_we = cfg_we && cfg_addr[10] && cfg_addr[0];

  // ---- links ----
  wire [ 5:0] link;
  wire [17:0] link_from;
  wire [ 7:0] waiting = {2'b0, ~rx_empty};  // lanes 6 and 7 do not exist
  wire [63:0] bytes = {16'b0, rx_data};
  wire [ 5:0] moves;     // a byte goes into TX FIFO s on this clock
  wire [ 7:0] taken[6];  // and from which RX FIFO
  for (genvar s = 0; s < 6; s++) begin : g_link
    wire [2:0] from = link_from[3*s+:3];
    assign moves[s] = link[s] && waiting[from] && !tx_full[s];
    assign taken[s] = 8'(moves[s]) << from;
  end
  wire [7:0] all_taken = taken[0] | taken[1] | taken[2] | taken[3] | taken[4] | taken[5];

  // ---- blocks ----
  wire crc_out, crc_zero;
  wire [3:0] crc_in[3];
  wire [2:0] sent[3];
  wire [5:0] heard[3];
  assign heard[0] = {sent[2], sent[1]};
  assign heard[1] = {sent[2], sent[0]};
  assign heard[2] = {sent[1], sent[0]};

  for (genvar b = 0; b < 3; b++) begin : g_block
    localparam int PINS = b < 2 ? 3 : 2;
    localparam int OUTS = b < 1 ? 3 : 2;
    localparam int INS = b < 2 ? 2 : 1;
    localparam int OUT0 = b < 1 ? 0 : 2 * b + 1;
    wire [15:0] tx_in;
    for (genvar i = 0; i < 2; i++) begin : g_lane
      assign tx_in[8*i+:8] = link[2*b+i] ? bytes[8*link_from[3*(2*b+i)+:3]+:8] : tx_data;
    end
    block #(.FSMS(b < 2 ? 2 : 1), .PINS(PINS), .OUTS(OUTS), .INS(INS)) u (
        .clk, .rst_n, .run(run[b]),
        .cfg_we(cfg_we && cfg_addr[10:8] == 3'(b)), .cfg_addr(cfg_addr[7:0]), .cfg_data,
        .row_we(2'(row_we && cfg_addr[9:8] == 2'(b)) << cfg_addr[7]),
        .row_addr(cfg_addr[6:1]), .row({row_hi, cfg_data}),
        .go(go[2*b+:2]), .link(link[2*b+:2]), .link_from(link_from[6*b+:6]), .tx_data(tx_in),
        .tx_push((link[2*b+:2] & moves[2*b+:2]) | (~link[2*b+:2] & tx_push[2*b+:2])),
        .tx_clear(tx_clear[2*b+:2]), .tx_empty(tx_empty[2*b+:2]), .tx_full(tx_full[2*b+:2]),
        .rx_data(rx_data[16*b+:16]), .rx_pop(rx_pop[2*b+:2] | all_taken[2*b+:2]),
        .rx_clear(rx_clear[2*b+:2]), .rx_empty(rx_empty[2*b+:2]), .rx_full(rx_full[2*b+:2]),
        .rx_overflow(rx_overflow[2*b+:2]),
        .crc_out, .crc_zero, .cross_in(heard[b]), .cross_out(sent[b]),
        .crc_sel(b == 0 ? crc_sel : 24'b0), .crc_in(crc_in[b]),
        .pin_in(pad_in[3*b+:PINS]), .pin_out(pad_out[3*b+:PINS]), .pin_oe(pad_oe[3*b+:PINS]),
        .out_pad(only_out[OUT0+:OUTS]), .in_pad(only_in[2*b+:INS]));
  end

  crc u_crc (.clk, .rst_n(rst_n && run[0]), .poly, .ones, .invert, .clear(crc_in[0][0]),
             .en(crc_in[0][1]), .send(crc_in[0][2]), .din(crc_in[0][3]),
             .out(crc_out), .zero(crc_zero));

  wire _unused = &{1'b0, all_taken[7:6], crc_in[1], crc_in[2]};

endmodule
