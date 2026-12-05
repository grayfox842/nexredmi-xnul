#!/usr/bin/env python3
"""Check RAM framebuffer scanout through QEMU's actual screendump path."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import time

BASE = 0x5e605000
WIDTH, HEIGHT, STRIDE = 96, 160, 416


def run(binary, outdir, machine='virt,gic-version=3'):
    outdir = Path(outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    checks = []
    with tempfile.TemporaryDirectory(prefix='angelica-fb-', dir='/tmp/opencode') as tmp:
        mon = str(Path(tmp) / 'qmp.sock')
        command = [str(Path(binary).resolve()), '-M', machine,
                   '-cpu', 'cortex-a53', '-m', '2G' if machine == 'mt6765-angelica' else '1G', '-accel', 'qtest',
                   '-display', 'none', '-serial', 'none', '-monitor', 'none',
                   '-nic', 'none', '-qtest', 'stdio',
                   '-qmp', f'unix:{mon},server=on,wait=off']
        for prop, value in (('width', WIDTH), ('height', HEIGHT), ('stride', STRIDE)):
            command += ['-global', f'mt6765-fb.{prop}={value}']
        with (outdir / 'qtest-stderr.txt').open('w') as log:
            p = subprocess.Popen(command, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=log, text=True)
            sock = socket.socket(socket.AF_UNIX)
            sock.settimeout(10)
            try:
                deadline = time.monotonic() + 10
                while True:
                    try:
                        sock.connect(mon)
                        break
                    except (FileNotFoundError, ConnectionRefusedError):
                        if p.poll() is not None or time.monotonic() >= deadline:
                            raise RuntimeError('QEMU did not open QMP; see qtest-stderr.txt')
                        time.sleep(0.02)
                with sock.makefile('rw') as qmp:
                    json.loads(qmp.readline())

                    def call(name, **arguments):
                        qmp.write(json.dumps({'execute': name, 'arguments': arguments}) + '\n')
                        qmp.flush()
                        while True:
                            reply = json.loads(qmp.readline())
                            if 'error' in reply:
                                raise RuntimeError(reply['error'])
                            if 'return' in reply:
                                return reply['return']

                    def query(command):
                        p.stdin.write(command + '\n')
                        p.stdin.flush()
                        reply = p.stdout.readline().strip()
                        if not reply.startswith('OK'):
                            raise RuntimeError(f'{command}: {reply!r}')
                        return reply[2:].strip()

                    def write(address, data):
                        query(f'write {address:#x} {len(data)} 0x{data.hex()}')

                    call('qmp_capabilities')
                    if machine == 'mt6765-angelica':
                        assert call('qom-get', path='/machine/cpu0',
                                    property='angelica-tcr-el1') == 0
                        assert call('qom-get', path='/machine/cpu7',
                                    property='angelica-ttbr1-el1') == 0
                        checks.append('native read-only CPU MMU register properties')
                        for step in (1, 75, 1, 65537, 1000000000, 2000000003):
                            query(f'clock_step {step}')
                            ns = call('qom-get', path='/machine', property='angelica-virtual-clock-ns')
                            for cpu in (0, 7):
                                ticks = call('qom-get', path=f'/machine/cpu{cpu}', property='angelica-counter')
                                assert ticks == ns * 13000000 // 1000000000, (ns, ticks)
                        checks.append('exact 13 MHz counter including fractional nanosecond boundaries')
                    colors = bytes.fromhex('0000ff00 00ff007f ff0000ff ffffff00')
                    write(BASE, colors)
                    write(BASE + WIDTH * 4, b'\xee' * (STRIDE - WIDTH * 4))
                    write(BASE + STRIDE, bytes.fromhex('332211ff'))
                    write(BASE + (HEIGHT - 1) * STRIDE + (WIDTH - 1) * 4,
                          bytes.fromhex('ff00ff00'))
                    image = outdir / 'scanout.ppm'
                    call('screendump', filename=str(image), format='ppm')
                    magic, dimensions, maximum, pixels = image.read_bytes().split(b'\n', 3)
                    assert (magic, dimensions, maximum) == (b'P6', b'96 160', b'255')
                    assert len(pixels) == WIDTH * HEIGHT * 3
                    checks.append('native display dimensions and RGB output size')
                    assert pixels[:12] == bytes.fromhex('ff0000 00ff00 0000ff ffffff')
                    checks.append('guest BGRA color order; alpha does not mask pixels')
                    assert pixels[WIDTH * 3:WIDTH * 3 + 3] == bytes.fromhex('112233')
                    assert pixels[-3:] == bytes.fromhex('ff00ff')
                    checks.append('padded guest row stride and final pixel')
                    observed = bytes.fromhex(query(f'read {BASE:#x} {len(colors)}')[2:])
                    assert observed == colors
                    checks.append('scanout leaves guest framebuffer memory unchanged')
            finally:
                sock.close()
                p.terminate()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
    result = {'passed': len(checks), 'checks': checks}
    (outdir / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('qemu')
    parser.add_argument('outdir')
    parser.add_argument('--machine', default='virt,gic-version=3')
    args = parser.parse_args()
    print(json.dumps(run(args.qemu, args.outdir, args.machine), indent=2))
