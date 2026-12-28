# cmake -S rp2350 -B build/rp2350 -DPICO_SDK_PATH=<pico-sdk 2.3.1> && cmake --build build/rp2350
cmake_minimum_required(VERSION 3.13)
set(PICO_BOARD workbench_io)
list(APPEND PICO_BOARD_HEADER_DIRS ${CMAKE_CURRENT_LIST_DIR}/boards)
include(${PICO_SDK_PATH}/pico_sdk_init.cmake)
project(workbench_io C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(workbench_io main.c io_rp2350.c ../core/session.c)
target_compile_options(workbench_io PRIVATE -Wall -Wextra)
target_link_libraries(workbench_io pico_stdlib hardware_adc hardware_clocks)
pico_minimize_runtime(workbench_io)
