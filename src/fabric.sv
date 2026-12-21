// The units, the crossbar between them, and the registers the host writes.
//
// 8 PIN, 8 CNT, 4 SHR (each with a TX and an RX FIFO), 16 GLUE, 2 FSM, in two
// identical halves, and one CRC that listens to half 0 and is heard by both. The crossbar is one mux per unit input, with a 6-bit select:
//   - most inputs choose from a short list of signals in their own half
//   - each GLUE input chooses from half the signals on the chip, arranged so
//     that every signal reaches two of the four inputs of every GLUE
// A select the input does not offer reads as 0. All registers reset to 0, which
// leaves every pin let go.
//
// Register map (byte addresses). host/chipmunk.py writes this for you.
//   000 + 8c   CNT c   0-1 period, 2-3 start_value, 4 start, 5 en
//   040 + 8s   SHR s   0 {from[1:0], link, 0, start_bit, lsb_first}, 1 load, 2 shift, 3 din, 4 RX push
//   060 + 4p   PIN p   0 open_drain, 1 out, 2 oe
//   080 + 8g   GLUE g  0-1 lut, 2-5 inputs 0-3
//   100 + 80f  FSM f   4r+0..2 row r, 40-47 inputs 0-7
//   148        CRC     0-1 poly, 2 {invert, ones}, 3 clear, 4 en, 5 send, 6 din
//
// TX FIFO s is popped by SHR s's load; the bytes use fixed wires.
// With link set, TX FIFO s takes its bytes from RX FIFO `from` instead of the host,
// one per clock while there is a byte and room. Only one link per RX FIFO.
// Only odd CNTs may count their partner's tick, so ticks cannot form a loop.

