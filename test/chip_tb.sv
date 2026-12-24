// The three-block chip through its pins: host commands, pages, run bits, pads, every CROSS wire,
// every FIFO link, the CRC and every FSM table.
`default_nettype none
`timescale 1ns / 1ps

module chip_tb;
  reg clk = 0, rst_n = 0, cs_n = 1, sck = 0, mosi = 0;
  reg [4:0] ins = 0;
  reg [7:0] pads = 0;
  wire [7:0] uo, pad_out, pad_oe;
  wire [6:0] outs = uo[7:1];
  always #8.333 clk = ~clk;
  tt_um_mrroy09_chipmunk chip (.ui_in({ins, mosi, sck, cs_n}), .uo_out(uo), .uio_in(pads), .uio_out(pad_out),
                               .uio_oe(pad_oe), .ena(1'b1), .clk, .rst_n);

  localparam SET = 0, PUSH = 1, READ = 2, GO = 3, CLEAR_TX = 4, CLEAR_RX = 5, STATUS = 6;
  localparam GLUE = 2, GO0 = 20, LEVEL = 34, FSM = 40, CRC = 54, CROSS = 58;  // select numbers

  reg [7:0] back;
  integer k;
  task spi(input [7:0] v);
    for (k = 7; k >= 0; k = k - 1) begin
      mosi = v[k]; #100 sck = 1; back[k] = uo[0]; #100 sck = 0;
    end
  endtask
  task start(input integer op, input integer arg);
    begin cs_n = 0; #100 spi({op[2:0], arg[4:0]}); end
  endtask
  task stop;
    begin #100 cs_n = 1; #200; end
  endtask
  task set(input integer a, input integer v);
    begin start(SET, a >> 8); spi(a[7:0]); spi(v[7:0]); stop; end
  endtask
  task mask(input integer op, input integer m);
    begin start(op, 0); spi(m[7:0]); stop; end
  endtask
  task put(input integer lane, input [7:0] v);
    begin start(PUSH, lane); spi(v); stop; end
  endtask
  task get(input integer lane, output [7:0] v);
    begin start(READ, lane); spi(0); v = back; stop; end
  endtask
  reg [31:0] flags;  // TX empty, TX full, RX full, RX overflowed
  task status;
    begin
      start(STATUS, 0);
      spi(0); flags[31:24] = back; spi(0); flags[23:16] = back; spi(0); flags[15:8] = back; spi(0); flags[7:0] = back;
      stop;
    end
  endtask
  task reset;
    begin rst_n = 0; #200 rst_n = 1; #200; end
  endtask
  // GLUE g of block b: input 0 passed on, or a constant 1. Every signal here is heard by input
  // `place`; the select is its rank among the signals that input is offered.
  function integer rank(input integer place, input integer sig);
    integer i;
    begin
      rank = 0;
      for (i = 0; i < sig; i = i + 1) if (place == i % 4 || place == (i + 1 + (i / 4) % 3) % 4) rank = rank + 1;
    end
  endfunction
  task pass(input integer b, input integer g, input integer sig);
    reg [15:0] lut;
    integer v, place;
    begin
      place = sig % 4;
      for (v = 0; v < 16; v = v + 1) lut[v] = v[place];
      set(256 * b + 'h40 + 8 * g, lut[7:0]); set(256 * b + 'h41 + 8 * g, lut[15:8]);
      set(256 * b + 'h42 + 8 * g + place, rank(place, sig));
    end
  endtask
  task same(input integer got, input integer want, input [8*40-1:0] what);
    if (got !== want) $fatal(1, "%0s: got %0h, want %0h", what, got, want);
  endtask

  integer b, i, n, s, r, x, f, o;
  reg [7:0] v, sum;
  reg [15:0] word;
  reg [23:0] bits;
  initial begin
    // ---- host port: replies, FIFOs, status, overflow ----
    reset;
    status; same(back, 0, "overflow at reset"); same(flags, 32'h3F000000, "status at reset");
    for (i = 0; i < 6; i = i + 1) begin
      for (n = 0; n < 8; n = n + 1) put(i, 8'(16 * i + n));
      status; same(flags[23:16], (1 << (i + 1)) - 1, "TX full"); same(flags[31:24], 63 & ~((1 << (i + 1)) - 1), "TX empty");
    end
    mask(CLEAR_TX, 6'b101010); status; same(flags[31:16], 16'h2A15, "clear TX");
    mask(CLEAR_TX, 6'b010101);
    // Each lane: go loads the SHR, and a GLUE that hears go a clock later stores it.
    for (i = 0; i < 6; i = i + 1) begin
      b = i / 2; s = i % 2;
      pass(b, s, GO0 + s);
      set(256 * b + 'h31 + 8 * s, GO0 + s);
      set(256 * b + 'h34 + 8 * s, GLUE + s);
      put(i, 8'hA0 + 8'(i));
    end
    mask(GO, 63);
    status; same(flags[31:24], 0, "go moved a stopped block");
    set('h300, 7);
    mask(GO, 6'b110101);
    status; same(back, 0, "status"); same(flags[31:24], 6'b110101, "go");
    mask(GO, 6'b001010);
    start(STATUS, 0); same(back, 8'h3F, "bytes waiting"); stop;
    for (i = 0; i < 6; i = i + 1) begin get(i, v); same(v, 8'hA0 + i, "read"); get(i, v); same(v, 0, "read an empty FIFO"); end
    for (n = 0; n < 9; n = n + 1) mask(GO, 6'b010000);
    start(STATUS, 0); same(back, 8'h90, "overflow in the reply"); stop;
    status; same(flags[15:0], 16'h1010, "overflow in the status");
    mask(CLEAR_RX, 6'b010000); status; same(flags, 32'h3F000000, "clear RX");

    // A byte that arrives while the host reads the empty FIFO must still be there afterwards.
    pass(0, 2, LEVEL - 12 + 4); set('h34, GLUE + 2);  // SHR 0 stores on a rising edge of IN 0
    start(READ, 0);
    fork
      begin spi(0); same(back, 0, "read an empty FIFO"); end
      begin #700 ins = 1; #100 ins = 0; end
    join
    spi(0); same(back, 8'hA0, "a byte that came during a read"); stop;
    set('h34, GLUE);

    // ---- every link, with the lanes set up as above ----
    for (r = 0; r < 6; r = r + 1)
      for (s = 0; s < 6; s = s + 1) if (r != s) begin
        set(256 * (s / 2) + 'h30 + 8 * (s % 2), 4 | r << 4);
        put(s, 8'hEE);                      // not heard while the link is set
        v = 8'(16 * r + s + 1);
        put(r, v); mask(GO, 1 << r);
        #200 status; same(flags[31:24], 63 & ~(1 << s), "link");
        mask(GO, 1 << s);
        start(STATUS, 0); same(back, 1 << s, "link left a byte behind"); stop;
        get(s, sum); same(sum, v, "linked byte");
        set(256 * (s / 2) + 'h30 + 8 * (s % 2), 0);
      end

    // ---- pads: each PIN, OUT and IN alone ----
    reset;
    same(pad_oe, 0, "PINs at reset"); same(outs, 0, "OUTs at reset");
    set('h300, 7);
    for (i = 0; i < 8; i = i + 1) begin
      n = 256 * (i / 3) + 'hB0 + 4 * (i % 3);
      set(n + 1, 1); set(n + 2, 1);
      same({pad_oe, pad_out & pad_oe}, 16'h0101 << i, "PIN");
      set(n + 2, 0); set(n + 1, 0);
    end
    for (i = 0; i < 7; i = i + 1) begin
      b = i < 3 ? 0 : (i - 1) / 2; o = i - (b == 0 ? 0 : 2 * b + 1);
      set(256 * b + 'hC0 + o, 1); same(outs, 1 << i, "OUT"); set(256 * b + 'hC0 + o, 0);
    end
    for (b = 0; b < 3; b = b + 1) begin    // everything the block can hear, on its first OUT
      for (i = 0; i < 6; i = i + 1) begin
        pass(b, 0, LEVEL + i);
        set(256 * b + 'hC0, GLUE);
        for (n = 0; n < 13; n = n + 1) begin
          {ins, pads} = 13'd1 << n;
          #200 o = i < 4 ? 3 * b + i : 8 + 2 * b + i - 4;  // which pad it should be
          x = i < 4 ? i < (b < 2 ? 3 : 2) : i - 4 < (b < 2 ? 2 : 1);
          same(outs[b == 0 ? 0 : 2 * b + 1], x && n == o, "PIN or IN heard");
        end
      end
      {ins, pads} = 0;
      set(256 * b + 'hC0, 0);
    end

    // ---- run: one block at a time ----
    for (b = 0; b < 3; b = b + 1) set(256 * b + 'hC0, 1);
    for (i = 0; i < 8; i = i + 1) begin
      set('h300, i); same(outs, i[0] | i[1] << 3 | i[2] << 5, "run");
    end

    // ---- CROSS: block b's wire x carries its IN 0, heard by both others and nobody else ----
    reset; set('h300, 7);
    for (b = 0; b < 3; b = b + 1) for (x = 0; x < 3; x = x + 1) begin
      pass(b, 11, LEVEL + 4); set(256 * b + 'hC8 + x, GLUE + 11);
      for (r = 0; r < 3; r = r + 1) begin
        set(256 * r + 'hC0, GLUE);
        for (n = 0; n < 6; n = n + 1) begin
          pass(r, 0, CROSS + n);
          ins = 5'd1 << 2 * b; #300;
          // place n is wire n % 3 of the lower (n < 3) or the higher of the other two blocks
          i = n < 3 ? (r == 0 ? 1 : 0) : (r == 2 ? 1 : 2);
          same(outs[r == 0 ? 0 : 2 * r + 1], i == b && n % 3 == x, "CROSS");
          ins = 0; #300;
          same(outs, 0, "CROSS did not go low");
        end
        set(256 * r + 'hC0, 0);
      end
      set(256 * b + 'hC8 + x, 0);
    end

    // ---- CRC-8 (07) over 24 bits from pin 0, then heard by all three blocks ----
    reset;
    set('h308, 0); set('h309, 8'h07);
    set('h30B, GO0); pass(0, 0, GO0 + 1); set('h30C, GLUE); set('h30E, LEVEL);
    // send comes from FSM 0, output 0, see below
    set('h30D, FSM);
    set('hA3, LEVEL + 1);                   // FSM 0 input 3; signal 35 (3 mod 8) reaches 3, 4 and 6
    // row 0: wait for pin 1, out 0; row 1: stay, out 1
    start(SET, 4); spi(0); word = {3'd3, 3'd3, 6'd1, 4'd0}; spi(word[15:8]); spi(word[7:0]);
    word = {3'd7, 3'd7, 6'd1, 4'd1}; spi(word[15:8]); spi(word[7:0]); stop;
    for (b = 0; b < 3; b = b + 1) begin set(256 * b + 'hC0, CRC); pass(b, 3, CRC + 1); set(256 * b + 'hC1, GLUE + 3); end
    set('h300, 7);
    mask(GO, 1);
    bits = 24'h31C5F2; sum = 0;
    for (i = 23; i >= 0; i = i - 1) begin
      pads[0] = bits[i]; #200 mask(GO, 2);
      sum = {sum[6:0], 1'b0} ^ ((sum[7] ^ bits[i]) ? 8'h07 : 8'h00);
    end
    pads[0] = 0; pads[1] = 1; #300;
    for (i = 7; i >= 0; i = i - 1) begin
      same({outs[5], outs[3], outs[0]}, {3{sum[i]}}, "CRC bit"); mask(GO, 2); #100;
    end
    same({outs[6], outs[4], outs[1]}, 7, "CRC zero");

    // ---- FSM tables: five different ones in one long message per table, 64 rows each ----
    reset;
    pads = 0;
    for (f = 0; f < 5; f = f + 1) begin
      n = 'h400 + 'h80 * f;
      start(SET, n >> 8); spi(n[7:0]);
      for (i = 0; i < 64; i = i + 1) begin   // walk through all rows: wait on the constant 1
        word = {3'd1, 3'd1, 6'(i + 1), 4'(i * 7 + f * 3)};
        spi(word[15:8]); spi(word[7:0]);
      end
      stop;
      set(256 * (f / 2) + 'hA1 + 8 * (f % 2), 1);
    end
`ifndef GL_TEST  // looks inside the fabric, which a laid-out netlist does not have
    start(SET, 3); spi(0);
    fork
      spi(7);
      begin                                  // row 0 shows one clock after run
        wait (chip.fabric.run === 3'd7);
        @(negedge clk) same(chip.fabric.g_block[0].u.s[47:40], 0, "FSM output before row 0");
        for (i = 0; i < 130; i = i + 1) begin
          @(negedge clk);
          same(chip.fabric.g_block[0].u.s[47:40], {4'(i % 64 * 7 + 3), 4'(i % 64 * 7)}, "FSM 0, 1");
          same(chip.fabric.g_block[1].u.s[47:40], {4'(i % 64 * 7 + 9), 4'(i % 64 * 7 + 6)}, "FSM 2, 3");
          same(chip.fabric.g_block[2].u.s[47:40], {4'd0, 4'(i % 64 * 7 + 12)}, "FSM 4");
        end
      end
    join
`endif
    $display("chip: PASS (host commands, run, 20 pads, 9 CROSS wires, 30 links, CRC, 5 FSM tables)");
    $finish;
  end
endmodule
