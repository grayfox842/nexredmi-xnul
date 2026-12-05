/*
 * MT6765 MSDC0: polled PIO/basic-DMA controller for the Angelica XNU port.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Register layout and transfer ordering follow bsd/dev/angelica_msdc.c.
 * Card commands, state, media I/O and eMMC semantics use QEMU's emmc device.
 * This diagnostic device maps itself so it can be attached to the virt board
 * at the phone's MMIO address. Descriptor DMA, tuning, IRQ delivery and real
 * controller timing are not implemented. No guest driver hooks are used.
 */

#include "qemu/osdep.h"
#include "hw/core/qdev-properties.h"
#include "hw/core/sysbus.h"
#include "hw/sd/sd.h"
#include "qapi/error.h"
#include "qemu/error-report.h"
#include "qemu/log.h"
#include "qemu/module.h"
#include "qemu/timer.h"
#include "system/address-spaces.h"
#include "system/dma.h"

#define TYPE_MT6765_MSDC "mt6765-msdc"
OBJECT_DECLARE_SIMPLE_TYPE(MT6765MSDCState, MT6765_MSDC)

#define MSDC_CFG       (0x00 / 4)
#define MSDC_PS        (0x08 / 4)
#define MSDC_INT       (0x0c / 4)
#define MSDC_FIFOCS    (0x14 / 4)
#define MSDC_TXDATA    (0x18 / 4)
#define MSDC_RXDATA    (0x1c / 4)
#define SDC_CMD        (0x34 / 4)
#define SDC_ARG        (0x38 / 4)
#define SDC_STS        (0x3c / 4)
#define SDC_RESP0      (0x40 / 4)
#define SDC_BLK_NUM    (0x50 / 4)
#define MSDC_DMA_HIGH  (0x8c / 4)
#define MSDC_DMA_SA    (0x90 / 4)
#define MSDC_DMA_CTRL  (0x98 / 4)
#define MSDC_DMA_CFG   (0x9c / 4)
#define MSDC_DMA_LEN   (0xa8 / 4)

#define CFG_CKPDN     (1U << 1)
#define CFG_RST       (1U << 2)
#define CFG_PIO       (1U << 3)
#define CFG_CKSTB     (1U << 7)
#define INT_CMDRDY    (1U << 8)
#define INT_CMDTMO    (1U << 9)
#define INT_XFER      (1U << 12)
#define INT_DMA_DONE  (1U << 13)
#define INT_DATTMO    (1U << 14)
#define DMA_START     (1U << 0)
#define DMA_STOP      (1U << 1)
#define DMA_MODE_DESC (1U << 8)
#define FIFO_BYTES    128
#define MMIO_SIZE     0x10000

struct MT6765MSDCState {
    SysBusDevice parent_obj;
    MemoryRegion iomem;
    SDBus sdbus;
    QEMUTimer *dma_timer;
    uint64_t addr;
    uint64_t dma_delay_ns;
    uint32_t regs[MMIO_SIZE / 4];
    uint32_t remaining;
    bool write_data;
    uint64_t commands;
    uint64_t transfers;
    uint64_t bytes;
};

static void msdc_finish(MT6765MSDCState *s, bool dma, bool error)
{
    s->regs[MSDC_DMA_CFG] &= ~1U;
    s->regs[MSDC_DMA_CTRL] &= ~DMA_START;
    s->regs[SDC_STS] = 0;
    s->regs[MSDC_INT] |= error ? INT_DATTMO :
        (INT_XFER | (dma ? INT_DMA_DONE : 0));
    if (!error) {
        s->transfers++;
    }
}

static bool msdc_card_data(MT6765MSDCState *s, uint8_t *buf, size_t length)
{
    if (s->write_data) {
        if (!sdbus_receive_ready(&s->sdbus)) {
            return false;
        }
        sdbus_write_data(&s->sdbus, buf, length);
    } else {
        if (!sdbus_data_ready(&s->sdbus)) {
            return false;
        }
        sdbus_read_data(&s->sdbus, buf, length);
    }
    s->remaining -= length;
    s->bytes += length;
    return true;
}

