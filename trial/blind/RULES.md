# The blind trial: rules

Written on 2026-12-26. In force once this file is on the public `main` branch; no test is written before that. If that is after the draw's
time below, the draw is void and a commit sets a later round first.

The first trial (`../RULES.md`) had four weak points: the rules were not public before the draw, one author wrote both
the settings and the tests, the settings did not go in through the SPI port, and nothing showed that the judge can say no.

## The chip

`src/` as in commit `7984f75`, and the netlist laid out from it. Nothing under `src/` may change.

## Part A: protocols new to us

**The list.** Every decoder in sigrok's development version (`libsigrokdecode` commit `71f4514`) that is not in
`../catalogue.txt`: `ad5626 ad79x0 adxl345 caliper cjtag ir_irmp ir_sirc lfast ltc242x ltc26x7 max72xx mcp230xx nrf905
numbers_and_state pjdl pjon sae_j1850_vpw sbus_futaba sdq sipi sle44xx st25r39xx_spi xy2-100`. That is 23, and all are done but two, so there is no draw.
A decoder is taken out only if it defines no protocol or does not load, and only before any test is written. Two are out: `numbers_and_state` shows wires as numbers
and defines no protocol; `ir_irmp` needs a library that sigrok does not ship. **21 are left**, and were seen to start on empty samples (`Dockerfile`, on 2026-12-26).
Reported in three groups: 9 with signalling new to us (`caliper cjtag lfast pjdl pjon sdq sipi sle44xx xy2-100`), 9 devices on SPI or I2C
(`ad5626 ad79x0 adxl345 ltc242x ltc26x7 max72xx mcp230xx nrf905 st25r39xx_spi`), and 3 the repository already had (`ir_sirc sae_j1850_vpw sbus_futaba`).

## Part B: do the old passes hold?

20 of the 100 decoders that passed the first trial, drawn by drand round 6765446 (default chain, due at 18:00:00 UTC on 2026-12-27;
order by SHA-256 of `<randomness>:blind:<name>`). Their settings are frozen at the commit that puts these rules in force. Only the bytes the host sends may differ.

## Who does what

Each role is a separate session of an AI model that sees only what is listed. The same model may play both, which is a limit and is said in the results.

- **Test author.** Gets the protocol's public documents, the decoder's source and an example testbench. Not the chip's settings. Writes a one-page
  sheet (wires, speed, what to send, what the far end answers), the testbench, and the strings sigrok must show.
- **Seal.** The SHA-256 of every test is pushed to the public repository before its settings author starts.
- **Settings author.** Gets the sheet and the repository. Not the testbench or the expected strings. Hands in once.
- The commands both sessions ran are kept, and searched for a look at the other side's files.

## What counts

- **Pass.** Set up only through the chip's pins and its SPI port, at the protocol's real timing, the chip makes sigrok show every expected string in order
  with no error, on the first hand-in, in RTL and again on the netlist (without gate delays). `../RULES.md` says how slow protocols are scaled.
- **Fail.** Anything else. A second try is reported beside the first and never replaces it.
- **Fault of the test.** If the test contradicts the protocol's documents, the case counts as a fail and is marked, with the evidence. It is not taken out.
- **The judge must be able to say no.** For each pass, two spoilt runs must be refused: one bit of the message changed, and the chip's clock 15% off. If either is accepted, the pass is marked
  "weak". A protocol that sends its own clock may accept the second; it is then marked "own clock".

## What is reported

Every case, in one table, whatever the result: part, first hand-in, netlist, the two spoilt runs, the reason for a fail. The headline is part A's first hand-ins on the 9 with new signalling,
then all 21.
