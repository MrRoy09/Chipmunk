#   make lint    verilator -Wall
#   make sim     cocotb against src/
#   make unit    self-checking unit tests (iverilog)
#   make test    lint + unit + sim
#   make formal  bounded proof of the tx frame contract (docker)
#   make area    mapped cells + area on CMOS5L (docker)

SRCS := src/uart_tx.sv src/tt_um_mrroy09_chipmunk.sv
UNITS := src/cnt.sv src/shr.sv src/pin.sv src/glue.sv src/fifo.sv src/fsm.sv

.PHONY: all lint unit sim test formal area clean
all: test

lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME $(SRCS) --top-module tt_um_mrroy09_chipmunk
	verilator --lint-only -Wall src/cnt.sv
	verilator --lint-only -Wall src/shr.sv
	verilator --lint-only -Wall src/pin.sv
	verilator --lint-only -Wall src/glue.sv
	verilator --lint-only -Wall src/fifo.sv
	verilator --lint-only -Wall src/fsm.sv

test/.venv:
	uv venv --python 3.12 $@ && uv pip install --python $@ -r test/requirements.txt

sim: test/.venv
	PATH=$(CURDIR)/test/.venv/bin:$$PATH $(MAKE) -C test clean all
	test/.venv/bin/python -m cocotb_tools.check_results test/results.xml

unit:
	mkdir -p test/sim_build
	iverilog -g2012 -o test/sim_build/cnt_tb src/cnt.sv test/cnt_tb.sv
	vvp -n test/sim_build/cnt_tb
	iverilog -g2012 -o test/sim_build/shr_tb src/shr.sv test/shr_tb.sv
	vvp -n test/sim_build/shr_tb
	iverilog -g2012 -o test/sim_build/pin_tb src/pin.sv test/pin_tb.sv
	vvp -n test/sim_build/pin_tb
	iverilog -g2012 -o test/sim_build/glue_tb src/glue.sv test/glue_tb.sv
	vvp -n test/sim_build/glue_tb
	iverilog -g2012 -o test/sim_build/fifo_tb src/fifo.sv test/fifo_tb.sv
	vvp -n test/sim_build/fifo_tb
	iverilog -g2012 -o test/sim_build/fsm_tb src/fsm.sv test/fsm_tb.sv
	vvp -n test/sim_build/fsm_tb
	iverilog -g2012 -o test/sim_build/uart_units_tb $(UNITS) src/uart_tx.sv test/uart_units_tb.sv
	vvp -n test/sim_build/uart_units_tb
	iverilog -g2012 -o test/sim_build/spi_units_tb $(UNITS) test/spi_units_tb.sv
	vvp -n test/sim_build/spi_units_tb
	iverilog -g2012 -o test/sim_build/spi_burst_tb $(UNITS) test/spi_burst_tb.sv
	vvp -n test/sim_build/spi_burst_tb
	iverilog -g2012 -o test/sim_build/i2c_units_tb $(UNITS) test/i2c_units_tb.sv
	vvp -n test/sim_build/i2c_units_tb

test: lint unit sim

formal:
	docker run --rm -v "$(CURDIR):/work" -w /work/formal hdlc/formal:all \
		bash -lc "rm -rf uart_tx && sby -f uart_tx.sby"

area:
	./synth/area.sh

clean:
	rm -rf test/sim_build test/results.xml test/tb.fst formal/uart_tx synth/area.txt
