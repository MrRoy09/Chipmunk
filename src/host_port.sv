// Host port: fixed SPI target (mode 0, b7 first) through which the host sets
// registers and moves bytes. CS low starts a message; its first byte is the
// command, high half = what, low half = which:
//
//   0x00-0x03  set registers: address (low 8 bits), then values; the address
//              moves on by itself. The low two command bits are address bits 9:8.
//   0x1L       the bytes that follow go into TX FIFO L
//   0x2L       read bytes from RX FIFO L (0 when empty)
//   0x3M       go, one bit per lane
//   0x4M 0x5M  clear TX / RX FIFOs, one bit per lane
//   0xB1 0xC1 0xD1  the same three for lane 4
//   0x60       read {tx_full, tx_empty}, then {rx_full, rx_empty} of lanes 0-3,
//              then {tx_full, tx_empty, rx_full, rx_empty} of lane 4
//   0x7L       load the table of FSM L (0-4): the bytes that follow are rows, two bytes
//              each, high byte first, from row 0 upward. Inside the chip they are register
//              writes like the others, to 0x400 + 0x80 L onward (see src/fabric.sv), so a
//              last byte without its pair is dropped, and after 64 rows the bytes go on
//              into the table of FSM L+1.
//
// During every command byte the host reads {tx_full, RX byte waiting} of lanes 0-3.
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
    output reg  [ 4:0] go,
    output reg  [ 4:0] tx_push,
    output reg  [ 4:0] tx_clear,
    input  wire [ 4:0] tx_empty,
    input  wire [ 4:0] tx_full,
    input  wire [39:0] rx_data,
    output reg  [ 4:0] rx_pop,
    output reg  [ 4:0] rx_clear,
    input  wire [ 4:0] rx_empty,
    input  wire [ 4:0] rx_full
);

  localparam logic [3:0] SET = 0, PUSH = 1, READ = 2, GO = 3, CLEAR_TX = 4, CLEAR_RX = 5, STATUS = 6, ROWS = 7;
  typedef enum logic [1:0] {COMMAND, ADDRESS, DETAILS} stage_t;

  reg [2:0] sck_s;
  reg [1:0] cs_s, mosi_s;
  wire rise = sck_s[1] && !sck_s[2];
  wire fall = !sck_s[1] && sck_s[2];

  stage_t     stage;
  reg   [3:0] op;
  reg   [2:0] lane;
  reg   [1:0] count;    // STATUS: which byte
  reg         showing;  // READ: the byte going out really came from the FIFO
  reg   [2:0] nbit;
  reg   [6:0] sr;
  reg   [7:0] out;
  wire  [7:0] in = {sr, mosi_s[1]};

  wire  [7:0] waiting = {3'b0, ~rx_empty};  // lanes 5-7 do not exist
  wire [63:0] bytes = {24'b0, rx_data};

  assign miso = out[7];

  always_ff @(posedge clk) begin
    sck_s  <= {sck_s[1:0], sck};
    cs_s   <= {cs_s[0], cs_n};
    mosi_s <= {mosi_s[0], mosi};

    cfg_we   <= 1'b0;
    go       <= '0;
    tx_push  <= '0;
    tx_clear <= '0;
    rx_pop   <= '0;
    rx_clear <= '0;
    if (cfg_we) cfg_addr <= cfg_addr + 1'b1;

    if (!rst_n || cs_s[1]) begin
      stage   <= COMMAND;
      op      <= '0;
      lane    <= '0;
      count   <= '0;
      showing <= 1'b0;
      nbit    <= '0;
      out     <= {tx_full[3:0], ~rx_empty[3:0]};
    end else begin
      if (rise) begin
        sr   <= in[6:0];
        nbit <= nbit + 1'b1;
      end

      if (rise && nbit == 3'd7) begin
        case (stage)
          COMMAND: begin
            op    <= in[7:4];
            lane  <= in[2:0];
            if (in[7:4] == SET) stage <= ADDRESS;
            else stage <= DETAILS;
            if (in[6:4] == GO[2:0]) go <= in[7] ? {in[0], 4'b0} : {1'b0, in[3:0]};
            if (in[6:4] == CLEAR_TX[2:0]) tx_clear <= in[7] ? {in[0], 4'b0} : {1'b0, in[3:0]};
            if (in[6:4] == CLEAR_RX[2:0]) rx_clear <= in[7] ? {in[0], 4'b0} : {1'b0, in[3:0]};
            if (in[7:4] == ROWS) cfg_addr <= {1'b1, in[2:0], 7'b0};
          end
          ADDRESS: begin
            cfg_addr <= {1'b0, lane[1:0], in};
            stage    <= DETAILS;
          end
          default: begin
            data <= in;
            if (count != 2) count <= count + 1'b1;
            if (op == SET || op == ROWS) cfg_we <= 1'b1;
            if (op == PUSH) tx_push <= 5'd1 << lane;
            if (op == READ && showing) rx_pop <= 5'd1 << lane;
          end
        endcase
      end

      if (fall) begin
        if (nbit != 0) out <= {out[6:0], 1'b0};
        else begin
          showing <= waiting[lane];
          case (op)
            READ:    out <= waiting[lane] ? bytes[8*lane+:8] : 8'h00;
            STATUS:
              case (count)
                0:       out <= {tx_full[3:0], tx_empty[3:0]};
                1:       out <= {rx_full[3:0], rx_empty[3:0]};
                default: out <= {4'b0, tx_full[4], tx_empty[4], rx_full[4], rx_empty[4]};
              endcase
            default: out <= 8'h00;
          endcase
        end
      end
    end

    if (!rst_n) begin
      sck_s    <= '0;
      cs_s     <= '1;
      mosi_s   <= '0;
      cfg_we   <= 1'b0;
      cfg_addr <= '0;
      data     <= '0;
      sr       <= '0;
    end
  end

endmodule
