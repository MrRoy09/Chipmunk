#   make lint    verilator -Wall
#   make sim     cocotb against src/
#   make unit    self-checking unit tests (iverilog)
#   make test    lint + unit + sim
#   make formal  bounded proof of the tx frame contract (docker)
#   make area-fabric  the same for the fabric, plus a check for logic loops
#   make area    mapped cells + area on CMOS5L (docker)

SRCS := src/uart_tx.sv src/tt_um_mrroy09_chipmunk.sv
UNITS := src/cnt.sv src/shr.sv src/pin.sv src/glue.sv src/fifo.sv src/fsm.sv

.PHONY: all lint unit sim test formal area area-fabric clean
all: test

lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME $(SRCS) --top-module tt_um_mrroy09_chipmunk
	verilator --lint-only -Wall src/cnt.sv
	verilator --lint-only -Wall src/shr.sv
	verilator --lint-only -Wall src/pin.sv
	verilator --lint-only -Wall src/glue.sv
	verilator --lint-only -Wall src/fifo.sv
	verilator --lint-only -Wall src/fsm.sv
	verilator --lint-only -Wall -Wno-UNOPTFLAT src/fabric.sv $(UNITS) --top-module fabric

test/.venv:
	uv venv --python 3.12 $@ && uv pip install --python $@ -r test/requirements.txt

sim: test/.venv
	PATH=$(CURDIR)/test/.venv/bin:$$PATH $(MAKE) -C test clean all
	test/.venv/bin/python -m cocotb_tools.check_results test/results.xml

# One target per testbench, so `make -j4 unit` runs them side by side.
UNIT_TESTS := cnt shr pin glue fifo fsm uart_units spi_units spi_burst i2c_units fabric crossbar

unit: $(UNIT_TESTS:%=unit-%)

unit-%:
	@mkdir -p test/sim_build
	@iverilog -g2012 -s $*_tb -o test/sim_build/$*_tb src/fabric.sv $(UNITS) src/uart_tx.sv test/$*_tb.sv
	@python3 test/$(if $(filter crossbar,$*),crossbar_map,fabric_config).py > test/sim_build/$*.hex
	@vvp -n test/sim_build/$*_tb +cfg=test/sim_build/$*.hex

test: lint unit sim

formal:
	docker run --rm -v "$(CURDIR):/work" -w /work/formal hdlc/formal:all \
		bash -lc "rm -rf uart_tx && sby -f uart_tx.sby"

area:
	./synth/area.sh

area-fabric:
	./synth/area.sh fabric src/fabric.sv $(UNITS)

clean:
	rm -rf test/sim_build test/results.xml test/tb.fst formal/uart_tx synth/area.txt
