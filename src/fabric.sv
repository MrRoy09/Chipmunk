// The units, the crossbar between them, and the registers the host writes.
//
// Two identical halves, each with 4 PIN, 3 OUT, 2 IN, 6 CNT, 2 SHR (each with a TX and an
// RX FIFO, and a comparator on its 8 bits), 12 GLUE and 2 FSM.
// A smaller third block with 2 PIN, 1 OUT,
// 1 IN, 4 CNT, 1 SHR, 8 GLUE and 1 FSM. One CRC that listens to half 0 and is
// heard by both halves. OUT and IN are pins that only go one way; an IN is a PIN that never
// drives. The third block has no pads of its own: PIN 8 and 9 can take over the pads of
// PIN 3 and 7, OUT 6 that of OUT 2, and IN 4 hears the pad of IN 3.
// The crossbar is one mux per unit input, with a 6-bit select:
//   - most inputs choose from a short list of signals in their own block
//   - each FSM input chooses from three eighths of the signals its FSM may use. Signal i
//     (its select number) reaches inputs i, i+1 and i+3, modulo 8
//   - each GLUE input chooses from a third of what its GLUE can hear: every signal of its
//     own block, some CROSS wires from the other blocks, and the CRC
// The blocks only talk over CROSS wires. Each carries one GLUE, a clock late, to all GLUEs
// of another block. That keeps the wires short: when every GLUE heard the whole chip, two
// blocks could not be routed.
// A select the input does not offer reads as 0. All registers reset to 0, which
// leaves every PIN let go and every OUT low.
// Each FSM keeps its table of 64 rows in a memory block of the kit (src/fsm_ram.sv). The
// blocks are not registers: they are not cleared at reset, and an FSM stands still, with
// its outputs low, until the host has loaded its table and set its run bit.
//
// Register map (byte addresses), with the third block's units in brackets.
// host/chipmunk.py writes this for you.
//   000 + 8c   CNT c   0-1 period, 2-3 start_value, 4 start, 5 en     [12-15: 0C0 on]
//   060 + 8s   SHR s   0 {from[1:0], link, 0, start_bit, lsb_first},
//                      1 load, 2 shift, 3 din, 4 RX push,
//                      5 match value, 6 match mask                    [4: 0E0, no link]
//   080 + 4p   PIN p   0 {take the pad, open_drain}, 1 out, 2 oe      [8-9: 0E8 on]
//   0A0 + o    OUT o   out; bit 7 of OUT 6: take the pad
//   0A8 + x    CROSS x which GLUE                                     [8-11: 0F8 on]
//              0-3 half 0 to 1, 4-7 half 1 to 0; the third block hears 0, 1, 4 and 5
//              8-9 third block to half 0, 10-11 third block to half 1
//   0B0        CRC     0-1 poly, 2 {invert, ones}, 3 clear, 4 en, 5 send, 6 din
//   100 + 8g   GLUE g  0-1 lut, 2-5 inputs 0-3                        [24-31]
//   240 + 80f  FSM f   inputs 0-7 (f = 0, 1)
//   270 + 80f  FSM f+2 inputs 0-7                                     [4: 320]
//   328        FSM     run, bit f for FSM f
//   400 + 80f  FSM f   2r row r, high byte first, for f = 0 to 4. The row is written into
//                      the block when its low byte arrives, and only while run is 0.
//
// TX FIFO s is popped by SHR s's load; the bytes use fixed wires.
// SHR s's match (see src/shr.sv) is offered to the FSMs and GLUEs of its block.
// With link set, TX FIFO s takes its bytes from RX FIFO `from` instead of the host,
// one per clock while there is a byte and room. Only one link per RX FIFO.
// Only odd CNTs may count their partner's tick, so ticks cannot form a loop.

