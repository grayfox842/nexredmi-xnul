/*
 * Redmi 9C (angelica/MT6765), post-LK XNU bring-up machine.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Address/affinity/timer data: angelica stock DT and tools/mkadt.py.
 * This is an independent MachineState, not a renamed virt machine.  It
 * intentionally has no virt PCI, virtio, PL011, RTC, flash or GIC aliases.
 * The boot boundary is nonsecure EL1 after firmware has initialized DRAM;
 * QEMU supplies the PSCI SMC service. EL2/EL3 firmware, the DRAM controller,
 * cache timing/coherency, DVFS, DSI, PowerVR and other SoC blocks are not
 * modeled. Unimplemented MMIO remains unmapped, never fake success RAM.
 */

#include "qemu/osdep.h"
#include "qapi/error.h"
#include "qapi/visitor.h"
#include "qemu/error-report.h"
#include "qemu/module.h"
#include "qemu/log.h"
#include "qemu/units.h"
#include "qemu/timer.h"
#include "qobject/qlist.h"
#include "hw/core/boards.h"
#include "hw/core/qdev-properties.h"
#include "hw/core/sysbus.h"
#include "hw/arm/boot.h"
#include "hw/arm/machines-qom.h"
#include "hw/intc/arm_gicv3_common.h"
#include "system/address-spaces.h"
#include "system/reset.h"
#include "target/arm/cpu.h"
#include "target/arm/gtimer.h"
#include "target/arm/internals.h"

#define TYPE_MT6765_ANGELICA MACHINE_TYPE_NAME("mt6765-angelica")
#define ANGELICA_DRAM_BASE UINT64_C(0x40000000)
#define ANGELICA_GICD      UINT64_C(0x0c000000)
#define ANGELICA_GICR      UINT64_C(0x0c100000)
#define ANGELICA_CNTFRQ    13000000
#define ANGELICA_SPI_COUNT 256

typedef struct AngelicaMachineState AngelicaMachineState;
typedef struct AngelicaControlWindow {
    MemoryRegion mmio;
    hwaddr base;
    AngelicaMachineState *machine;
} AngelicaControlWindow;

struct AngelicaMachineState {
    MachineState parent_obj;
    AngelicaControlWindow control[8];
    uint32_t armpll_con0, armpll_con1, armpll_con3;
};

/*
 * The kernel reads these NS snapshots around the native PSCI CPU_ON call.
 * SPM register layout: MT6765 mtk_spm_reg.h; boot-state encodings and CPU
 * status bits: the project's saved eight-core hardware boot trace. This is
 * a limited post-firmware register model, not an ATF/SPMC implementation.
 * Secure power registers are read-only to the guest. CPU state is taken
 * from QEMU's PSCI state, never from a fabricated "all CPUs on" mask.
 */
static uint32_t angelica_power_mask(void)
{
    uint32_t mask = 0;
    for (unsigned int i = 0; i < current_machine->smp.cpus; i++) {
        if (ARM_CPU(qemu_get_cpu(i))->power_state != PSCI_OFF) {
            mask |= 1U << i;
        }
    }
    return mask;
}

