/* Raw position-independent image: entry point first, code and constants together. */
ENTRY(entry)
SECTIONS
{
  .text : {
    KEEP(*(.first))
    *(.text .text.* .rodata .rodata.* .glue_7 .glue_7t)
    . = ALIGN(4);
  }
  .got  : { *(.got .got.*) }
  .data : { *(.data .data.* .init_array .init_array.* .ctors) }
  .bss  : { *(.bss .bss.* COMMON) }
  /DISCARD/ : { *(.comment .note* .ARM.attributes .ARM.exidx* .ARM.extab*) }
}
