#!/usr/bin/env python3
"""Install opt-in rational ARM timer conversion in the pinned QEMU tree.

The default path and legacy virt machines retain upstream timer semantics.
Each exact source anchor is verified, including on repeated builds.
"""
from pathlib import Path
import sys


def replace(path, old, new):
    text = path.read_text()
    if new in text:
        return
    if text.count(old) != 1:
        raise RuntimeError(f'{path}: cannot uniquely locate exact-timer anchor')
    path.write_text(text.replace(old, new))


def apply(source):
    replace(source / 'target/arm/cpu.h',
            '    uint64_t gt_cntfrq_hz;',
            '    uint64_t gt_cntfrq_hz;\n    bool gt_cntfrq_exact; /* opt-in rational counter/deadlines */')
    replace(source / 'target/arm/cpu.h',
            'unsigned int gt_cntfrq_period_ns(ARMCPU *cpu);',
            'unsigned int gt_cntfrq_period_ns(ARMCPU *cpu);\n'
            'void gt_timer_mod(ARMCPU *cpu, QEMUTimer *timer, uint64_t ticks);')
    replace(source / 'target/arm/cpu.c',
            '    DEFINE_PROP_BOOL("backcompat-cntfrq", ARMCPU, backcompat_cntfrq, false),',
            '    DEFINE_PROP_BOOL("backcompat-cntfrq", ARMCPU, backcompat_cntfrq, false),\n'
            '    DEFINE_PROP_BOOL("x-exact-counter", ARMCPU, gt_cntfrq_exact, false),')
    replace(source / 'target/arm/cpu.c',
            '    if (!cpu->gt_cntfrq_hz) {',
            '    if (cpu->gt_cntfrq_exact &&\n'
            '        (!cpu->gt_cntfrq_hz || cpu->gt_cntfrq_hz > UINT32_MAX)) {\n'
            '        error_setg(errp, "x-exact-counter needs a nonzero 32-bit cntfrq");\n'
            '        return;\n'
            '    }\n\n    if (!cpu->gt_cntfrq_hz) {')
    replace(source / 'target/arm/helper.c',
            '    return qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / gt_cntfrq_period_ns(cpu);',
            '    if (cpu->gt_cntfrq_exact) {\n'
            '        return muldiv64(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL),\n'
            '                        cpu->gt_cntfrq_hz, NANOSECONDS_PER_SECOND);\n'
            '    }\n'
            '    return qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / gt_cntfrq_period_ns(cpu);')
    replace(source / 'target/arm/helper.c',
            'static void gt_update_gicv5_ppi(CPUARMState *env, int timeridx, bool level)',
            '''/* Match floor(ns * Hz / 1e9) with a ceiling deadline, without overflow.
 * Only opt-in boards use this conversion; timer_mod_ns bypasses the rounded
 * QEMUTimer scale. This keeps counter reads and IRQ deadlines true inverses.
 */
void gt_timer_mod(ARMCPU *cpu, QEMUTimer *timer, uint64_t ticks)
{
    if (!cpu->gt_cntfrq_exact) {
        timer_mod(timer, ticks);
        return;
    }
    uint64_t hz = cpu->gt_cntfrq_hz;
    uint64_t seconds = ticks / hz;
    if (seconds > INT64_MAX / NANOSECONDS_PER_SECOND) {
        timer_mod_ns(timer, INT64_MAX);
        return;
    }
    uint64_t ns = seconds * NANOSECONDS_PER_SECOND;
    uint64_t fraction = ((ticks % hz) * NANOSECONDS_PER_SECOND + hz - 1) / hz;
    timer_mod_ns(timer, fraction > INT64_MAX - ns ? INT64_MAX : ns + fraction);
}

static void gt_update_gicv5_ppi(CPUARMState *env, int timeridx, bool level)''')
    replace(source / 'target/arm/helper.c',
            '            timer_mod(cpu->gt_timer[timeridx], nexttick);',
            '            gt_timer_mod(cpu, cpu->gt_timer[timeridx], nexttick);')
    # WFE event streams share the architectural counter. A53 has no WFxT,
    # but those paths also need the same inverse if another board opts in.
    path = source / 'target/arm/tcg/op_helper.c'
    text = path.read_text()
    for value in ('nexttick', 'next_event'):
        old = f'timer_mod(cpu->wfxt_timer, {value});'
        new = f'gt_timer_mod(cpu, cpu->wfxt_timer, {value});'
        if old in text:
            text = text.replace(old, new)
        elif new not in text:
            raise RuntimeError(f'{path}: no WFxT/event-stream timer anchor')
    path.write_text(text)


if __name__ == '__main__':
    apply(Path(sys.argv[1]))
