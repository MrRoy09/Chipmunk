// One block: units, the wires between them, and the registers that choose those wires.
//
// 6 CNT, 12 GLUE, 2 SHR (each with a TX and an RX FIFO, and a comparator) and 3 CROSS wires
// out. The parameters say how many FSM, PIN, OUT and IN it has; a unit that is missing reads
// as 0 and leaves its registers unused, so every block has the same numbers and addresses.
//
// Signals, by select number. Every unit input that chooses a signal uses this numbering:
//    0      constant 0            40-47  FSM f, output k: 40 + 4f + k
//    1      constant 1            48-49  SHR dout
//    2-13   GLUE                  50-51  TX FIFO empty
//   14-19   CNT tick              52-53  RX FIFO full
//   20-21   go                    54     CRC out
//   22-27   rise  \  PIN p: + p   55     CRC zero
//   28-33   fall   | IN i: + 4+i  56-57  SHR match
//   34-39   level /               58-63  CROSS wires in
//
// What an input may choose from:
//   GLUE input k   signal i if k is i % 4 or (i + 1 + (i/4) % 3) % 4. That is 32 signals
//                  for each input, two in every group of four, and the 5-bit select counts
//                  through them in order
//   FSM input k    signal i if k is i, i+1 or i+3, modulo 8, and i is of a kind in FSM_IN
//   all others     a list of kinds, below
// A 6-bit select that the input is not offered reads as 0.
//
// Registers, by offset in the block's page:
//   00 + 8c   CNT c    0-1 period, 2-3 start_value, 4 start, 5 en
//   30 + 8s   SHR s    0 {0, from[2:0], 0, link, start_bit, lsb_first}, 1 load, 2 shift, 3 din,
//                      4 RX push, 5 match value, 6 match mask
//   40 + 8g   GLUE g   0-1 lut, 2-5 inputs 0-3
//   A0 + 8f   FSM f    inputs 0-7
//   B0 + 4p   PIN p    0 open_drain, 1 out, 2 oe
//   C0 + o    OUT o    out
//   C8 + x    CROSS x  which signal, GLUEs only
//
// run = 0 holds the units in their reset state, lets go of every PIN and keeps every OUT low.
// Settings and FSM tables are written then, in any order. Two things go on while run is 0:
//   - the FIFOs, so the host can fill them before the start
//   - the PIN and IN synchronisers. They reset to 1, so if they were held, a wire that is
//     low would look like a falling edge just after the start.
//
// Only odd CNTs may count their partner's tick, so ticks cannot form a loop. Even and odd ticks
// are separate wires below, which lets lint check that there is none.

