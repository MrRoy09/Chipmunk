// The link from RX FIFOs to TX FIFOs, for every pair, against a queue model:
// nothing lost, doubled or reordered, both FIFOs fill up behind a slow reader,
// and the other lanes are left alone.
`default_nettype none
`timescale 1ns / 1ps

module link_tb;
  reg clk = 0, rst_n = 0;
  always #5 clk = ~clk;

  reg cfg_we = 0;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0, tx_data = 0;
  reg [5:0] go = 0, tx_push = 0, tx_clear = 0, rx_pop = 0, rx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  fabric dut (.*, .rx_overflow(), .only_in(5'h1F), .only_out(), .pad_in(8'hFF));

  reg [18:0] word;
  reg [1023:0] path;
  reg [7:0] q[$], v;
  integer fd, s, d, o, i, n, held, moved = 0, was_full = 0;

  task set(input [10:0] a, input [7:0] b);
    begin cfg_addr = a; cfg_data = b; cfg_we = 1; @(negedge clk) cfg_we = 0; end
  endtask
  function [10:0] at(input integer s);  // SHR s's first register
    at = 11'h100 * (s / 2) + 11'h30 + 8 * (s % 2);
  endfunction
  task push(input [2:0] lane, input [7:0] b);
    begin tx_data = b; tx_push = 6'd1 << lane; @(negedge clk) tx_push = 0; end
  endtask
  task pulse(input [2:0] lane);
    begin go = 6'd1 << lane; @(negedge clk) go = 0; repeat (3) @(negedge clk); end
  endtask
  task take(input [2:0] lane, input [7:0] want);
    begin
      if (rx_empty[lane]) $fatal(1, "%0d to %0d: byte %h never came", s, d, want);
      if (rx_data[8*lane+:8] !== want) $fatal(1, "%0d to %0d: got %h, want %h", s, d, rx_data[8*lane+:8], want);
      rx_pop = 6'd1 << lane; @(negedge clk) rx_pop = 0;
    end
  endtask

  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open config");
    while ($fscanf(fd, "%h\n", word) == 1) set(word[18:8], word[7:0]);

    for (s = 0; s < 6; s = s + 1) for (d = 0; d < 6; d = d + 1) begin
      // Off: a byte in RX FIFO s stays there.
      push(s, 8'hA5); pulse(s);
      repeat (5) @(negedge clk);
      if (rx_empty[s] || tx_empty !== 6'h3F) $fatal(1, "%0d to %0d: moved without a link", s, d);
      // On: it moves by itself.
      q = {8'hA5};
      set(at(d), 8'h04 | s << 4);
      repeat (2) @(negedge clk);
      if (!rx_empty[s] || tx_empty[d]) $fatal(1, "%0d to %0d: did not move", s, d);
      if (s == d) begin  // the byte goes round and round
        repeat (3) begin
          pulse(s);
          if (!rx_empty[s] || tx_empty !== ~(6'd1 << s)) $fatal(1, "%0d to itself: lost the byte", s);
        end
        tx_clear = 6'd1 << s; @(negedge clk) tx_clear = 0;
      end else begin
        held = 1;  // bytes in RX FIFO s and TX FIFO d
        for (i = 0; i < 1500; i = i + 1) begin
          case ($urandom_range(i / 250 % 2 ? 4 : 9))  // mostly filling, then mostly draining
            0, 1: if (held > 0) begin  // read one at the far end
              pulse(d); take(d, q.pop_front()); held = held - 1; moved = moved + 1;
            end
            2: push(d, 8'hEE);  // the host may not push into a linked FIFO
            default: if (held < 16) begin
              v = $urandom; push(s, v); pulse(s); q.push_back(v); held = held + 1;
            end
          endcase
          repeat (2) @(negedge clk);
          if (tx_full[d] !== (held >= 8) || rx_full[s] !== (held == 16))
            $fatal(1, "%0d to %0d: %0d held, tx_full %b, rx_full %b", s, d, held, tx_full, rx_full);
          if (held == 16) was_full = was_full + 1;
          for (o = 0; o < 6; o = o + 1)
            if ((o != d && !tx_empty[o]) || (o != s && !rx_empty[o])) $fatal(1, "%0d to %0d: lane %0d disturbed", s, d, o);
        end
        while (held > 0) begin pulse(d); take(d, q.pop_front()); held = held - 1; end
      end
      set(at(d), 8'h00);
      if (tx_empty !== 6'h3F || rx_empty !== 6'h3F) $fatal(1, "%0d to %0d: bytes left over", s, d);
    end

    // Two links at once: 0 to 3 and 1 to 0, moving on the same clocks.
    for (i = 0; i < 6; i = i + 1) begin push(0, 8'h10 + i); push(1, 8'h20 + i); go = 6'b000011; @(negedge clk) go = 0; repeat (3) @(negedge clk); end
    set(at(3), 8'h04); set(at(0), 8'h14);
    repeat (10) @(negedge clk);
    if (tx_empty !== 6'b110110 || rx_empty !== 6'h3F) $fatal(1, "two links: tx_empty %b, rx_empty %b", tx_empty, rx_empty);
    for (i = 0; i < 6; i = i + 1) begin pulse(3); take(3, 8'h10 + i); end
    // TX 0 now feeds SHR 0, whose bytes go on through RX 0 to TX 3.
    for (i = 0; i < 6; i = i + 1) begin pulse(0); pulse(3); take(3, 8'h20 + i); end

    if (was_full == 0) $fatal(1, "never filled both FIFOs");
    $display("link: PASS (%0d bytes over 30 pairs, both FIFOs full %0d times)", moved, was_full);
    $finish;
  end
endmodule
