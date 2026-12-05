#!/usr/bin/env python3
"""Execute A53 4K MMU, eight-CPU TLBI and physical/virtual timer IRQ tests."""
import argparse
import json
from pathlib import Path
import subprocess


def run(binary, outdir, threading='multi', icount=None):
    outdir = Path(outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).resolve().parent
    elf = outdir / 'mmu-probe.elf'
    build = ['clang', '--target=aarch64-none-elf', '-mcpu=cortex-a53',
             '-mgeneral-regs-only', '-O2', '-ffreestanding', '-fno-builtin',
             '-fno-stack-protector', '-nostdlib', '-fuse-ld=lld',
             '-Wl,-Ttext=0x40200000', '-Wl,-e,_start',
             str(source / 'mmu-probe.S'), str(source / 'mmu-probe.c'), '-o', str(elf)]
    subprocess.run(build, check=True, capture_output=True, text=True)
    command = [str(Path(binary).resolve()), '-M', 'mt6765-angelica',
               '-cpu', 'cortex-a53', '-smp', '8', '-m', '2G',
               '-accel', f'tcg,thread={threading}', '-display', 'none',
               '-serial', 'none', '-monitor', 'none', '-nic', 'none',
               '-semihosting-config', 'enable=on,target=native',
               '-device', f'loader,file={elf},cpu-num=0', '-no-reboot']
    if icount is not None:
        if threading != 'single':
            raise ValueError('instruction counting requires single-threaded TCG')
        command += ['-icount', f'shift={icount},align=off,sleep=off']
    timed_out = False
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=45)
        output, returncode = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired as error:
        def decode(value):
            return value.decode(errors='replace') if isinstance(value, bytes) else value or ''
        output = decode(error.stdout) + decode(error.stderr)
        returncode, timed_out = None, True
    (outdir / 'probe.txt').write_text(output)
    checks = [line[5:] for line in output.splitlines() if line.startswith('PASS ')]
    result = {'machine': 'mt6765-angelica', 'threading': threading,
              'icount': icount, 'timed_out': timed_out,
              'returncode': returncode, 'passed': len(checks),
              'success': returncode == 0 and 'ALL CHECKS PASSED' in output,
              'checks': checks, 'command': command, 'build': build}
    (outdir / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    if not result['success']:
        raise RuntimeError(('QEMU probe timed out\n' if timed_out else '') + output)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('qemu')
    parser.add_argument('outdir')
    parser.add_argument('--threading', choices=('single', 'multi'), default='multi')
    parser.add_argument('--icount', type=int, choices=range(11), metavar='SHIFT')
    args = parser.parse_args()
    if args.icount is not None and args.threading != 'single':
        parser.error('--icount requires --threading single')
    print(json.dumps(run(args.qemu, args.outdir, args.threading, args.icount), indent=2))
