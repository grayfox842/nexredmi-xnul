#!/usr/bin/env python3
"""Verify eight-core GIC affinities and the Redmi GICR wake-address alias."""
import argparse
import json
from pathlib import Path
import subprocess


def run(binary, outdir, machine='virt,gic-version=3'):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    with (outdir / 'qtest-stderr.txt').open('w') as log:
        native = machine == 'mt6765-angelica'
        p = subprocess.Popen([binary, '-M', machine, '-cpu',
            'cortex-a53', '-smp', '8', '-m', '4G' if native else '1G', '-accel', 'qtest',
            '-display', 'none', '-serial', 'none', '-monitor', 'none',
            '-nic', 'none', '-qtest', 'stdio'], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=log, text=True)
        checks = []
        try:
            def query(command):
                p.stdin.write(command + '\n')
                p.stdin.flush()
                reply = p.stdout.readline().strip()
                if not reply.startswith('OK'):
                    raise RuntimeError(f'{command}: {reply!r}')
                return reply[2:].strip()

            mpidrs = []
            for cpu, expected in enumerate([0, 1, 2, 3, 0x100, 0x101, 0x102, 0x103]):
                normal = (0x0c100000 if native else 0x080a0000) + cpu * 0x20000
                alias = 0x0c100000 + cpu * 0x20000
                typer = int(query(f'readq {normal + 8:#x}'), 16)
                assert int(query(f'readq {alias + 8:#x}'), 16) == typer
                assert typer >> 32 == expected, (cpu, hex(typer))
                assert bool(typer & 0x10) == (cpu == 7)
                query(f'writel {alias + 0x14:#x} 0')
                waker = int(query(f'readl {normal + 0x14:#x}'), 16)
                assert not waker & 2
                assert int(query(f'readl {alias + 0x14:#x}'), 16) == waker
                mpidrs.append(hex(expected))
            checks += ['eight GICR affinities match two four-core MT6765 clusters',
                       'native Redmi GICR MMIO' if native else 'all Redmi GICR aliases read the same live controller',
                       'GICR Last bit only on CPU7',
                       'wake writes reach the native GICR']
            if native:
                typer = int(query('readl 0x0c000004'), 16)
                assert (typer & 31) == 8, hex(typer)
                checks.append('native GICD has 256 SPIs plus 32 private interrupts')
                for addr in (0x40000000, 0x5e605000, 0xbffffff8, 0x100000000, 0x13ffffff8):
                    query(f'writeq {addr:#x} {addr ^ 0x12345678:#x}')
                    assert int(query(f'readq {addr:#x}'), 16) == addr ^ 0x12345678
                checks.append('DRAM including physical addresses above 4 GiB')
                for addr in (0x3ffffff8, 0x140000000, 0x08000000, 0x080a0000):
                    query(f'writeq {addr:#x} 0x12345678')
                    assert int(query(f'readq {addr:#x}'), 16) == 0
                checks.append('DRAM boundaries and no legacy virt GIC aliases')
                assert int(query('readl 0x10006180'), 16) == 0x434c
                assert int(query('readl 0x10006184'), 16) == 0x434c
                assert int(query('readl 0x1020003c'), 16) == 0x1000
                assert int(query('readl 0x1020023c'), 16) == 0
                checks.append('SPM and cluster snapshots show only boot CPU powered on')
                query('writel 0x10006180 0xffffffff')
                assert int(query('readl 0x10006180'), 16) == 0x434c
                checks.append('NS write cannot fabricate secure power status')
                assert int(query('readl 0x1000c20c'), 16) == 0x190
                assert int(query('readl 0x1000c218'), 16) == 2
                query('writel 0x1000c218 3')
                assert int(query('readl 0x1000c218'), 16) == 0x80000003
                query('writel 0x1000c218 1')
                query('writel 0x1000c20c 0x800191')
                assert int(query('readl 0x1000c218'), 16) == 0x80000001
                assert int(query('readl 0x1000c20c'), 16) == 0x191
                checks.append('ARMPLL power acknowledgment and self-clearing divider latch')
        finally:
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
    result = {'machine': machine, 'passed': len(checks), 'mpidrs': mpidrs, 'checks': checks}
    (outdir / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('qemu')
    parser.add_argument('outdir')
    parser.add_argument('--machine', default='virt,gic-version=3')
    args = parser.parse_args()
    print(json.dumps(run(args.qemu, args.outdir, args.machine), indent=2))
