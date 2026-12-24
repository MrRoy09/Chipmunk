// The CAN sender that waits and gives way, wired by test/can_arb_config.py, on a bus with
// other traffic built here. The chip's pin0 and this bench pull one wire low; pin1 hears it.
//
// Every round the chip gets one frame and go while the bus is busy. Then one of:
//   free    nobody else wants the bus: the frame must begin 11 bits after the bus went
//           high, not before, and come out bit for bit
//   twice   more traffic begins before the 11 bits are over: the chip must wait again
//   flag    the bus goes low again and comes back up just when 11 bits from the first
//           rising edge are over, as after an error flag: that is no free bus
//   quiet   no traffic at all: the frame begins within 11 bits of go
//   rival   another sender begins its own frame within a quarter bit of the chip. The
//           two identifiers differ in one bit. If the chip has the 0 there it wins and its
//           whole frame must come out. If not it must let go at once, leave one byte in
//           RX FIFO 0, and send the frame when the host queues it again. A rival early
//           enough to be heard in time makes the chip wait instead; both are right.
// The rival's clock is up to 1.2% off and its edges move by up to 20 ns. There is no
// transceiver here: the chip hears the bus with no delay.
`default_nettype none
`timescale 1ns / 1ps

module can_arb_tb;
  localparam realtime CLK = 16.667;
  localparam int BIT = 60;
  localparam int FREE = 11 * BIT - 10;  // as in the settings
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg cfg_we = 0, line = 1;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0, tx_data = 0;
  reg [5:0] go = 0, tx_push = 0, rx_pop = 0;
  wire [5:0] tx_clear = 0, rx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  wire pull = pad_oe[0] && !pad_out[0];
  wire bus = line && !pull;
  fabric dut (.*, .rx_overflow(), .only_in(5'h1F), .only_out(), .pad_in({6'h3F, bus, 1'b1}));

  integer r = 0;
  reg forbid = 1;  // the chip has no business on the bus now
  realtime bit_ns = 1000, t_free, jit, off;
  integer kind;
  always @(posedge pull) if (forbid)
    $fatal(1, "round %0d, kind %0d: the chip pulled the bus when it had to keep off, %0.0f ns after the bus went high", r, kind, $realtime - t_free);
  always @(negedge clk) if (pad_oe[7:1] != 0) $fatal(1, "the chip drives another pin");

  // ---- the host: takes bytes out of RX FIFO 0, feeds TX FIFO 0 ----
  integer nrx = 0, total = 0, pushed = 0;
  reg [7:0] txq[16];
  always @(negedge clk) begin
    rx_pop = 0; tx_push = 0;
    if (!rx_empty[0]) begin nrx = nrx + 1; rx_pop = 6'b000001; end
    if (pushed < total && !tx_full[0]) begin tx_data = txq[pushed]; tx_push = 6'b000001; pushed = pushed + 1; end
  end
  task set(input [10:0] a, input [7:0] b);
    begin cfg_addr = a; cfg_data = b; cfg_we = 1; @(negedge clk) cfg_we = 0; end
  endtask

  // ---- frames: f[0:len-1], then the CRC by long division, then stuffed into s[0:slen-1] ----
  reg f[160], rest[160], s[200], want[200], mine[200];
  integer len, slen, m, m2, d, i, j, k, run;
  reg last;
  reg [7:0] v;
  reg [18:0] head;
  task build(input [10:0] id, input integer n);
    begin
      head = {1'b0, id, 3'b000, 4'(n)};
      for (i = 0; i < 19; i = i + 1) f[i] = head[18-i];
      len = 19 + 8 * n;
      for (i = 0; i < n; i = i + 1) begin
        v = r % 4 == 0 ? 8'h00 : r % 4 == 1 ? 8'hFF : $urandom;
        for (j = 0; j < 8; j = j + 1) f[19+8*i+j] = v[7-j];
      end
      for (i = 0; i < 160; i = i + 1) rest[i] = i < len ? f[i] : 1'b0;
      for (i = 0; i < len; i = i + 1)
        if (rest[i]) for (k = 0; k < 16; k = k + 1) rest[i+k] = rest[i+k] ^ 1'(16'hC599 >> (15 - k));
      for (i = 0; i < 15; i = i + 1) f[len+i] = rest[len+i];
      slen = 0; run = 0; last = 1'bx;
      for (i = 0; i < len + 15; i = i + 1) begin
        run = f[i] === last ? run + 1 : 1; last = f[i];
        s[slen] = last; slen = slen + 1;
        if (run == 5) begin last = !last; run = 1; s[slen] = last; slen = slen + 1; end
      end
    end
  endtask
  task queue;  // what a host does for the frame in f: its length (CNT 2), its bytes, go
    begin
      @(negedge clk);  // or the first write is over before a clock edge sees it
      set(11'h010, 8'(len - 1)); set(11'h011, 0); set(11'h012, 8'(len - 15)); set(11'h013, 0);
      for (int b = 0; b < (len + 7) / 8; b = b + 1)
        for (int q = 0; q < 8; q = q + 1) txq[b][7-q] = 8 * b + q < len ? f[8*b+q] : 1'b1;
      pushed = 0; total = (len + 7) / 8;
      repeat (6) @(negedge clk);
      go = 6'b000001;
      @(negedge clk) go = 0;
    end
  endtask

  // ---- the others on the bus ----
  integer ones;
  task blocker;  // somebody's traffic: begins low, is never high for 11 bits, ends with a rising edge
    begin
      ones = 5;  // so that the first bit is low
      for (int b = 12 + $urandom_range(28); b > 0; b = b - 1) begin
        line = b > 1 && ones < 5 && $urandom_range(1);
        ones = line ? ones + 1 : 0;
        #(bit_ns);
      end
      line = 1; t_free = $realtime;
    end
  endtask
  reg started, rival_won;
  task rival;  // the frame in mine; gives way where it sends a 1 and the chip a 0
    begin
      rival_won = 1;
      for (int b = 0; b < m2 && rival_won; b = b + 1)
        if (b == d && started && !want[d]) rival_won = 0;
        else begin
          jit = $urandom_range(20);
          #(jit) line = mine[b];
          #(bit_ns - jit);
        end
      line = 1;
      if (rival_won) begin
        #(bit_ns) line = 0;  // a third node acknowledges
        #(bit_ns) line = 1; t_free = $realtime;
      end
    end
  endtask

  // ---- the chip's frame on the wire: its first `upto` places ----
  task chip_frame(input integer upto, input realtime limit);
    begin
      started = 0;
      while (!pull && $realtime < limit) @(negedge clk);
      if (pull) begin
        started = 1;
        repeat (BIT / 2) @(negedge clk);
        for (int b = 0; b < upto; b = b + 1) begin
          if (pull === want[b]) $fatal(1, "round %0d: the chip sends %b in place %0d of %0d", r, !pull, b, m);
          if (upto == m && bus !== want[b]) $fatal(1, "round %0d: the bus is %b in place %0d of %0d", r, bus, b, m);
          repeat (BIT) @(negedge clk);
        end
        if (pull) $fatal(1, "round %0d: the chip still pulls after place %0d of %0d", r, upto, m);
      end
      forbid = 1;
    end
  endtask
  integer sent = 0, won = 0, gave = 0, deferred = 0, waited = 0, acked = 0, flags = 0;
  task whole_frame;  // must begin 11 bits after t_free
    begin
      #10700 forbid = 0;
      chip_frame(m, t_free + 11300.0);
      if (!started) $fatal(1, "round %0d: the bus was free for 11.3 bits and the chip did not start", r);
      ended;
    end
  endtask
  task ended;  // in the middle of the CRC delimiter
    begin
      sent = sent + 1;
      repeat (BIT / 2) @(negedge clk);
      if ($urandom_range(1)) begin line = 0; repeat (BIT) @(negedge clk); line = 1; acked = acked + 1; end
    end
  endtask
  task after_traffic(input again);
    begin
      fork
        blocker;
        queue;
      join
      if (again) begin
        #(1000 + $urandom_range(9700));
        blocker;
        waited = waited + 1;
      end
      whole_frame;
    end
  endtask

  reg [18:0] word;
  reg [1023:0] path;
  reg [10:0] id_c, id_t;
  integer fd;
  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open config");
    while ($fscanf(fd, "%h\n", word) == 1) set(word[18:8], word[7:0]);
    repeat (500) @(negedge clk);

    for (r = 0; r < 300; r = r + 1) begin
      bit_ns = 988.0 + $urandom_range(240) / 10.0;
      id_c = r == 1 ? 11'h000 : r == 2 ? 11'h7FF : $urandom;
      id_t = id_c ^ (11'd1 << $urandom_range(10));
      build(id_t, $urandom_range(8));
      for (i = 0; i < slen; i = i + 1) mine[i] = s[i];
      m2 = slen;
      build(id_c, r == 2 ? 8 : $urandom_range(8));
      for (i = 0; i < slen; i = i + 1) want[i] = s[i];
      m = slen;
      d = 0;
      while (want[d] === mine[d]) d = d + 1;
      kind = r == 0 ? 4 : $urandom_range(6);
      case (kind)
        4: begin  // no traffic: within 11 bits of go
          queue;
          forbid = 0;
          chip_frame(m, $realtime + 11300.0);
          if (!started) $fatal(1, "the chip did not start on a quiet bus");
          ended;
        end
        0: after_traffic(0);
        1: after_traffic(1);
        5: begin  // the second rising edge comes within 4 clocks of where the first one's 11 bits end
          fork
            blocker;
            queue;
          join
          #(5 * bit_ns) line = 0;
          #((FREE + 3) * CLK + (r % 16 - 8) * CLK / 2 - 5 * bit_ns) line = 1;
          t_free = $realtime;
          flags = flags + 1;
          whole_frame;
        end
        default: begin
          fork
            blocker;
            queue;
          join
          off = $urandom_range(270);
          off = off - 170.0;
          started = 0;
          fork
            begin
              #(11 * bit_ns + off);
              rival;
            end
            begin
              #10700 forbid = 0;
              chip_frame(want[d] ? d : m, t_free + 11300.0);
              if (started && !want[d]) ended;
            end
          join
          if (!started) begin  // it heard the rival in time and waited: no giving way, nothing to tell the host
            if (!rival_won) $fatal(1, "bench: the rival gave way to nobody");
            deferred = deferred + 1;
            whole_frame;
          end else if (!want[d]) begin
            if (rival_won) $fatal(1, "bench: the rival did not give way");
            won = won + 1;
          end else begin
            while (!tx_empty[0]) @(negedge clk);
            repeat (45 * BIT) @(negedge clk);
            if (nrx != 1) $fatal(1, "round %0d: gave way and left %0d bytes in RX FIFO 0, want 1", r, nrx);
            nrx = 0; gave = gave + 1;
            after_traffic(0);  // the host queues it again
          end
        end
      endcase
      repeat (3 * BIT) @(negedge clk);
      #($urandom_range(20000));
      if (!tx_empty[0]) $fatal(1, "round %0d left bytes behind", r);
      if (nrx != 0) $fatal(1, "round %0d: %0d bytes in RX FIFO 0 and the chip did not give way", r, nrx);
    end
    if (won == 0 || gave == 0 || deferred == 0 || waited == 0 || acked == 0 || flags < 16)
      $fatal(1, "weak test: a case was never tried (%0d %0d %0d %0d %0d)", won, gave, deferred, waited, flags);
    $display("can arb: PASS (%0d rounds, %0d frames sent; against a rival: won %0d, gave way and sent again %0d, heard it in time and waited %0d; waited twice %0d, after a flag %0d)",
             r, sent, won, gave, deferred, waited, flags);
    $finish;
  end
endmodule
