// An I2C controller at 400 kHz and a computer at 115200 baud, both talking at once through
// test/i2c_uart_config.py.
`default_nettype none
`timescale 1ns / 1ps

module i2c_uart_tb;
  localparam realtime BIT = 8680.6;
  reg scl = 1, sda = 1, rx = 1;
  wire bus;
  wire [7:0] pads = {5'h1F, bus, scl, 1'b1};
  `define INS {rx, 4'hF}
  `include "bench.svh"
  `include "i2c_controller.svh"
  wire tx = pad_oe[3] ? pad_out[3] : 1'b1, waiting = dut.only_out[0];

  reg [7:0] down[$], up[$], heard, v;  // on their way to the UART, and from it
  integer b, ndown = 0, nup = 0, k, i, n, r;
  reg ok, done = 0;
  always @(negedge tx) if (rst_n) begin
    #(BIT / 2) if (tx) $fatal(1, "bad start bit");
    for (b = 0; b < 8; b = b + 1) #BIT heard[b] = tx;
    #BIT if (!tx) $fatal(1, "bad stop bit");
    if (down.size() == 0) $fatal(1, "%h was never written", heard);
    if (heard !== down[0]) $fatal(1, "UART sent %h, want %h", heard, down[0]);
    void'(down.pop_front()); ndown = ndown + 1;
  end

  task compute;  // the computer: bursts of up to 12 bytes
    reg [7:0] c;
    repeat (20) begin
      repeat (1 + $urandom_range(11)) begin
        c = $urandom; up.push_back(c);
        rx = 0; #BIT for (k = 0; k < 8; k = k + 1) begin rx = c[k]; #BIT; end
        rx = 1; #BIT;
      end
      #($urandom_range(300000));
    end
  endtask

  initial begin
    setup;
    #5000;
    if (waiting || !tx) $fatal(1, "not quiet after setup");
    fork
      begin compute; done = 1; end
      begin
        while (!done || waiting) begin
          if (waiting) begin  // read as long as there is something
            start; put(8'h85, ok);
            if (!ok) $fatal(1, "no answer to a read");
            get(0, v); stop;
            if (v !== up[0]) $fatal(1, "read %h, want %h", v, up[0]);
            void'(up.pop_front()); nup = nup + 1;
          end else if (down.size() < 4) begin
            start; put(8'h84, ok);
            n = 1 + $urandom_range(9);
            repeat (n) begin v = $urandom; down.push_back(v); put(v, ok); if (!ok) $fatal(1, "not acknowledged"); end
            stop;
          end else #5000;
        end
      end
    join
    #(20 * 11 * BIT);
    if (down.size() != 0 || up.size() != 0) $fatal(1, "%0d and %0d bytes never came", down.size(), up.size());
    if (tx_empty !== 6'h3F || rx_empty !== 6'h3F) $fatal(1, "bytes left over");
    $display("i2c uart: PASS (%0d bytes to the UART, %0d from it, at once, host silent)", ndown, nup);
    $finish;
  end
endmodule
