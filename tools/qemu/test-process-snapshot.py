#!/usr/bin/env python3
"""Check the actual snapshot reader's page walk and bounded stack handling."""
import ast
from pathlib import Path
import struct


source = Path(__file__).with_name('process-snapshot.py').read_text()
tree = ast.parse(source)
helpers = {'physical', 'translate', 'memory', 'u64', 'backtrace'}
module = ast.Module(body=[node for node in tree.body
                         if isinstance(node, ast.FunctionDef) and node.name in helpers],
                    type_ignores=[])
namespace = {'struct': struct, 'ram_start': 0x40000000, 'ram_end': 0x40010000}
exec(compile(module, '<snapshot reader helpers>', 'exec'), namespace)

# A bad offset/PTE must never turn a physical read into an MMIO side effect.
for address, size in [(0x11230000, 4), (0x3fffffff, 1), (0x40010000, 1),
                      (0x4000ffff, 2), (0x40000000, -1)]:
    try:
        namespace['physical'](address, size)
    except ValueError:
        pass
    else:
        raise AssertionError('Out-of-DRAM read was not rejected')

pages = {address: bytearray(4096) for address in
         (0x40000000, 0x40001000, 0x40002000, 0x40003000, 0x40005000)}
def physical(address, size):
    page = pages[address & ~4095]
    return bytes(page[address & 4095:(address & 4095) + size])

def entry(table, index, value):
    struct.pack_into('<Q', pages[table], index * 8, value)

namespace.update({'physical': physical, 'pu64': lambda address: struct.unpack('<Q', physical(address, 8))[0],
                  'kernel_table': 0x40000000})
entry(0x40000000, 0, 0x40001003)
entry(0x40001000, 0, 0x40002003)
entry(0x40002000, 1, 0x40003003)
entry(0x40002000, 2, 0x40005003)
walk = namespace['translate']
assert walk(0x1234, 0x40000000) == 0x40003234
assert walk(0xffffff8000001234, 0x40000000) == 0x40003234
pages[0x40003000][-8:] = b'ABCDEFGH'
pages[0x40005000][:8] = b'IJKLMNOP'
assert namespace['memory'](0x1ff8, 16, 0x40000000) == b'ABCDEFGHIJKLMNOP'

# 2-MiB and 1-GiB block leaves must retain the full block offset.
entry(0x40001000, 1, 0x80000001)
entry(0x40000000, 1, 0xc0000001)
assert walk(0x201234, 0x40000000) == 0x80001234
assert walk(0x40001234, 0x40000000) == 0xc0001234
for address in (0x3000, 0x400000, 0x80000000):
    try:
        walk(address, 0x40000000)
    except ValueError:
        pass
    else:
        raise AssertionError('Invalid PTE was accepted')

# Repeated/decreasing frame pointers and a nonresident stack end unwinding.
struct.pack_into('<QQ', pages[0x40003000], 0x100, 0x1100, 0x180002000)
state = {'pc': '0x180000000', 'lr': '0x180001000', 'fp': '0x1100'}
assert namespace['backtrace'](state, 0x40000000) == [
    '0x180000000', '0x180001000', '0x180002000']
state['fp'] = '0x3000'
assert namespace['backtrace'](state, 0x40000000) == ['0x180000000', '0x180001000']
print('15 reader checks passed: DRAM bounds, 4-KiB pages, block leaves, holes, stack termination')
