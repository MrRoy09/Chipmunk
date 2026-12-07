# Connection table

Every wire between units that each protocol mapping needs. This table decides
the crossbar: which output classes must reach which input classes, and how
many sources each class needs.

## Signal classes

| Class | Meaning | Examples |
| --- | --- | --- |
| **event** | 1-cycle pulse | `CNT.tick`, `CNT.zero`, `PIN.fall`, `GLUE.out` (pulse mode) |
| **level** | held boolean | `CNT.running`, `FIFO.not_empty`, `PIN.level` |
| **bit** | serial data value (a level carrying data) | `SHR.serial_out`, `PIN.level`, `PIN.captured` |
| **byte** | 8+ bit parallel value; **not** on the 1-bit crossbar | `FIFO.data` <-> `SHR.parallel` |

Open question: `bit` and `level` may be the same class in hardware (both are
held 1-bit values). They're kept separate here to see whether any input ever
needs to mix them.

## UART TX (8N1)

Units: PIN tx, CNT baud (repeat 434), CNT bits (10), SHR (load `{1, byte, 0}`,
LSB first, idles at 1), GLUE0, FIFO.

| # | From | Class | To | Class | Purpose |
| --- | --- | --- | --- | --- | --- |
| 1 | FIFO.not_empty | level | GLUE0.a | level | data waiting |
| 2 | CNT baud.running | level | GLUE0.b | level | busy |
| 3 | GLUE0.out (`a AND NOT b`) | event | SHR.load, CNT baud.start, CNT bits.start, FIFO.pop | event | start a frame |
| 4 | FIFO.data | byte | SHR.parallel_in | byte | dedicated path |
| 5 | CNT baud.tick | event | SHR.shift | event | next bit |
| 6 | CNT baud.tick | event | CNT bits.count | event | count bits |
| 7 | CNT bits.zero | event | CNT baud.stop | event | frame done |
| 8 | SHR.serial_out | bit | PIN tx.drive | bit | the line |

## UART RX (8N1)

Units: PIN rx, CNT bitclk (first 651, repeat 434), CNT bits (8), SHR (LSB first),
GLUE1, FIFO. Start-bit glitch check (sample at 217) not yet included.

| # | From | Class | To | Class | Purpose |
| --- | --- | --- | --- | --- | --- |
| 1 | PIN rx.fall | event | GLUE1.a | event | start bit edge |
| 2 | CNT bitclk.running | level | GLUE1.b | level | ignore edges mid-byte |
| 3 | GLUE1.out (`a AND NOT b`) | event | CNT bitclk.start, CNT bits.start | event | begin byte |
| 4 | CNT bitclk.tick | event | SHR.shift | event | sample mid-bit |
| 5 | PIN rx.level | bit | SHR.serial_in | bit | data in |
| 6 | CNT bitclk.tick | event | CNT bits.count | event | count bits |
| 7 | CNT bits.zero | event | CNT bitclk.stop, FIFO.push | event | byte done |
| 8 | SHR.parallel_out | byte | FIFO.data | byte | dedicated path |

## SPI controller (mode 0, MSB first)

Units: PIN sclk, PIN mosi, PIN miso, PIN cs, CNT sclk (repeat 25), CNT bits (8),
SHR (MSB first, full duplex), GLUE start, GLUE toggle (T flip-flop), GLUE fall,
GLUE rise, GLUE cs (set/reset flip-flop), FIFO tx, FIFO rx.

| # | From | Class | To | Class | Purpose |
| --- | --- | --- | --- | --- | --- |
| 1 | FIFO tx.not_empty | level | GLUE start.a | level | data waiting |
| 2 | CNT sclk.running | level | GLUE start.b | level | busy |
| 3 | GLUE start.out | event | SHR.load, CNT sclk.start, CNT bits.start, FIFO tx.pop, GLUE cs.set | event | begin transfer |
| 4 | FIFO tx.data | byte | SHR.parallel_in | byte | dedicated path |
| 5 | GLUE cs.out | level | PIN cs.drive (inverted) | bit | CS low during transfer |
| 6 | CNT sclk.tick | event | GLUE toggle.t | event | make the clock |
| 7 | GLUE toggle.out | level | PIN sclk.drive | bit | SCLK |
| 8 | CNT sclk.tick + GLUE toggle.out | event + level | GLUE fall (`tick AND sclk`) | | falling-edge strobe |
| 9 | CNT sclk.tick + GLUE toggle.out | event + level | GLUE rise (`tick AND NOT sclk`) | | rising-edge strobe |
| 10 | GLUE fall.out | event | SHR.shift | event | change MOSI on falling edge |
| 11 | GLUE rise.out | event | PIN miso.capture, CNT bits.count | event | sample MISO on rising edge |
| 12 | PIN miso.captured | bit | SHR.serial_in | bit | full duplex |
| 13 | SHR.serial_out | bit | PIN mosi.drive | bit | MOSI |
| 14 | CNT bits.zero | event | CNT sclk.stop, GLUE cs.reset, FIFO rx.push | event | end transfer |
| 15 | SHR.parallel_out | byte | FIFO rx.data | byte | dedicated path |

