/* Standalone EL1 test, separate from the XNU payload. */
.section .text.boot, "ax"
.global _start
_start:
    msr daifset, #15
    mrs x0, mpidr_el1
    and x1, x0, #0xff
    ubfx x0, x0, #8, #8
    add x0, x1, x0, lsl #2
    mov x1, #0x41000000
    sub x1, x1, x0, lsl #16
    mov sp, x1
    adr x1, vectors
    msr vbar_el1, x1
    isb
    bl probe_main
1:  wfe
    b 1b

.balign 2048
vectors:
.rept 5
    b probe_exception
    .balign 128
.endr
    b probe_timer_irq
    .balign 128
.rept 10
    b probe_exception
    .balign 128
.endr
probe_timer_irq:
    stp x14, x15, [sp, #-32]!
    stp x16, x17, [sp, #16]
    mrs x17, icc_iar1_el1
    cmp x17, #27
    b.eq 4f
    cmp x17, #30
    b.ne 5f
    msr cntp_ctl_el0, xzr
    b 6f
4:  msr cntv_ctl_el0, xzr
6:  mrs x16, cntpct_el0
    mrs x14, mpidr_el1
    and x15, x14, #0xff
    ubfx x14, x14, #8, #8
    add x14, x15, x14, lsl #2
    adrp x15, timer_fired
    add x15, x15, :lo12:timer_fired
    str x16, [x15, x14, lsl #3]
    adrp x15, timer_irq_count
    add x15, x15, :lo12:timer_irq_count
    ldr x16, [x15, x14, lsl #3]
    add x16, x16, #1
    str x16, [x15, x14, lsl #3]
5:  msr icc_eoir1_el1, x17
    dsb sy
    ldp x16, x17, [sp, #16]
    ldp x14, x15, [sp], #32
    eret

probe_exception:
    sub sp, sp, #32
    stp x16, x17, [sp]
    adrp x17, fault_esr
    mrs x16, esr_el1
    str x16, [x17, :lo12:fault_esr]
    adrp x17, fault_far
    mrs x16, far_el1
    str x16, [x17, :lo12:fault_far]
    adrp x17, fault_count
    ldr x16, [x17, :lo12:fault_count]
    add x16, x16, #1
    str x16, [x17, :lo12:fault_count]
    mrs x16, esr_el1
    lsr x16, x16, #26
    cmp x16, #0x21
    b.eq 2f
    mrs x16, elr_el1
    add x16, x16, #4
    b 3f
2:  mov x16, x30
3:  msr elr_el1, x16
    ldp x16, x17, [sp]
    add sp, sp, #32
    eret
