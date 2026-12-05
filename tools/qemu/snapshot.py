#!/usr/bin/env python3
"""Save a consistent screen, console and CPU checkpoint without ending a run."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
spec = importlib.util.spec_from_file_location(
    'qemu_angelica', Path(__file__).resolve().parent.parent / 'qemu-angelica.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir')
    parser.add_argument('kernel', help='matching unstripped Mach-O')
    parser.add_argument('outdir', help='new/empty checkpoint directory')
    parser.add_argument('--quit', action='store_true', help='close this QEMU after saving consistent raw evidence')
    args = parser.parse_args()
    run_dir = Path(args.run_dir).resolve()
    out = Path(args.outdir).resolve()
    if out.exists() and any(out.iterdir()):
        parser.error('checkpoint directory must be empty')
    metadata = json.loads((run_dir / 'run.json').read_text())
    payload = Path(metadata['payload']).read_bytes()
    _, (runner.FB_BASE, runner.FB_W, runner.FB_H, runner.FB_STRIDE) = runner.guest_tree(payload)
    virt = struct.unpack_from('<Q', payload, 0x10)[0]
    phys = struct.unpack_from('<Q', payload, 0x38)[0]
    symbols = subprocess.check_output(['llvm-nm', '--defined-only', args.kernel], text=True)
    symbols = {line.split()[-1]: int(line.split()[0], 16)
               for line in symbols.splitlines() if len(line.split()) >= 3}
    required = ('_angelica_log_ring', '_angelica_log_total', '_iso_font')
    if any(name not in symbols for name in required):
        parser.error('matching Angelica kernel must have console ring and font symbols')
    font = runner.payload_data(payload, symbols['_iso_font'], 256 * 16)
    out.mkdir(parents=True, exist_ok=True)
    dumps = [(runner.FB_BASE, runner.FB_STRIDE * runner.FB_H, str(out / 'fb.raw'))]
    dumps += [(symbols[name] - virt + phys, size, str(out / (name + '.bin')))
              for name, size in (('_angelica_log_ring', 4 << 20), ('_angelica_log_total', 8))]
    mon = str(run_dir / 'mon.sock')
    running = 'running' in runner.qmp(mon, 'info status')[0]
    captured = False
    try:
        _, cpus, registers = runner.qmp(mon, 'stop', 'info cpus', 'info registers -a', pmemsaves=dumps)
        captured = True
    finally:
        if captured and args.quit:
            runner.qmp(mon, 'quit')
        elif running:
            runner.qmp(mon, 'cont')
    (out / 'regs.txt').write_text(cpus + registers)
    raw = (out / 'fb.raw').read_bytes()
    runner.write_png(str(out / 'fb.png'), raw)
    screen, unknown = runner.decode_screen(raw, font)
    (out / 'fb.txt').write_text(screen)
    total, = struct.unpack('<Q', (out / '_angelica_log_total.bin').read_bytes())
    ring = (out / '_angelica_log_ring.bin').read_bytes()
    start = max(0, total - len(ring))
    offset = start % len(ring)
    log = (ring[offset:] + ring[:offset])[:total - start].decode('utf-8', errors='replace')
    (out / 'kernel-log.txt').write_text(log)
    history_path = run_dir / 'kernel-log-full.txt'
    history = history_path.read_text(errors='replace') if history_path.exists() else ''
    observed_log = history + '\n' + log if history else log
    result = runner.console_result(runner.screen_result(screen, unknown), observed_log, total, len(ring))
    initialized = re.findall(r'(\d+)/(\d+) CPUs initialized, SGI1 verified', observed_log)
    result['cpu_init_observed'] = list(map(int, initialized[-1])) if initialized else None
    result['guest_resumed'] = running and not args.quit
    result['qemu_quit'] = bool(args.quit)
    result['history_included'] = bool(history)
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    (out / 'fb.raw').unlink()
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
