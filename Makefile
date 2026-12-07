#   make lint    verilator -Wall
#   make sim     cocotb against src/
#   make test    lint + sim
#   make formal  bounded proof of the tx frame contract (docker)
#   make area    mapped cells + area on CMOS5L (docker)

SRCS := src/uart_tx.sv src/tt_um_mrroy09_chipmunk.sv

.PHONY: all lint sim test formal area clean
all: test

lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME $(SRCS) --top-module tt_um_mrroy09_chipmunk

test/.venv:
	uv venv --python 3.12 $@ && uv pip install --python $@ -r test/requirements.txt

sim: test/.venv
	PATH=$(CURDIR)/test/.venv/bin:$$PATH $(MAKE) -C test clean all
	test/.venv/bin/python -m cocotb_tools.check_results test/results.xml

test: lint sim

formal:
	docker run --rm -v "$(CURDIR):/work" -w /work/formal hdlc/formal:all \
		bash -lc "rm -rf uart_tx && sby -f uart_tx.sby"

area:
	./synth/area.sh

clean:
	rm -rf test/sim_build test/results.xml test/tb.fst formal/uart_tx synth/area.txt
