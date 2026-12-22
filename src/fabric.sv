// The units, the crossbar between them, and the registers the host writes.
//
// Two identical halves, each with 4 PIN, 3 OUT, 2 IN, 6 CNT, 2 SHR (each with a TX
// and an RX FIFO), 12 GLUE and 2 FSM (of 16
// and 8 rows), and one CRC that listens to half 0 and is heard
// by both. OUT and IN are pins that only go one way; an IN is a PIN that never drives.
// The crossbar is one mux per unit input, with a 6-bit select:
//   - most inputs choose from a short list of signals in their own half
//   - each GLUE input chooses from half of what its GLUE can hear: every signal of
//     its own half, the GLUEs of the other half, and the CRC. Every signal reaches
//     two of the four inputs.
// So the halves only talk through GLUEs. That keeps the wires short: when every GLUE
// heard the whole chip, this many units could not be routed.
// A select the input does not offer reads as 0. All registers reset to 0, which
// leaves every PIN let go and every OUT low.
//
// Register map (byte addresses). host/chipmunk.py writes this for you.
//   000 + 8c   CNT c   0-1 period, 2-3 start_value, 4 start, 5 en
//   060 + 8s   SHR s   0 {from[1:0], link, 0, start_bit, lsb_first}, 1 load, 2 shift, 3 din, 4 RX push
//   080 + 4p   PIN p   0 open_drain, 1 out, 2 oe
//   0A0 + o    OUT o   out
//   0B0        CRC     0-1 poly, 2 {invert, ones}, 3 clear, 4 en, 5 send, 6 din
//   100 + 8g   GLUE g  0-1 lut, 2-5 inputs 0-3
//   200 + 80f  FSM f   4r+0..2 row r, 40-47 inputs 0-7 (f = 0, 1: 16 rows)
//   250 + 80f  FSM f+2 4r+0..2 row r, 20-27 inputs 0-7 (8 rows)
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
    input  wire [ 9:0] cfg_addr,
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

    input  wire [ 7:0] pad_in,    // PIN
    output wire [ 7:0] pad_out,
    output wire [ 7:0] pad_oe,
    output reg  [ 5:0] only_out,  // OUT
    input  wire [ 3:0] only_in    // IN
);

  // Bits that no unit reads are removed in synthesis.
  /* verilator lint_off UNUSEDSIGNAL */
  // A false alarm: verilator sees all ticks as one signal. Bit by bit there is no
  // loop, because only odd CNTs are offered a tick on en (synth/area.sh checks).
  /* verilator lint_off UNOPTFLAT */

  localparam int BYTES = 'h300;
  reg [8*BYTES-1:0] cfg;
  always_ff @(posedge clk) begin
    if (!rst_n)      cfg <= '0;
    else if (cfg_we) begin
      // One address check per byte. Writing cfg[{cfg_addr, 3'b000}+:8] instead
      // builds two huge shifters, whose wires congest the whole chip.
      for (int i = 0; i < BYTES; i++)
        if (cfg_addr == 10'(i)) cfg[8*i+:8] <= cfg_data;
    end
  end

  // level, rise and fall, per half: 4 PINs, then 2 INs
  wire [11:0] tick, level, rise, fall;
  wire [ 7:0] fsm_out, small_out;  // FSM 0-1, FSM 2-3
  wire [ 3:0] dout;
  wire [23:0] y;
  wire crc_out, crc_zero;

  // ---- signals within one half, by select number ----
  localparam logic [63:0] ONE   = 64'h1 << 1;
  localparam logic [63:0] GLUE  = 64'hFFF << 2;
  localparam logic [63:0] TICK  = 64'h3F << 14;
  localparam logic [63:0] GO    = 64'h3 << 20;
  localparam logic [63:0] RISE  = 64'h3F << 22;
  localparam logic [63:0] FALL  = 64'h3F << 28;
  localparam logic [63:0] LEVEL = 64'h3F << 34;
  localparam logic [63:0] FSM   = (64'hF << 40) | (64'hF << 52);
  localparam logic [63:0] DOUT  = 64'h3 << 44;
  localparam logic [63:0] EMPTY = 64'h3 << 46;
  localparam logic [63:0] FULL  = 64'h3 << 48;
  localparam logic [63:0] CRC   = 64'h1 << 50;
  localparam logic [63:0] ZERO  = 64'h1 << 51;

  wire [63:0] half[2];
  // ---- what a GLUE can hear, by GLUE numbering ----
  wire [65:0] heard[2];
  for (genvar h = 0; h < 2; h++) begin : g_half
    assign half[h] = {8'b0, small_out[4*h+:4], crc_zero, crc_out, rx_full[2*h+:2], tx_empty[2*h+:2],
                      dout[2*h+:2], fsm_out[4*h+:4],
                      level[6*h+:6], fall[6*h+:6], rise[6*h+:6], go[2*h+:2], tick[6*h+:6],
                      y[12*h+:12], 1'b1, 1'b0};
    assign heard[h] = {small_out[4*h+:4], crc_zero, crc_out, y[12*(1-h)+:12], go[2*h+:2],
                       rx_full[2*h+:2], tx_empty[2*h+:2], fall[6*h+:6], rise[6*h+:6], level[6*h+:6],
                       fsm_out[4*h+:4], y[12*h+:12], dout[2*h+:2], tick[6*h+:6]};
  end

  function automatic logic pick(input logic [63:0] offered, input logic [5:0] sel);
    pick = offered[sel];
  endfunction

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

  // ---- units ----
  for (genvar c = 0; c < 12; c++) begin : g_cnt
    localparam logic [63:0] PARTNER = 64'h1 << (14 + ((c ^ 1) % 6));
    wire [47:0] r = cfg[8*(8*c)+:48];
    wire start = pick(half[c/6] & (GLUE | GO | RISE | FALL | PARTNER), r[37:32]);
    wire en = pick(half[c/6] & (ONE | GLUE | RISE | FALL | FSM | (c % 2 == 1 ? PARTNER : '0)), r[45:40]);
    cnt u (.clk, .rst_n, .period(r[15:0]), .start_value(r[31:16]), .start, .en, .tick(tick[c]));
  end

  // move[s][r]: a byte goes from RX FIFO r into TX FIFO s on this clock
  wire [3:0] move[4];
  wire [3:0] taken = move[0] | move[1] | move[2] | move[3];

  for (genvar s = 0; s < 4; s++) begin : g_shr
    localparam logic [63:0] OTHER = 64'h1 << (44 + ((s ^ 1) % 2));
    wire [39:0] r = cfg[8*('h60+8*s)+:40];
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
    localparam int I = 6 * (p / 4) + p % 4;
    wire [23:0] r = cfg[8*('h80+4*p)+:24];
    wire out = pick(half[p/4] & (ONE | DOUT | GLUE | FSM | CRC), r[13:8]);
    wire oe = pick(half[p/4] & (ONE | GLUE | FSM), r[21:16]);
    pin u (.clk, .rst_n, .open_drain(r[0]), .out, .oe, .level(level[I]), .rise(rise[I]), .fall(fall[I]),
           .pad_in(pad_in[p]), .pad_out(pad_out[p]), .pad_oe(pad_oe[p]));
  end

  for (genvar o = 0; o < 6; o++) begin : g_out
    wire out = pick(half[o/3] & (ONE | DOUT | GLUE | FSM | CRC), cfg[8*('hA0+o)+:6]);
    always_ff @(posedge clk) only_out[o] <= rst_n && out;
  end

  for (genvar i = 0; i < 4; i++) begin : g_in
    localparam int I = 6 * (i / 2) + 4 + i % 2;
    wire no_out, no_oe;
    pin u (.clk, .rst_n, .open_drain(1'b0), .out(1'b0), .oe(1'b0), .level(level[I]), .rise(rise[I]), .fall(fall[I]),
           .pad_in(only_in[i]), .pad_out(no_out), .pad_oe(no_oe));
  end

  for (genvar g = 0; g < 24; g++) begin : g_glue
    wire [47:0] r = cfg[8*('h100+8*g)+:48];
    wire [3:0] in;
    for (genvar k = 0; k < 4; k++) begin : g_sel
      wire [63:0] offered;
      assign offered[63:33] = '0;
      for (genvar j = 0; j < 33; j++) begin : g_sig
        assign offered[j] = heard[g/12][6*(j/3)+offer(k, j%3)];
      end
      assign in[k] = pick(offered, r[16+8*k+:6]);
    end
    glue u (.clk, .rst_n, .lut(r[15:0]), .in, .y(y[g]));
  end

  for (genvar f = 0; f < 2; f++) begin : g_fsm
    localparam int BASE = 'h200 + 'h80 * f;
    wire [16*18-1:0] rows;
    wire [7:0] in;
    for (genvar r = 0; r < 16; r++) begin : g_row
      assign rows[18*r+:18] = cfg[8*(BASE+4*r)+:18];
    end
    for (genvar k = 0; k < 8; k++) begin : g_sel
      assign in[k] = pick(half[f] & (GLUE | TICK | GO | RISE | FALL | LEVEL | EMPTY | FULL | ZERO),
                          cfg[8*(BASE+'h40+k)+:6]);
    end
    fsm u (.clk, .rst_n, .rows, .in, .out(fsm_out[4*f+:4]));
  end

  for (genvar f = 0; f < 2; f++) begin : g_small
    localparam int BASE = 'h250 + 'h80 * f;
    wire [8*18-1:0] rows;
    wire [7:0] in;
    for (genvar r = 0; r < 8; r++) begin : g_row
      assign rows[18*r+:18] = cfg[8*(BASE+4*r)+:18];
    end
    for (genvar k = 0; k < 8; k++) begin : g_sel
      assign in[k] = pick(half[f] & (GLUE | TICK | GO | RISE | FALL | LEVEL | EMPTY | FULL | ZERO),
                          cfg[8*(BASE+'h20+k)+:6]);
    end
    fsm #(.ROWS(8)) u (.clk, .rst_n, .rows, .in, .out(small_out[4*f+:4]));
  end

  wire [55:0] rc = cfg[8*'h0B0+:56];
  crc u_crc (.clk, .rst_n, .poly(rc[15:0]), .ones(rc[16]), .invert(rc[17]),
             .clear(pick(half[0] & (GLUE | GO | FSM), rc[29:24])),
             .en(pick(half[0] & (GLUE | TICK | RISE | FALL), rc[37:32])),
             .send(pick(half[0] & (GLUE | FSM), rc[45:40])),
             .din(pick(half[0] & (GLUE | DOUT | LEVEL), rc[53:48])),
             .out(crc_out), .zero(crc_zero));

endmodule
