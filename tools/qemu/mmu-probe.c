/*
 * Executed AArch64 architectural checks, not a simulated pmap result.
 * Does not replace XNU's own pmap tests or reproduce physical cache timing.
 * SPDX-License-Identifier: GPL-2.0-or-later
 */
typedef unsigned long u64;
typedef unsigned int u32;
#define PAGE 4096
#define ALIAS 0x80000000UL
#define DATA  0x48000000UL
#define LEAF  (3UL | (1UL << 10) | (3UL << 8) | (1UL << 11))
#define READ_SYS(r) ({ u64 v; __asm__ volatile("mrs %0, " #r : "=r"(v)); v; })
#define WRITE_SYS(r, v) __asm__ volatile("msr " #r ", %0" :: "r"((u64)(v)) : "memory")
#define BARRIER() __asm__ volatile("dsb ish; isb" ::: "memory")
static u64 l1[512] __attribute__((aligned(PAGE)));
static u64 l2[512] __attribute__((aligned(PAGE)));
static u64 l3[512] __attribute__((aligned(PAGE)));
static u64 other_l1[512] __attribute__((aligned(PAGE)));
static u64 other_l2[512] __attribute__((aligned(PAGE)));
static u64 other_l3[512] __attribute__((aligned(PAGE)));
volatile u64 fault_esr, fault_far, fault_count;
volatile u64 timer_fired[8], timer_irq_count[8];
static volatile u64 timer_ok[8], timer_elapsed[8][2];
static volatile u64 ready[8], done[8], observed[8], stage;
static volatile u64 mpidrs[8], mmfrs[8], frequencies[8], tcrs[8];
extern void _start(void);

static u64 semihost(u64 operation, const void *arg)
{
    register u64 x0 __asm__("x0") = operation;
    register const void *x1 __asm__("x1") = arg;
    __asm__ volatile("hlt #0xf000" : "+r"(x0) : "r"(x1) : "memory");
    return x0;
}

static void text(const char *s) { semihost(4, s); }
static void hex(u64 v)
{
    char s[19] = "0x0000000000000000";
    for (unsigned i = 0; i < 16; i++) s[17-i] = "0123456789abcdef"[(v >> (i*4)) & 15];
    text(s);
}

static void exit_probe(int code)
{
    u64 args[] = {0x20026, (u64)code};
    semihost(0x20, args);
    for (;;) __asm__ volatile("wfe");
}

static void check(int condition, const char *name)
{
    if (!condition) {
        text("FAIL "); text(name); text(" ESR="); hex(fault_esr);
        text(" FAR="); hex(fault_far); text("\n"); exit_probe(1);
    }
    text("PASS "); text(name); text("\n");
}

static void enable_mmu(u64 asid, u64 *root)
{
    /* 39-bit TTBR0/TTBR1, 4-KiB granules on both sides, 40-bit PA. */
    const u64 tcr = (2UL << 32) | (2UL << 30) | (3UL << 28) |
        (1UL << 26) | (1UL << 24) | (25UL << 16) |
        (3UL << 12) | (1UL << 10) | (1UL << 8) | 25;
    WRITE_SYS(mair_el1, 0xff);
    WRITE_SYS(tcr_el1, tcr);
    WRITE_SYS(ttbr0_el1, (asid << 48) | (u64)root);
    WRITE_SYS(ttbr1_el1, (asid << 48) | (u64)root);
    __asm__ volatile("dsb sy; tlbi vmalle1; dsb sy; isb" ::: "memory");
    WRITE_SYS(sctlr_el1, READ_SYS(sctlr_el1) | 1 | (1 << 2) | (1 << 12));
    __asm__ volatile("isb" ::: "memory");
}

static void remap(unsigned index, u64 value)
{
    u64 va = (ALIAS >> 12) + index;
    l3[index] = 0;
    __asm__ volatile("dsb ishst; tlbi vaae1is, %0; dsb ish; isb" :: "r"(va) : "memory");
    l3[index] = value;
    BARRIER();
}

static void wait_all(volatile u64 *slots)
{
    u64 start = READ_SYS(cntpct_el0);
    for (unsigned i = 1; i < 8; i++) {
        while (!slots[i]) {
            if (READ_SYS(cntpct_el0) - start > 130000000UL)
                check(0, "secondary CPU completion deadline");
            __asm__ volatile("yield" ::: "memory");
        }
    }
    BARRIER();
}

