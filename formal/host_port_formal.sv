// What src/host_port.sv promises, for every message on its SPI wires and any length of time. Times are in
// samples: the chip looks at CS, SCK and MOSI once a clock. A level that lasts n + 1 clocks on the
// wire gives at least n samples, however a flop decides when it catches an edge.
//
// Commands, at any speed at which each level of SCK gives a sample:
//   - A bit is MOSI in the first sample with SCK high, while CS is low. Eight make a byte, bit 7 first.
//     A byte that CS cuts short does nothing. On the wire MOSI has to be still for a clock either side of
//     the rise, since the two wires do not reach the flops at the same moment.
//   - Each whole byte after the first does what the table in src/host_port.sv says, once, 3 clocks
//     after its last bit, and nothing else is done at any time: set a register, at the address given
//     plus the number of bytes before this one; push; go; clear; or take a byte from an RX FIFO.
//   - Lanes 6 and 7 do not exist: nothing happens for them.
//
// Replies on MISO, bit 7 first:
//   - During the command byte {any overflow, 0, byte waiting per lane}, as it was at one moment just
//     after CS fell. Then for a read the oldest byte of the RX FIFO, or 0 if it was empty; for status
//     the four bytes in turn; otherwise 0.
//   - Each bit is there from 3 samples after SCK falls until 2 samples after it falls again. So a host may
//     take it as SCK rises if SCK is low for 3 samples or more, or as SCK falls if a whole period is.
//   - Reading loses and invents nothing: a byte leaves the FIFO when and only when the host has had all
//     8 bits of it, and it is the byte the host was sent. This needs SCK high for 2 samples or more.
//   - SCK has to be low when CS falls (SPI mode 0).
// The RX FIFO's oldest byte is assumed to stay until it is taken or cleared, as fifo_formal.sv shows.

