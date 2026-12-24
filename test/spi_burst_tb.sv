// SPI controller with FIFOs: 1 to 8 bytes in one transfer, CS low throughout.
//
// When a byte is done, the TX FIFO decides: another byte waiting means carry
// on, empty means raise CS. The sensor needs MOSI steady 5 ns before SCK rises
// and takes 20 ns to change MISO.
//
// Known limit: 15 MHz fails here. The next byte is loaded one clock after the
// last bit, so its first bit reaches MOSI just as SCK rises.
`default_nettype none
`timescale 1ns / 1ps

module spi_burst_tb;
  localparam realtime CLK = 16.667;

  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg [15:0] half = 29;
  reg drive = 0;

  // ---- host side ----
  reg go = 0, h_push = 0, h_pop = 0;
  reg [7:0] h_byte = 0;
  wire [7:0] h_read;
  wire rx_empty;

  // ---- the controller ----
  wire tick, done, sck_i, shift, busy, cs_i, load, save, mosi_i, miso_i, empty;
  wire [7:0] tx_data, rx_data;
  wire cs_o, sck_o, mosi_o, cs_e, sck_e, mosi_e;

  cnt  a (.clk, .rst_n, .period(half), .start_value(16'd0), .start(go), .en(busy), .tick);
  cnt  b (.clk, .rst_n, .period(16'd7), .start_value(16'd0), .start(go), .en(shift), .tick(done));
  glue g_sck   (.clk, .rst_n, .lut(16'h0006), .in({2'b0, tick, sck_i}), .y(sck_i));         // flip on tick
  glue g_shift (.clk, .rst_n, .lut(16'h0008), .in({2'b0, sck_i, tick}), .y(shift));         // tick & SCK
  glue g_busy  (.clk, .rst_n, .lut(16'h0EEE), .in({empty, done, go, busy}), .y(busy));      // (busy|go)&!(done&empty)
  glue g_cs    (.clk, .rst_n, .lut(16'hF111), .in({empty, done, go, busy}), .y(cs_i));      // the opposite
  glue g_load  (.clk, .rst_n, .lut(16'h00F2), .in({1'b0, go, empty, done}), .y(load));      // go|(done&!empty)
  glue g_save  (.clk, .rst_n, .lut(16'h0002), .in({3'b0, done}), .y(save));                 // done, 1 clock later
  shr  s (.clk, .rst_n, .empty(1'b0), .lsb_first(1'b0), .start_bit(1'b0), .load, .shift, .din(miso_i),
          .data_in(tx_data), .dout(mosi_i), .data_out(rx_data));
  fifo tx (.clk, .rst_n, .clear(1'b0), .push(h_push), .data_in(h_byte), .pop(load), .data_out(tx_data), .empty, .full());
  fifo rx (.clk, .rst_n, .clear(1'b0), .push(save), .data_in(rx_data), .pop(h_pop), .data_out(h_read), .empty(rx_empty), .full());

  tri1 cs;
  tri0 sck;
  tri0 mosi;
  assign cs   = cs_e ? cs_o : 1'bz;
  assign sck  = sck_e ? sck_o : 1'bz;
  assign mosi = mosi_e ? mosi_o : 1'bz;
  reg miso = 1'bx;
  pin p_cs   (.clk, .rst_n, .open_drain(1'b0), .out(cs_i), .oe(drive), .level(), .rise(), .fall(),
              .pad_in(cs), .pad_out(cs_o), .pad_oe(cs_e));
  pin p_sck  (.clk, .rst_n, .open_drain(1'b0), .out(sck_i), .oe(drive), .level(), .rise(), .fall(),
              .pad_in(sck), .pad_out(sck_o), .pad_oe(sck_e));
  pin p_mosi (.clk, .rst_n, .open_drain(1'b0), .out(mosi_i), .oe(drive), .level(), .rise(), .fall(),
              .pad_in(mosi), .pad_out(mosi_o), .pad_oe(mosi_e));
  pin p_miso (.clk, .rst_n, .open_drain(1'b0), .out(1'b0), .oe(1'b0), .level(miso_i), .rise(), .fall(),
              .pad_in(miso), .pad_out(), .pad_oe());

  // ---- the sensor: bit streams, b7 of byte 0 first ----
  reg [63:0] send = 0, reply = 0, heard = 0;
  integer nbits = 0, transfers = 0;
  realtime mosi_moved = 0;
  always @(mosi) mosi_moved = $realtime;
  always @(negedge cs) begin
    nbits = 0; heard = 0; miso = 1'bx;
    #20 miso = reply[63];
  end
  always @(posedge sck) if (cs === 1'b0) begin
    #0.1;  // let a MOSI change at this very instant count as too late
    if ($realtime - mosi_moved < 5) $fatal(1, "half=%0d: MOSI not steady at bit %0d", half, nbits);
    heard[63-nbits] = mosi;
    nbits = nbits + 1;
  end
  always @(negedge sck) if (cs === 1'b0) begin
    miso = 1'bx;
    #20 miso = nbits < 64 ? reply[63-nbits] : 1'b0;
  end
  always @(posedge cs) if (rst_n) begin
    if (sck !== 1'b0) $fatal(1, "SCK not low when CS rises");
    transfers = transfers + 1;
  end

  integer k, r, n, j, want = 0;
  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    repeat (4) @(negedge clk);
    drive = 1;
    repeat (20) @(negedge clk);
    for (k = 0; k < 3; k = k + 1) begin
      half = k == 0 ? 29 : k == 1 ? 4 : 2;  // 1, 6, 10 MHz
      for (r = 0; r < 160; r = r + 1) begin
        n = 1 + r % 8;
        send = {$urandom, $urandom};
        reply = {$urandom, $urandom};
        for (j = 0; j < n; j = j + 1) begin
          h_byte = send[63-8*j-:8]; h_push = 1;
          @(negedge clk);
        end
        h_push = 0; go = 1;
        @(negedge clk) go = 0;
        want = want + 1;
        repeat (16 * n * (half + 1) + 12) @(negedge clk);
        if (transfers != want) $fatal(1, "half=%0d n=%0d: CS rose %0d times, want %0d", half, n, transfers, want);
        if (nbits != 8 * n) $fatal(1, "half=%0d n=%0d: %0d clocks", half, n, nbits);
        for (j = 0; j < n; j = j + 1) begin
          if (heard[63-8*j-:8] !== send[63-8*j-:8])
            $fatal(1, "half=%0d byte %0d of %0d: sensor heard %h want %h", half, j, n, heard[63-8*j-:8], send[63-8*j-:8]);
          if (rx_empty || h_read !== reply[63-8*j-:8])
            $fatal(1, "half=%0d byte %0d of %0d: we read %h want %h", half, j, n, h_read, reply[63-8*j-:8]);
          h_pop = 1;
          @(negedge clk) h_pop = 0;
        end
        if (!rx_empty) $fatal(1, "extra byte received");
      end
    end
    $display("spi burst: PASS (%0d transfers of 1 to 8 bytes at 1, 6 and 10 MHz)", want);
    $finish;
  end
endmodule
