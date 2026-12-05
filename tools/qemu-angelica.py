#!/usr/bin/env python3
"""Boot an ANGELICAXNU payload on MT6765 or the legacy QEMU virt stand.

  qemu-angelica.py PAYLOAD OUTDIR [--secs N] [--gdb]

Does what xnul/loader.c does on the phone, but on the host: places the
kernel segments, ADT and boot_args at their physical addresses and starts
the CPU at a 6-instruction stub that jumps to the entry with x0 = boot_args.
Both maps place DRAM at 0x40000000. Native MT6765 retains the payload's GIC
addresses and 13 MHz timebase; --virt adapts them for the legacy comparison.

After N seconds (or when the guest stops) it writes into OUTDIR:
   fb.png     the framebuffer described by the payload ADT
  regs.txt   QEMU's view of CPU state
  qemu.log   exceptions with ESR/FAR/ELR (-d int,guest_errors)

With --kernel KERNEL (the matching unstripped Mach-O), also decode the
framebuffer using its iso_font into fb.txt and capture the kernel console
ring. result.json reports console and framebuffer observations separately.
--fail-on-panic returns 2 for an observed panic, or 3 if neither source can
be decoded. Absence of a panic does not prove boot or a working GUI.

--pmap-selftest redirects bsd_init's call to IOKitInitializeTime to the
kernel's built-in pmap_test, in guest RAM only. This skips calendar setup
and its RTC wait, and exercises pmap before the unavailable MSDC root.
It is a diagnostic boot, not an unmodified boot or a userland reproduction.
The original payload and kernel files are never changed.
"""
import argparse, json, os, signal, socket, struct, subprocess, sys, time, zlib
import adt

FB_BASE, FB_W, FB_H = 0x5e605000, 720, 1600
FB_STRIDE = FB_W * 4
PAGE = 0x4000
STUB_PA = 0x40200000	# above the dtb QEMU places at RAM base
BOOT_LINE_LENGTH = 608


def build_image(payload, adt_blob=None, cmdline=None):
    """Return (phys_base, ram_image, boot_args_pa, entry_pa)."""
    magic, ver, nsegs = struct.unpack_from('<8sII', payload, 0)
    # mkpayload.py and loader.c use an eight-byte field (the name is truncated).
    assert magic == b'ANGELICA' and ver == 1, 'not an ANGELICAXNU v1 payload'
    virt_base, entry_va, adt_off, adt_size, kernel_end, phys_base, mem_size = \
        struct.unpack_from('<7Q', payload, 0x10)
    if cmdline is None:
        cmdline = payload[0x48:0x48 + BOOT_LINE_LENGTH]
    else:
        cmdline = cmdline.encode()
        if len(cmdline) >= BOOT_LINE_LENGTH:
            raise ValueError('boot arguments exceed the payload command-line field')
        cmdline = cmdline.ljust(BOOT_LINE_LENGTH, b'\0')
    if adt_blob is None:
        adt_blob = payload[adt_off:adt_off + adt_size]
    adt_size = len(adt_blob)
    delta = phys_base - virt_base
    adt_pa = kernel_end + delta
    ba_pa = (adt_pa + adt_size + PAGE - 1) & ~(PAGE - 1)
    top = ba_pa + PAGE
    img = bytearray(top - phys_base)
    for i in range(nsegs):
        vmaddr, vmsize, foff, fsize = struct.unpack_from('<4Q', payload, 0x2a8 + 32 * i)
        o = vmaddr + delta - phys_base
        img[o:o + fsize] = payload[foff:foff + fsize]
    img[adt_pa - phys_base:adt_pa - phys_base + adt_size] = adt_blob
    ba = struct.pack('<HH4x4Q6QI4xQI', 2, 2, virt_base, phys_base, mem_size, top,
                     FB_BASE, 1, FB_STRIDE, FB_W, FB_H, 32, 0, adt_pa - delta, adt_size)
    ba += cmdline + b'\0' * 4 + struct.pack('<QQ', 0, mem_size)
    assert len(ba) == 736
    img[ba_pa - phys_base:ba_pa - phys_base + len(ba)] = ba
    return phys_base, bytes(img), ba_pa, entry_va + delta


