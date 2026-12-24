// The units wired by hand into an I2C controller that writes bytes.
//
// The FSM only says which step we are in. The sensor is a separate model that
// sees the two wires, and a checker enforces the fast-mode bus timing.
// Not covered: reading, repeated start, clock stretching, slow wire edges.
`default_nettype none
`timescale 1ns / 1ps

module i2c_units_tb;
  localparam realtime CLK = 16.667;
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg [15:0] half = 299;  // clocks per half SCL period, minus 1
  reg drive = 0;
  reg go = 0, h_push = 0, h_clear = 0;
  reg [7:0] h_byte = 0;

  // ---- the table ----  inputs: 0 go, 1 tick, 2 SCL falling, 3 byte done, 4 ok
  // out = {SCL running, SCL level, SDA from SHR, SDA level}
  // A row: wait for input w; then go to row y if input c is 1, else to the next row.
  function [15:0] row(input [2:0] w, input [2:0] c, input [5:0] y, input [3:0] o);
    row = {w, c, y, o};
  endfunction
  wire [7*16-1:0] rows = {
    row(1, 1, 0, 4'b0100),  // 6 Stop B:  SCL high, SDA low; Idle then lets SDA rise
    row(1, 1, 6, 4'b0000),  // 5 Stop A:  both low
    row(2, 4, 3, 4'b1001),  // 4 ACK:     let go of SDA; answered and more to send? Else Stop A
    row(3, 3, 4, 4'b1010),  // 3 Byte:    SDA from SHR
    row(1, 1, 3, 4'b0000),  // 2 Start B: both low
    row(1, 1, 2, 4'b0100),  // 1 Start A: SCL high, SDA low
    row(0, 0, 1, 4'b0101)   // 0 Idle:    let go of both
  };
  reg f_run = 0, f_load = 0;
  reg [5:0] f_addr = 0;

  // ---- the controller ----
  wire tick, done, scl_i, sda_i, falling, shift, ok, load, dout, sda_level, empty;
  wire [7:0] tx_data;
  wire [3:0] st;
  wire run = st[3], scl_lvl = st[2], data = st[1], sda_lvl = st[0];

  fsm_ram f (.clk, .rst_n, .run(f_run), .load(f_load), .load_addr(f_addr), .load_row(rows[16*f_addr+:16]),
             .in({3'b0, ok, done, falling, tick, go}), .out(st));
  cnt  a (.clk, .rst_n, .period(half), .start_value(16'd0), .start(go), .en(1'b1), .tick);
  cnt  b (.clk, .rst_n, .period(16'd7), .start_value(16'd0), .start(go), .en(shift), .tick(done));
  glue g_scl   (.clk, .rst_n, .lut(16'h66F0), .in({run, scl_lvl, tick, scl_i}), .y(scl_i));     // run ? scl^tick : level
  glue g_fall  (.clk, .rst_n, .lut(16'h0008), .in({2'b0, tick, scl_i}), .y(falling));           // tick & SCL
  glue g_shift (.clk, .rst_n, .lut(16'h0080), .in({1'b0, data, tick, scl_i}), .y(shift));       // the same, in Byte only
  glue g_ok    (.clk, .rst_n, .lut(16'h0001), .in({2'b0, sda_level, empty}), .y(ok));           // SDA low & FIFO not empty
  glue g_load  (.clk, .rst_n, .lut(16'h0008), .in({scl_lvl, data, ok, falling}), .y(load));     // after Start A, and after ACK
  glue g_sda   (.clk, .rst_n, .lut(16'h00AC), .in({1'b0, data, sda_lvl, dout}), .y(sda_i));     // data ? SHR : level
  shr  s (.clk, .rst_n, .empty(1'b0), .lsb_first(1'b0), .start_bit(1'b0), .load, .shift, .din(1'b1),
          .data_in(tx_data), .dout, .data_out());
  fifo tx (.clk, .rst_n, .clear(h_clear), .push(h_push), .data_in(h_byte), .pop(load), .data_out(tx_data), .empty, .full());

  tri1 scl, sda;
  wire scl_o, scl_e, sda_o, sda_e;
  reg pull = 0;  // the sensor pulling SDA low
  assign scl = scl_e ? scl_o : 1'bz;
  assign sda = sda_e ? sda_o : 1'bz;
  assign sda = pull ? 1'b0 : 1'bz;
  pin p_scl (.clk, .rst_n, .open_drain(1'b1), .out(scl_i), .oe(drive), .level(), .rise(), .fall(),
             .pad_in(scl), .pad_out(scl_o), .pad_oe(scl_e));
  pin p_sda (.clk, .rst_n, .open_drain(1'b1), .out(sda_i), .oe(drive), .level(sda_level), .rise(), .fall(),
             .pad_in(sda), .pad_out(sda_o), .pad_oe(sda_e));

  // ---- bus timing (fast mode, ns) ----
  realtime t_rise = 0, t_fall = 0, t_sda = 0, t_start = 0;
  integer starts = 0, stops = 0;
  always @(posedge scl) if (drive) begin
    if ($realtime - t_fall < 1300) $fatal(1, "SCL low too short");
    if ($realtime - t_sda < 100) $fatal(1, "SDA not steady before SCL rises");
    t_rise = $realtime;
  end
  always @(negedge scl) if (drive) begin
    if ($realtime - t_rise < 600) $fatal(1, "SCL high too short");
    if ($realtime - t_start < 600) $fatal(1, "start too short");
    t_fall = $realtime;
  end
  always @(sda) begin
    t_sda = $realtime;
    if (drive && scl === 1'b1) begin
      if ($realtime - t_rise < 600) $fatal(1, "start or stop too soon after SCL rises");
      if (sda === 1'b0) begin starts = starts + 1; t_start = $realtime; end
      else stops = stops + 1;
    end
  end

  // ---- the sensor ----
  reg [6:0] my_addr = 7'h48;
  integer accept = 99;  // data bytes it acknowledges
  reg [7:0] got[16];
  integer ngot = 0, nbit = 0, nbyte = 0;
  reg active = 0;
  reg [7:0] sr = 0;
  always @(negedge sda) if (drive && scl === 1'b1) begin active = 1; nbit = 0; nbyte = 0; ngot = 0; end
  always @(posedge sda) if (scl === 1'b1) active = 0;
  always @(posedge scl) if (active) begin
    if (nbit < 8) sr = {sr[6:0], sda};
    nbit = nbit + 1;
  end
  always @(negedge scl) if (active) begin
    if (nbit == 8) begin
      if (nbyte == 0 ? sr == {my_addr, 1'b0} : nbyte <= accept) #800 pull = 1;  // slow but legal answer
      if (nbyte > 0) begin got[ngot] = sr; ngot = ngot + 1; end
      nbyte = nbyte + 1;
    end else if (nbit == 9) begin
      #100 pull = 0;
      nbit = 0;
    end
  end

  // ---- the host ----
  reg [7:0] msg[8];
  integer want = 0;
  task send(input integer n, input integer bytes_on_wire);
    integer j;
    begin
      for (j = 0; j < n; j = j + 1) begin
        h_byte = msg[j]; h_push = 1;
        @(negedge clk);
      end
      h_push = 0; go = 1;
      @(negedge clk) go = 0;
      want = want + 1;
      repeat ((18 * bytes_on_wire + 8) * (half + 1)) @(negedge clk);
      if (starts != want || stops != want)
        $fatal(1, "n=%0d: %0d starts, %0d stops, want %0d", n, starts, stops, want);
      if (nbyte != bytes_on_wire) $fatal(1, "n=%0d: %0d bytes on the wire, want %0d", n, nbyte, bytes_on_wire);
      if (scl !== 1'b1 || sda !== 1'b1) $fatal(1, "bus not free afterwards");
    end
  endtask
  task drop_unsent;  // a refused transfer leaves bytes in the FIFO
    begin
      if (empty) $fatal(1, "expected unsent bytes");
      h_clear = 1;
      @(negedge clk) h_clear = 0;
      if (!empty) $fatal(1, "clear left bytes behind");
    end
  endtask

  integer k, r, n, j;
  initial begin
    repeat (2) @(negedge clk);
    rst_n = 1;
    f_load = 1;
    for (k = 0; k < 7; k = k + 1) begin f_addr = k[5:0]; @(negedge clk); end
    f_load = 0;
    f_run = 1;
    repeat (4) @(negedge clk);
    drive = 1;
    repeat (200) @(negedge clk);
    if (starts != 0) $fatal(1, "false start while idle");
    for (k = 0; k < 2; k = k + 1) begin
      half = k == 0 ? 299 : 78;  // 100 kHz, 380 kHz
      for (r = 0; r < 70; r = r + 1) begin
        n = 1 + r % 8;
        msg[0] = {my_addr, 1'b0};
        for (j = 1; j < n; j = j + 1) msg[j] = 8'($urandom);
        send(n, n);
        if (ngot != n - 1) $fatal(1, "sensor got %0d bytes, want %0d", ngot, n - 1);
        for (j = 1; j < n; j = j + 1)
          if (got[j-1] !== msg[j]) $fatal(1, "byte %0d: sensor got %h want %h", j, got[j-1], msg[j]);
      end
      // Nobody at this address: stop after one byte.
      msg[0] = 8'h22;
      send(4, 1);
      if (ngot != 0) $fatal(1, "wrong sensor took data");
      drop_unsent;
      // Sensor refuses its second data byte: stop there.
      msg[0] = {my_addr, 1'b0};
      accept = 1;
      send(6, 3);
      accept = 99;
      drop_unsent;
      // The next message must be clean.
      msg[1] = 8'h5A;
      send(2, 2);
      if (ngot != 1 || got[0] !== 8'h5A) $fatal(1, "message after clear: got %0d bytes, %h", ngot, got[0]);
    end
    $display("i2c from units: PASS (%0d writes at 100 and 380 kHz, no answer, refused byte)", want);
    $finish;
  end
endmodule