`default_nettype none

module host_port_formal (
    input wire        clk,
    input wire        rst_n,
    input wire        cs_n,
    input wire        sck,
    input wire        mosi,
    input wire [ 5:0] tx_empty,
    input wire [ 5:0] tx_full,
    input wire [47:0] rx_data,
    input wire [ 5:0] rx_empty,
    input wire [ 5:0] rx_full,
    input wire [ 5:0] rx_overflow
);

  wire miso, cfg_we;
  wire [10:0] cfg_addr;
  wire [7:0] data;
  wire [5:0] go, tx_push, tx_clear, rx_pop, rx_clear;

  host_port dut (
      .clk(clk), .rst_n(rst_n), .cs_n(cs_n), .sck(sck), .mosi(mosi), .miso(miso), .cfg_we(cfg_we),
      .cfg_addr(cfg_addr), .data(data), .go(go), .tx_push(tx_push), .tx_clear(tx_clear),
      .tx_empty(tx_empty), .tx_full(tx_full), .rx_data(rx_data), .rx_pop(rx_pop), .rx_clear(rx_clear),
      .rx_empty(rx_empty), .rx_full(rx_full), .rx_overflow(rx_overflow)
  );

  reg ready = 0;
  always @(posedge clk) ready <= 1;
  always @(*) assume (ready || !rst_n);

  // The wires as they were one, two and three samples ago. The model lives two samples in the past.
  reg [3:1] clocks;
  reg [2:1] selects, bits, replies;
  always @(posedge clk) begin
    clocks  <= rst_n ? {clocks[2:1], sck} : 0;
    selects <= rst_n ? {selects[1], cs_n} : 2'b11;
    bits    <= rst_n ? {bits[1], mosi} : 0;
    replies <= {replies[1], miso};
  end
  wire off = selects[2];
  wire rises = !off && clocks[2] && !clocks[3];
  wire falls = !off && !clocks[2] && clocks[3];

  // ---- the message so far ----
  reg [7:0] first, second;  // its first two bytes
  reg [1:0] which;          // the byte coming in: 0, 1, or 2 for all later ones
  reg [10:0] later;         // how many bytes came after the second
  reg [2:0] n;              // bits of this byte
  reg [6:0] so_far;
  wire [7:0] whole = {so_far, bits[2]};
  wire done = rises && n == 7;
  always @(posedge clk)
    if (!rst_n || off) begin
      {which, later, n} <= 0;
      if (!rst_n) so_far <= 0;
    end else if (rises) begin
      so_far <= whole[6:0];
      n <= n + 1;
      if (done) begin
        if (which == 0) first <= whole;
        if (which == 1) second <= whole;
        if (which == 2) later <= later + 1;
        else which <= which + 1;
      end
    end
  wire [2:0] command = first[7:5], lane = first[2:0];
  wire [5:0] one_lane = lane == 0 ? 1 : lane == 1 ? 2 : lane == 2 ? 4 : lane == 3 ? 8 : lane == 4 ? 16 : lane == 5 ? 32 : 0;

  // ---- what it asks for ----
  reg sets;
  reg [10:0] address;
  reg [7:0] value;
  reg [5:0] pushes, takes, goes, clears_tx, clears_rx;
  reg from_fifo;  // the byte going out is one of the lane's
  always @(posedge clk) begin
    sets      <= rst_n && done && command == 0 && which == 2;
    address   <= {lane, second} + later;
    value     <= whole;
    pushes    <= rst_n && done && which != 0 && command == 1 ? one_lane : 0;
    takes     <= rst_n && done && which != 0 && command == 2 && from_fifo ? one_lane : 0;
    goes      <= rst_n && done && which != 0 && command == 3 ? whole : 0;
    clears_tx <= rst_n && done && which != 0 && command == 4 ? whole : 0;
    clears_rx <= rst_n && done && which != 0 && command == 5 ? whole : 0;
  end

  // ---- the reply ----
  wire waits = |(one_lane & ~rx_empty);
  wire [7:0] oldest = lane == 0 ? rx_data[7:0] : lane == 1 ? rx_data[15:8] : lane == 2 ? rx_data[23:16] :
                      lane == 3 ? rx_data[31:24] : lane == 4 ? rx_data[39:32] : rx_data[47:40];
  reg [7:0] reply;
  reg [2:0] place;  // the bit on MISO
  reg [1:0] turn;   // status: which of the four
  always @(posedge clk)
    if (!rst_n || off) begin
      reply <= {|rx_overflow, 1'b0, ~rx_empty};
      place <= 0;
      turn <= 0;
      from_fifo <= 0;
    end else if (falls) begin
      place <= n;
      if (n == 0) begin
        turn <= turn + 1;
        from_fifo <= which != 0 && command == 2 && waits;
        reply <= which == 0 ? 0 :
                 command == 2 ? (waits ? oldest : 0) :
                 command == 6 ? (turn == 0 ? tx_empty : turn == 1 ? tx_full : turn == 2 ? rx_full : rx_overflow) : 0;
      end
    end

  // ---- the host's side: how long the levels were ----
  reg [2:0] level, before, older;  // samples of this level of SCK and of the two before it, up to 7
  reg good;                 // so far in this message SCK was low for the start, and high long enough
  always @(posedge clk)
    if (!rst_n || off) begin
      level <= 1;
      before <= 0;
      older <= 0;
      good <= rst_n && !clocks[1] && !clocks[2];
    end else begin
      if (clocks[1] != clocks[2]) {level, before, older} <= {3'd1, level, before};
      else if (level != 7) level <= level + 1;
      if (clocks[2] && !clocks[1] && level < 2) good <= 0;
    end

  // A byte in an RX FIFO stays the oldest until it is taken or cleared.
  reg [5:0] had;
  reg [47:0] held;
  always @(posedge clk) begin
    had  <= ~rx_empty & ~rx_pop & ~rx_clear;
    held <= rx_data;
  end
  integer l;
  always @(*)
    if (ready) for (l = 0; l < 6; l = l + 1)
      if (had[l]) assume (!rx_empty[l] && rx_data[8*l+:8] == held[8*l+:8]);

  // The unit's own registers, joined by name when the design is flattened. Only for the induction.
  (* hierconn *) wire [2:0] \dut.sck_s ;
  (* hierconn *) wire [1:0] \dut.cs_s ;
  (* hierconn *) wire [1:0] \dut.mosi_s ;
  (* hierconn *) wire [1:0] \dut.stage ;
  (* hierconn *) wire [2:0] \dut.op ;
  (* hierconn *) wire [2:0] \dut.arg ;
  (* hierconn *) wire [1:0] \dut.count ;
  (* hierconn *) wire \dut.showing ;
  (* hierconn *) wire [2:0] \dut.nbit ;
  (* hierconn *) wire [6:0] \dut.sr ;
  (* hierconn *) wire [7:0] \dut.out ;

  reg active;  // CS was low, two samples ago, in the clock before
  always @(posedge clk) active <= rst_n && !off;
  wire reading = which != 0 && command == 2 && (n != 0 || !clocks[3]);  // a byte of a read is on its way

  always @(*)
    if (ready) begin
      assert (cfg_we == sets && (!sets || (cfg_addr == address && data == value)));
      assert (tx_push == pushes && (pushes == 0 || data == value));
      assert (rx_pop == takes && go == goes && tx_clear == clears_tx && rx_clear == clears_rx);

      assert (miso == reply[7-place]);
      if (good && rises && before >= 3) assert (replies[2] == reply[7-place]);
      if (good && falls && before + older >= 3) assert (replies[2] == reply[7-place]);
      if (good && takes != 0) assert ((takes & rx_empty) == 0 && reply == oldest);

      // Ties for the induction, proven as well.
      assert (\dut.sck_s == clocks && \dut.cs_s == selects && \dut.mosi_s == bits);
      assert (\dut.nbit == n && \dut.sr == so_far && \dut.count == turn && which != 3);
      assert (\dut.stage == (which == 0 ? 0 : which == 1 && command == 0 ? 1 : 2));
      if (which != 0) assert (\dut.op == command && \dut.arg == lane);
      else assert (\dut.op == 0);
      if (which != 2) assert (later == 0);
      if (which == 2 && command == 0) assert (cfg_addr + cfg_we == {lane, second} + later);
      if (!active) assert (which == 0 && n == 0 && place == 0);
      else assert (place == n - clocks[3] || (which == 0 && n == 0 && place == 0));
      assert (\dut.out == reply << place);
      assert (level != 0 && (level == 1) == (!active || clocks[2] != clocks[3]));
      if (takes != 0 || clears_rx != 0) assert (active && n == 0 && clocks[3]);
      if (reading) assert (\dut.showing == from_fifo);
      if (reading && from_fifo && good) assert (waits && oldest == reply);
    end

  // The proof is not empty: these can all happen.
  always @(posedge clk)
    if (ready && rst_n) begin
      cover (sets && address == 0 && value == 8'hA5);
      cover (good && takes == 6'h20 && reply == 8'hA5);
      cover (goes == 6'h3F);
    end

endmodule