def guest_tree(payload, virt=False, smp=1, native=False):
    """Keep the payload ADT, optionally adapting only CPUs, GIC and timebase."""
    offset, size = struct.unpack_from('<2Q', payload, 0x20)
    root, _ = adt.parse(payload[offset:offset + size])

    def child(parent, name):
        return next(n for n in parent.children if n.name == name)

    def prop(node, name, value):
        node.props = [(n, f, value if n == name else v) for n, f, v in node.props]

    if virt:
        armio = child(root, 'arm-io')
        soc_base = struct.unpack_from('<Q', armio.prop('ranges'), 8)[0]
        prop(child(armio, 'gic'), 'reg',
             struct.pack('<4Q', 0x08000000 - soc_base, 0x10000,
                         0x080a0000 - soc_base, 0x100000))
    if virt or native:
        cpus = child(root, 'cpus')
        if smp > len(cpus.children):
            raise ValueError('payload contains too few CPU nodes')
        cpus.children = cpus.children[:smp]
        if virt:
            for cpu in cpus.children:
                for name in ('timebase-frequency', 'peripheral-frequency', 'fixed-frequency'):
                    prop(cpu, name, struct.pack('<I', 62500000))

    if native:
        armio = child(root, 'arm-io')
        soc_base = struct.unpack_from('<Q', armio.prop('ranges'), 8)[0]
        gic = struct.unpack('<4Q', child(armio, 'gic').prop('reg'))
        if (gic[0] + soc_base, gic[2] + soc_base) != (0x0c000000, 0x0c100000):
            raise ValueError('native machine requires the original MT6765 GIC addresses')
        for cpu in child(root, 'cpus').children:
            if struct.unpack('<I', cpu.prop('timebase-frequency'))[0] != 13000000:
                raise ValueError('native machine requires the original 13 MHz ADT timer')

    fb = child(root, 'angelica-fbcon')
    config = (struct.unpack_from('<Q', fb.prop('reg'))[0],
              *(struct.unpack('<I', fb.prop(name))[0] for name in ('width', 'height', 'stride')))
    return adt.serialize(root), config


def stub(ba_pa, entry_pa):
    # ldr x0, =ba ; ldr x1, =entry ; br x1 ; nop ; .quad ba ; .quad entry
    return struct.pack('<4I2Q', 0x58000080, 0x580000a1, 0xd61f0020, 0xd503201f, ba_pa, entry_pa)


def write_png(path, raw):
    rows = []
    for y in range(FB_H):
        line = raw[y * FB_STRIDE:(y + 1) * FB_STRIDE]
        rgb = bytearray(FB_W * 3)	# a8r8g8b8 little endian = B G R A in memory
        rgb[0::3], rgb[1::3], rgb[2::3] = line[2::4], line[1::4], line[0::4]
        rows.append(b'\0' + bytes(rgb))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', FB_W, FB_H, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(b''.join(rows), 6)) + chunk(b'IEND', b'')
    open(path, 'wb').write(png)


def payload_data(payload, va, size):
    """Read initialized segment bytes by VA (the payload has no slide)."""
    nsegs = struct.unpack_from('<I', payload, 12)[0]
    for i in range(nsegs):
        vmaddr, _, foff, fsize = struct.unpack_from('<4Q', payload, 0x2a8 + 32 * i)
        if vmaddr <= va and va + size <= vmaddr + fsize:
            offset = foff + va - vmaddr
            return payload[offset:offset + size]
    raise ValueError(f'VA {va:#x}+{size:#x} not in initialized payload segments')


