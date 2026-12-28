# make test                      session tests and the Python tool against a simulated board, needs only a C compiler and Python
# make test-rtl EMULATOR=<path>  the same board with the emulator's real design inside, needs Verilator and a clone of
#                                sg13cmos5l-protocol-emulator
# make test-targets EMULATOR=<path>  whole I2C, SWD, SPI, JTAG and UART transactions with simulated targets: the emulator's
#                                host_txn.py builds the I2C and SWD programs, and its shipped SPI, JTAG and UART images run unchanged
CFLAGS = -std=c11 -O2 -Wall -Wextra -Werror
B = build
CORE = core/session.c core/session.h core/pins.h core/io.h test/board_model.c test/board_model.h

test: $(B)/test_session $(B)/sim_board
	python3 test/check_pins.py
	$(B)/test_session
	python3 test/test_host.py

$(B)/test_session: $(CORE) test/test_session.c test/emulator_model.c
	mkdir -p $(B)
	$(CC) $(CFLAGS) -o $@ core/session.c test/board_model.c test/emulator_model.c test/test_session.c -lm

$(B)/sim_board: $(CORE) core/link.c core/link.h test/sim_board.c test/emulator_model.c
	mkdir -p $(B)
	$(CC) $(CFLAGS) -o $@ core/session.c core/link.c test/board_model.c test/emulator_model.c test/sim_board.c -lm

RTL = $(EMULATOR)/src/tt_um_2amlogic_protocol_emulator.v $(addprefix $(EMULATOR)/rtl/,protocol_core.v protocol_program_memory.v \
      protocol_boot_rom.v protocol_engine_shim.v vendor/RM_IHPSG13_1P_256x16_c2_bm_bist.v vendor/RM_IHPSG13_1P_core_behavioral_bm_bist.v)

$(B)/rtl/Vemu__ALL.a: $(RTL)
	mkdir -p $(B)
	verilator --cc --build -j 4 -Wno-fatal -Wno-lint -Wno-style -DFUNCTIONAL --top-module tt_um_2amlogic_protocol_emulator --prefix Vemu \
	  -Mdir $(B)/rtl $(RTL) > $(B)/verilator.log 2>&1 || (tail -20 $(B)/verilator.log; exit 1)

VERILATED = $(shell verilator --getenv VERILATOR_ROOT)/include
RTL_C = core/session.c core/link.c test/board_model.c test/targets.c test/sim_board.c
RTL_LINK = $(CXX) -std=c++17 -O2 -pthread -Itest -I$(B)/rtl -isystem $(VERILATED) -isystem $(VERILATED)/vltstd

$(B)/rtl.stamp: $(RTL_C) $(CORE) core/link.h test/targets.h test/emulator_rtl.cpp test/test_rtl.cpp $(B)/rtl/Vemu__ALL.a
	mkdir -p $(B)/obj && cd $(B)/obj && $(CC) $(CFLAGS) -c $(addprefix $(CURDIR)/,$(RTL_C))
	cd $(B)/obj && ar rcs ../board.a session.o link.o board_model.o targets.o
	$(RTL_LINK) -o $(B)/test_rtl test/test_rtl.cpp test/emulator_rtl.cpp $(B)/board.a $(B)/rtl/*.a
	$(RTL_LINK) -o $(B)/sim_board_rtl $(B)/obj/sim_board.o test/emulator_rtl.cpp $(B)/board.a $(B)/rtl/*.a
	touch $@

test-rtl: $(B)/rtl.stamp
	$(B)/test_rtl $(EMULATOR)/firmware/build/swd_probe.hex

test-targets: $(B)/rtl.stamp
	python3 test/test_targets.py $(EMULATOR)

clean:
	rm -rf $(B)

.PHONY: test test-rtl test-targets clean
