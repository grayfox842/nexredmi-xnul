#!/usr/bin/env python3
"""Read-only, paused XNU process/thread snapshot through QMP physical reads.

Offsets must be compiled from the matching XNU configuration; see process-offsets.c.
Supports only this port's 39-bit VA, 4-KiB translation-table geometry.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import socket
import struct
import subprocess
import time

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('run')
ap.add_argument('output')
ap.add_argument('--kernel', required=True, help='matching unstripped kernel Mach-O')
ap.add_argument('--offsets', required=True, help='JSON offsets compiled for this kernel configuration')
ap.add_argument('--names', default='backboardd,SpringBoard,logd,logd_helper,containermanagerd,launchd')
args = ap.parse_args()
run = Path(args.run)
output = Path(args.output)
if output.exists():
    raise SystemExit('Refusing to overwrite a snapshot')
run_metadata = json.loads((run / 'run.json').read_text())
hardware = run_metadata.get('hardware', {})
if hardware.get('machine') != 'mt6765-angelica':
    raise SystemExit('Only the native MT6765 machine is supported')
ram_start = int(hardware['dram_base'], 0)
ram_end = ram_start + hardware['dram_bytes']
offsets = json.loads(Path(args.offsets).read_text())
kernel_hash = hashlib.sha256(Path(args.kernel).read_bytes()).hexdigest()
manifest_path = run / 'build-manifest.json'
if manifest_path.exists():
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('kernel_sha256') and kernel_hash != manifest['kernel_sha256']:
        raise SystemExit('Kernel hash differs from this run; refusing incorrect symbol addresses')
nm = subprocess.check_output(['llvm-nm', '--defined-only', args.kernel], text=True)
symbols = {p[-1]: int(p[0], 16) for line in nm.splitlines() if len(p := line.split()) >= 3}
if '_allproc' not in symbols:
    raise SystemExit('Matching kernel does not have the allproc symbol')
sock = socket.socket(socket.AF_UNIX)
sock.settimeout(30)
sock.connect(str(run / 'mon.sock'))
stream = sock.makefile('rw')
stream.readline()
def qmp(command, **arguments):
    stream.write(json.dumps({'execute': command, 'arguments': arguments}) + '\n')
    stream.flush()
    while True:
        value = json.loads(stream.readline())
        if 'error' in value:
            raise RuntimeError(str(value['error']))
        if 'return' in value:
            return value['return']
def hmp(command):
    return qmp('human-monitor-command', **{'command-line': command})
qmp('qmp_capabilities')
running = qmp('query-status')['running']
pages = {}
def physical(address, size):
    if address < ram_start or size < 0 or address + size > ram_end:
        raise ValueError(f'Refusing a physical read outside DRAM: {address:#x} + {size:#x}')
    result = bytearray()
    while size:
        page = address & ~4095
        if page not in pages:
            text = hmp(f'xp /512gx {page:#x}')
            values = []
            for line in text.splitlines():
                if ':' in line:
                    values.extend(int(value, 16) for value in re.findall(r'0x([0-9a-fA-F]{16})', line.split(':', 1)[1]))
            if len(values) != 512:
                raise RuntimeError(f'Physical read failed: {address:#x}: {text[:200]}')
            pages[page] = struct.pack('<512Q', *values)
        length = min(size, 4096 - (address & 4095))
        result.extend(pages[page][address & 4095:(address & 4095) + length])
        address += length
        size -= length
    return bytes(result)
def pu64(address):
    return struct.unpack('<Q', physical(address, 8))[0]
def translate(va, table):
    for shift in (30, 21, 12):
        entry = pu64((table & 0xfffffffff000) + (((va >> shift) & 511) * 8))
        if not entry & 1:
            raise ValueError(f'Unmapped VA {va:#x}, shift {shift}, PTE {entry:#x}')
        if shift == 12 or entry & 3 == 1:
            mask = (1 << shift) - 1
            return (entry & 0xfffffffff000 & ~mask) | (va & mask)
        table = entry
    raise AssertionError('No leaf')
def memory(va, size, table=None):
    table = kernel_table if table is None or va >> 63 else table
    result = bytearray()
    while size:
        length = min(size, 4096 - (va & 4095))
        result.extend(physical(translate(va, table), length))
        va += length
        size -= length
    return bytes(result)
def u64(va, table=None):
    return struct.unpack('<Q', memory(va, 8, table))[0]
def number(va, count, table=None):
    return int.from_bytes(memory(va, count, table), 'little')
def field(base, name, count=8, table=None):
    return number(base + offsets[name], count, table)
def cstring(pointer):
    return memory(pointer, min(256, 4096 - (pointer & 4095))).split(b'\0')[0].decode(errors='replace')
def descriptors(proc):
    result = []
    base = proc + offsets['proc_fd']
    count = field(base, 'fd_nfiles', 4)
    files = field(base, 'fd_ofiles')
    for index in range(min(count, 256)):
        pointer = u64(files + index * 8)
        if pointer < 0xffffff8000000000:
            continue
        entry = {'fd': index}
        try:
            glob = field(pointer, 'fp_glob')
            ops = field(glob, 'fg_ops')
            kind = field(ops, 'fileops_type', 4)
            entry['type'] = kind
            if kind == 1:
                vnode = field(glob, 'fg_data')
                entry['vnode'] = hex(vnode)
                parts = []
                seen = set()
                while vnode and vnode not in seen and len(seen) < 64:
                    seen.add(vnode)
                    name = field(vnode, 'vnode_name')
                    if name:
                        parts.append(cstring(name))
                    vnode = field(vnode, 'vnode_parent')
                # Parent chains do not cross mount points; this is not a full path.
                entry['vnode_path'] = '/' + '/'.join(reversed([part for part in parts if part != '/']))
        except (ValueError, RuntimeError) as exc:
            entry['error'] = str(exc)
        result.append(entry)
    return result
def saved_state(pointer, table):
    raw = memory(pointer, 272)
    return {'address': hex(pointer), 'flavor': struct.unpack_from('<I', raw)[0],
            'pc': hex(struct.unpack_from('<Q', raw, offsets['ss_pc'])[0]),
            'lr': hex(struct.unpack_from('<Q', raw, offsets['ss_lr'])[0]),
            'sp': hex(struct.unpack_from('<Q', raw, offsets['ss_sp'])[0]),
            'fp': hex(struct.unpack_from('<Q', raw, offsets['ss_fp'])[0]),
            'x': [hex(value) for value in struct.unpack_from('<29Q', raw, 8)]}
def backtrace(state, table):
    addresses = [state['pc'], state['lr']]
    frame = int(state['fp'], 16)
    seen = set()
    for _ in range(32):
        if not frame or frame in seen or frame & 7:
            break
        seen.add(frame)
        try:
            next_frame, lr = struct.unpack('<QQ', memory(frame, 16, table))
        except ValueError:
            break
        addresses.append(hex(lr))
        if next_frame <= frame:
            break
        frame = next_frame
    return addresses
start = time.monotonic()
report = {'run': str(run), 'guest_memory_writes': False, 'kernel': args.kernel,
          'kernel_sha256': kernel_hash, 'offsets': offsets, 'processes': [], 'selected': [],
          'host_timestamp_unix': time.time(),
          'limits': {'processes': 512, 'threads_per_process': 128, 'file_descriptors': 256,
                     'stack_frames': 32, 'vnode_parents': 64},
          'vnode_path_note': 'Parent-name chains omit intervening mount points'}
try:
    qmp('stop')
    kernel_table = qmp('qom-get', path='/machine/cpu0', property='angelica-ttbr1-el1')
    tcr = qmp('qom-get', path='/machine/cpu0', property='angelica-tcr-el1')
    if (tcr & 63) != 25 or ((tcr >> 16) & 63) != 25 or ((tcr >> 14) & 3) != 0 or ((tcr >> 30) & 3) != 2:
        raise RuntimeError(f'Unsupported translation geometry: {tcr:#x}')
    report['tcr_el1'] = hex(tcr)
    report['ttbr1_el1'] = hex(kernel_table)
    report['guest_virtual_clock_ns'] = qmp('qom-get', path='/machine', property='angelica-virtual-clock-ns')
    report['guest_counter_ticks'] = qmp('qom-get', path='/machine/cpu0', property='angelica-counter')
    if '_angelica_log_total' in symbols:
        report['console_total_bytes'] = u64(symbols['_angelica_log_total'])
    proc = u64(symbols['_allproc'])
    seen = set()
    while proc and proc not in seen and len(seen) < 512:
        seen.add(proc)
        name = memory(proc + offsets['proc_name'], 64).split(b'\0')[0].decode(errors='replace')
        pid = field(proc, 'proc_pid', 4)
        record = {'proc': hex(proc), 'pid': pid, 'name': name}
        report['processes'].append(record.copy())
        if any(name.startswith(wanted) for wanted in args.names.split(',')):
            try:
                record['files'] = descriptors(proc)
                ro = field(proc, 'proc_ro')
                record['proc_ro'] = hex(ro)
                task = field(ro, 'ro_task')
                record['task'] = hex(task)
                map_ = field(task, 'task_map')
                record['map'] = hex(map_)
                pmap = field(map_, 'map_pmap')
                record['pmap'] = hex(pmap)
                table = field(pmap, 'pmap_ttep')
                record['ttep'] = hex(table)
                shared = field(task, 'task_shared_region')
                record['shared_region'] = hex(shared)
                record.update({'task': hex(task), 'pmap': hex(pmap), 'ttep': hex(table),
                    'slide': hex(field(shared, 'shared_region_slide', 4)) if shared else None,
                    'mach_header': hex(field(task, 'task_mach_header')), 'threads': []})
                head = task + offsets['task_threads']
                link = u64(head)
                seen_threads = set()
                while link and link != head and link not in seen_threads and len(seen_threads) < 128:
                    seen_threads.add(link)
                    # XNU queue_iterate uses element chains: links are thread bases.
                    thread = link
                    entry = {'thread': hex(thread), 'state': hex(field(thread, 'thread_state', 4)),
                        'wait_event': hex(field(thread, 'thread_wait_event')), 'block_hint': field(thread, 'thread_block_hint', 2)}
                    for key in ['thread_upcb', 'thread_kpcb']:
                        pointer = field(thread, key)
                        if pointer:
                            try:
                                state = saved_state(pointer, table)
                                state['backtrace'] = backtrace(state, table)
                                entry[key] = state
                            except (ValueError, RuntimeError) as exc:
                                entry[key + '_error'] = str(exc)
                    record['threads'].append(entry)
                    link = field(thread, 'thread_next')
            except (ValueError, RuntimeError) as exc:
                record['error'] = str(exc)
            report['selected'].append(record)
        proc = field(proc, 'proc_next')
    report['cpu_registers'] = hmp('info registers -a')
    report['kernel_cpu_stacks'] = []
    for cpu, text in enumerate(report['cpu_registers'].split('CPU#')[1:]):
        pc = re.search(r' PC=([0-9a-f]+)', text)
        fp = re.search(r'X29=([0-9a-f]+)', text)
        lr = re.search(r'X30=([0-9a-f]+)', text)
        if pc and fp and lr and int(pc[1], 16) >> 63:
            state = {'pc': '0x' + pc[1], 'fp': '0x' + fp[1], 'lr': '0x' + lr[1]}
            report['kernel_cpu_stacks'].append({'cpu': cpu, 'backtrace': backtrace(state, kernel_table)})
    report['physical_pages_read'] = len(pages)
finally:
    report['pause_seconds'] = round(time.monotonic() - start, 3)
    try:
        if running:
            qmp('cont')
    finally:
        stream.close()
        sock.close()
with output.open('x') as destination:
    destination.write(json.dumps(report, indent=2) + '\n')
print(json.dumps({'output': str(output), 'processes': len(report['processes']),
    'selected': [{'name': p['name'], 'pid': p['pid'], 'threads': len(p.get('threads', [])),
                  'error': p.get('error')} for p in report['selected']],
    'pause_seconds': report['pause_seconds'], 'pages': len(pages)}, indent=2))