static void timer_probe(u64 cpu)
{
    volatile u32 *redist = (volatile u32 *)(0x0c100000UL + cpu * 0x20000);
    redist[0x14 / 4] = 0; /* GICR_WAKER: wake this redistributor. */
    while (redist[0x14 / 4] & 4) __asm__ volatile("yield");
    redist[(0x10000 + 0x80) / 4] = (1U << 27) | (1U << 30);
    redist[(0x10000 + 0x100) / 4] = (1U << 27) | (1U << 30);
    WRITE_SYS(icc_sre_el1, 1);
    __asm__ volatile("isb" ::: "memory");
    WRITE_SYS(icc_pmr_el1, 0xff);
    WRITE_SYS(icc_ctlr_el1, 0);
    WRITE_SYS(icc_igrpen1_el1, 1);
    BARRIER();
    for (unsigned type = 0; type < 2; type++) {
        __asm__ volatile("msr daifset, #2" ::: "memory");
        timer_irq_count[cpu] = 0;
        u64 start = READ_SYS(cntpct_el0);
        u64 deadline = start + 13001;
        if (type) {
            WRITE_SYS(cntv_cval_el0, deadline);
            WRITE_SYS(cntv_ctl_el0, 1);
        } else {
            WRITE_SYS(cntp_cval_el0, deadline);
            WRITE_SYS(cntp_ctl_el0, 1);
        }
        /* A pending, masked IRQ wakes WFI; unmask only after returning.
         * This avoids a load/WFI race after the handler disables its timer. */
        __asm__ volatile("isb; wfi; msr daifclr, #2; isb" ::: "memory");
        while (!timer_irq_count[cpu]) __asm__ volatile("yield" ::: "memory");
        timer_elapsed[cpu][type] = timer_fired[cpu] - start;
        if (timer_irq_count[cpu] == 1 && timer_fired[cpu] >= deadline &&
            timer_elapsed[cpu][type] < 13000000)
            timer_ok[cpu] |= 1UL << type;
    }
    __asm__ volatile("msr daifset, #2" ::: "memory");
}

