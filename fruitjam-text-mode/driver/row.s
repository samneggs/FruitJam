@ void draw_row(const u8 *ch, const u8 *attr, u32 n, u32 *dst, const RowArgs *k)
@   RowArgs: font, pal, pairs, step (bytes per scanline), height
@ Expands n cells to height (8 to 16) scanlines of RGB332. pairs[16] caches "4 pixels in the current
@ colors" for each glyph nibble; it is rebuilt only when the attribute changes.
@ INTERP=1 lets the SIO interpolators form the table addresses.
    .syntax unified
    .thumb
    .section .text.draw_row,"ax",%progbits
    .global draw_row
    .type draw_row, %function
    .balign 4
.macro out
    strd    r10, r11, [r9]
    add     r9, r6
.endm
.macro line g, hi, lo
    ubfx    r10, \g, #\hi, #4
    ubfx    r11, \g, #\lo, #4
    ldr     r10, [r5, r10, lsl #2]
    ldr     r11, [r5, r11, lsl #2]
    out
.endm
.macro two_plain g
    line    \g, 4, 0
    line    \g, 12, 8
.endm
.macro two_interp g                    @ two scanlines from the low 16 bits of g
    str     \g, [r5]            @ interp0 accum0
    str     \g, [r5, #0x40]     @ interp1 accum0
    ldr     r10, [r5, #0x20]    @ peek lanes: table addresses
    ldr     r11, [r5, #0x24]
    ldr     r10, [r10]
    ldr     r11, [r11]
    out
    ldr     r10, [r5, #0x60]
    ldr     r11, [r5, #0x64]
    ldr     r10, [r10]
    ldr     r11, [r11]
    out
.endm
.macro one g                    @ the last scanline of an odd height
.if INTERP
    str     \g, [r5]
    ldr     r10, [r5, #0x20]
    ldr     r11, [r5, #0x24]
    ldr     r10, [r10]
    ldr     r11, [r11]
    out
.else
    line    \g, 4, 0
.endif
.endm
.macro cells height, shift
    .balign 4
1:  ldrb    r10, [r1], #1
    cmp     r10, r7
    it      ne
    blne    colors
    ldrb    r10, [r0], #1
    add     r12, r4, r10, lsl #\shift
    mov     r9, r3
    .rept \height / 2
    ldrh    r8, [r12], #2
.if INTERP
    two_interp r8
.else
    two_plain r8
.endif
    .endr
    .if \height & 1
    ldrb    r8, [r12]
    one     r8
    .endif
    adds    r3, #8
    subs    r2, #1
    bne     1b
    pop     {r4-r11, pc}
.endm
draw_row:
    push    {r4-r11, lr}
    ldr     lr, [sp, #36]
    ldr     r4, [lr]            @ font
    ldr     r5, [lr, #8]        @ pairs
    ldr     r6, [lr, #12]       @ step
.if INTERP
    ldr     r12, =0xD0000080
    str     r5, [r12, #0x08]    @ base0, base1 of both
    str     r5, [r12, #0x0C]
    str     r5, [r12, #0x48]
    str     r5, [r12, #0x4C]
    movw    r10, #(2 | 2 << 5 | 5 << 10)        @ bits 4-7 -> 2-5
    str     r10, [r12, #0x2C]
    movw    r10, #(10 | 2 << 5 | 5 << 10)       @ bits 12-15
    str     r10, [r12, #0x6C]
    ldr     r10, =(30 | 2 << 5 | 5 << 10 | 1 << 16)     @ bits 0-3, lane 1 reads accum0
    str     r10, [r12, #0x30]
    ldr     r10, =(6 | 2 << 5 | 5 << 10 | 1 << 16)      @ bits 8-11
    str     r10, [r12, #0x70]
    mov     r5, r12
.endif
    ldr     r10, [lr, #16]
    mov     r7, #-1             @ attribute held in pairs
    subs    r10, #8
    cmp     r10, #8
    it      hi
    movhi   r10, #8
    tbh     [pc, r10, lsl #1]
9:  .hword  (row8 - 9b) / 2, (row9 - 9b) / 2, (row10 - 9b) / 2, (row11 - 9b) / 2, (row12 - 9b) / 2
    .hword  (row13 - 9b) / 2, (row14 - 9b) / 2, (row15 - 9b) / 2, (row16 - 9b) / 2
    .balign 4
row8:
    cells 8, 3
    .balign 4
row9:
    cells 9, 4
    .balign 4
row10:
    cells 10, 4
    .balign 4
row11:
    cells 11, 4
    .balign 4
row12:
    cells 12, 4
    .balign 4
row13:
    cells 13, 4
    .balign 4
row14:
    cells 14, 4
    .balign 4
row15:
    cells 15, 4
    .balign 4
row16:
    cells 16, 4

colors:                         @ rebuild pairs for attribute r10
    mov     r7, r10
    ldr     r12, [sp, #36]      @ RowArgs
    push    {r0-r3}
    ldr     r2, [r12, #4]       @ palette
    and     r0, r7, #15
    lsr     r1, r7, #4
    ldr     r0, [r2, r0, lsl #2]
    ldr     r1, [r2, r1, lsl #2]    @ r1 = bg
    eor     r0, r0, r1              @ r0 = fg ^ bg
    ldr     r2, [r12, #8]
    adr     r3, masks
    .rept 4
    ldmia   r3!, {r8, r9, r10, r11}
    and     r8, r8, r0
    and     r9, r9, r0
    and     r10, r10, r0
    and     r11, r11, r0
    eor     r8, r8, r1
    eor     r9, r9, r1
    eor     r10, r10, r1
    eor     r11, r11, r1
    stmia   r2!, {r8, r9, r10, r11}
    .endr
    pop     {r0-r3}
    bx      lr
    .balign 4
masks:
    .word 0x00000000, 0xFF000000, 0x00FF0000, 0xFFFF0000, 0x0000FF00, 0xFF00FF00, 0x00FFFF00, 0xFFFFFF00
    .word 0x000000FF, 0xFF0000FF, 0x00FF00FF, 0xFFFF00FF, 0x0000FFFF, 0xFF00FFFF, 0x00FFFFFF, 0xFFFFFFFF
    .ltorg
    .size draw_row, . - draw_row