static void msdc_dma(void *opaque)
{
    MT6765MSDCState *s = opaque;
    uint64_t address = s->regs[MSDC_DMA_SA] |
        ((uint64_t)(s->regs[MSDC_DMA_HIGH] & 0xf) << 32);
    uint32_t length = s->regs[MSDC_DMA_LEN];
    uint8_t block[512];
    uint32_t done = 0;
    bool error = false;

    if (!length || length != s->remaining ||
        (s->regs[MSDC_DMA_CTRL] & DMA_MODE_DESC)) {
        error_report("mt6765-msdc: invalid basic DMA length=%u remaining=%u ctrl=%#x",
                     length, s->remaining, s->regs[MSDC_DMA_CTRL]);
        msdc_finish(s, true, true);
        return;
    }
    while (done < length) {
        size_t chunk = MIN(sizeof(block), length - done);
        MemTxResult tx;
        if (s->write_data) {
            tx = dma_memory_read(&address_space_memory, address + done,
                                 block, chunk, MEMTXATTRS_UNSPECIFIED);
            error = tx != MEMTX_OK || !msdc_card_data(s, block, chunk);
        } else {
            if (!msdc_card_data(s, block, chunk)) {
                error = true;
                break;
            }
            tx = dma_memory_write(&address_space_memory, address + done,
                                  block, chunk, MEMTXATTRS_UNSPECIFIED);
            error = tx != MEMTX_OK;
        }
        if (error) {
            break;
        }
        done += chunk;
    }
    if (s->transfers < 8 || !(s->transfers % 16384) || error) {
        error_report("mt6765-msdc: DMA cmd=%u lba=%u pa=%#" PRIx64
                     " bytes=%u/%u transfers=%" PRIu64 " error=%u",
                     s->regs[SDC_CMD] & 0x3f, s->regs[SDC_ARG], address,
                     done, length, s->transfers, error);
    }
    msdc_finish(s, true, error);
}

static void msdc_command(MT6765MSDCState *s)
{
    uint32_t raw = s->regs[SDC_CMD];
    uint32_t dtype = (raw >> 11) & 3;
    uint32_t block_length = (raw >> 16) & 0xfff;
    SDRequest req = { .cmd = raw & 0x3f, .arg = s->regs[SDC_ARG] };
    uint8_t response[16] = { 0 };
    size_t rlen;

    s->commands++;
    s->remaining = 0;
    s->regs[SDC_STS] = 0;
    memset(&s->regs[SDC_RESP0], 0, 16);
    if (!sdbus_get_inserted(&s->sdbus)) {
        s->regs[MSDC_INT] |= INT_CMDTMO;
        return;
    }
    rlen = sdbus_do_command(&s->sdbus, &req, response, sizeof(response));
    if (!rlen && ((raw >> 7) & 7)) {
        s->regs[MSDC_INT] |= INT_CMDTMO;
        return;
    }
    if (rlen == 4) {
        s->regs[SDC_RESP0] = ldl_be_p(response);
    } else if (rlen == 16) {
        for (unsigned i = 0; i < 4; i++) {
            s->regs[SDC_RESP0 + 3 - i] = ldl_be_p(response + i * 4);
        }
    }
    s->regs[MSDC_INT] |= INT_CMDRDY;
    if (dtype) {
        uint32_t count = dtype == 1 ? 1 : s->regs[SDC_BLK_NUM];
        uint64_t length = (uint64_t)block_length * count;
        if (!length || length > 16 * 1024 * 1024) {
            s->regs[MSDC_INT] |= INT_DATTMO;
        } else {
            s->remaining = length;
            s->write_data = (raw & (1U << 13)) != 0;
            s->regs[SDC_STS] = 1;
        }
    }
    if (s->commands <= 16) {
        error_report("mt6765-msdc: CMD%u arg=%#x resp=%#x bytes=%u pio=%u",
                     req.cmd, req.arg, s->regs[SDC_RESP0], s->remaining,
                     (s->regs[MSDC_CFG] & CFG_PIO) != 0);
    }
}

static uint64_t msdc_read(void *opaque, hwaddr offset, unsigned size)
{
    MT6765MSDCState *s = opaque;
    unsigned reg = offset / 4;
    switch (reg) {
    case MSDC_PS:
        return 1U << 16; /* DAT0 ready, card inserted */
    case MSDC_FIFOCS:
        return s->write_data ? 0 : MIN(FIFO_BYTES, s->remaining);
    case MSDC_RXDATA: {
        uint8_t word[4] = { 0 };
        unsigned count = MIN(4, s->remaining);
        if (!count || s->write_data || !msdc_card_data(s, word, count)) {
            msdc_finish(s, false, true);
            return 0;
        }
        if (!s->remaining) {
            msdc_finish(s, false, false);
        }
        return ldl_le_p(word);
    }
    default:
        return s->regs[reg];
    }
}

