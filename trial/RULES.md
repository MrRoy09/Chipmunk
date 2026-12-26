# A random sample of sigrok's protocols

Written on 2026-12-24, before the draw. The question: of the protocols that someone else
listed, how many can the chip speak without a change to its hardware?

## The list

The 111 protocol decoders that Ubuntu 26.04 ships with `sigrok-cli` 0.7.2, in
`trial/catalogue.txt`. Nine are taken out before the draw:

- `counter`, `guess_bitrate`, `jitter`, `timing`, `signature`, `ook_vis`, `i2cdemux`,
  `i2cfilter` measure or reshape a signal and define no protocol;
- `avr_pdi` does not load in this build of sigrok, so nothing can be judged by it.

That leaves 102.

## The draw

Round 6756976 of drand's default chain, due at 19:25:00 UTC on 2026-12-24. The decoders are
ordered by SHA-256 of `<randomness>:<name>`; the first 20 are the sample. `trial/draw.py`
does exactly this.

## The hardware

`src/` as in commit `7984f75`. No file under `src/` may change. A protocol is added with a
settings file, host code, and a testbench.

## What counts

For each decoder of the sample, in the order of the draw:

- **Pass.** The chip, set up only through its host port, puts the protocol on its pins in
  simulation. Where the protocol has two sides, the chip plays one and the testbench the
  other. The waveform on the pins is given to `sigrok-cli` with the drawn decoder, on top of
  the lower decoders it needs. The decoder must show the content that the test meant to send,
  with no error or warning, at the protocol's real timing.
- **Fail.** Anything else, with the reason: no way found, too few pins, too fast, the
  decoder disagrees, and so on.
- **Slow protocols.** If one message takes longer than 20 ms, the simulation may divide
  every time in the settings by a whole number, and the waveform is then given to sigrok
  stretched back to real time. The settings must still build at real time, with every value
  in range. Such a pass is marked as "timing scaled".
- A protocol that the repository already had before the draw counts, and is marked.
- If the work stops before all 20 are done, the result is over the first ones in draw order,
  and says how many.
- The time spent on each is written down.

## Who does the work

Claude (an AI model), which also designed and wrote the settings for the protocols the
repository already has. So this measures the hardware, not how easy the chip is for a newcomer.

## What this is not

These rules were not committed or published before the draw: the repository is private and
nothing outside it proves the order of events.

# The extension: the other 82

Written on 2026-12-25 at 20:31 UTC, after the first 20 (all passed) and before any work on number 21.

- **Order.** No new draw. Round 6756976 already orders all 102 decoders; the extension goes on
  from number 21 to 102 (`python3 trial/draw.py 102`). Nothing is skipped.
- **Same rules.** The hardware, "pass", "fail" and "slow protocols" are as above. The judge is the
  same tool; settings, host code and testbenches may be added, nothing under `src/`.
- **How the settings get in.** As in the first 20, the testbench writes the host port's list of
  (address, byte) into the fabric directly. The rule above says "through its host port"; this is a
  known deviation and applies to all 102.
- **Families.** Decoders that sit on the same bus (I2C, SPI, 1-Wire, UART, waves) may be worked on
  together, out of order. If the work stops early, only the unbroken run from number 1 counts;
  passes after the first one not tried are listed but not counted.
- **A fail stays a fail.** It is recorded with its reason. If a later idea turns it into a pass, both
  are written down.
- **What the number becomes.** If all 102 are done it is a count of the whole list and no longer an
  estimate from a sample. The first 20 stay quoted on their own as the random sample.