Open detail: the stop must wait for SCLK's last falling edge so SCLK idles low.

## I2C controller

Units: PIN scl, PIN sda (both open-drain: drive 1 = let go), CNT quarter
(repeat Q), CNT bits (9), SHR pattern (rotate `0011`), SHR data (`{byte, 1}`,
MSB first, full duplex), GLUE stretch, GLUE change, GLUE sample, FSM, FIFO tx,
FIFO rx.

| # | From | Class | To | Class | Purpose |
| --- | --- | --- | --- | --- | --- |
| 1 | SHR pattern.serial_out + PIN scl.level | bit + bit | GLUE stretch (`NOT(released AND level==0)`) | | detect clock stretching |
| 2 | GLUE stretch.out | level | CNT quarter.enable | level | pause while stretched |
| 3 | CNT quarter.tick | event | SHR pattern.shift | event | step the clock pattern |
| 4 | SHR pattern.serial_out | bit | PIN scl.drive | bit | SCL |
| 5 | CNT quarter.tick + SHR pattern.tapA | event + level | GLUE change (`tick AND tapA`) | | "change SDA now" strobe |
| 6 | CNT quarter.tick + SHR pattern.tapB | event + level | GLUE sample (`tick AND tapB`) | | "sample SDA now" strobe |
| 7 | GLUE change.out | event | SHR data.shift | event | next bit while SCL low |
| 8 | GLUE sample.out | event | PIN sda.capture, CNT bits.count | event | read SDA while SCL high |
| 9 | PIN sda.captured | bit | SHR data.serial_in | bit | ACK and read data |
| 10 | SHR data.serial_out | bit | PIN sda.drive | bit | SDA (9th bit 1 = let go for ACK) |
| 11 | CNT bits.zero | event | FSM.event, FIFO rx.push | event | byte + ACK done |
| 12 | FIFO tx.not_empty | level | FSM.event | level | host command waiting |
| 13 | FSM.out | event | FIFO tx.pop, SHR data.load, CNT bits.start | event | next byte |
| 14 | FIFO tx.data / SHR data.parallel_out | byte | SHR data.parallel_in / FIFO rx.data | byte | dedicated paths |
| 15 | FSM.out | level | PIN sda / PIN scl drive override | level | START / STOP: **not designed yet** |

Correction to the earlier sketch: I2C needs **3 GLUE units**, not 1. The tap
strobes need `tick AND tap`.

## Observations so far

1. **GLUE is everywhere:** UART TX 1, UART RX 1, SPI 5, I2C 3. Its inputs must
   accept every class (event, level, bit). That makes it the universal adapter.
2. **Event inputs are fed by:** `CNT.tick`, `CNT.zero`, `PIN.fall`, `GLUE.out`,
   `FSM.out`. No protocol so far feeds an event input from a level directly.
3. **Bit inputs are fed by:** `SHR.serial_out`, `PIN.level`, `PIN.captured`,
   `GLUE.out`.
4. **Byte paths are always FIFO <-> SHR.** They can be dedicated (each FIFO
   paired with an SHR, or a small mux) instead of going through the crossbar.
5. **`tick AND level` is the most common GLUE function** (SPI x2, I2C x2). It's
   a candidate for a built-in "qualified tick" option on CNT, which would save
   a GLUE unit each time.
6. **PIN needs a capture flip-flop** with an event input (SPI MISO, I2C SDA).

## Unit counts per protocol

| Protocol | PIN | CNT | SHR | GLUE | FSM | FIFO |
| --- | --- | --- | --- | --- | --- | --- |
| UART TX | 1 | 2 | 1 | 1 | 0 | 1 |
| UART RX | 1 | 2 | 1 | 1 | 0 | 1 |
| SPI controller | 4 | 2 | 1 | 5 | 0 | 2 |
| I2C controller | 2 | 2 | 2 | 3 | 1 | 2 |