static void msdc_write(void *opaque, hwaddr offset, uint64_t value,
                       unsigned size)
{
    MT6765MSDCState *s = opaque;
    unsigned reg = offset / 4;
    switch (reg) {
    case MSDC_CFG:
        if (value & CFG_RST) {
            timer_del(s->dma_timer);
            s->regs[MSDC_DMA_CFG] &= ~1U;
            s->regs[SDC_STS] = 0;
            s->remaining = 0;
        }
        s->regs[reg] = (value & ~(CFG_RST | CFG_CKSTB)) |
            ((value & CFG_CKPDN) ? 0 : CFG_CKSTB);
        break;
    case MSDC_INT:
        s->regs[reg] &= ~value; /* write one to clear */
        break;
    case MSDC_FIFOCS:
        if (value & (1U << 31)) {
            s->remaining = 0;
            s->regs[SDC_STS] = 0;
        }
        break;
    case SDC_CMD:
        s->regs[reg] = value;
        msdc_command(s);
        break;
    case MSDC_DMA_CTRL:
        s->regs[reg] = value & ~(DMA_START | DMA_STOP);
        if (value & DMA_STOP) {
            timer_del(s->dma_timer);
            s->regs[MSDC_DMA_CFG] &= ~1U;
        } else if (value & DMA_START) {
            s->regs[reg] |= DMA_START;
            s->regs[MSDC_DMA_CFG] |= 1;
            timer_mod(s->dma_timer,
                      qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + s->dma_delay_ns);
        }
        break;
    case MSDC_DMA_CFG:
        s->regs[reg] = (value & ~1U) | (s->regs[reg] & 1);
        break;
    case MSDC_TXDATA: {
        uint8_t word[4];
        unsigned count = MIN(4, s->remaining);
        stl_le_p(word, value);
        if (!count || !s->write_data || !msdc_card_data(s, word, count)) {
            msdc_finish(s, false, true);
        } else if (!s->remaining) {
            msdc_finish(s, false, false);
        }
        break;
    }
    default:
        s->regs[reg] = value;
        break;
    }
}

static const MemoryRegionOps msdc_ops = {
    .read = msdc_read,
    .write = msdc_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 4, .max_access_size = 4, .unaligned = false },
    .impl = { .min_access_size = 4, .max_access_size = 4 },
};

static void msdc_reset(DeviceState *dev)
{
    MT6765MSDCState *s = MT6765_MSDC(dev);
    timer_del(s->dma_timer);
    memset(s->regs, 0, sizeof(s->regs));
    s->regs[MSDC_CFG] = CFG_CKSTB | CFG_PIO | 1;
    s->remaining = 0;
    s->write_data = false;
    s->commands = s->transfers = s->bytes = 0;
}

static void msdc_realize(DeviceState *dev, Error **errp)
{
    MT6765MSDCState *s = MT6765_MSDC(dev);
    if (s->addr & (MMIO_SIZE - 1)) {
        error_setg(errp, "mt6765-msdc: addr must be 64K aligned");
        return;
    }
    /* This address is inside virt's otherwise unused PCI MMIO aperture. */
    memory_region_add_subregion_overlap(get_system_memory(), s->addr,
                                       &s->iomem, 1);
}

static void msdc_unrealize(DeviceState *dev)
{
    MT6765MSDCState *s = MT6765_MSDC(dev);
    timer_del(s->dma_timer);
    memory_region_del_subregion(get_system_memory(), &s->iomem);
}

static void msdc_init(Object *obj)
{
    MT6765MSDCState *s = MT6765_MSDC(obj);
    memory_region_init_io(&s->iomem, obj, &msdc_ops, s,
                          TYPE_MT6765_MSDC, MMIO_SIZE);
    qbus_init(&s->sdbus, sizeof(s->sdbus), TYPE_SD_BUS, DEVICE(obj), "angelica-msdc");
    s->dma_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, msdc_dma, s);
}

static void msdc_finalize(Object *obj)
{
    MT6765MSDCState *s = MT6765_MSDC(obj);
    timer_free(s->dma_timer);
}

static const Property msdc_properties[] = {
    DEFINE_PROP_UINT64("addr", MT6765MSDCState, addr, 0x11230000),
    DEFINE_PROP_UINT64("dma-delay-ns", MT6765MSDCState, dma_delay_ns, 50000),
};

static void msdc_class_init(ObjectClass *klass, const void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);
    dc->desc = "MT6765 MSDC0 polled PIO/basic DMA (Angelica diagnostic model)";
    dc->realize = msdc_realize;
    dc->unrealize = msdc_unrealize;
    device_class_set_legacy_reset(dc, msdc_reset);
    device_class_set_props(dc, msdc_properties);
    set_bit(DEVICE_CATEGORY_STORAGE, dc->categories);
}

static const TypeInfo msdc_info = {
    .name = TYPE_MT6765_MSDC,
    .parent = TYPE_SYS_BUS_DEVICE,
    .instance_size = sizeof(MT6765MSDCState),
    .instance_init = msdc_init,
    .instance_finalize = msdc_finalize,
    .class_init = msdc_class_init,
};

static void msdc_register_types(void)
{
    type_register_static(&msdc_info);
}

type_init(msdc_register_types)
