#   make lint    verilator -Wall
#   make sim     cocotb against src/
#   make unit    self-checking unit tests (iverilog)
#   make test    lint + unit + sim
#   make formal  proofs of every unit, the wiring between them, the host port, uart_tx,
#                and that protocols cannot disturb each other, 8 minutes (docker)
#   make formal-broken  do the proofs notice bugs? 115 broken versions, 25 minutes (docker)
#   make area    logic loop check, mapped cells + area on CMOS5L (docker)

UNITS := src/cnt.sv src/shr.sv src/pin.sv src/glue.sv src/fifo.sv src/fsm_ram.sv src/crc.sv
# The kit's simulation model of the memory block (Apache-2.0, copied unchanged from the kit).
RAM_MODEL := test/ihp_sram/RM_IHPSG13_1P_64x16_c2.v test/ihp_sram/RM_IHPSG13_1P_core_behavioral.v
SRCS := $(UNITS) src/ram_box.v src/block.sv src/fabric.sv src/host_port.sv src/tt_um_mrroy09_chipmunk.sv

.PHONY: all lint unit sim test formal formal-broken area clean
all: test

lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME $(SRCS) --top-module tt_um_mrroy09_chipmunk

test/.venv:
	uv venv --python 3.12 $@ && uv pip install --python $@ -r test/requirements.txt

sim: test/.venv
	PATH=$(CURDIR)/test/.venv/bin:$$PATH $(MAKE) -C test clean all
	test/.venv/bin/python -m cocotb_tools.check_results test/results.xml

# One target per testbench, so `make -j12 unit` runs them side by side.
# The slow ones come first, so that a parallel run does not end waiting for one.
UNIT_TESTS := codes i2c_spi chip block servo i2c_target quadrature ethernet ethernet_rx dht22 wiegand dali can_listen nec can onewire place i2c_read i2c_units fabric cnt shr pin glue fifo fsm_ram host_port crc uart_units spi_units spi_burst ws2812 spi_target i2s link bridge dmx ps2 rs485 dshot jtag lin dcc hx711 nec_listen can_ack can_arb swd mdio ssi biss stepper pair wave match spi_i2c i2c_uart can_uart waves

unit: $(UNIT_TESTS:%=unit-%)

unit-waves:
	@python3 host/waves.py

unit-codes:
	@python3 test/codes.py

unit-%:
	@mkdir -p test/sim_build
	@iverilog -g2012 -DFUNCTIONAL -I test -s $*_tb -o test/sim_build/$*_tb $(UNITS) src/block.sv src/fabric.sv src/host_port.sv src/tt_um_mrroy09_chipmunk.sv $(RAM_MODEL) src/uart_tx.sv test/$*_tb.sv
	@python3 $(firstword $(wildcard test/$*_config.py) test/fabric_config.py) > test/sim_build/$*.hex
	@vvp -n test/sim_build/$*_tb +cfg=test/sim_build/$*.hex

test: lint unit sim

formal:
	docker run --rm -v "$(CURDIR):/work" -w /work/formal hdlc/formal:all \
		bash -lc "sby -f units.sby && python3 wiring.py > wiring_formal.sv && sby -f wiring.sby && python3 isolation.py > isolation_formal.sv && sby -f isolation.sby && sby -f uart_tx.sby"

formal-broken:
	docker run --rm -v "$(CURDIR):/work" -w /work/formal hdlc/formal:all python3 -u broken.py

area:
	./synth/area.sh tt_um_mrroy09_chipmunk $(SRCS)

clean:
	rm -rf test/sim_build test/results.xml test/tb.fst formal/uart_tx formal/units formal/units_* formal/wiring formal/wiring_* formal/isolation formal/isolation_* synth/area.txt
