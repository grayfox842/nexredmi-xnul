#!/usr/bin/env python3
"""Wrap a complete HFS+/HFSX root in a disposable, sparse GPT eMMC disk.

The root source is opened read-only. The destination must not already exist.
Use QEMU snapshot=on for runs so this generated disk also remains a baseline.
"""
import argparse
import errno
import json
import os
from pathlib import Path
import struct
import uuid
import zlib

SECTOR = 512
FIRST = 2048
ENTRIES = 128
ENTRY_SIZE = 128


def gpt_header(current, alternate, first, last, table_lba, table_crc, disk_id):
    header = bytearray(SECTOR)
    struct.pack_into('<8sIIIIQQQQ16sQIII', header, 0, b'EFI PART', 0x10000,
                     92, 0, 0, current, alternate, first, last, disk_id,
                     table_lba, ENTRIES, ENTRY_SIZE, table_crc)
    struct.pack_into('<I', header, 16, zlib.crc32(header[:92]))
    return header


def copy_extent(src, dst, start, end, dest_base):
    done = start
    while done < end:
        length = min(16 << 20, end - done)
        try:
            copied = os.copy_file_range(src, dst, length, done, dest_base + done)
        except OSError as exc:
            if exc.errno not in (errno.EXDEV, errno.EINVAL, errno.ENOSYS,
                                 errno.EOPNOTSUPP):
                raise
            block = os.pread(src, length, done)
            copied = 0
            while copied < len(block):
                n = os.pwrite(dst, block[copied:], dest_base + done + copied)
                if not n:
                    raise OSError('short write while copying rootfs')
                copied += n
        if not copied:
            raise OSError('unexpected EOF while copying rootfs')
        done += copied


def build(source, destination):
    source = Path(source).resolve()
    destination = Path(destination).resolve()
    with source.open('rb') as src:
        stat = os.fstat(src.fileno())
        size = stat.st_size
        volume = os.pread(src.fileno(), 512, 1024)
        if volume[:2] not in (b'H+', b'HX'):
            raise ValueError('source must be a raw HFS+/HFSX volume')
        block_size, blocks = struct.unpack_from('>II', volume, 40)
        if size % SECTOR or block_size * blocks != size:
            raise ValueError('source is truncated or its HFS volume size disagrees')
        root_sectors = size // SECTOR
        total = FIRST + root_sectors + FIRST
        last = total - 1
        table = bytearray(ENTRIES * ENTRY_SIZE)
        struct.pack_into('<16s16sQQQ72s', table, 0,
                         uuid.UUID('48465300-0000-11aa-aa11-00306543ecac').bytes_le,
                         uuid.UUID('a96b6ca1-5e06-45de-a42f-1450bade0001').bytes_le,
                         FIRST, FIRST + root_sectors - 1, 0,
                         'userdata'.encode('utf-16le'))
        disk_id = uuid.UUID('a96b6ca1-5e06-45de-a42f-1450bade0000').bytes_le
        crc = zlib.crc32(table)
        mbr = bytearray(SECTOR)
        struct.pack_into('<B3sB3sII', mbr, 446, 0, b'\0\2\0', 0xee,
                         b'\xff\xff\xff', 1, min(last, 0xffffffff))
        mbr[510:512] = b'\x55\xaa'
        with destination.open('xb') as dst:
            dst.truncate(total * SECTOR)
            dst.write(mbr)
            dst.write(gpt_header(1, last, 34, last - 33, 2, crc, disk_id))
            dst.write(table)
            dst.seek((last - 32) * SECTOR)
            dst.write(table)
            dst.write(gpt_header(last, 1, 34, last - 33, last - 32, crc, disk_id))
            dst.flush()
            position = 0
            while position < size:
                try:
                    start = os.lseek(src.fileno(), position, os.SEEK_DATA)
                    end = min(size, os.lseek(src.fileno(), start, os.SEEK_HOLE))
                except OSError as exc:
                    if exc.errno == errno.ENXIO:
                        break
                    if exc.errno not in (errno.EINVAL, errno.ENOTSUP):
                        raise
                    start, end = position, size
                copy_extent(src.fileno(), dst.fileno(), start, end, FIRST * SECTOR)
                position = end
            if os.fstat(src.fileno()).st_mtime_ns != stat.st_mtime_ns:
                raise RuntimeError('source rootfs changed while copying')
            os.fsync(dst.fileno())
        metadata = {'source': str(source), 'source_bytes': size,
                    'source_mtime_ns': stat.st_mtime_ns,
                    'disk': str(destination), 'disk_bytes': total * SECTOR,
                    'partition_name': 'userdata', 'first_lba': FIRST,
                    'last_lba': FIRST + root_sectors - 1}
        with Path(str(destination) + '.json').open('x') as info:
            info.write(json.dumps(metadata, indent=2) + '\n')
        return metadata


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rootfs')
    parser.add_argument('output')
    args = parser.parse_args()
    print(json.dumps(build(args.rootfs, args.output), indent=2))
