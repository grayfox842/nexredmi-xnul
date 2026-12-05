#!/usr/bin/env python3
"""Exercise actual BSD strategy/write-buffer functions against a memory disk.

This tests buffering and partition bounds, not the hardware DMA implementation.
The separate qtest and a complete XNU boot are required for transport testing.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess


def extract(source, name):
    matches = list(re.finditer(r'(?m)^static (?:int|void)\n' + name + r'\(', source))
    if len(matches) != 1:
        raise ValueError(f'expected one definition of {name}')
    start = matches[0].start()
    brace = source.index('{', matches[0].end())
    depth = 1
    end = brace + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


PREFIX = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define MSDC_BLOCK 512u
#define B_READ 1
#define MIN(a,b) ((a)<(b)?(a):(b))
typedef uintptr_t addr64_t;
typedef uintptr_t vm_offset_t;
typedef char *caddr_t;
typedef struct buffer {
    int64_t block;
    uint32_t count, flags, resid;
    int error, completed, mapped;
    char *bytes;
} *buf_t;
static uint8_t disk[180224], before[180224], expected[180224], input[140000];
static uint8_t bounce[65536];
static struct {
    uint8_t sector[512], *bounce;
    uint32_t bounce_size, secsize;
    uint64_t first_block, nblocks, dma_pa;
    bool writable, pio;
    const char *last_stage;
} sm;
static unsigned reads, writes, fail_at, checks;
static int locked;
static addr64_t kvtophys(vm_offset_t p) { return p; }
static int msdc_xfer(uint64_t lba, uint32_t blocks, uint8_t *buf,
                     addr64_t physical, bool write) {
    assert(locked && write && blocks == 1 && physical == (uintptr_t)buf);
    assert(lba >= sm.first_block && lba < sm.first_block + sm.nblocks);
    if (++writes == fail_at) return EIO;
    memcpy(disk + lba * 512, buf, 512);
    return 0;
}
static int msdc_read_blocks(uint64_t lba, uint32_t blocks) {
    assert(locked && blocks && blocks <= 128);
    assert(lba >= sm.first_block && lba + blocks <= sm.first_block + sm.nblocks);
    memcpy(blocks > 1 ? sm.bounce : sm.sector, disk + lba * 512, blocks * 512);
    reads++;
    return 0;
}
static void msdc_lock_acquire(void) { assert(!locked); locked = 1; }
static void msdc_lock_release(void) { assert(locked); locked = 0; }
#define buf_blkno(bp) ((bp)->block)
#define buf_count(bp) ((bp)->count)
#define buf_flags(bp) ((bp)->flags)
#define buf_setresid(bp, v) ((bp)->resid = (v))
#define buf_seterror(bp, v) ((bp)->error = (v))
static int buf_map(buf_t bp, caddr_t *ptr) {
    assert(!bp->mapped); bp->mapped = 1; *ptr = bp->bytes; return 0;
}
static void buf_unmap(buf_t bp) { assert(bp->mapped); bp->mapped = 0; }
static void buf_biodone(buf_t bp) { assert(!bp->mapped); bp->completed++; }
'''

SUFFIX = r'''
static void reset(void) {
    for (unsigned i = 0; i < sizeof(disk); i++) disk[i] = (i * 137 + 41) & 255;
    memcpy(before, disk, sizeof(disk)); memcpy(expected, disk, sizeof(disk));
    for (unsigned i = 0; i < sizeof(input); i++) input[i] = (i * 53 + 19) & 255;
    memset(&sm, 0, sizeof(sm));
    sm.bounce = bounce; sm.bounce_size = sizeof(bounce);
    sm.first_block = 8; sm.nblocks = 320; sm.secsize = 512;
    sm.dma_pa = (uintptr_t)bounce; sm.writable = true;
    reads = writes = fail_at = 0; locked = 0;
}
static void check_write(int64_t block, uint32_t count, uint32_t secsize) {
    reset(); sm.secsize = secsize;
    struct buffer bp = {.block = block, .count = count, .bytes = (char *)input};
    uint64_t offset = sm.first_block * 512 + (uint64_t)block * secsize;
    assert(offset + count <= (sm.first_block + sm.nblocks) * 512);
    memcpy(expected + offset, input, count);
    angelica_msdc_strategy(&bp);
    assert(!bp.error && bp.resid == 0 && bp.completed == 1 && !locked);
    assert(memcmp(disk, expected, sizeof(disk)) == 0);
    if (count % 512) assert(reads != 0);
    checks++;
}
static void check_reject(int64_t block, uint32_t count, bool enabled) {
    reset(); sm.writable = enabled;
    struct buffer bp = {.block = block, .count = count, .bytes = (char *)input};
    angelica_msdc_strategy(&bp);
    assert(bp.error == (enabled ? EINVAL : EROFS));
    assert(bp.resid == count && bp.completed == 1 && !writes && !reads && !locked);
    assert(memcmp(disk, before, sizeof(disk)) == 0);
    checks++;
}
int main(void) {
    check_write(0, 512, 512); check_write(0, 1, 512);
    check_write(1, 513, 512); check_write(3, 65536, 512);
    check_write(3, 65537, 512); check_write(3, 131073, 512);
    check_write(319, 512, 512); check_write(320, 0, 512);
    check_write(1, 65537, 1024); check_write(1, 65537, 4096);
    check_write(1, 65537, 16384);
    uint32_t random = 0x6765;
    for (unsigned i = 0; i < 192; i++) {
        random = random * 1664525u + 1013904223u;
        uint32_t block = random % 320;
        random = random * 1664525u + 1013904223u;
        uint32_t count = random % (MIN(139999u, (320 - block) * 512) + 1);
        check_write(block, count, 512);
    }
    check_reject(0, 512, false); check_reject(-1, 512, true);
    check_reject(INT64_MAX, 512, true); check_reject(320, 1, true);
    check_reject(319, 513, true); check_reject(321, 0, true);
    reset(); sm.writable = false;
    struct buffer read = {.block = 2, .count = 65537, .flags = B_READ,
                          .bytes = (char *)input};
    angelica_msdc_strategy(&read);
    assert(!read.error && !read.resid && read.completed == 1 && !writes);
    assert(memcmp(input, disk + sm.first_block * 512 + 1024, 65537) == 0);
    assert(memcmp(disk, before, sizeof(disk)) == 0); checks++;
    reset(); fail_at = 2;
    struct buffer failed = {.block = 2, .count = 1024, .bytes = (char *)input};
    angelica_msdc_strategy(&failed);
    assert(failed.error == EIO && failed.resid && failed.completed == 1 && !locked);
    assert(memcmp(disk, before, sm.first_block * 512 + 1024) == 0);
    assert(memcmp(disk + sm.first_block * 512 + 1536,
                  before + sm.first_block * 512 + 1536,
                  sizeof(disk) - sm.first_block * 512 - 1536) == 0); checks++;
    reset(); sm.pio = true;
    assert(msdc_write_blocks(sm.first_block, 1) == EROFS && !writes); checks++;
    reset(); locked = 1;
    assert(msdc_write_blocks(sm.first_block - 1, 1) == EINVAL);
    assert(msdc_write_blocks(sm.first_block + sm.nblocks - 1, 2) == EINVAL);
    assert(msdc_write_blocks(sm.first_block, 0) == EINVAL);
    assert(msdc_write_blocks(sm.first_block, 129) == EINVAL && !writes); checks++;
    printf("PASS %u driver buffering, partial-sector, bound and error checks\n", checks);
    return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', help='patched bsd/dev/angelica_msdc.c')
    parser.add_argument('outdir')
    parser.add_argument('--cc', default='cc')
    args = parser.parse_args()
    source = Path(args.source).read_text()
    directory = Path(args.outdir).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    program = PREFIX + '\n' + extract(source, 'msdc_write_blocks')
    program += '\n' + extract(source, 'angelica_msdc_strategy') + '\n' + SUFFIX
    path = directory / 'driver-write-probe.c'
    path.write_text(program)
    command = [args.cc, '-std=gnu11', '-O1', '-g', '-Wall', '-Wextra',
               '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
               str(path), '-o', str(directory / 'driver-write-probe')]
    build = subprocess.run(command, text=True, capture_output=True)
    (directory / 'build.log').write_text(build.stdout + build.stderr)
    build.check_returncode()
    result = subprocess.run([str(directory / 'driver-write-probe')],
                            text=True, capture_output=True, timeout=20)
    output = result.stdout + result.stderr
    (directory / 'probe.txt').write_text(output)
    matches = re.findall(r'^PASS (\d+) ', output, re.M)
    report = {'passed': int(matches[-1]) if matches else 0,
              'returncode': result.returncode, 'build': command,
              'source': str(Path(args.source).resolve()),
              'transport_test': False}
    (directory / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(output, end='')
    result.check_returncode()


if __name__ == '__main__':
    main()
