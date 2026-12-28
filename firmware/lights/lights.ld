/* STM32C031x6: 32 KB flash, 12 KB RAM (DS13867 Rev 4 p1) */
MEMORY { FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 32K  RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 12K }
ENTRY(reset)
stack_top = ORIGIN(RAM) + LENGTH(RAM);
SECTIONS {
  .text : { KEEP(*(.vectors)) *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  .data : { data_start = .; *(.data*) . = ALIGN(4); data_end = .; } > RAM AT > FLASH
  data_load = LOADADDR(.data);
  .bss (NOLOAD) : { bss_start = .; *(.bss*) *(COMMON) . = ALIGN(4); bss_end = .; } > RAM
  /DISCARD/ : { *(.ARM.exidx*) *(.comment*) *(.note*) }
}
