## How it works

Chipmunk speaks serial protocols without running a program. It holds generic units
and a crossbar that connects them:

| Unit | Count | Job |
| --- | --- | --- |
| PIN | 8 | drives or listens to a pin, finds edges, open drain |
| OUT | 7 | drives a pin |
| IN | 5 | listens to a pin, finds edges |
| CNT | 18 | counts clocks or events and ticks |
| SHR | 6 | 8-bit shift register with a TX and an RX FIFO, and a comparator on its 8 bits |
| GLUE | 36 | any function of 4 signals, with a flip-flop |
| FSM | 5 | steps through a table of up to 64 rows, kept in one of the kit's 64x16 memory blocks |
| CRC | 1 | checksum of 1 to 16 bits, worked out as the bits go by |

The units sit in three blocks, wired inside and joined by a few wires (CROSS). Each block has a
run bit: the host stops a block, writes its settings in any order, then starts it.

The host writes the settings and connections over SPI after power-up. A UART
receiver, for example, is a counter started by the falling edge of the start bit,
whose ticks shift the pin into a shift register, plus a second counter that knows
when the byte is complete. Other settings make an SPI or I2C controller from the
same units, and several protocols can run at once.

A TX FIFO can also be fed from any RX FIFO instead of from the host. That bridges two
protocols: `test/bridge_config.py` is a UART to SPI adapter that needs no host once set up.

## How to test

Clock at 60 MHz and pulse `rst_n` low. Every `uio` pin is let go until it is set up,
and `uo_out[7:1]` (OUT 0 to 6) are low. `ui_in[7:3]` are IN 0 to 4.

The host is an SPI controller (mode 0, most significant bit first) on `ui_in[0]` CS,
`ui_in[1]` SCK, `ui_in[2]` MOSI and `uo_out[0]` MISO. The first byte after CS falls
is the command:

| Command | Meaning | Then |
| --- | --- | --- |
| `0x00` + A | set registers, A = address bits 10:8; FSM tables are registers too | address bits 7:0, values |
| `0x20` + L | fill TX FIFO L, 0 to 5 (ignored while it is linked to an RX FIFO) | bytes |
| `0x40` + L | read RX FIFO L | clock out bytes |
| `0x60` | go | lane masks, bit L for lane L |
| `0x80` `0xA0` | clear TX / RX FIFOs | lane masks |
| `0xC0` | status | read four lane masks: TX empty, TX full, RX full, RX overflowed |

While sending any command the host reads {any RX overflowed, 0, RX byte waiting in lanes 5 to 0}. That is the state as CS falls. A byte that
arrives during the read command itself is still handed over and removed, though its flag says 0. So a host that waits for bytes first sends
the read command alone, and reads bytes only once the flag is 1.

`host/chipmunk.py` builds these messages from named connections.
`test/fabric_config.py` sets up SPI (SCK pin 0, MOSI pin 1, MISO IN 1, CS pin 2),
I2C (pins 4, 5) and UART (IN 0, pin 3 out) together. `make sim` runs exactly that through the pins.

## External hardware

A host with an SPI controller, such as the RP2040 on the demo board, and whatever
the chosen protocol talks to. I2C needs pull-up resistors.