void probe_main(u64 cpu)
{
    if (cpu) {
        timer_probe(cpu);
        enable_mmu(1, l1);
        mpidrs[cpu] = READ_SYS(mpidr_el1);
        mmfrs[cpu] = READ_SYS(id_aa64mmfr0_el1);
        frequencies[cpu] = READ_SYS(cntfrq_el0);
        tcrs[cpu] = READ_SYS(tcr_el1);
        observed[cpu] = *(volatile u64 *)ALIAS; /* warm this CPU's TLB */
        BARRIER(); ready[cpu] = 1; BARRIER();
        while (!stage) __asm__ volatile("yield" ::: "memory");
        BARRIER();
        observed[cpu] = *(volatile u64 *)ALIAS;
        BARRIER(); done[cpu] = 1; BARRIER();
        for (;;) __asm__ volatile("wfe");
    }

    mpidrs[0] = READ_SYS(mpidr_el1);
    mmfrs[0] = READ_SYS(id_aa64mmfr0_el1);
    frequencies[0] = READ_SYS(cntfrq_el0);
    check(*(volatile u32 *)0x10006180 == 0x434c &&
          *(volatile u32 *)0x1020023c == 0,
          "SPM snapshots reflect boot CPU only before PSCI");
    check(((READ_SYS(midr_el1) >> 4) & 0xfff) == 0xd03, "Cortex-A53 MIDR");
    check(((mmfrs[0] >> 28) & 15) == 0 && ((mmfrs[0] >> 24) & 15) == 0 &&
          ((mmfrs[0] >> 20) & 15) == 0, "4K and 64K supported; 16K unsupported");
    check(frequencies[0] == 13000000, "13 MHz CNTFRQ");
    *(volatile u32 *)0x0c000000 = 0x12; /* ARE_NS and Group 1 enabled. */
    BARRIER();
    timer_probe(0);

    /* Device-nGnRnE for low MMIO, normal WB for boot/data and test leaves. */
    l1[0] = 1 | (1 << 10) | (1 << 2);
    l1[1] = 0x40000000UL | 1 | (1 << 10) | (3 << 8); /* identity boot/data */
    l1[2] = (u64)l2 | 3;
    l2[0] = (u64)l3 | 3;
    for (unsigned i = 0; i < 4; i++) {
        l3[i] = (DATA + i * PAGE) | LEAF;
        *(volatile u64 *)(DATA + i * PAGE) = 0xabc000 + i;
    }
    BARRIER();
    enable_mmu(1, l1);
    tcrs[0] = READ_SYS(tcr_el1);
    for (unsigned i = 0; i < 4; i++)
        check(*(volatile u64 *)(ALIAS + i * PAGE) == 0xabc000 + i,
              "independent 4K leaf within 16K group");
    check(*(volatile u64 *)0xffffff8080000000UL == 0xabc000,
          "TTBR1 high-half 4K translation");

    remap(0, (DATA + PAGE) | LEAF);
    check(*(volatile u64 *)ALIAS == 0xabc001, "break-before-make and local TLBI");
    remap(0, DATA | LEAF | (1 << 7)); /* EL1 read-only */
    fault_count = 0;
    __asm__ volatile("str xzr, [%0]" :: "r"(ALIAS) : "memory");
    check(fault_count == 1 && (fault_esr >> 26) == 0x25 &&
          (fault_esr & 63) == 15 && fault_far == ALIAS &&
          *(volatile u64 *)DATA == 0xabc000, "read-only leaf raises L3 permission fault");
    remap(0, DATA | LEAF | (1UL << 53)); /* PXN */
    fault_count = 0;
    __asm__ volatile("blr %0" :: "r"(ALIAS) : "x30", "memory");
    check(fault_count == 1 && (fault_esr >> 26) == 0x21 &&
          (fault_esr & 63) == 15 && fault_far == ALIAS, "PXN leaf prevents execution");
    remap(0, 0);
    fault_count = 0;
    __asm__ volatile("ldr xzr, [%0]" :: "r"(ALIAS) : "memory");
    check(fault_count == 1 && (fault_esr & 63) == 7 && fault_far == ALIAS,
          "invalid leaf raises L3 translation fault");
    remap(0, DATA | LEAF);

    other_l1[0] = l1[0]; other_l1[1] = l1[1]; other_l1[2] = (u64)other_l2 | 3;
    other_l2[0] = (u64)other_l3 | 3; other_l3[0] = (DATA + PAGE) | LEAF;
    BARRIER();
    WRITE_SYS(ttbr0_el1, (2UL << 48) | (u64)other_l1);
    __asm__ volatile("isb" ::: "memory");
    check(*(volatile u64 *)ALIAS == 0xabc001, "ASID 2 independent address space");
    WRITE_SYS(ttbr0_el1, (1UL << 48) | (u64)l1);
    __asm__ volatile("isb" ::: "memory");
    check(*(volatile u64 *)ALIAS == 0xabc000, "ASID 1 restored without global flush");

    for (u64 i = 1; i < 8; i++) {
        register u64 x0 __asm__("x0") = 0xc4000003;
        register u64 x1 __asm__("x1") = (i / 4) * 0x100 + i % 4;
        register u64 x2 __asm__("x2") = (u64)_start;
        register u64 x3 __asm__("x3") = 0;
        __asm__ volatile("smc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3) : "memory");
        check(x0 == 0, "PSCI SMC CPU_ON");
    }
    wait_all(ready);
    for (unsigned i = 1; i < 8; i++)
        check(observed[i] == 0xabc000, "secondary CPU warms original 4K mapping");
    remap(0, (DATA + 3 * PAGE) | LEAF);
    stage = 1; BARRIER();
    wait_all(done);
    check(*(volatile u32 *)0x10006180 == 0xfdf4c &&
          *(volatile u32 *)0x1020003c == 0xf000 &&
          *(volatile u32 *)0x1020023c == 0xf000,
          "SPM snapshots follow actual PSCI startup of all eight CPUs");
    for (unsigned i = 1; i < 8; i++)
        check(observed[i] == 0xabc003, "TLBI broadcast reaches secondary CPU");
    for (unsigned i = 0; i < 8; i++) {
        check(timer_ok[i] & 1, "physical timer IRQ wakes WFI after CVAL on CPU");
        check(timer_ok[i] & 2, "virtual timer IRQ wakes WFI after CVAL on CPU");
        check((mpidrs[i] & 0xffff) == (i / 4) * 0x100 + i % 4 &&
              mmfrs[i] == mmfrs[0] && frequencies[i] == frequencies[0] &&
              tcrs[i] == tcrs[0], "CPU affinity, MMFR, CNTFRQ and TCR match");
        text("CPU "); hex(i); text(" MPIDR="); hex(mpidrs[i]);
        text(" MMFR0="); hex(mmfrs[i]); text(" TCR="); hex(tcrs[i]); text("\n");
        text("TIMER CPU "); hex(i); text(" physical_ticks="); hex(timer_elapsed[i][0]);
        text(" virtual_ticks="); hex(timer_elapsed[i][1]); text("\n");
    }
    text("ALL CHECKS PASSED\n");
    exit_probe(0);
}