def redirect_guest_call(image, virt_base, symbols, caller, original, replacement):
    """Redirect exactly one AArch64 BL within a symbol-bounded function."""
    for name in (caller, original, replacement):
        if name not in symbols:
            raise ValueError(f'kernel has no {name} symbol')
    begin = symbols[caller]
    end = min(address for address in symbols.values() if address > begin)
    offset, length = begin - virt_base, end - begin
    if offset < 0 or offset + length > len(image):
        raise ValueError(f'{caller} is outside the guest image')
    matches = []
    for relative in range(0, length - 3, 4):
        instruction, = struct.unpack_from('<I', image, offset + relative)
        if instruction & 0xfc000000 != 0x94000000:
            continue
        immediate = instruction & 0x3ffffff
        if immediate & 0x2000000:
            immediate -= 0x4000000
        pc = begin + relative
        if pc + immediate * 4 == symbols[original]:
            matches.append((pc, offset + relative, instruction))
    if len(matches) != 1:
        raise ValueError(f'expected one {caller} call to {original}, found {len(matches)}')
    pc, offset, old = matches[0]
    delta = symbols[replacement] - pc
    if delta % 4 or not -(1 << 27) <= delta < (1 << 27):
        raise ValueError('replacement BL target is unaligned or out of range')
    new = 0x94000000 | ((delta // 4) & 0x3ffffff)
    result = bytearray(image)
    struct.pack_into('<I', result, offset, new)
    return bytes(result), {'caller': caller, 'call_site': hex(pc),
                           'original': original, 'replacement': replacement,
                           'original_instruction': hex(old), 'replacement_instruction': hex(new)}


def decode_screen(raw, font):
    """Exact glyph matching for pe_serial.c's 2x, white-on-black fbcon."""
    glyphs = {font[c * 16:(c + 1) * 16]: chr(c) for c in range(32, 127)}
    rows, unknown = [], 0
    for row in range(FB_H // 32):
        chars = []
        for col in range(FB_W // 16):
            glyph = bytearray(16)
            for y in range(16):
                offset = (row * 32 + y * 2) * FB_STRIDE + col * 16 * 4
                for x in range(8):
                    if raw[offset + x * 8:offset + x * 8 + 4] == b'\xff' * 4:
                        glyph[y] |= 1 << x
            key = bytes(glyph)
            char = glyphs.get(key, '?')
            unknown += key not in glyphs
            chars.append(char)
        rows.append(''.join(chars).rstrip())
    return '\n'.join(rows).rstrip() + '\n', unknown


def screen_result(screen, unknown):
    if 'panic(cpu ' in screen or 'ANGELICA EARLY PANIC:' in screen:
        status = 'panic'
    elif unknown:
        status = 'incomplete_decode'
    elif screen.strip():
        status = 'no_panic_observed'
    else:
        status = 'blank_screen'
    return {'status': status, 'unknown_glyphs': unknown, 'snapshot_only': True}


def console_result(result, log, total, capacity):
    """Prefer the kernel text ring over an incomplete framebuffer decoding."""
    result = dict(result)
    result['framebuffer_status'] = result['status']
    result['console_total_bytes'] = total
    result['console_ring_wrapped'] = total > capacity
    result['boot_observed'] = {
        'hfs_mounted': 'hfs: mounted iOSRoot on device' in log,
        'launchd_exec': 'ANGELICA init: exec /sbin/launchd returned 0' in log,
        'early_boot_complete': 'Early boot complete. Continuing system boot.' in log,
        'springboard_exec': any('ANGELICA exec:' in line and
                               'name SpringBoard ' in line for line in log.splitlines()),
    }
    if 'panic(cpu ' in log or 'ANGELICA EARLY PANIC:' in log:
        result['status'] = 'panic'
    elif log.strip() and result['status'] != 'panic':
        result['status'] = 'no_panic_observed'
    return result


def console_since(ring, total, previous=0):
    """Return newly retained bytes and explicitly report overwritten bytes."""
    if total < previous:
        raise ValueError('console byte counter moved backwards')
    start = max(previous, total - len(ring))
    offset = start % len(ring)
    return (ring[offset:] + ring[:offset])[:total - start], start - previous


def qmp(sock_path, *cmds, pmemsaves=()):
    """Run QEMU human-monitor commands over QMP (synchronous, unlike the echoing HMP socket)."""
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(30)
    s.connect(sock_path)
    f = s.makefile('rw')
    f.readline()

    def call(execute, **args):
        f.write(json.dumps({'execute': execute, 'arguments': args}) + '\n')
        f.flush()
        while True:
            line = f.readline()
            if not line:
                raise RuntimeError('QEMU closed the QMP connection')
            r = json.loads(line)
            if 'return' in r or 'error' in r:
                return r

    call('qmp_capabilities')
    out = []
    for c in cmds:
        r = call('human-monitor-command', **{'command-line': c})
        if 'error' in r:
            print(f'qmp {c!r}: {r["error"]}', file=sys.stderr)
        out.append(r.get('return', ''))
    for address, size, filename in pmemsaves:
        # Native QMP avoids HMP path parsing (including '-' in paths).
        r = call('pmemsave', val=address, size=size, filename=filename)
        if 'error' in r:
            raise RuntimeError(f'qmp pmemsave: {r["error"]}')
    f.close()
    s.close()
    return out


def main():
    global FB_BASE, FB_W, FB_H, FB_STRIDE
    ap = argparse.ArgumentParser()
    ap.add_argument('payload'); ap.add_argument('outdir')
    ap.add_argument('--secs', type=float, default=20)
    ap.add_argument('--gdb', action='store_true', help='start halted, gdb stub on :1234, no timeout')
    ap.add_argument('--hmp', action='append', default=[], help='extra monitor command run after stop (repeatable), e.g. "x /8gx 0xfffffe..."')
    ap.add_argument('--cpu', default='cortex-a53')
    ap.add_argument('--smp', type=int, choices=(1, 2, 4, 8), help='CPU count; default 8 for native MT6765, 1 for legacy virt')
    ap.add_argument('--tcg-thread', choices=('single', 'multi'), help='explicit QEMU TCG scheduling mode; CPU topology is unchanged')
    ap.add_argument('--icount', type=int, choices=range(11), metavar='SHIFT', help='instruction-count virtual clock; requires --tcg-thread single')
    ap.add_argument('--capture-interval', type=float, default=0, help='save regular framebuffer/console checkpoints and append the console before its ring wraps (seconds)')
    ap.add_argument('--stop-on-panic', action='store_true', help='finish immediately after a checkpoint observes a panic; requires --capture-interval and --kernel')
    ap.add_argument('--trace', default='int,guest_errors,unimp', help='QEMU -d trace categories; guest_errors,unimp avoids the large per-exception trace')
    ap.add_argument('--qemu', default='qemu-system-aarch64', help='QEMU executable (use the local MSDC build with --emmc)')
    ap.add_argument('--display', choices=('none', 'gtk'), default='none', help='open the live Redmi 9C framebuffer in a GTK window (local QEMU build)')
    ap.add_argument('--virt', action='store_true', help='adapt ADT GIC/timebase/CPU count to QEMU virt; does not emulate MediaTek devices')
    ap.add_argument('--machine', choices=('virt', 'mt6765-angelica'), default='virt',
                    help='use mt6765-angelica for the independent Redmi map and 13 MHz timer; --virt is legacy only')
    ap.add_argument('--ram-mib', type=int, default=4096,
                    help='physical DRAM size; native machine supports 2048..4096 MiB (payload managed-memory budget is unchanged)')
    ap.add_argument('--emmc', help='GPT eMMC disk for mt6765-msdc + native QEMU emmc; always uses a temporary write overlay')
    ap.add_argument('--cmdline', help='override boot arguments in guest memory only (payload file is unchanged)')
    ap.add_argument('--kernel', help='matching unstripped kernel, for exact framebuffer text decoding (uses llvm-nm)')
    ap.add_argument('--pmap-selftest', action='store_true', help='run built-in pmap_test instead of calendar setup, in guest RAM only; requires --kernel')
    ap.add_argument('--fail-on-panic', action='store_true', help='exit 2 for a visible panic, 3 for incomplete/blank decoding; requires --kernel')
    a = ap.parse_args()
    if a.fail_on_panic and not a.kernel:
        ap.error('--fail-on-panic requires --kernel')
    if a.pmap_selftest and not a.kernel:
        ap.error('--pmap-selftest requires --kernel')
    native = a.machine == 'mt6765-angelica'
    if a.smp is None:
        a.smp = 8 if native else 1
    if native and a.virt:
        ap.error('--virt cannot be combined with --machine mt6765-angelica')
    if native and a.cpu != 'cortex-a53':
        ap.error('MT6765 requires --cpu cortex-a53')
    if a.ram_mib < 1 or (native and not 2048 <= a.ram_mib <= 4096):
        ap.error('native physical DRAM must be 2048..4096 MiB')
    if a.emmc and not (a.virt or native):
        ap.error('--emmc requires --virt or --machine mt6765-angelica')
    if a.smp != 1 and not (a.virt or native):
        ap.error('--smp requires --virt or --machine mt6765-angelica')
    if a.emmc and not os.path.isfile(a.emmc):
        ap.error('--emmc image does not exist')
    if a.icount is not None and a.tcg_thread != 'single':
        ap.error('--icount requires --tcg-thread single')
    if a.capture_interval < 0:
        ap.error('--capture-interval cannot be negative')
    if a.stop_on_panic and not (a.capture_interval and a.kernel):
        ap.error('--stop-on-panic requires --capture-interval and --kernel')
    payload = open(a.payload, 'rb').read()
    adt_blob, (FB_BASE, FB_W, FB_H, FB_STRIDE) = guest_tree(payload, a.virt, a.smp, native)
    font = None
    symbol_addresses = {}
    if a.kernel:
        symbols = subprocess.check_output(['llvm-nm', '--defined-only', a.kernel], text=True)
        symbol_addresses = {line.split()[-1]: int(line.split()[0], 16)
                            for line in symbols.splitlines() if len(line.split()) >= 3}
        fonts = [int(line.split()[0], 16) for line in symbols.splitlines()
                 if line.split()[-1:] == ['_iso_font']]
        if len(fonts) != 1:
            ap.error('kernel must contain exactly one _iso_font symbol')
        font = payload_data(payload, fonts[0], 256 * 16)
    os.makedirs(a.outdir, exist_ok=True)
    out = os.path.abspath(a.outdir)
    if os.path.exists(f'{out}/run.json'):
        ap.error('output directory already contains a run; use a new directory to preserve evidence')

    phys_base, img, ba_pa, entry_pa = build_image(payload, adt_blob, a.cmdline)
    guest_patches = []
    if a.pmap_selftest:
        virt_base = struct.unpack_from('<Q', payload, 0x10)[0]
        img, patch = redirect_guest_call(img, virt_base, symbol_addresses,
                                        '_bsd_init', '_IOKitInitializeTime', '_pmap_test')
        guest_patches.append(patch)
        print('guest-only selftest patch:', json.dumps(patch), file=sys.stderr)
    open(f'{out}/guest-patches.json', 'w').write(json.dumps(guest_patches, indent=2) + '\n')
    open(f'{out}/ram.bin', 'wb').write(img)
    open(f'{out}/stub.bin', 'wb').write(stub(ba_pa, entry_pa))
    print(f'phys_base={phys_base:#x} boot_args={ba_pa:#x} entry={entry_pa:#x}', file=sys.stderr)

    mon = f'{out}/mon.sock'
    if os.path.exists(mon):
        os.unlink(mon)
    # virt RAM starts at 0x40000000: cover the payload's RAM.
    mem_size = struct.unpack_from('<Q', payload, 0x40)[0]
    if phys_base < 0x40000000 or phys_base + mem_size > 0x40000000 + (a.ram_mib << 20):
        ap.error('payload managed-memory range is outside the configured physical DRAM')
    machine = 'mt6765-angelica' if native else 'virt,gic-version=3'
    cmd = [a.qemu, '-M', machine, '-cpu', a.cpu, '-smp', str(a.smp), '-m', f'{a.ram_mib}M',
           '-nographic', '-nic', 'none', '-serial', f'file:{out}/serial.txt', '-qmp', f'unix:{mon},server,nowait',
           '-d', a.trace, '-D', f'{out}/qemu.log', '-no-reboot',
           '-device', f'loader,file={out}/ram.bin,addr={phys_base:#x},force-raw=on',
           '-device', f'loader,file={out}/stub.bin,addr={STUB_PA:#x},force-raw=on',
           '-device', f'loader,addr={STUB_PA:#x},cpu-num=0']
    if a.display != 'none':
        cmd.remove('-nographic')
        cmd += ['-display', 'gtk,gl=off,zoom-to-fit=on', '-monitor', 'none',
                '-name', f'Redmi 9C - iOS 16.7.16 - {a.smp} CPUs ({a.machine})']
        for prop, value in (('addr', FB_BASE), ('width', FB_W),
                            ('height', FB_H), ('stride', FB_STRIDE)):
            cmd += ['-global', f'mt6765-fb.{prop}={value}']
    if a.emmc:
        disk = os.path.abspath(a.emmc).replace(',', ',,')
        cmd += ['-drive', f'if=none,id=angelica-emmc,file={disk},format=raw,snapshot=on',
                 '-device', 'emmc,drive=angelica-emmc,bus=angelica-msdc']
    if a.tcg_thread:
        cmd += ['-accel', f'tcg,thread={a.tcg_thread}']
    if a.icount is not None:
        cmd += ['-icount', f'shift={a.icount},align=off,sleep=off']
    if a.gdb:
        cmd += ['-S', '-gdb', 'tcp::1234']
    open(f'{out}/run.json', 'w').write(json.dumps({'command': cmd,
        'payload': os.path.abspath(a.payload), 'cmdline': a.cmdline,
        'emmc_snapshot': bool(a.emmc), 'guest_patches': guest_patches,
        'hardware': {'machine': machine, 'cpu': a.cpu, 'cpus': a.smp,
            'dram_base': '0x40000000', 'dram_bytes': a.ram_mib << 20,
            'kernel_phys_base': hex(phys_base), 'kernel_managed_bytes': mem_size,
            'timer_hz': 13000000 if native else 62500000,
            'gicd': '0x0c000000' if native else '0x08000000',
            'gicr': '0x0c100000' if native else '0x080a0000',
            'hardware_granule_expected': 4096,
            'xnu_vm_page_bytes': 16384,
            'limitations': ['post-LK EL1 boundary; EL2/EL3 firmware supplied by QEMU',
                'no cache-coherency or DRAM-controller timing model',
                'no DSI, PowerVR GPU, touchscreen or DVFS model']}}, indent=2) + '\n')
    with open(f'{out}/qemu-stderr.txt', 'w') as errors:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stderr=errors)
    if a.gdb:
        print('gdb stub on :1234; QMP socket:', mon, file=sys.stderr)
        p.wait()
        return
    capture_log = all(n in symbol_addresses for n in ('_angelica_log_ring', '_angelica_log_total'))
    console_total = 0
    console_lost = 0
    captures = 0
    stream_path = f'{out}/kernel-log-full.txt'
    if capture_log:
        open(stream_path, 'wb').close()

    def capture(destination):
        nonlocal console_total, console_lost, captures
        os.makedirs(destination, exist_ok=True)
        dumps = [(FB_BASE, FB_STRIDE * FB_H, f'{destination}/fb.raw')]
        if capture_log:
            virt_base = struct.unpack_from('<Q', payload, 0x10)[0]
            for name, size in (('_angelica_log_ring', 4 << 20), ('_angelica_log_total', 8)):
                dumps.append((symbol_addresses[name] - virt_base + phys_base, size, f'{destination}/{name}.bin'))
        mmu_commands = []
        if native:
            mmu_commands = [f'qom-get /machine/cpu{cpu} angelica-{reg}-el1'
                            for cpu in range(a.smp) for reg in ('tcr', 'ttbr0', 'ttbr1', 'sctlr')]
        commands = a.hmp + mmu_commands
        _, cpus, regs, *extra = qmp(mon, 'stop', 'info cpus', 'info registers -a', *commands, pmemsaves=dumps)
        open(f'{destination}/regs.txt', 'w').write(cpus + regs + ''.join(f'\n(qemu) {c}\n{r}' for c, r in zip(commands, extra)))
        if native:
            mmu_values = extra[len(a.hmp):]
            mmu = []
            for cpu in range(a.smp):
                values = [json.loads(value) for value in mmu_values[cpu * 4:cpu * 4 + 4]]
                tcr, ttbr0, ttbr1, sctlr = values
                mmu.append({'cpu': cpu, 'tcr_el1': hex(tcr), 'ttbr0_el1': hex(ttbr0),
                    'ttbr1_el1': hex(ttbr1), 'sctlr_el1': hex(sctlr),
                    'mmu_enabled': bool(sctlr & 1),
                    'tg0_bytes': {0: 4096, 1: 65536, 2: 16384}.get((tcr >> 14) & 3),
                    'tg1_bytes': {2: 4096, 1: 16384, 3: 65536}.get((tcr >> 30) & 3)})
            open(f'{destination}/mmu.json', 'w').write(json.dumps(mmu, indent=2) + '\n')
        raw = open(f'{destination}/fb.raw', 'rb').read()
        write_png(f'{destination}/fb.png', raw)
        result = {'status': 'not_decoded'}
        if font is not None:
            screen, unknown = decode_screen(raw, font)
            open(f'{destination}/fb.txt', 'w').write(screen)
            result = screen_result(screen, unknown)
        if capture_log:
            total, = struct.unpack('<Q', open(f'{destination}/_angelica_log_total.bin', 'rb').read())
            ring = open(f'{destination}/_angelica_log_ring.bin', 'rb').read()
            retained, _ = console_since(ring, total)
            log = retained.decode('utf-8', errors='replace')
            open(f'{destination}/kernel-log.txt', 'w').write(log)
            new_bytes, lost = console_since(ring, total, console_total)
            with open(stream_path, 'ab') as stream:
                if lost:
                    stream.write(f'\n[CAPTURE GAP: {lost} console bytes overwritten]\n'.encode())
                stream.write(new_bytes)
            console_total = total
            console_lost += lost
            full_log = open(stream_path, errors='replace').read()
            result = console_result(result, full_log, total, len(ring))
            result['console_capture_lost_bytes'] = console_lost
            result['console_stream_complete'] = console_lost == 0
        os.unlink(f'{destination}/fb.raw')
        captures += 1
        result['capture_number'] = captures
        result['elapsed_seconds'] = round(time.monotonic() - t0, 3)
        if native:
            result['mmu_observed'] = {
                'enabled_cpus': [row['cpu'] for row in mmu if row['mmu_enabled']],
                'all_cpus_use_4k': len(mmu) == a.smp and all(
                    row['mmu_enabled'] and row['tg0_bytes'] == 4096 and
                    row['tg1_bytes'] == 4096 for row in mmu)}
        open(f'{destination}/result.json', 'w').write(json.dumps(result, indent=2) + '\n')
        return result

    t0 = time.monotonic()
    next_capture = t0 + a.capture_interval
    stop_signal = None

    def request_stop(number, frame):
        nonlocal stop_signal
        stop_signal = number

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    result = {'status': 'qemu_exited', 'qemu_returncode': None}
    try:
        while p.poll() is None and not stop_signal and time.monotonic() - t0 < a.secs:
            if a.capture_interval and time.monotonic() >= next_capture:
                result = capture(f'{out}/checkpoints/{captures + 1:04d}')
                print(json.dumps(result), file=sys.stderr, flush=True)
                if a.stop_on_panic and result['status'] == 'panic':
                    break
                qmp(mon, 'cont')
                next_capture = time.monotonic() + a.capture_interval
            time.sleep(0.2)
        if p.poll() is None:
            result = capture(out)
            if stop_signal:
                result['stop_signal'] = stop_signal
        else:
            result = dict(result, status='qemu_exited', qemu_returncode=p.returncode)
            print(f'qemu exited early: {p.returncode}', file=sys.stderr)
    except (OSError, RuntimeError, ValueError) as exc:
        result = {'status': 'capture_failed', 'error': str(exc), 'completed_captures': captures}
        print(json.dumps(result), file=sys.stderr)
    finally:
        if p.poll() is None:
            p.kill()
        p.wait()
        if os.path.exists(f'{out}/ram.bin'):
            os.unlink(f'{out}/ram.bin')
    open(f'{out}/result.json', 'w').write(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result), file=sys.stderr)
    print(f'{out}/fb.png  {out}/regs.txt  {out}/qemu.log', file=sys.stderr)
    if a.fail_on_panic and result['status'] == 'panic':
        return 2
    if a.fail_on_panic and result['status'] in ('incomplete_decode', 'blank_screen'):
        return 3
    if result['status'] in ('qemu_exited', 'capture_failed'):
        return 1


if __name__ == '__main__':
    sys.exit(main())
