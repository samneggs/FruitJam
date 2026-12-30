@ HardFault handler: saves the fault in the POWMAN scratch registers, which survive a restart, then restarts.
.syntax unified
.cpu cortex-m33
.thumb
    tst   lr, #4
    ite   eq
    mrseq r0, msp
    mrsne r0, psp
    ldr   r1, =0x401000B0
    ldr   r2, =0xC4A5D001       @ marker first, in case the stack itself is bad
    str   r2, [r1]
    str   r0, [r1, #24]
    ldr   r3, =0xE000ED28
    ldr   r2, [r3]              @ CFSR
    str   r2, [r1, #12]
    ldr   r2, [r3, #16]         @ BFAR
    str   r2, [r1, #16]
    ldr   r3, =0xD0000000
    ldr   r2, [r3]              @ core
    str   r2, [r1, #20]
    ldr   r2, [r0, #24]         @ PC
    str   r2, [r1, #4]
    ldr   r2, [r0, #20]         @ LR
    str   r2, [r1, #8]
    ldr   r2, [r0, #28]         @ xPSR: what was running
    str   r2, [r1, #28]
    ldr   r3, =0x400D8000
    mov   r2, #0x80000000       @ watchdog: restart now
    str   r2, [r3]
1:  b     1b
