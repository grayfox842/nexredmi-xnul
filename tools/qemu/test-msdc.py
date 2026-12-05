#!/usr/bin/env python3
"""Exercise the native MSDC device using QEMU's qtest MMIO/DMA interface."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

BASE = 0x11230000
RAM = 0x40010000
HIGH_RAM = 0x100010000
CMDRDY, CMDTMO, XFER, DMA_DONE, DATTMO = [1 << n for n in (8, 9, 12, 13, 14)]
ALL = 0xffffffff


class QTest:
    def __init__(self, binary, disk, log, machine='virt,gic-version=3'):
        self.log = log
        self.p = subprocess.Popen([binary, '-M', machine,
            '-cpu', 'cortex-a53', '-m', '4G', '-accel', 'qtest',
            '-display', 'none', '-serial', 'none', '-monitor', 'none',
            '-qtest', 'stdio', '-nic', 'none',
            '-drive', f'if=none,id=card,file={disk},format=raw,snapshot=on',
            '-device', 'emmc,drive=card,bus=angelica-msdc'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
            text=True, bufsize=1)

    def query(self, command):
        self.p.stdin.write(command + '\n')
        self.p.stdin.flush()
        answer = self.p.stdout.readline().strip()
        if not answer.startswith('OK'):
            raise RuntimeError(f'{command}: {answer!r}; see qtest stderr')
        return answer[2:].strip()

    def wr(self, offset, value):
        self.query(f'writel {BASE + offset:#x} {value:#x}')

    def rd(self, offset):
        return int(self.query(f'readl {BASE + offset:#x}'), 16)

    def advance(self):
        self.query('clock_step 1000000')

    def read(self, address, size):
        return bytes.fromhex(self.query(f'read {address:#x} {size}')[2:])

    def write(self, address, data):
        self.query(f'write {address:#x} {len(data)} 0x{data.hex()}')

    def command(self, opcode, arg=0, response=1, dtype=0, write=False, blocks=1):
        self.wr(0x0c, ALL)
        self.wr(0x50, blocks)
        self.wr(0x38, arg)
        self.wr(0x34, opcode | response << 7 | dtype << 11 |
                int(write) << 13 | 512 << 16)
        status = self.rd(0x0c)
        assert status & CMDRDY and not status & CMDTMO, (opcode, hex(status))
        return self.rd(0x40)

    def dma(self, address, size, descriptor=False):
        self.wr(0x8c, address >> 32)
        self.wr(0x90, address & 0xffffffff)
        self.wr(0xa8, size)
        self.wr(0x98, 1 | (0x100 if descriptor else 0))
        assert self.rd(0x9c) & 1
        self.advance()
        assert not self.rd(0x9c) & 1
        return self.rd(0x0c)

    def stop(self):
        self.command(12, response=1)

    def close(self):
        self.p.terminate()
        try:
            self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()


def run(binary, outdir, machine='virt,gic-version=3'):
    passed = []
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='msdc-qtest-', dir='/tmp/opencode') as tmp:
        disk = Path(tmp) / 'emmc.img'
        data = bytes((i * 17 + 0x3b) & 255 for i in range(1024))
        with disk.open('xb') as f:
            f.truncate(4 << 30)
            f.seek(4096 * 512)
            f.write(data)
        with (outdir / 'qtest-stderr.txt').open('w') as log:
            q = QTest(binary, str(disk), log, machine)
            try:
                q.wr(0x00, 1 | 4 | 8)
                assert q.rd(0x00) & 0x80 and not q.rd(0x00) & 4
                passed.append('clock stable and reset self-clear')
                q.command(0, response=0)
                for _ in range(10):
                    if q.command(1, 0x40ff8080, response=3) & (1 << 31):
                        break
                    q.advance()
                else:
                    raise AssertionError('eMMC power-up did not finish')
                q.command(2, response=2)
                q.command(3, 0x10000)
                q.command(7, 0x10000)
                q.command(16, 512)
                assert q.command(13, 0x10000) & 0x100
                passed.append('native eMMC identification and selection')
                q.command(6, (3 << 24) | (183 << 16) | (1 << 8), response=7)
                assert q.command(13, 0x10000) & 0x100
                passed.append('eMMC SWITCH and ready status')
                q.wr(0x00, 1 | 8)
                q.command(8, dtype=1)
                ext_csd = b''.join(struct.pack('<I', q.rd(0x1c)) for _ in range(128))
                assert len(ext_csd) == 512 and ext_csd[33] == 0
                assert q.rd(0x0c) & XFER
                passed.append('PIO EXT_CSD cache-state query for opt-in write driver')
                q.command(17, 4096, dtype=1)
                q.wr(0x0c, CMDRDY)
                assert not q.rd(0x0c) & CMDRDY
                received = bytearray()
                while len(received) < 512:
                    avail = q.rd(0x14) & 0xff
                    assert 0 < avail <= 128 and avail % 4 == 0
                    for _ in range(avail // 4):
                        received += struct.pack('<I', q.rd(0x1c))
                assert received == data[:512]
                assert q.rd(0x0c) & XFER
                q.wr(0x0c, XFER)
                assert not q.rd(0x0c) & XFER
                passed.append('PIO byte-counted FIFO, data and W1C interrupts')
                q.wr(0x00, 1)
                q.command(17, 4096, dtype=1)
                status = q.dma(RAM, 512)
                assert status & XFER and status & DMA_DONE and not status & DATTMO
                assert q.read(RAM, 512) == data[:512] and q.rd(0x3c) == 0
                passed.append('single-block basic DMA')
                q.command(18, 4096, dtype=2, blocks=2)
                assert q.dma(RAM, 1024) & XFER
                assert q.read(RAM, 1024) == data
                q.stop()
                passed.append('multi-block DMA and STOP_TRANSMISSION')
                q.command(17, 4097, dtype=1)
                assert q.dma(HIGH_RAM, 512) & XFER
                assert q.read(HIGH_RAM, 512) == data[512:]
                passed.append('36-bit DMA address above 4 GiB')
                sentinel = b'\xa5' * 512
                q.write(RAM, sentinel)
                q.command(17, 4096, dtype=1)
                status = q.dma(RAM, 256)
                assert status & DATTMO and not status & XFER
                assert q.read(RAM, 512) == sentinel
                q.stop()
                passed.append('invalid DMA length rejects before copying')
                q.command(17, 4096, dtype=1)
                q.wr(0x90, RAM)
                q.wr(0x8c, 0)
                q.wr(0xa8, 512)
                q.wr(0x98, 1)
                q.wr(0x98, 2)
                q.advance()
                assert not q.rd(0x9c) & 1 and not q.rd(0x0c) & XFER
                assert q.read(RAM, 512) == sentinel
                q.stop()
                passed.append('DMA STOP cancels pending transfer')
                q.command(24, 4096, dtype=1, write=True)
                assert q.dma(RAM, 512) & XFER
                status = q.command(13, 0x10000)
                assert status & 0x100 and (status >> 9) & 15 == 4
                assert not status & 0xfff98080
                q.command(17, 4096, dtype=1)
                assert q.dma(HIGH_RAM, 512) & XFER
                assert q.read(HIGH_RAM, 512) == sentinel
                with disk.open('rb') as f:
                    f.seek(4096 * 512)
                    assert f.read(512) == data[:512]
                passed.append('DMA writes stay in temporary snapshot')
                q.command(17, 4096, dtype=1)
                status = q.dma(RAM, 512, descriptor=True)
                assert status & DATTMO and not status & XFER
                q.stop()
                passed.append('unsupported descriptor DMA reports error')
            finally:
                q.close()
    result = {'passed': len(passed), 'checks': passed}
    (outdir / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('qemu')
    parser.add_argument('outdir')
    parser.add_argument('--machine', default='virt,gic-version=3')
    args = parser.parse_args()
    print(json.dumps(run(args.qemu, args.outdir, args.machine), indent=2))