static MemTxResult angelica_control_read(void *opaque, hwaddr offset,
                                        uint64_t *data, unsigned int size,
                                        MemTxAttrs attrs)
{
    AngelicaControlWindow *window = opaque;
    AngelicaMachineState *s = window->machine;
    hwaddr pa = window->base + offset;
    uint32_t mask = angelica_power_mask();
    bool cluster1 = mask & 0xf0;
    uint32_t power = 0x14c | ((mask & 15) << 9) | ((mask >> 4) << 16) |
                     ((mask & 15) ? 1U << 14 : 0) | (cluster1 ? 1U << 15 : 0);

    switch (pa) {
    case 0x10006180: case 0x10006184: *data = power; break;
    case 0x10006188: case 0x1000618c: *data = 0; break;
    case 0x10006000: *data = 3; break;
    case 0x10006204: case 0x10006208: *data = 0xd0001045; break;
    case 0x10006218: *data = cluster1 ? 0xd10011a7 : 0x110011a3; break;
    case 0x1000621c: *data = cluster1 ? 0xd10001b7 : 0x110001b3; break;
    case 0x10001258: *data = cluster1 ? 0xf1fc0044 : 0xf9fcc844; break;
    case 0x1020003c: *data = (mask & 15) << 12; break;
    case 0x1020023c: *data = (mask >> 4) << 12; break;
    case 0x10200788: *data = 0x3a00203b; break;
    case 0x1020078c: *data = cluster1 ? 0x3a40c043 : 0x0640c043; break;
    case 0x10201c30: *data = 0x0070f9ba; break;
    case 0x10203c30: *data = cluster1 ? 0x0070f9ba : 0; break;
    case 0x10201638: *data = 0x00011000; break;
    case 0x10203638: *data = cluster1 ? 0x00010000 : 0; break;
    case 0x10203c00: *data = cluster1 ? 0x3f3f3f3f : 0; break;
    case 0x1000c20c: *data = s->armpll_con0; break;
    case 0x1000c210: *data = s->armpll_con1; break;
    case 0x1000c218: *data = s->armpll_con3; break;
    case 0x10007000: case 0x1000700c: case 0x10007018:
    case 0x100062b4: case 0x100062b8: case 0x10006258: case 0x1000625c:
    case 0x10006560: case 0x10200288: case 0x10201c34:
    case 0x10203c04: case 0x10203c08: case 0x10226000:
        *data = 0; break;
    case 0x10200038: case 0x10200238:
        /* ATF's private trampoline is not part of this post-LK boot path. */
        qemu_log_mask(LOG_UNIMP, "angelica: secure boot-address snapshot unavailable at 0x%" HWADDR_PRIx "\n", pa);
        *data = 0; break;
    default:
        qemu_log_mask(LOG_UNIMP, "angelica: unsupported control read at 0x%" HWADDR_PRIx "\n", pa);
        return MEMTX_ERROR;
    }
    return MEMTX_OK;
}

static MemTxResult angelica_control_write(void *opaque, hwaddr offset,
                                         uint64_t data, unsigned int size,
                                         MemTxAttrs attrs)
{
    AngelicaControlWindow *window = opaque;
    AngelicaMachineState *s = window->machine;
    hwaddr pa = window->base + offset;
    switch (pa) {
    case 0x1000c20c: s->armpll_con0 = data & ~0x00800000U; return MEMTX_OK;
    case 0x1000c210: s->armpll_con1 = data & ~0x80000000U; return MEMTX_OK;
    case 0x1000c218:
        s->armpll_con3 = (data & 3) | ((data & 1) ? 0x80000000U : 0);
        return MEMTX_OK;
    default:
        qemu_log_mask(LOG_UNIMP, "angelica: NS control write dropped at 0x%" HWADDR_PRIx " = 0x%" PRIx64 "\n", pa, data);
        return MEMTX_OK;
    }
}

static const MemoryRegionOps angelica_control_ops = {
    .read_with_attrs = angelica_control_read,
    .write_with_attrs = angelica_control_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 4, .max_access_size = 4 },
};

static void angelica_reset_control(void *opaque)
{
    AngelicaMachineState *s = opaque;
    s->armpll_con0 = 0x190;
    s->armpll_con1 = 0;
    s->armpll_con3 = 2;
}

static void angelica_reset_cpu(void *opaque)
{
    cpu_reset(CPU(opaque));
}

static void angelica_virtual_clock(Object *obj, Visitor *visitor,
                                   const char *name, void *opaque, Error **errp)
{
    uint64_t value = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    visit_type_uint64(visitor, name, &value, errp);
}

static void angelica_counter(Object *obj, Visitor *visitor,
                             const char *name, void *opaque, Error **errp)
{
    uint64_t value = gt_get_countervalue(&ARM_CPU(obj)->env);
    visit_type_uint64(visitor, name, &value, errp);
}

