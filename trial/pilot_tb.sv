// The UART sender says "Hi" and A5; trial/judge.py gives the wire to sigrok.
`default_nettype none
`timescale 1ns / 1ps

module pilot_tb;
  `include "wires.svh"
  initial begin
    setup;
    pause(100000);
    send(3, "H"); pulse_go(3); pause(100000);
    send(3, "i"); pulse_go(3); pause(100000);
    send(3, 8'hA5); pulse_go(3); pause(200000);
    $finish;
  end
endmodule
