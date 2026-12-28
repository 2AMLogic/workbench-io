# make test                      session tests and the Python tool against a simulated board, needs only a C compiler and Python
# make test-rtl EMULATOR=<path>  the same board with the emulator's real design inside, needs Verilator and a clone of
#                                sg13cmos5l-protocol-emulator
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

test-rtl: $(CORE) test/test_rtl.cpp
	mkdir -p $(B)
	$(CC) $(CFLAGS) -c -o $(B)/session.o core/session.c
	$(CC) $(CFLAGS) -c -o $(B)/board_model.o test/board_model.c
	verilator --cc --exe --build -j 4 -Wno-fatal -Wno-lint -Wno-style -DFUNCTIONAL --top-module tt_um_2amlogic_protocol_emulator --prefix Vemu \
	  -Mdir $(B)/rtl -CFLAGS "-I$(CURDIR)/test" -o test_rtl $(RTL) $(CURDIR)/test/test_rtl.cpp $(CURDIR)/$(B)/session.o $(CURDIR)/$(B)/board_model.o > $(B)/verilator.log 2>&1 \
	  || (tail -20 $(B)/verilator.log; exit 1)
	$(B)/rtl/test_rtl $(EMULATOR)/firmware/build/swd_probe.hex $(PROGRAMS)

clean:
	rm -rf $(B)

.PHONY: test test-rtl clean
