// The bench of the CAN listener, with test/can_uart_config.py: the bytes come out on a UART.
`define BENCH can_uart_tb
`define VIA_UART
`include "can_listen_tb.sv"