static void angelica_init(MachineState *ms)
{
    AngelicaMachineState *s = (AngelicaMachineState *)ms;
    MemoryRegion *memory = get_system_memory();
    unsigned int ncpu = ms->smp.cpus;
    DeviceState *gic;
    SysBusDevice *gicbus;
    QList *redistributors;

    if (strcmp(ms->cpu_type, ARM_CPU_TYPE_NAME("cortex-a53"))) {
        error_report("mt6765-angelica requires cortex-a53");
        exit(1);
    }
    if (ms->ram_size < 2 * GiB || ms->ram_size > 4 * GiB) {
        error_report("mt6765-angelica supports 2..4 GiB of DRAM");
        exit(1);
    }
    if (ms->kernel_filename || ms->firmware || ms->dtb) {
        error_report("mt6765-angelica boots a post-LK payload with -device loader");
        exit(1);
    }
    memory_region_add_subregion(memory, ANGELICA_DRAM_BASE, ms->ram);
    object_property_add(OBJECT(ms), "angelica-virtual-clock-ns", "uint64",
                        angelica_virtual_clock, NULL, NULL, NULL);

    const hwaddr controls[] = {0x10001000, 0x1000c000, 0x10006000, 0x10007000,
                               0x10200000, 0x10201000, 0x10203000, 0x10226000};
    for (unsigned int i = 0; i < ARRAY_SIZE(controls); i++) {
        AngelicaControlWindow *w = &s->control[i];
        w->base = controls[i];
        w->machine = s;
        g_autofree char *name = g_strdup_printf("mt6765.smp-control.%x", (unsigned)w->base);
        memory_region_init_io(&w->mmio, OBJECT(ms), &angelica_control_ops, w, name, 0x1000);
        memory_region_add_subregion(memory, w->base, &w->mmio);
    }
    qemu_register_reset(angelica_reset_control, s);

    for (unsigned int i = 0; i < ncpu; i++) {
        Object *obj = object_new(ms->cpu_type);
        g_autofree char *name = g_strdup_printf("cpu%u", i);
        object_property_add_child(OBJECT(ms), name, obj);
        object_property_set_int(obj, "mp-affinity", (i / 4) * 0x100 + i % 4,
                                &error_fatal);
        /* Firmware services are provided by QEMU, guest executes at EL1. */
        object_property_set_bool(obj, "has_el2", false, &error_fatal);
        object_property_set_bool(obj, "has_el3", false, &error_fatal);
        object_property_set_int(obj, "cntfrq", ANGELICA_CNTFRQ, &error_fatal);
        object_property_set_bool(obj, "x-exact-counter", true, &error_fatal);
        object_property_set_int(obj, "psci-conduit", QEMU_PSCI_CONDUIT_SMC,
                                &error_fatal);
        object_property_set_bool(obj, "start-powered-off", i != 0, &error_fatal);
        object_property_set_link(obj, "memory", OBJECT(memory), &error_fatal);
        qdev_realize(DEVICE(obj), NULL, &error_fatal);
        /* Read-only paused-QMP evidence of the actual guest MMU setup. */
        CPUARMState *env = &ARM_CPU(obj)->env;
        object_property_add_uint64_ptr(obj, "angelica-tcr-el1", &env->cp15.tcr_el[1], OBJ_PROP_FLAG_READ);
        object_property_add_uint64_ptr(obj, "angelica-ttbr0-el1", &env->cp15.ttbr0_el[1], OBJ_PROP_FLAG_READ);
        object_property_add_uint64_ptr(obj, "angelica-ttbr1-el1", &env->cp15.ttbr1_el[1], OBJ_PROP_FLAG_READ);
        object_property_add_uint64_ptr(obj, "angelica-sctlr-el1", &env->cp15.sctlr_el[1], OBJ_PROP_FLAG_READ);
        object_property_add(obj, "angelica-counter", "uint64",
                            angelica_counter, NULL, NULL, NULL);
        qemu_register_reset(angelica_reset_cpu, obj);
        object_unref(obj);
    }

    gic = qdev_new("arm-gicv3");
    object_property_add_child(OBJECT(ms), "gic", OBJECT(gic));
    qdev_prop_set_uint32(gic, "revision", 3);
    qdev_prop_set_uint32(gic, "num-cpu", ncpu);
    qdev_prop_set_uint32(gic, "num-irq", ANGELICA_SPI_COUNT + 32);
    qdev_prop_set_bit(gic, "has-security-extensions", false);
    redistributors = qlist_new();
    qlist_append_int(redistributors, ncpu);
    qdev_prop_set_array(gic, "redist-region-count", redistributors);
    gicbus = SYS_BUS_DEVICE(gic);
    sysbus_realize_and_unref(gicbus, &error_fatal);
    sysbus_mmio_map(gicbus, 0, ANGELICA_GICD);
    sysbus_mmio_map(gicbus, 1, ANGELICA_GICR);

    for (unsigned int i = 0; i < ncpu; i++) {
        DeviceState *cpu = DEVICE(qemu_get_cpu(i));
        int base = ANGELICA_SPI_COUNT + i * 32;
        const int timer_irq[] = {
            [GTIMER_PHYS] = 30,
            [GTIMER_VIRT] = 27,
            [GTIMER_HYP] = 26,
            [GTIMER_SEC] = 29,
        };
        for (unsigned int t = 0; t < ARRAY_SIZE(timer_irq); t++) {
            qdev_connect_gpio_out(cpu, t, qdev_get_gpio_in(gic, base + timer_irq[t]));
        }
        qdev_connect_gpio_out_named(cpu, "gicv3-maintenance-interrupt", 0,
                                    qdev_get_gpio_in(gic, base + 25));
        qdev_connect_gpio_out_named(cpu, "pmu-interrupt", 0,
                                    qdev_get_gpio_in(gic, base + 23));
        sysbus_connect_irq(gicbus, i, qdev_get_gpio_in(cpu, ARM_CPU_IRQ));
        sysbus_connect_irq(gicbus, i + ncpu, qdev_get_gpio_in(cpu, ARM_CPU_FIQ));
        sysbus_connect_irq(gicbus, i + 2 * ncpu, qdev_get_gpio_in(cpu, ARM_CPU_VIRQ));
        sysbus_connect_irq(gicbus, i + 3 * ncpu, qdev_get_gpio_in(cpu, ARM_CPU_VFIQ));
    }

    DeviceState *msdc = qdev_new("mt6765-msdc");
    object_property_add_child(OBJECT(ms), "msdc", OBJECT(msdc));
    sysbus_realize_and_unref(SYS_BUS_DEVICE(msdc), &error_fatal);

    DeviceState *fb = qdev_new("mt6765-fb");
    object_property_add_child(OBJECT(ms), "angelica-fb", OBJECT(fb));
    sysbus_realize_and_unref(SYS_BUS_DEVICE(fb), &error_fatal);
}

static void angelica_class_init(ObjectClass *oc, const void *data)
{
    MachineClass *mc = MACHINE_CLASS(oc);
    mc->desc = "Redmi 9C MT6765 post-LK bring-up (8 Cortex-A53, 13 MHz, native map)";
    mc->init = angelica_init;
    mc->default_cpu_type = ARM_CPU_TYPE_NAME("cortex-a53");
    mc->min_cpus = 1;
    mc->max_cpus = 8;
    mc->default_cpus = 8;
    mc->default_ram_size = 4 * GiB;
    mc->default_ram_id = "mt6765.dram";
    mc->no_cdrom = true;
    mc->no_floppy = true;
    mc->no_parallel = true;
}

static const TypeInfo angelica_type = {
    .name = TYPE_MT6765_ANGELICA,
    .parent = TYPE_MACHINE,
    .instance_size = sizeof(AngelicaMachineState),
    .class_init = angelica_class_init,
    .interfaces = aarch64_machine_interfaces,
};

static void angelica_register_types(void)
{
    type_register_static(&angelica_type);
}

type_init(angelica_register_types)
