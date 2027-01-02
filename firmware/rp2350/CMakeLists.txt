# cmake -S rp2350 -B build/rp2350 -DPICO_SDK_PATH=<pico-sdk 2.3.1> && cmake --build build/rp2350
cmake_minimum_required(VERSION 3.13)
set(PICO_BOARD workbench_io)
list(APPEND PICO_BOARD_HEADER_DIRS ${CMAKE_CURRENT_LIST_DIR}/boards)
include(${PICO_SDK_PATH}/pico_sdk_init.cmake)
project(workbench_io C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

set(SOURCES main.c io_rp2350.c ../core/session.c ../core/sense.c ../core/i2c_bus.c ../core/link.c ../core/lights.c)
add_executable(workbench_io ${SOURCES})
target_compile_options(workbench_io PRIVATE -Wall -Wextra)
# Only this repo's files: the SDK's libraries and TinyUSB compile as part of this target too
set_source_files_properties(${SOURCES} PROPERTIES COMPILE_FLAGS -Werror)
target_link_libraries(workbench_io pico_stdlib hardware_adc hardware_clocks hardware_dma hardware_pio hardware_uart hardware_watchdog m)
pico_enable_stdio_usb(workbench_io 1)
pico_enable_stdio_uart(workbench_io 0)
pico_add_extra_outputs(workbench_io)   # .bin, .hex, .map and .dis; also .uf2 when picotool is in use
# The main loop services TinyUSB and the voltage monitor together, including during USB backpressure.
target_compile_definitions(workbench_io PRIVATE PICO_STDIO_USB_ENABLE_IRQ_BACKGROUND_TASK=0)