`default_nettype none

module block #(
    parameter int FSMS = 2,  // at most 2
    parameter int PINS = 3,  // at most 4
    parameter int OUTS = 3,  // at most 8
    parameter int INS  = 2   // at most 2
) (
    input  wire            clk,
    input  wire            rst_n,       // synchronous, active low
    input  wire            run,

    input  wire            cfg_we,      // a write to this block's page
    input  wire [     7:0] cfg_addr,
    input  wire [     7:0] cfg_data,
    input  wire [     1:0] row_we,      // a row for FSM f, ignored while run is 1
    input  wire [     5:0] row_addr,
    input  wire [    15:0] row,

    input  wire [     1:0] go,          // one-cycle pulses

    // FIFOs, one bit or byte per lane. link and link_from are settings for whoever drives
    // tx_push and tx_data: take the bytes from RX FIFO link_from, not from the host.
    output wire [     1:0] link,
    output wire [     5:0] link_from,
    input  wire [    15:0] tx_data,
    input  wire [     1:0] tx_push,
    input  wire [     1:0] tx_clear,
    output wire [     1:0] tx_empty,
    output wire [     1:0] tx_full,
    output wire [    15:0] rx_data,     // oldest byte
    input  wire [     1:0] rx_pop,
    input  wire [     1:0] rx_clear,
    output wire [     1:0] rx_empty,
    output wire [     1:0] rx_full,
    output reg  [     1:0] rx_overflow, // a byte was lost; stays until rx_clear

    input  wire            crc_out,
    input  wire            crc_zero,
    input  wire [     5:0] cross_in,    // from the other blocks
    output reg  [     2:0] cross_out,
    input  wire [    23:0] crc_sel,     // selects for the CRC's inputs, if it listens here:
    output wire [     3:0] crc_in,      // {din, send, en, clear}

    input  wire [PINS-1:0] pin_in,
    output wire [PINS-1:0] pin_out,
    output wire [PINS-1:0] pin_oe,
    output reg  [OUTS-1:0] out_pad,
    input  wire [ INS-1:0] in_pad
);

  // ---- settings ----
  localparam int BYTES = 'hCB;
  // The gaps in the map, and the top bits of the selects, are not read: no flops come of them.
  /* verilator lint_off UNUSEDSIGNAL */
  reg [8*BYTES-1:0] cfg;
  /* verilator lint_on UNUSEDSIGNAL */
  always_ff @(posedge clk) begin
    if (!rst_n)      cfg <= '0;
    else if (cfg_we) begin
      // One address check per byte. Writing cfg[{cfg_addr, 3'b000}+:8] instead builds
      // two huge shifters, whose wires congest the whole chip.
      for (int i = 0; i < BYTES; i++)
        if (cfg_addr == 8'(i)) cfg[8*i+:8] <= cfg_data;
    end
  end

  wire live_n = rst_n && run;  // the reset of everything that run holds

  // ---- signals ----
  wire [11:0] y;
  wire [ 2:0] tick_even, tick_odd;
  wire [ 5:0] rise, fall, level;
  wire [ 7:0] fsm_out;
  wire [ 1:0] dout, match;
  wire [ 5:0] tick = {tick_odd[2], tick_even[2], tick_odd[1], tick_even[1], tick_odd[0], tick_even[0]};
  // Everything but the ticks and the CRC, then with ticks, then all.
  wire [63:0] calm = {cross_in, match, 2'b0, rx_full, tx_empty, dout, fsm_out,
                      level, fall, rise, go, 6'b0, y, 1'b1, 1'b0};
  wire [63:0] ticking = calm | 64'(tick) << 14;
  wire [63:0] s = ticking | 64'({crc_zero, crc_out}) << 54;

  localparam logic [63:0] ONE   = 64'h1 << 1;
  localparam logic [63:0] GLUE  = 64'hFFF << 2;
  localparam logic [63:0] TICK  = 64'h3F << 14;
  localparam logic [63:0] GO    = 64'h3 << 20;
  localparam logic [63:0] RISE  = 64'h3F << 22;
  localparam logic [63:0] FALL  = 64'h3F << 28;
  localparam logic [63:0] LEVEL = 64'h3F << 34;
  localparam logic [63:0] FSM   = 64'hFF << 40;
  localparam logic [63:0] DOUT  = 64'h3 << 48;
  localparam logic [63:0] EMPTY = 64'h3 << 50;
  localparam logic [63:0] FULL  = 64'h3 << 52;
  localparam logic [63:0] CRC   = 64'h1 << 54;
  localparam logic [63:0] ZERO  = 64'h1 << 55;
  localparam logic [63:0] MATCH = 64'h3 << 56;
  localparam logic [63:0] FSM_IN =
      ONE | GLUE | TICK | GO | RISE | FALL | LEVEL | EMPTY | FULL | ZERO | MATCH;

  function automatic logic pick(input logic [63:0] offered, input logic [5:0] sel);
    pick = offered[sel];
  endfunction

  // The signals that FSM input k is wired to, of any kind.
  function automatic logic [63:0] fsm_reach(input int k);
    fsm_reach = {8{(8'd1 << k) | (8'd1 << ((k + 7) % 8)) | (8'd1 << ((k + 5) % 8))}};
  endfunction

  // The j-th signal that GLUE input k is offered. Of the four signals 4q to 4q+3 it has
  // number k and one other.
  function automatic int glue_offer(input int k, input int j);
    int q, other;
    q = j / 2;
    other = (k + 3 - q % 3) % 4;
    glue_offer = 4 * q + ((j % 2 == 1) == (k > other) ? k : other);
  endfunction

  // ---- units ----
  // A = the address of a unit's first register.
  for (genvar c = 0; c < 6; c++) begin : g_cnt
    localparam int A = 8 * c;
    localparam logic [63:0] PARTNER = 64'h1 << (14 + (c ^ 1));
    wire en, tick_c;
    if (c % 2 == 0) begin : g_even
      assign en = pick(calm & (ONE | GLUE | RISE | FALL | FSM), cfg[8*(A+5)+:6]);
      assign tick_even[c/2] = tick_c;
    end else begin : g_odd
      wire [63:0] partner = 64'(tick_even[c/2]) << (14 + c - 1);
      assign en = pick(calm & (ONE | GLUE | RISE | FALL | FSM) | partner, cfg[8*(A+5)+:6]);
      assign tick_odd[c/2] = tick_c;
    end
    cnt u (.clk, .rst_n(live_n), .period(cfg[8*A+:16]), .start_value(cfg[8*(A+2)+:16]),
           .start(pick(s & (GLUE | GO | RISE | FALL | PARTNER), cfg[8*(A+4)+:6])),
           .en, .tick(tick_c));
  end

  for (genvar i = 0; i < 2; i++) begin : g_shr
    localparam int A = 'h30 + 8 * i;
    localparam logic [63:0] OTHER = 64'h1 << (48 + (i ^ 1));
    // The FIFOs are not held by run, so what the units do to them is.
    wire load = run && pick(s & (GLUE | GO | TICK | FALL), cfg[8*(A+1)+:6]);
    wire push = run && pick(s & (GLUE | TICK), cfg[8*(A+4)+:6]);
    wire [7:0] tx_byte, rx_byte;
    assign link[i] = cfg[8*A+2];
    assign link_from[3*i+:3] = cfg[8*A+4+:3];
    shr u (.clk, .rst_n(live_n), .lsb_first(cfg[8*A]), .start_bit(cfg[8*A+1]), .load,
           .shift(pick(s & (GLUE | TICK | RISE | FALL), cfg[8*(A+2)+:6])),
           .din(pick(s & (ONE | GLUE | LEVEL | OTHER), cfg[8*(A+3)+:6])),
           .empty(tx_empty[i]), .data_in(tx_byte), .match_value(cfg[8*(A+5)+:8]), .match_mask(cfg[8*(A+6)+:8]),
           .dout(dout[i]), .data_out(rx_byte), .match(match[i]));
    fifo tx (.clk, .rst_n, .clear(tx_clear[i]), .push(tx_push[i]), .data_in(tx_data[8*i+:8]),
             .pop(load), .data_out(tx_byte), .empty(tx_empty[i]), .full(tx_full[i]));
    fifo rx (.clk, .rst_n, .clear(rx_clear[i]), .push, .data_in(rx_byte),
             .pop(rx_pop[i]), .data_out(rx_data[8*i+:8]), .empty(rx_empty[i]), .full(rx_full[i]));
    always_ff @(posedge clk) begin
      if (!rst_n || rx_clear[i])   rx_overflow[i] <= 1'b0;
      else if (push && rx_full[i]) rx_overflow[i] <= 1'b1;
    end
  end

  for (genvar g = 0; g < 12; g++) begin : g_glue
    localparam int A = 'h40 + 8 * g;
    wire [3:0] in;
    for (genvar k = 0; k < 4; k++) begin : g_in
      wire [31:0] offered;
      for (genvar j = 0; j < 32; j++) begin : g_offer
        assign offered[j] = s[glue_offer(k, j)];
      end
      assign in[k] = offered[cfg[8*(A+2+k)+:5]];
    end
    glue u (.clk, .rst_n(live_n), .lut(cfg[8*A+:16]), .in, .y(y[g]));
  end

  for (genvar f = 0; f < 2; f++) begin : g_fsm
    if (f < FSMS) begin : g_have
      wire [7:0] in;
      for (genvar k = 0; k < 8; k++) begin : g_in
        assign in[k] = pick(s & FSM_IN & fsm_reach(k), cfg[8*('hA0+8*f+k)+:6]);
      end
      fsm_ram u (.clk, .rst_n, .run, .load(row_we[f]), .load_addr(row_addr), .load_row(row),
                 .in, .out(fsm_out[4*f+:4]));
    end else begin : g_none
      assign fsm_out[4*f+:4] = '0;
      wire _unused = &{1'b0, row_we[f]};
    end
  end

  // The CRC cannot listen to itself: its own two signals are not in ticking.
  assign crc_in = {pick(ticking & (GLUE | DOUT | LEVEL), crc_sel[23:18]),
                   pick(ticking & (GLUE | FSM), crc_sel[17:12]),
                   pick(ticking & (GLUE | TICK | RISE | FALL), crc_sel[11:6]),
                   pick(ticking & (GLUE | GO | FSM), crc_sel[5:0])};

  // ---- pins: places 0-3 of rise, fall and level are PINs, 4-5 INs ----
  for (genvar p = 0; p < 4; p++) begin : g_pin
    if (p < PINS) begin : g_have
      localparam int A = 'hB0 + 4 * p;
      pin u (.clk, .rst_n, .open_drain(cfg[8*A]),
             .out(pick(s & (ONE | DOUT | GLUE | FSM | CRC), cfg[8*(A+1)+:6])),
             .oe(run && pick(s & (ONE | GLUE | FSM), cfg[8*(A+2)+:6])),
             .level(level[p]), .rise(rise[p]), .fall(fall[p]),
             .pad_in(pin_in[p]), .pad_out(pin_out[p]), .pad_oe(pin_oe[p]));
    end else begin : g_none
      assign {level[p], rise[p], fall[p]} = '0;
    end
  end

  for (genvar i = 0; i < 2; i++) begin : g_in
    if (i < INS) begin : g_have  // a PIN that never drives
      wire _unused_out, _unused_oe;
      pin u (.clk, .rst_n, .open_drain(1'b0), .out(1'b0), .oe(1'b0),
             .level(level[4+i]), .rise(rise[4+i]), .fall(fall[4+i]),
             .pad_in(in_pad[i]), .pad_out(_unused_out), .pad_oe(_unused_oe));
    end else begin : g_none
      assign {level[4+i], rise[4+i], fall[4+i]} = '0;
    end
  end

  for (genvar o = 0; o < OUTS; o++) begin : g_out
    wire out = pick(s & (ONE | DOUT | GLUE | FSM | CRC), cfg[8*('hC0+o)+:6]);
    always_ff @(posedge clk) out_pad[o] <= live_n && out;
  end

  for (genvar x = 0; x < 3; x++) begin : g_cross
    wire in = pick(s & GLUE, cfg[8*('hC8+x)+:6]);
    always_ff @(posedge clk) cross_out[x] <= live_n && in;
  end

endmodule
