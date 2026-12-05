#!/bin/sh
# Build a separate QEMU with the MT6765 post-LK machine and legacy virt stand.
set -eu
if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
    printf 'Usage: sh tools/qemu/build.sh QEMU_11_1_3_SOURCE [BUILD_DIR]\n' >&2
    exit 2
fi
device_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source_dir=$(CDPATH= cd -- "$1" && pwd)
if [ "$(cat "$source_dir/VERSION")" != 11.1.3 ]; then
    printf 'This integration is tested with QEMU 11.1.3.\n' >&2
    exit 2
fi
build_dir=${2:-"$source_dir/build-angelica"}
mkdir -p -- "$build_dir"
build_dir=$(CDPATH= cd -- "$build_dir" && pwd)
cp -- "$device_dir/mt6765-msdc.c" "$source_dir/hw/sd/mt6765-msdc.c"
cp -- "$device_dir/mt6765-fb.c" "$source_dir/hw/display/mt6765-fb.c"
cp -- "$device_dir/mt6765-angelica.c" "$source_dir/hw/arm/mt6765-angelica.c"
cp -- "$device_dir/angelica.mak" "$source_dir/configs/devices/aarch64-softmmu/angelica.mak"
python3 "$device_dir/patch-timer.py" "$source_dir"
python3 - "$source_dir" <<'PY'
from pathlib import Path
import sys
source = Path(sys.argv[1])
path = source / 'hw/arm/meson.build'
line = "arm_common_ss.add(when: 'CONFIG_ARM_VIRT', if_true: files('mt6765-angelica.c'))"
text = path.read_text()
if line not in text:
    path.write_text(text + '\n' + line + '\n')
path = source / 'hw/sd/meson.build'
line = "system_ss.add(when: 'CONFIG_SD', if_true: files('mt6765-msdc.c'))"
text = path.read_text()
if line not in text:
    path.write_text(text + '\n' + line + '\n')
path = source / 'hw/display/meson.build'
line = "system_ss.add(files('mt6765-fb.c'))"
text = path.read_text()
if line not in text:
    path.write_text(text + '\n' + line + '\n')
path = source / 'hw/arm/virt.c'
text = path.read_text()
marker = '    /* Angelica diagnostic MSDC0 (native eMMC on angelica-msdc). */'
anchor = '    create_platform_bus(vms);'
if marker not in text:
    if text.count(anchor) != 1:
        raise RuntimeError('cannot uniquely locate virt MSDC insertion point')
    text = text.replace(anchor, anchor + '''
    /* Angelica diagnostic MSDC0 (native eMMC on angelica-msdc). */
    if (object_class_by_name("mt6765-msdc")) {
        DeviceState *msdc = qdev_new("mt6765-msdc");
        object_property_add_child(OBJECT(vms), "msdc", OBJECT(msdc));
        sysbus_realize_and_unref(SYS_BUS_DEVICE(msdc), &error_fatal);
    }
''')
    path.write_text(text)
text = path.read_text()
marker = '    /* Angelica CPU driver uses PSCI over SMC at EL1. */'
anchor = '        vms->psci_conduit = QEMU_PSCI_CONDUIT_HVC;\n    }'
if marker not in text:
    if text.count(anchor) != 1:
        raise RuntimeError('cannot uniquely locate virt PSCI conduit selection')
    text = text.replace(anchor, anchor + '''
    /* Angelica CPU driver uses PSCI over SMC at EL1. */
    if (object_class_by_name("mt6765-msdc") && !vms->secure && !vms->virt) {
        vms->psci_conduit = QEMU_PSCI_CONDUIT_SMC;
    }
''')
    path.write_text(text)
text = path.read_text()
marker = '    /* Angelica: two Cortex-A53 clusters, MPIDR 0..3 and 0x100..0x103. */'
anchor = '    return arm_build_mp_affinity(idx, clustersz);'
if marker not in text:
    if text.count(anchor) != 1:
        raise RuntimeError('cannot uniquely locate virt CPU affinity selection')
    text = text.replace(anchor, '''
    /* Angelica: two Cortex-A53 clusters, MPIDR 0..3 and 0x100..0x103. */
    if (object_class_by_name("mt6765-msdc")) {
        clustersz = 4;
    }
''' + anchor)
    path.write_text(text)
text = path.read_text()
marker = '    /* Angelica cluster1 wake uses the physical Redmi GICR address. */'
anchor = '    create_platform_bus(vms);'
if marker not in text:
    if text.count(anchor) != 1:
        raise RuntimeError('cannot uniquely locate virt GICR alias insertion point')
    text = text.replace(anchor, anchor + '''
    /* Angelica cluster1 wake uses the physical Redmi GICR address. */
    if (object_class_by_name("mt6765-msdc") &&
        vms->gic_version == VIRT_GIC_VERSION_3) {
        MemoryRegion *redist = sysbus_mmio_get_region(SYS_BUS_DEVICE(vms->gic), 1);
        MemoryRegion *alias = g_new0(MemoryRegion, 1);
        memory_region_init_alias(alias, OBJECT(vms), "angelica-gicr-alias",
                                 redist, 0, memory_region_size(redist));
        memory_region_add_subregion(get_system_memory(), 0x0c100000, alias);
    }
''')
    path.write_text(text)
text = path.read_text()
marker = '    /* Angelica boot framebuffer: scan out the existing guest RAM. */'
anchor = '    create_platform_bus(vms);'
if marker not in text:
    if text.count(anchor) != 1:
        raise RuntimeError('cannot uniquely locate virt framebuffer insertion point')
    text = text.replace(anchor, anchor + '''
    /* Angelica boot framebuffer: scan out the existing guest RAM. */
    if (object_class_by_name("mt6765-fb")) {
        DeviceState *fb = qdev_new("mt6765-fb");
        object_property_add_child(OBJECT(vms), "angelica-fb", OBJECT(fb));
        sysbus_realize_and_unref(SYS_BUS_DEVICE(fb), &error_fatal);
    }
''')
    path.write_text(text)
PY
cd -- "$build_dir"
"$source_dir/configure" --target-list=aarch64-softmmu \
    --with-devices-aarch64=angelica --without-default-features \
    --without-default-devices --enable-tcg --enable-fdt=system \
    --enable-gnutls --enable-tools --enable-pixman --enable-gtk \
    --disable-docs --disable-werror
ninja -j "${JOBS:-3}" qemu-system-aarch64 qemu-img