`default_nettype none

module fabric (
    input  wire        clk,
    input  wire        rst_n,  // synchronous, active low

    input  wire        cfg_we,
    input  wire [ 8:0] cfg_addr,
    input  wire [ 7:0] cfg_data,

    input  wire [ 3:0] go,        // one-cycle pulses, usable as signals
    input  wire [ 7:0] tx_data,
    input  wire [ 3:0] tx_push,
    input  wire [ 3:0] tx_clear,
    output wire [ 3:0] tx_empty,
    output wire [ 3:0] tx_full,
    output wire [31:0] rx_data,   // oldest byte of each RX FIFO
    input  wire [ 3:0] rx_pop,
    input  wire [ 3:0] rx_clear,
    output wire [ 3:0] rx_empty,
    output wire [ 3:0] rx_full,

    input  wire [ 7:0] pad_in,
    output wire [ 7:0] pad_out,
    output wire [ 7:0] pad_oe
);

  // Bits that no unit reads are removed in synthesis.
  /* verilator lint_off UNUSEDSIGNAL */
  // A false alarm: verilator sees all ticks as one signal. Bit by bit there is no
  // loop, because only odd CNTs are offered a tick on en (synth/area.sh checks).
  /* verilator lint_off UNOPTFLAT */

  reg [4095:0] cfg;
  always_ff @(posedge clk) begin
    if (!rst_n)      cfg <= '0;
    else if (cfg_we) begin
      // One address check per byte. Writing cfg[{cfg_addr, 3'b000}+:8] instead
      // builds two 4096-bit shifters, whose wires congest the whole chip.
      for (int i = 0; i < 512; i++)
        if (cfg_addr == 9'(i)) cfg[8*i+:8] <= cfg_data;
    end
  end

  wire [ 7:0] tick, level, rise, fall, fsm_out;
  wire [ 3:0] dout;
  wire [15:0] y;
  wire crc_out, crc_zero;

  // ---- signals within one half, by select number ----
  localparam logic [63:0] ONE   = 64'h1 << 1;
  localparam logic [63:0] GLUE  = 64'hFF << 2;
  localparam logic [63:0] TICK  = 64'hF << 10;
  localparam logic [63:0] GO    = 64'h3 << 14;
  localparam logic [63:0] RISE  = 64'hF << 16;
  localparam logic [63:0] FALL  = 64'hF << 20;
  localparam logic [63:0] LEVEL = 64'hF << 24;
  localparam logic [63:0] FSM   = 64'hF << 28;
  localparam logic [63:0] DOUT  = 64'h3 << 32;
  localparam logic [63:0] EMPTY = 64'h3 << 34;
  localparam logic [63:0] FULL  = 64'h3 << 36;
  localparam logic [63:0] CRC   = 64'h1 << 38;
  localparam logic [63:0] ZERO  = 64'h1 << 39;

  wire [63:0] half[2];
  for (genvar h = 0; h < 2; h++) begin : g_half
    assign half[h] = {24'b0, crc_zero, crc_out, rx_full[2*h+:2], tx_empty[2*h+:2],
                      dout[2*h+:2], fsm_out[4*h+:4],
                      level[4*h+:4], fall[4*h+:4], rise[4*h+:4], go[2*h+:2], tick[4*h+:4],
                      y[8*h+:8], 1'b1, 1'b0};
  end

  function automatic logic pick(input logic [63:0] offered, input logic [5:0] sel);
    pick = offered[sel];
  endfunction

  // ---- every signal, for the GLUEs ----
  wire [77:0] all = {4'b0, crc_zero, crc_out, go, rx_full, tx_empty, fall, rise, level, fsm_out, y, dout, tick};

  // Signal i reaches the pair of GLUE inputs numbered i % 6:
  // 0:(0,1) 1:(2,3) 2:(0,2) 3:(1,3) 4:(0,3) 5:(1,2). So input k is offered
  // three signals out of every six; this gives the r-th of them.
  function automatic int offer(input int k, input int r);
    case (4 * r + k)
      0: offer = 0;  1: offer = 0;  2: offer = 1;  3: offer = 1;
      4: offer = 2;  5: offer = 3;  6: offer = 2;  7: offer = 3;
      8: offer = 4;  9: offer = 5;  10: offer = 5; default: offer = 4;
    endcase
  endfunction

  wire [63:0] glue_in[4];
  for (genvar k = 0; k < 4; k++) begin : g_offer
    assign glue_in[k][63:39] = '0;
    for (genvar j = 0; j < 39; j++) begin : g_sig
      assign glue_in[k][j] = all[6*(j/3)+offer(k, j%3)];
    end
  end

  // ---- units ----
  for (genvar c = 0; c < 8; c++) begin : g_cnt
    localparam logic [63:0] PARTNER = 64'h1 << (10 + ((c ^ 1) % 4));
    wire [47:0] r = cfg[8*(8*c)+:48];
    wire start = pick(half[c/4] & (GLUE | GO | RISE | FALL | PARTNER), r[37:32]);
    wire en = pick(half[c/4] & (ONE | GLUE | RISE | FALL | FSM | (c % 2 == 1 ? PARTNER : '0)), r[45:40]);
    cnt u (.clk, .rst_n, .period(r[15:0]), .start_value(r[31:16]), .start, .en, .tick(tick[c]));
  end

  // move[s][r]: a byte goes from RX FIFO r into TX FIFO s on this clock
  wire [3:0] move[4];
  wire [3:0] taken = move[0] | move[1] | move[2] | move[3];

  for (genvar s = 0; s < 4; s++) begin : g_shr
    localparam logic [63:0] OTHER = 64'h1 << (32 + ((s ^ 1) % 2));
    wire [39:0] r = cfg[8*('h40+8*s)+:40];
    wire load = pick(half[s/2] & (GLUE | GO | TICK | FALL), r[13:8]);
    wire shift = pick(half[s/2] & (GLUE | TICK | RISE | FALL), r[21:16]);
    wire din = pick(half[s/2] & (ONE | GLUE | LEVEL | OTHER), r[29:24]);
    wire push = pick(half[s/2] & (GLUE | TICK), r[37:32]);
    wire link = r[2];
    wire [1:0] from = r[5:4];
    assign move[s] = {3'b0, link && !rx_empty[from] && !tx_full[s]} << from;
    wire [7:0] tx_byte, rx_byte;
    shr u (.clk, .rst_n, .lsb_first(r[0]), .start_bit(r[1]), .load, .shift, .din,
           .data_in(tx_byte), .dout(dout[s]), .data_out(rx_byte));
    fifo tx (.clk, .rst_n, .clear(tx_clear[s]), .push(link ? |move[s] : tx_push[s]),
             .data_in(link ? rx_data[8*from+:8] : tx_data), .pop(load), .data_out(tx_byte),
             .empty(tx_empty[s]), .full(tx_full[s]));
    fifo rx (.clk, .rst_n, .clear(rx_clear[s]), .push, .data_in(rx_byte), .pop(rx_pop[s] | taken[s]),
             .data_out(rx_data[8*s+:8]), .empty(rx_empty[s]), .full(rx_full[s]));
  end

  for (genvar p = 0; p < 8; p++) begin : g_pin
    wire [23:0] r = cfg[8*('h60+4*p)+:24];
    wire out = pick(half[p/4] & (ONE | DOUT | GLUE | FSM | CRC), r[13:8]);
    wire oe = pick(half[p/4] & (ONE | GLUE | FSM), r[21:16]);
    pin u (.clk, .rst_n, .open_drain(r[0]), .out, .oe, .level(level[p]), .rise(rise[p]), .fall(fall[p]),
           .pad_in(pad_in[p]), .pad_out(pad_out[p]), .pad_oe(pad_oe[p]));
  end

  for (genvar g = 0; g < 16; g++) begin : g_glue
    wire [47:0] r = cfg[8*('h80+8*g)+:48];
    wire [3:0] in;
    for (genvar k = 0; k < 4; k++) begin : g_in
      assign in[k] = pick(glue_in[k], r[16+8*k+:6]);
    end
    glue u (.clk, .rst_n, .lut(r[15:0]), .in, .y(y[g]));
  end

  for (genvar f = 0; f < 2; f++) begin : g_fsm
    localparam int BASE = 'h100 + 'h80 * f;
    wire [16*18-1:0] rows;
    wire [7:0] in;
    for (genvar r = 0; r < 16; r++) begin : g_row
      assign rows[18*r+:18] = cfg[8*(BASE+4*r)+:18];
    end
    for (genvar k = 0; k < 8; k++) begin : g_in
      assign in[k] = pick(half[f] & (GLUE | TICK | GO | RISE | FALL | LEVEL | EMPTY | FULL | ZERO),
                          cfg[8*(BASE+'h40+k)+:6]);
    end
    fsm u (.clk, .rst_n, .rows, .in, .out(fsm_out[4*f+:4]));
  end

  wire [55:0] rc = cfg[8*'h148+:56];
  crc u_crc (.clk, .rst_n, .poly(rc[15:0]), .ones(rc[16]), .invert(rc[17]),
             .clear(pick(half[0] & (GLUE | GO | FSM), rc[29:24])),
             .en(pick(half[0] & (GLUE | TICK | RISE | FALL), rc[37:32])),
             .send(pick(half[0] & (GLUE | FSM), rc[45:40])),
             .din(pick(half[0] & (GLUE | DOUT | LEVEL), rc[53:48])),
             .out(crc_out), .zero(crc_zero));

endmodule
