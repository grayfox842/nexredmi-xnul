#!/usr/bin/env python3
"""Check console-ring wrap, loss detection and preservation of boot evidence."""
import importlib.util
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
spec = importlib.util.spec_from_file_location(
    'runner', Path(__file__).resolve().parent.parent / 'qemu-angelica.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def main():
    rng = random.Random(203)
    cases = 0
    for capacity in (8, 64, 4096):
        history = rng.randbytes(capacity * 4)
        for total in (0, 1, capacity - 1, capacity, capacity + 1, capacity * 3 + 7):
            ring = bytearray(capacity)
            for index, value in enumerate(history[:total]):
                ring[index % capacity] = value
            for previous in (0, max(0, total - capacity // 2), total):
                data, lost = runner.console_since(bytes(ring), total, previous)
                start = max(previous, total - capacity)
                assert data == history[start:total]
                assert lost == start - previous
                cases += 1
    try:
        runner.console_since(bytes(8), 1, 2)
    except ValueError:
        pass
    else:
        raise AssertionError('a backwards byte counter must fail closed')

    history = (b'hfs: mounted iOSRoot on device b(1, 0)\n'
               b'ANGELICA init: exec /sbin/launchd returned 0\n'
               b'Early boot complete. Continuing system boot.\n'
               b'ANGELICA exec: pid 25 name SpringBoard uid 501\n')
    history += b'continued activity\n' * 500
    history += b'panic(cpu 1 caller 0x1234): diagnostic sentinel\n'
    ring = bytearray(256)
    collected = bytearray()
    previous = 0
    for total in list(range(80, len(history), 80)) + [len(history)]:
        for index in range(previous, total):
            ring[index % len(ring)] = history[index]
        new, lost = runner.console_since(bytes(ring), total, previous)
        assert lost == 0
        collected += new
        previous = total
    assert collected == history
    result = runner.console_result({'status': 'blank_screen'}, collected.decode(),
                                   len(history), len(ring))
    assert result['status'] == 'panic'
    assert all(result['boot_observed'].values())
    assert result['console_ring_wrapped']
    print(json.dumps({'passed': cases + 2, 'checks': [
        '54 empty, partial, wrapped and incremental ring cases',
        'backwards byte counter rejected',
        'stream retains all four boot milestones and late panic after ring wrap',
    ]}, indent=2))


if __name__ == '__main__':
    main()
