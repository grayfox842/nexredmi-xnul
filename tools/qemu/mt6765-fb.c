/*
 * Angelica bootloader framebuffer scanout for the QEMU diagnostic board.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Displays the existing guest RAM framebuffer; no guest code or DSI/GPU
 * registers are replaced. Panel transport, GPU and input are not emulated.
 */

#include "qemu/osdep.h"
#include "hw/core/qdev-properties.h"
#include "hw/core/sysbus.h"
#include "qapi/error.h"
#include "qemu/module.h"
#include "system/address-spaces.h"
#include "ui/console.h"

#define TYPE_MT6765_FB "mt6765-fb"
OBJECT_DECLARE_SIMPLE_TYPE(MT6765FBState, MT6765_FB)

struct MT6765FBState {
    SysBusDevice parent_obj;
    QemuConsole *con;
    uint64_t addr;
    uint32_t width;
    uint32_t height;
    uint32_t stride;
};

static bool angelica_fb_update(void *opaque)
{
    MT6765FBState *s = opaque;
    DisplaySurface *surface = qemu_console_surface(s->con);
    uint8_t *dest = surface_data(surface);
    int pitch = surface_stride(surface);

    if (s->stride == pitch) {
        address_space_read(&address_space_memory, s->addr, MEMTXATTRS_UNSPECIFIED,
                           dest, (uint64_t)s->height * s->stride);
    } else {
        for (uint32_t y = 0; y < s->height; y++) {
            address_space_read(&address_space_memory,
                               s->addr + (uint64_t)y * s->stride,
                               MEMTXATTRS_UNSPECIFIED, dest + y * pitch,
                               s->width * 4);
        }
    }
    qemu_console_update_full(s->con);
    return true;
}

static const GraphicHwOps angelica_fb_ops = {
    .gfx_update = angelica_fb_update,
};

static void angelica_fb_realize(DeviceState *dev, Error **errp)
{
    MT6765FBState *s = MT6765_FB(dev);

    if (!s->width || s->width > 4096 || !s->height || s->height > 4096 ||
        s->stride < s->width * 4 || s->stride > 65536 || (s->stride & 3) ||
        s->addr > UINT64_MAX - (uint64_t)s->height * s->stride) {
        error_setg(errp, "mt6765-fb: invalid framebuffer dimensions/address");
        return;
    }
    s->con = qemu_graphic_console_create(dev, 0, &angelica_fb_ops, s);
    qemu_console_set_surface(s->con,
                            qemu_create_displaysurface(s->width, s->height));
}

static void angelica_fb_unrealize(DeviceState *dev)
{
    MT6765FBState *s = MT6765_FB(dev);
    qemu_graphic_console_close(s->con);
}

static const Property angelica_fb_properties[] = {
    DEFINE_PROP_UINT64("addr", MT6765FBState, addr, 0x5e605000),
    DEFINE_PROP_UINT32("width", MT6765FBState, width, 720),
    DEFINE_PROP_UINT32("height", MT6765FBState, height, 1600),
    DEFINE_PROP_UINT32("stride", MT6765FBState, stride, 2880),
};

static void angelica_fb_class_init(ObjectClass *klass, const void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);
    dc->desc = "Redmi 9C boot framebuffer (RAM scanout only)";
    dc->realize = angelica_fb_realize;
    dc->unrealize = angelica_fb_unrealize;
    device_class_set_props(dc, angelica_fb_properties);
    set_bit(DEVICE_CATEGORY_DISPLAY, dc->categories);
}

static const TypeInfo angelica_fb_info = {
    .name = TYPE_MT6765_FB,
    .parent = TYPE_SYS_BUS_DEVICE,
    .instance_size = sizeof(MT6765FBState),
    .class_init = angelica_fb_class_init,
};

static void angelica_fb_register_types(void)
{
    type_register_static(&angelica_fb_info);
}

type_init(angelica_fb_register_types)
