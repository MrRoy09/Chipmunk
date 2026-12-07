// UART transmitter, 8N1.
//
// The line idles high. A byte is framed as start(0), d0..d7 lsb first, stop(1),
// each bit held for CYCLES_PER_BIT clocks. A strobe while busy is ignored.

`default_nettype none

module uart_tx #(
    parameter int CYCLES_PER_BIT = 520  // 60 MHz / 115200 baud
) (
    input  wire       clk,
    input  wire       clear,       // synchronous, active high
    input  wire [7:0] data,
    input  wire       data_valid,
    output reg        tx,
    output wire       busy
);

  localparam int CW = $clog2(CYCLES_PER_BIT);

  typedef enum logic [1:0] {
    IDLE,
    START,
    DATA,
    STOP
  } state_t;

  state_t        state;
  reg     [CW-1:0] baud_counter;
  reg     [   2:0] bit_index;
  reg     [   7:0] shift;

  wire bit_done = baud_counter == CW'(CYCLES_PER_BIT - 1);

  assign busy = state != IDLE;

  always_ff @(posedge clk) begin
    if (clear) begin
      state        <= IDLE;
      baud_counter <= '0;
      bit_index    <= '0;
      shift        <= '0;
      tx           <= 1'b1;
    end else begin
      case (state)
        IDLE:
        if (data_valid) begin
          shift        <= data;
          bit_index    <= '0;
          baud_counter <= '0;
          tx           <= 1'b0;  // start bit
          state        <= START;
        end
        START:
        if (bit_done) begin
          baud_counter <= '0;
          tx           <= shift[0];
          state        <= DATA;
        end else baud_counter <= baud_counter + 1'b1;
        DATA:
        if (bit_done) begin
          baud_counter <= '0;
          shift        <= shift >> 1;
          if (bit_index == 3'd7) begin
            tx    <= 1'b1;  // stop bit
            state <= STOP;
          end else begin
            bit_index <= bit_index + 1'b1;
            tx        <= shift[1];
          end
        end else baud_counter <= baud_counter + 1'b1;
        STOP:
        if (bit_done) begin
          baud_counter <= '0;
          state        <= IDLE;
        end else baud_counter <= baud_counter + 1'b1;
        default: state <= IDLE;
      endcase
    end
  end

endmodule
