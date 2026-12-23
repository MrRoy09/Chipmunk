## How it works

Chipmunk speaks serial protocols without running a program. It holds generic units
and a crossbar that connects them:

| Unit | Count | Job |
| --- | --- | --- |
| PIN | 8 | drives or listens to a pin, finds edges, open drain |
| OUT | 6 | drives a pin |
| IN | 4 | listens to a pin, finds edges |
| CNT | 16 | counts clocks or events and ticks |
| SHR | 5 | 8-bit shift register with a TX and an RX FIFO, and a comparator on its 8 bits |
| GLUE | 32 | any function of 4 signals, with a flip-flop |
| FSM | 5 | steps through a table of up to 64 rows, kept in one of the kit's 64x16 memory blocks |
| CRC | 1 | checksum of 1 to 16 bits, worked out as the bits go by |

The host writes the settings and connections over SPI after power-up. A UART
receiver, for example, is a counter started by the falling edge of the start bit,
whose ticks shift the pin into a shift register, plus a second counter that knows
when the byte is complete. Other settings make an SPI or I2C controller from the
same units, and several protocols can run at once.

A TX FIFO can also be fed from any RX FIFO instead of from the host. That bridges two
protocols: `test/bridge_config.py` is a UART to SPI adapter that needs no host once set up.

## How to test

Clock at 60 MHz and pulse `rst_n` low. Every `uio` pin is let go until it is set up,
and `uo_out[6:1]` (OUT 0 to 5) are low. `ui_in[6:3]` are IN 0 to 3.

The host is an SPI controller (mode 0, most significant bit first) on `ui_in[0]` CS,
`ui_in[1]` SCK, `ui_in[2]` MOSI and `uo_out[0]` MISO. The first byte after CS falls
is the command:

| Command | Meaning | Then |
| --- | --- | --- |
| `0x00` to `0x03` | set registers (low two bits are address bits 9:8) | address, values |
| `0x1L` | fill TX FIFO L (ignored while it is linked to an RX FIFO) | bytes |
| `0x2L` | read RX FIFO L | clock out bytes |
| `0x3M` | go, one bit per lane | |
| `0x4M` `0x5M` | clear TX / RX FIFOs | |
| `0xB1` `0xC1` `0xD1` | go, clear TX and clear RX for lane 4 | |
| `0x7L` | load the table of FSM L, from its row 0 on (while that FSM is stopped) | rows, two bytes each, high byte first |
| `0x60` | status | read {tx_full, tx_empty}, {rx_full, rx_empty} of lanes 0-3, then all four flags of lane 4 |

While sending any command the host reads {tx_full, RX byte waiting}.

`host/chipmunk.py` builds these messages from named connections.
`test/fabric_config.py` sets up SPI (pins 0, 1, 2, 3), I2C (4, 5) and UART (IN 0,
pin 6 out) together. `make sim` runs exactly that through the pins.

## External hardware

A host with an SPI controller, such as the RP2040 on the demo board, and whatever
the chosen protocol talks to. I2C needs pull-up resistors.
