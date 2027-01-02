# make test                      session tests and the Python tool against a simulated board, needs only a C compiler and Python
# make test-rtl EMULATOR=<path>  the same board with the emulator's real design inside, needs Verilator and a clone of
#                                sg13cmos5l-protocol-emulator
# make test-targets EMULATOR=<path>  whole I2C, SWD, SPI, JTAG and UART transactions with simulated targets: the emulator's
#                                host_txn.py builds the I2C and SWD programs, and its shipped SPI, JTAG and UART images run unchanged
CFLAGS = -std=c11 -O2 -Wall -Wextra -Werror
B = build
# The light microcontroller's portable half. The simulated board runs it too
LIGHTS = lights/panel.c lights/panel.h lights/practice.c lights/practice.h core/light_frame.h
PANEL = lights/panel.c lights/practice.c
CORE = core/session.c core/session.h core/sense.c core/sense.h core/lights.c core/lights.h core/pins.h core/io.h test/board_model.c test/board_model.h $(LIGHTS)

test: $(B)/test_session $(B)/test_bus $(B)/test_lights $(B)/sim_board
	python3 test/check_pins.py
	$(B)/test_session
	$(B)/test_bus
	$(B)/test_lights
	python3 test/test_host.py

$(B)/test_session: $(CORE) test/test_session.c test/emulator_model.c
	mkdir -p $(B)
	$(CC) $(CFLAGS) -o $@ core/session.c core/sense.c core/lights.c $(PANEL) test/board_model.c test/emulator_model.c test/test_session.c -lm

# The sensing bus bit by bit, against slaves that follow each edge
$(B)/test_bus: core/i2c_bus.c core/sense.c core/sense.h core/io.h core/pins.h test/test_bus.c
	mkdir -p $(B)
	$(CC) $(CFLAGS) -o $@ core/i2c_bus.c core/sense.c test/test_bus.c -lm

$(B)/sim_board: $(CORE) core/link.c core/link.h test/sim_board.c test/emulator_model.c
	mkdir -p $(B)
	$(CC) $(CFLAGS) -o $@ core/session.c core/sense.c core/link.c core/lights.c $(PANEL) test/board_model.c test/emulator_model.c test/sim_board.c -lm

# The light microcontroller: its portable half, tested here, and the image for the chip (make lights)
$(B)/test_lights: $(LIGHTS) test/test_lights.c
	mkdir -p $(B)
	$(CC) $(CFLAGS) -o $@ lights/panel.c lights/practice.c test/test_lights.c

ARM = arm-none-eabi-
lights: $(B)/lights.elf
$(B)/lights.elf: $(LIGHTS) lights/main.c lights/pins.h lights/stm32c031.h lights/lights.ld
	mkdir -p $(B)
	$(ARM)gcc -mcpu=cortex-m0plus -mthumb -std=c11 -Os -Wall -Wextra -Werror -ffreestanding -fno-tree-loop-distribute-patterns -nostdlib -ffunction-sections -Wl,--gc-sections \
	  -T lights/lights.ld -o $@ lights/main.c lights/panel.c lights/practice.c -lgcc
	$(ARM)objcopy -O ihex $@ $(B)/lights.hex
	$(ARM)size $@

RTL = $(EMULATOR)/src/tt_um_2amlogic_protocol_emulator.v $(addprefix $(EMULATOR)/rtl/,protocol_core.v protocol_program_memory.v \
      protocol_boot_rom.v protocol_engine_shim.v vendor/RM_IHPSG13_1P_256x16_c2_bm_bist.v vendor/RM_IHPSG13_1P_core_behavioral_bm_bist.v)

$(B)/rtl/Vemu__ALL.a: $(RTL)
	mkdir -p $(B)
	verilator --cc --build -j 4 -Wno-fatal -Wno-lint -Wno-style -DFUNCTIONAL --top-module tt_um_2amlogic_protocol_emulator --prefix Vemu \
	  -Mdir $(B)/rtl $(RTL) > $(B)/verilator.log 2>&1 || (tail -20 $(B)/verilator.log; exit 1)

VERILATED = $(shell verilator --getenv VERILATOR_ROOT)/include
RTL_CXX = $(CXX) -std=c++17 -O2 -pthread -Itest -I$(B)/rtl -isystem $(VERILATED) -isystem $(VERILATED)/vltstd
RTL_HDRS = $(filter %.h,$(CORE)) core/link.h test/targets.h
# What both RTL executables link, and what only the simulated board adds
RTL_OBJ = $(addprefix $(B)/obj/,core/session.o core/sense.o core/lights.o $(PANEL:.c=.o) test/board_model.o test/targets.o test/emulator_rtl.o)
SIM_OBJ = $(addprefix $(B)/obj/,core/link.o test/sim_board.o)

$(filter-out %/emulator_rtl.o,$(RTL_OBJ)) $(SIM_OBJ): $(B)/obj/%.o: %.c $(RTL_HDRS)
	mkdir -p $(@D)
	$(CC) $(CFLAGS) -c -o $@ $<

# The adapter and test_rtl.cpp include headers that Verilator writes, so both wait for its archive
$(B)/obj/test/emulator_rtl.o: test/emulator_rtl.cpp $(RTL_HDRS) $(B)/rtl/Vemu__ALL.a
	mkdir -p $(@D)
	$(RTL_CXX) -c -o $@ $<

$(B)/test_rtl: test/test_rtl.cpp $(RTL_OBJ) $(RTL_HDRS) $(B)/rtl/Vemu__ALL.a
	$(RTL_CXX) -o $@ test/test_rtl.cpp $(RTL_OBJ) $(B)/rtl/*.a

$(B)/sim_board_rtl: $(SIM_OBJ) $(RTL_OBJ) $(B)/rtl/Vemu__ALL.a
	$(RTL_CXX) -o $@ $(SIM_OBJ) $(RTL_OBJ) $(B)/rtl/*.a

test-rtl: $(B)/test_rtl
	$(B)/test_rtl $(EMULATOR)/firmware/build/swd_probe.hex

test-targets: $(B)/sim_board_rtl
	python3 test/test_targets.py $(EMULATOR)

clean:
	rm -rf $(B)

.PHONY: test lights test-rtl test-targets clean
