// The acknowledging CAN receiver wired by test/can_ack_config.py, on a bus with a sender
// built here. The chip's pin0 and the sender pull one wire low; pin1 hears it.
//
// For every frame the chip must pull the bus low for the acknowledge bit and at no other
// time, or not at all: after a wrong CRC, a 0 where the CRC delimiter belongs, a 29-bit
// identifier, an error flag, a glitch.
// The sender's clock is up to 1.2% off and its edges move by up to 40 ns, as for the
// listener. The frames must still arrive in RX FIFO 0.
`default_nettype none
`timescale 1ns / 1ps

module can_ack_tb;
  localparam realtime CLK = 16.667;
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg cfg_we = 0, line = 1;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0;
  wire [7:0] tx_data = 0;
  reg [5:0] rx_pop = 0, rx_clear = 0;
  wire [5:0] go = 0, tx_push = 0, tx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  wire pull = pad_oe[0] && !pad_out[0];
  wire bus = line && !pull;
  fabric dut (.*, .rx_overflow(), .only_in(5'h1F), .only_out(), .pad_in({6'h3F, bus, bus}));
  always @(negedge clk)
    if (pad_oe[7:1] != 0 || (pad_oe[0] && pad_out[0])) $fatal(1, "the chip drives something other than a 0 on pin0");

  // ---- when the chip pulls ----
  integer npull = 0;
  realtime t_down, t_up;
  always @(posedge pull) begin t_down = $realtime; npull = npull + 1; end
  always @(negedge pull) t_up = $realtime;

  // ---- the host reads bytes as they come ----
  reg [7:0] heard[32];
  integer nheard = 0;
  always @(negedge clk) begin
    rx_pop = 0;
    if (!rx_empty[0] && rx_clear == 0) begin
      heard[nheard] = rx_data[7:0]; nheard = nheard + 1; rx_pop = 6'b000001;
    end
  end

  // ---- the sender ----
  realtime bit_ns = 1000, t_slot, j;
  reg sweep = 0;  // steady edges
  integer run = 0, nstuff = 0;
  reg last = 1;
  task raw(input b);  // edges up to 40 ns early or late; the next bit makes up for it
    begin
      j = sweep ? 0 : $urandom_range(40);
      #j line = b;
      #(bit_ns - j);
    end
  endtask
  task stuffed(input b);
    begin
      raw(b);
      run = b == last ? run + 1 : 1; last = b;
      if (run == 5) begin raw(!b); last = !b; run = 1; nstuff = nstuff + 1; end
    end
  endtask
  // One bit that the sender lets go of or another node pulls, looked at where receivers
  // look: 75% and 87.5% of the bit.
  reg at75, at87;
  task looked(input b);
    begin
      j = sweep ? 0 : $urandom_range(40);
      #j line = b;
      #(0.75 * bit_ns - j) at75 = bus;
      #(0.125 * bit_ns) at87 = bus;
      #(0.125 * bit_ns);
    end
  endtask

  localparam DATA = 0, REMOTE = 1, LONG = 2, DAMAGED = 3, NO_DELIMITER = 4;
  reg f[160], rest[160];
  reg [7:0] want[16];
  reg [28:0] ident;
  reg [3:0] dlc;
  reg [7:0] v;
  integer kind, len, nwant, i, k, r, n, cut, fd;
  integer frames = 0, acked = 0, broken = 0, glitches = 0, by_kind[5], by_size[9], others = 0, alone = 0, long_len = 0;
  realtime early = 1e9, late = -1e9, end_early = 1e9, end_late = -1e9;
  reg other;  // another node acknowledges too

  task put(input b);
    begin f[len] = b; len = len + 1; end
  endtask
  task build(input integer what, input integer size);
    begin
      kind = what; n = size; len = 0;
      ident = sweep || $urandom_range(3) == 0 ? 29'h0 : $urandom;
      dlc = n == 8 && $urandom_range(1) ? 4'(8 + $urandom_range(7)) : 4'(n);  // 9 to 15 also mean 8 bytes
      if (dlc > 8) long_len = long_len + 1;
      put(0);
      for (i = 10; i >= 0; i = i - 1) put(ident[18+i]);
      if (kind == LONG) begin
        put(1); put(1);                                    // SRR, IDE
        for (i = 17; i >= 0; i = i - 1) put(ident[i]);
        put(0); put(0); put(0);                            // RTR, r1, r0
      end else begin
        put(kind == REMOTE); put(0); put(0);               // RTR, IDE, r0
      end
      for (i = 3; i >= 0; i = i - 1) put(dlc[i]);
      if (kind == REMOTE) n = 0;
      for (i = 0; i < n; i = i + 1) begin
        v = r % 4 == 0 ? 8'h00 : r % 4 == 1 ? 8'hFF : $urandom;
        for (k = 7; k >= 0; k = k - 1) put(v[k]);
      end
      for (i = 0; i < 160; i = i + 1) rest[i] = i < len ? f[i] : 1'b0;
      for (i = 0; i < len; i = i + 1)
        if (rest[i]) for (k = 0; k < 16; k = k + 1) rest[i+k] = rest[i+k] ^ 1'(16'hC599 >> (15 - k));
      for (i = 0; i < 15; i = i + 1) f[len+i] = rest[len+i];
      len = len + 15;
      f[len] = 1;  // the CRC delimiter fills the last byte
      nwant = 5 + n;
      for (i = 0; i < nwant; i = i + 1)
        for (k = 0; k < 8; k = k + 1) want[i][7-k] = 8 * i + k < 5 ? 1'b0 : f[8*i+k-5];
      // One wrong bit anywhere after the start bit. The sender stuffs what it sends, so
      // only the CRC can tell.
      if (kind == DAMAGED) begin
        i = 1 + $urandom_range(len - 2);
        f[i] = !f[i];
      end
    end
  endtask
  task frame;
    begin
      run = 0; npull = 0;
      for (i = 0; i < len; i = i + 1) stuffed(f[i]);
      looked(kind != NO_DELIMITER);           // CRC delimiter
      if (kind != NO_DELIMITER && (!at75 || !at87)) $fatal(1, "frame %0d: the bus is low in the CRC delimiter", r);
      t_slot = $realtime;
      looked(!other);                         // acknowledge
      if (kind <= REMOTE && (at75 || at87)) $fatal(1, "frame %0d, kind %0d, %0d bytes: not acknowledged", r, kind, n);
      if (!other && kind >= LONG && (!at75 || !at87)) $fatal(1, "frame %0d, kind %0d: acknowledged", r, kind);
      looked(1);                              // its delimiter
      if (!at75 || !at87) $fatal(1, "frame %0d: the bus is low in the acknowledge delimiter", r);
      repeat (7) raw(1);                      // end of frame
      repeat (3) raw(1);                      // the least there is before the next frame
    end
  endtask
  task check;
    begin
      if (kind <= REMOTE) begin
        // Exactly one pull, one bit long. Where it may begin and end: after the latest point
        // anyone looks at the CRC delimiter (87.5% of that bit, so 125 ns before the edge) and
        // before the earliest anyone looks at the acknowledge bit (taken as 50%); the same
        // limits one bit later for its end. frame checks the three bits as a sender sees them.
        if (npull != 1) $fatal(1, "frame %0d: pulled %0d times", r, npull);
        if (t_down - t_slot < early) early = t_down - t_slot;
        if (t_down - t_slot > late) late = t_down - t_slot;
        if (t_up - t_slot - bit_ns < end_early) end_early = t_up - t_slot - bit_ns;
        if (t_up - t_slot - bit_ns > end_late) end_late = t_up - t_slot - bit_ns;
        if (t_down - t_slot < -125 || t_down - t_slot > 500) $fatal(1, "frame %0d: pull began %0.0f ns from the bit's edge", r, t_down - t_slot);
        if (t_up - t_slot - bit_ns < -125 || t_up - t_slot - bit_ns > 500) $fatal(1, "frame %0d: pull ended %0.0f ns from the bit's end", r, t_up - t_slot - bit_ns);
        if (nheard != nwant) $fatal(1, "frame %0d, %0d data bytes: %0d bytes came, want %0d", r, n, nheard, nwant);
        heard[0] = heard[0] & 8'h07;            // the top 5 bits are leftovers
        for (i = 0; i < nwant; i = i + 1)
          if (heard[i] !== want[i]) $fatal(1, "frame %0d, %0d data bytes: byte %0d is %h, want %h", r, n, i, heard[i], want[i]);
        acked = acked + 1; by_size[n] = by_size[n] + 1;
        if (other) others = others + 1; else alone = alone + 1;
      end else begin
        if (npull != 0) $fatal(1, "frame %0d, kind %0d: the chip pulled the bus", r, kind);
        rx_clear = 6'b000001; @(negedge clk) rx_clear = 0;  // what a host does with nonsense
      end
      nheard = 0; frames = frames + 1; by_kind[kind] = by_kind[kind] + 1;
    end
  endtask

  reg [18:0] word;
  reg [1023:0] path;
  initial begin
    for (i = 0; i < 5; i = i + 1) by_kind[i] = 0;
    for (i = 0; i < 9; i = i + 1) by_size[i] = 0;
    repeat (4) @(negedge clk);
    rst_n = 1;
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open config");
    r = 2; other = 1; build(DAMAGED, 8);  // whatever the chip makes of half a frame, it must not pull
    fork
      frame;  // already under way while the chip is being set up
      begin
        #20000;
        @(negedge clk);
        while ($fscanf(fd, "%h\n", word) == 1) begin
          {cfg_addr, cfg_data} = word; cfg_we = 1;
          @(negedge clk);
        end
        cfg_we = 0;
      end
    join
    if (npull != 0) $fatal(1, "pulled the bus in a frame that began before setup");
    if (nheard != 0) $fatal(1, "stored part of a frame that began before setup");

    for (r = 0; r < 600; r = r + 1) begin
      sweep = r < 130;
      bit_ns = sweep ? 1000.0 : 988.0 + $urandom_range(240) / 10.0;
      other = $urandom_range(2) == 0;
      // The first 130 frames, with steady edges, begin half a clock later each time measured
      // against the chip's bit timer, and have four 0s after the start bit: once the timer
      // ticked in the very clock the start bit arrived, and the 0s then counted as six equal bits.
      case (sweep ? 9 * (r % 2) : $urandom_range(9))
        0, 1: build(REMOTE, $urandom_range(8));
        2: build(LONG, $urandom_range(8));
        3: build(DAMAGED, $urandom_range(8));
        4: build(NO_DELIMITER, $urandom_range(8));  // a whole frame, then a 0 where the delimiter belongs
        default: build(DATA, $urandom_range(8));
      endcase
      frame;
      check;
      if (sweep) #(r * CLK / 2);
      else case ($urandom_range(9))
        0: #($urandom_range(20000));          // a quiet bus
        1: begin                              // a glitch too short to be a start bit
          npull = 0;
          line = 0; #($urandom_range(500)); line = 1; #12000;
          if (nheard != 0 || npull != 0) $fatal(1, "a glitch was stored or answered");
          glitches = glitches + 1;
        end
        2: begin                              // a frame broken off by an error flag
          build(DATA, $urandom_range(8)); run = 0; npull = 0;
          cut = 1 + $urandom_range(len - 2);
          for (i = 0; i < cut && i < len; i = i + 1) stuffed(f[i]);
          repeat (6 + $urandom_range(6)) raw(0);
          repeat (11) raw(1);
          if (npull != 0) $fatal(1, "pulled the bus in a frame broken off after %0d bits", cut);
          rx_clear = 6'b000001; @(negedge clk) rx_clear = 0;
          nheard = 0; broken = broken + 1;
        end
        3, 4, 5: #($urandom_range(1000));     // any part of a bit later: the chip's bit timer is anywhere
        default: ;                            // the next frame at once
      endcase
    end
    for (i = 0; i < 5; i = i + 1) if (by_kind[i] == 0) $fatal(1, "weak test: kind %0d never sent", i);
    for (i = 0; i < 9; i = i + 1) if (by_size[i] == 0) $fatal(1, "weak test: no acknowledged frame of %0d bytes", i);
    if (broken == 0 || glitches == 0 || others == 0 || alone == 0 || long_len == 0) $fatal(1, "weak test: a case was never tried");
    $display("can ack: PASS (%0d frames: %0d acknowledged, %0d of them alone; not acknowledged: %0d with a wrong bit, %0d with no CRC delimiter, %0d with a 29-bit identifier, %0d broken off, %0d glitches)",
             frames, acked, alone, by_kind[DAMAGED], by_kind[NO_DELIMITER], by_kind[LONG], broken, glitches);
    $display("          the pull begins %0.0f to %0.0f ns after the bit's edge and ends %0.0f to %0.0f ns after its end", early, late, end_early, end_late);
    $finish;
  end
endmodule