`default_nettype none

module fabric (
    input  wire        clk,
    input  wire        rst_n,  // synchronous, active low

    input  wire        cfg_we,
    input  wire [10:0] cfg_addr,
    input  wire [ 7:0] cfg_data,

    input  wire [ 4:0] go,        // one-cycle pulses, usable as signals
    input  wire [ 7:0] tx_data,
    input  wire [ 4:0] tx_push,
    input  wire [ 4:0] tx_clear,
    output wire [ 4:0] tx_empty,
    output wire [ 4:0] tx_full,
    output wire [39:0] rx_data,   // oldest byte of each RX FIFO
    input  wire [ 4:0] rx_pop,
    input  wire [ 4:0] rx_clear,
    output wire [ 4:0] rx_empty,
    output wire [ 4:0] rx_full,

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

  localparam int BYTES = 'h329;
  reg [8*BYTES-1:0] cfg;
  always_ff @(posedge clk) begin
    if (!rst_n)      cfg <= '0;
    else if (cfg_we) begin
      // One address check per byte. Writing cfg[{cfg_addr, 3'b000}+:8] instead
      // builds two huge shifters, whose wires congest the whole chip.
      for (int i = 0; i < BYTES; i++)
        if (cfg_addr == 11'(i)) cfg[8*i+:8] <= cfg_data;
    end
  end

  // A row for an FSM's memory block comes as two writes: the first byte waits here.
  reg [7:0] row_hi;
  always_ff @(posedge clk) if (cfg_we && cfg_addr[10] && !cfg_addr[0]) row_hi <= cfg_data;
  wire row_we = cfg_we && cfg_addr[10] && cfg_addr[0];

  // Everything is numbered as if there were three equal blocks; what the third one lacks is 0.
  // level, rise and fall, per block: 4 PINs, then 2 INs
  wire [17:0] tick, level, rise, fall;
  wire [11:0] fsm_out, small_out;  // FSM 0-1, FSM 2-4
  wire [ 5:0] dout, match;
  wire [35:0] y;
  wire crc_out, crc_zero;
  reg  [11:0] crossed;
  assign tick[17:16] = '0;
  assign {level[17], level[15:14]} = '0;
  assign {rise[17], rise[15:14]} = '0;
  assign {fall[17], fall[15:14]} = '0;
  assign fsm_out[11:8] = '0;
  assign dout[5] = 1'b0;
  assign match[5] = 1'b0;
  assign y[35:32] = '0;

  // ---- signals within one block, by select number ----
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
  localparam logic [63:0] MATCH = 64'h3 << 56;

  wire [63:0] half[3];
  // ---- what a GLUE can hear, by GLUE numbering ----
  wire [63:0] heard[3];
  wire [5:0] others[3];  // CROSS wires
  assign others[0] = {crossed[9:8], crossed[7:4]};
  assign others[1] = {crossed[11:10], crossed[3:0]};
  assign others[2] = {2'b0, crossed[5:4], crossed[1:0]};
  wire [5:0] go_all = {1'b0, go}, empty_all = {1'b0, tx_empty}, full_all = {1'b0, rx_full};
  for (genvar h = 0; h < 3; h++) begin : g_half
    wire [1:0] sum = h < 2 ? {crc_zero, crc_out} : 2'b0;
    assign half[h] = {6'b0, match[2*h+:2], small_out[4*h+:4], sum, full_all[2*h+:2], empty_all[2*h+:2],
                      dout[2*h+:2], fsm_out[4*h+:4],
                      level[6*h+:6], fall[6*h+:6], rise[6*h+:6], go_all[2*h+:2], tick[6*h+:6],
                      y[12*h+:12], 1'b1, 1'b0};
    assign heard[h] = {2'b0, match[2*h+:2], others[h][5:4], small_out[4*h+:4], sum, others[h][3:0], go_all[2*h+:2],
                       full_all[2*h+:2], empty_all[2*h+:2], fall[6*h+:6], rise[6*h+:6], level[6*h+:6],
                       fsm_out[4*h+:4], y[12*h+:12], dout[2*h+:2], tick[6*h+:6]};
  end

  function automatic logic pick(input logic [63:0] offered, input logic [5:0] sel);
    pick = offered[sel];
  endfunction

  // GLUE input k is offered signal i if bit 62*k+i of REACH is set. Every signal reaches one
  // input, 22 of them two. Signals that meet in one GLUE need different inputs; the table was
  // found by a search over all protocols. host/chipmunk.py has the same one.
  // Signals 60 and 61, the two matches, came later and sit on top, so that no select number
  // of an older signal moved: 60 on inputs 1 and 3, 61 on inputs 0 and 2.
  localparam logic [4*62-1:0] REACH = {  // input 3 first
    62'h13580c626ba008c8,
    62'h28423245405c740a,
    62'h1635011034210625,
    62'h20aac58885029332};

  // The r-th signal that GLUE input k is offered, or 63 if there are not that many.
  function automatic int offer(input int k, input int r);
    int left;
    left = r;
    offer = 63;
    for (int i = 0; i < 62; i++)
      if (REACH[62*k+i]) begin
        if (left == 0) offer = i;
        left = left - 1;
      end
  endfunction

  // ---- units ----
  for (genvar c = 0; c < 16; c++) begin : g_cnt
    localparam logic [63:0] PARTNER = 64'h1 << (14 + ((c ^ 1) % 6));
    wire [47:0] r = cfg[8*((c < 12 ? 0 : 'h60)+8*c)+:48];
    wire start = pick(half[c/6] & (GLUE | GO | RISE | FALL | PARTNER), r[37:32]);
    wire en = pick(half[c/6] & (ONE | GLUE | RISE | FALL | FSM | (c % 2 == 1 ? PARTNER : '0)), r[45:40]);
    cnt u (.clk, .rst_n, .period(r[15:0]), .start_value(r[31:16]), .start, .en, .tick(tick[c]));
  end

  // move[s][r]: a byte goes from RX FIFO r into TX FIFO s on this clock
  wire [3:0] move[4];
  wire [4:0] taken = {1'b0, move[0] | move[1] | move[2] | move[3]};

  for (genvar s = 0; s < 5; s++) begin : g_shr
    localparam logic [63:0] OTHER = 64'h1 << (44 + ((s ^ 1) % 2));
    wire [55:0] r = cfg[8*((s < 4 ? 'h60 : 'hC0)+8*s)+:56];
    wire load = pick(half[s/2] & (GLUE | GO | TICK | FALL), r[13:8]);
    wire shift = pick(half[s/2] & (GLUE | TICK | RISE | FALL), r[21:16]);
    wire din = pick(half[s/2] & (ONE | GLUE | LEVEL | OTHER), r[29:24]);
    wire push = pick(half[s/2] & (GLUE | TICK), r[37:32]);
    wire push_tx;
    wire [7:0] tx_in;
    if (s < 4) begin : g_link
      wire link = r[2];
      wire [2:0] from = {1'b0, r[5:4]};
      assign move[s] = {3'b0, link && !rx_empty[from] && !tx_full[s]} << from;
      assign push_tx = link ? |move[s] : tx_push[s];
      assign tx_in = link ? rx_data[8*from+:8] : tx_data;
    end else begin : g_no_link
      assign push_tx = tx_push[s];
      assign tx_in = tx_data;
    end
    wire [7:0] tx_byte, rx_byte;
    shr u (.clk, .rst_n, .lsb_first(r[0]), .start_bit(r[1]), .load, .shift, .din,
           .empty(tx_empty[s]), .data_in(tx_byte), .match_value(r[47:40]), .match_mask(r[55:48]),
           .dout(dout[s]), .data_out(rx_byte), .match(match[s]));
    fifo tx (.clk, .rst_n, .clear(tx_clear[s]), .push(push_tx),
             .data_in(tx_in), .pop(load), .data_out(tx_byte),
             .empty(tx_empty[s]), .full(tx_full[s]));
    fifo rx (.clk, .rst_n, .clear(rx_clear[s]), .push, .data_in(rx_byte), .pop(rx_pop[s] | taken[s]),
             .data_out(rx_data[8*s+:8]), .empty(rx_empty[s]), .full(rx_full[s]));
  end

  wire [9:0] pin_out, pin_oe;
  for (genvar p = 0; p < 10; p++) begin : g_pin
    localparam int I = 6 * (p / 4) + p % 4;
    localparam int PAD = p < 8 ? p : 4 * (p - 8) + 3;
    wire [23:0] r = cfg[8*((p < 8 ? 'h80 : 'hC8)+4*p)+:24];
    wire out = pick(half[p/4] & (ONE | DOUT | GLUE | FSM | CRC), r[13:8]);
    wire oe = pick(half[p/4] & (ONE | GLUE | FSM), r[21:16]);
    pin u (.clk, .rst_n, .open_drain(r[0]), .out, .oe, .level(level[I]), .rise(rise[I]), .fall(fall[I]),
           .pad_in(pad_in[PAD]), .pad_out(pin_out[p]), .pad_oe(pin_oe[p]));
  end
  wire [1:0] take = {cfg[8*'hEC+1], cfg[8*'hE8+1]};
  assign pad_out = {take[1] ? pin_out[9] : pin_out[7], pin_out[6:4], take[0] ? pin_out[8] : pin_out[3], pin_out[2:0]};
  assign pad_oe = {take[1] ? pin_oe[9] : pin_oe[7], pin_oe[6:4], take[0] ? pin_oe[8] : pin_oe[3], pin_oe[2:0]};

  wire [6:0] out_next;
  for (genvar o = 0; o < 7; o++) begin : g_out
    wire out = pick(half[o/3] & (ONE | DOUT | GLUE | FSM | CRC), cfg[8*('hA0+o)+:6]);
    assign out_next[o] = out;
  end
  for (genvar o = 0; o < 6; o++) begin : g_pad
    always_ff @(posedge clk)
      only_out[o] <= rst_n && out_next[o == 2 && cfg[8*'hA6+7] ? 6 : o];
  end

  for (genvar i = 0; i < 5; i++) begin : g_in
    localparam int I = 6 * (i / 2) + 4 + i % 2;
    wire no_out, no_oe;
    pin u (.clk, .rst_n, .open_drain(1'b0), .out(1'b0), .oe(1'b0), .level(level[I]), .rise(rise[I]), .fall(fall[I]),
           .pad_in(only_in[i < 4 ? i : 3]), .pad_out(no_out), .pad_oe(no_oe));
  end

  for (genvar x = 0; x < 12; x++) begin : g_cross
    wire in = pick(half[x/4] & GLUE, cfg[8*((x < 8 ? 'hA8 : 'hF0)+x)+:6]);
    always_ff @(posedge clk) crossed[x] <= rst_n && in;
  end

  function automatic logic [63:0] fsm_list(input int k);
    logic [7:0] b;
    b = (8'd1 << k) | (8'd1 << ((k + 7) % 8)) | (8'd1 << ((k + 5) % 8));
    fsm_list = {8{b}} & (ONE | GLUE | TICK | GO | RISE | FALL | LEVEL | EMPTY | FULL | ZERO | MATCH);
  endfunction

  // offered[h][k]: the signals that input k of a GLUE in block h chooses from
  wire [31:0] offered[3][4];
  for (genvar h = 0; h < 3; h++) begin : g_offer
    for (genvar k = 0; k < 4; k++) begin : g_in
      for (genvar j = 0; j < 32; j++) begin : g_sig
        assign offered[h][k][j] = heard[h][offer(k, j)];
      end
    end
  end

  for (genvar g = 0; g < 32; g++) begin : g_glue
    wire [47:0] r = cfg[8*('h100+8*g)+:48];
    wire [3:0] in;
    for (genvar k = 0; k < 4; k++) begin : g_sel
      wire [31:0] list = offered[g/12][k];
      assign in[k] = list[r[16+8*k+:5]];
    end
    glue u (.clk, .rst_n, .lut(r[15:0]), .in, .y(y[g]));
  end

  // FSM 0 and 1 belong to the halves; FSM 2, 3 and 4 are the second FSM of each block.
  for (genvar f = 0; f < 5; f++) begin : g_fsm
    localparam int H = f < 2 ? f : f - 2;
    localparam int SEL = f < 2 ? 'h240 + 'h80 * f : f < 4 ? 'h270 + 'h80 * (f - 2) : 'h320;
    wire [7:0] in;
    wire [3:0] out;
    for (genvar k = 0; k < 8; k++) begin : g_sel
      assign in[k] = pick(half[H] & fsm_list(k), cfg[8*(SEL+k)+:6]);
    end
    fsm_ram u (.clk, .rst_n, .run(cfg[8*'h328+f]), .load(row_we && cfg_addr[9:7] == 3'(f)),
               .load_addr(cfg_addr[6:1]), .load_row({row_hi, cfg_data}), .in, .out);
    if (f < 2) begin : g_big
      assign fsm_out[4*f+:4] = out;
    end else begin : g_small
      assign small_out[4*(f-2)+:4] = out;
    end
  end

  wire [55:0] rc = cfg[8*'h0B0+:56];
  crc u_crc (.clk, .rst_n, .poly(rc[15:0]), .ones(rc[16]), .invert(rc[17]),
             .clear(pick(half[0] & (GLUE | GO | FSM), rc[29:24])),
             .en(pick(half[0] & (GLUE | TICK | RISE | FALL), rc[37:32])),
             .send(pick(half[0] & (GLUE | FSM), rc[45:40])),
             .din(pick(half[0] & (GLUE | DOUT | LEVEL), rc[53:48])),
             .out(crc_out), .zero(crc_zero));

endmodule
