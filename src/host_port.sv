// Host port: fixed SPI target (mode 0, b7 first) through which the host sets
// registers and moves bytes. CS low starts a message; its first byte is
// {command[2:0], argument[4:0]}:
//
//   0  set registers   argument = address bits 10:8, next byte = bits 7:0, then the values;
//                      the address moves on by itself. FSM tables too (src/fabric.sv)
//   1  push            argument = lane; the bytes that follow go into its TX FIFO
//   2  read            argument = lane; bytes from its RX FIFO, 0 when empty
//   3  go              every byte that follows is a mask, bit n for lane n,
//   4  clear TX FIFOs  and acts on all its lanes in one clock
//   5  clear RX FIFOs  (and their overflow flags)
//   6  status          reads four bytes, over and over, bit n for lane n:
//                      TX empty, TX full, RX full, RX overflowed
//   7  nothing
//
// During every command byte the host reads {any RX overflow, 0, RX byte waiting[5:0]}.
//
// ponytail: SCK is sampled with clk, so MISO changes 2 to 3 clocks after SCK
// falls (up to 50 ns) and that limits read speed. Clock the shifter from SCK if it matters.

`default_nettype none

module host_port (
    input  wire        clk,
    input  wire        rst_n,  // synchronous, active low

    input  wire        cs_n,   // asynchronous
    input  wire        sck,
    input  wire        mosi,
    output wire        miso,

    output reg         cfg_we,
    output reg  [10:0] cfg_addr,
    output reg  [ 7:0] data,      // for cfg_we and tx_push
    output reg  [ 5:0] go,
    output reg  [ 5:0] tx_push,
    output reg  [ 5:0] tx_clear,
    input  wire [ 5:0] tx_empty,
    input  wire [ 5:0] tx_full,
    input  wire [47:0] rx_data,
    output reg  [ 5:0] rx_pop,
    output reg  [ 5:0] rx_clear,
    input  wire [ 5:0] rx_empty,
    input  wire [ 5:0] rx_full,
    input  wire [ 5:0] rx_overflow
);

  localparam logic [2:0] SET = 0, PUSH = 1, READ = 2, GO = 3, CLEAR_TX = 4, CLEAR_RX = 5, STATUS = 6;
  typedef enum logic [1:0] {COMMAND, ADDRESS, BYTES} stage_t;

  reg [2:0] sck_s;
  reg [1:0] cs_s, mosi_s;
  wire rise = sck_s[1] && !sck_s[2];
  wire fall = !sck_s[1] && sck_s[2];

  stage_t     stage;
  reg   [2:0] op;
  reg   [2:0] arg;
  reg   [1:0] count;    // STATUS: which byte
  reg         showing;  // READ: the byte going out really came from the FIFO
  reg   [2:0] nbit;
  reg   [6:0] sr;
  reg   [7:0] out;
  wire  [7:0] in = {sr, mosi_s[1]};

  wire  [7:0] waiting = {2'b0, ~rx_empty};  // lanes 6 and 7 do not exist
  wire [63:0] bytes = {16'b0, rx_data};

  assign miso = out[7];

  always_ff @(posedge clk) begin
    cfg_we   <= 1'b0;
    go       <= '0;
    tx_push  <= '0;
    tx_clear <= '0;
    rx_pop   <= '0;
    rx_clear <= '0;

    if (!rst_n) begin
      sck_s    <= '0;
      cs_s     <= '1;
      mosi_s   <= '0;
      cfg_addr <= '0;
      data     <= '0;
      sr       <= '0;
    end else begin
      sck_s  <= {sck_s[1:0], sck};
      cs_s   <= {cs_s[0], cs_n};
      mosi_s <= {mosi_s[0], mosi};
      if (cfg_we) cfg_addr <= cfg_addr + 1'b1;
    end

    if (!rst_n || cs_s[1]) begin
      stage   <= COMMAND;
      op      <= '0;
      arg     <= '0;
      count   <= '0;
      showing <= 1'b0;
      nbit    <= '0;
      out     <= {|rx_overflow, 1'b0, waiting[5:0]};
    end else begin
      if (rise) begin
        sr   <= in[6:0];
        nbit <= nbit + 1'b1;
      end

      if (rise && nbit == 3'd7) begin
        case (stage)
          COMMAND: begin
            op    <= in[7:5];
            arg   <= in[2:0];
            if (in[7:5] == SET) stage <= ADDRESS;
            else stage <= BYTES;
          end
          ADDRESS: begin
            cfg_addr <= {arg, in};
            stage    <= BYTES;
          end
          default: begin
            data <= in;
            case (op)
              SET:      cfg_we <= 1'b1;
              PUSH:     tx_push <= 6'(8'd1 << arg);
              READ:     if (showing) rx_pop <= 6'(8'd1 << arg);
              GO:       go <= in[5:0];
              CLEAR_TX: tx_clear <= in[5:0];
              CLEAR_RX: rx_clear <= in[5:0];
              default:  ;
            endcase
          end
        endcase
      end

      if (fall) begin
        if (nbit != 0) out <= {out[6:0], 1'b0};
        else begin
          showing <= waiting[arg];
          count   <= count + 1'b1;
          case (op)
            READ:    out <= waiting[arg] ? bytes[8*arg+:8] : 8'h00;
            STATUS:
              case (count)
                0:       out <= {2'b0, tx_empty};
                1:       out <= {2'b0, tx_full};
                2:       out <= {2'b0, rx_full};
                default: out <= {2'b0, rx_overflow};
              endcase
            default: out <= 8'h00;
          endcase
        end
      end
    end
  end

endmodule
