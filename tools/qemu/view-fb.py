#!/usr/bin/env python3
"""Attach a GTK screen window to an already running, headless Angelica QEMU."""
import argparse
import json
from pathlib import Path
import socket
import tempfile

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GdkPixbuf, GLib


def grab_frame(qmp, path, address, size):
    # QEMU's Unix QMP listener serves one connection at a time. Release it
    # after every frame so the runner can still capture/stop the guest.
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(3)
        sock.connect(qmp)
        with sock.makefile('rw') as channel:
            json.loads(channel.readline())

            def call(name, **arguments):
                channel.write(json.dumps({'execute': name, 'arguments': arguments}) + '\n')
                channel.flush()
                while True:
                    line = channel.readline()
                    if not line:
                        raise ConnectionError('QEMU disconnected')
                    reply = json.loads(line)
                    if 'error' in reply:
                        raise RuntimeError(reply['error'])
                    if 'return' in reply:
                        return reply['return']

            call('qmp_capabilities')
            call('pmemsave', val=address, size=size, filename=str(path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('qmp', help='existing QEMU Unix QMP socket')
    parser.add_argument('--addr', type=lambda s: int(s, 0), default=0x5e605000)
    parser.add_argument('--width', type=int, default=720)
    parser.add_argument('--height', type=int, default=1600)
    parser.add_argument('--stride', type=int, default=2880)
    args = parser.parse_args()
    if (not 0 < args.width <= 4096 or not 0 < args.height <= 4096 or
            not args.width * 4 <= args.stride <= 65536):
        parser.error('invalid framebuffer dimensions/stride')
    window = Gtk.Window(title='Redmi 9C - live framebuffer (QEMU)')
    window.set_default_size(360, 800)
    image = Gtk.Image()
    window.add(image)
    window.connect('destroy', Gtk.main_quit)
    window.show_all()
    with tempfile.TemporaryDirectory(prefix='angelica-screen-', dir='/tmp/opencode') as tmp:
        frame = Path(tmp) / 'frame.raw'

        def refresh():
            try:
                grab_frame(args.qmp, frame, args.addr, args.stride * args.height)
                raw = frame.read_bytes()
                rgb = bytearray(args.width * args.height * 3)
                for y in range(args.height):
                    row = raw[y * args.stride:y * args.stride + args.width * 4]
                    start = y * args.width * 3
                    rgb[start:start + args.width * 3:3] = row[2::4]
                    rgb[start + 1:start + args.width * 3:3] = row[1::4]
                    rgb[start + 2:start + args.width * 3:3] = row[0::4]
                pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(
                    GLib.Bytes.new(bytes(rgb)), GdkPixbuf.Colorspace.RGB,
                    False, 8, args.width, args.height, args.width * 3)
                scale = min(window.get_allocated_width() / args.width,
                            window.get_allocated_height() / args.height)
                image.set_from_pixbuf(pixbuf.scale_simple(
                    max(1, int(args.width * scale)), max(1, int(args.height * scale)),
                    GdkPixbuf.InterpType.BILINEAR))
                return True
            except (OSError, RuntimeError, ValueError) as exc:
                window.set_title('Redmi 9C - last frame (QEMU disconnected)')
                print(str(exc), flush=True)
                return False

        refresh()
        GLib.timeout_add(250, refresh)
        print('Live Redmi 9C framebuffer window opened', flush=True)
        Gtk.main()


if __name__ == '__main__':
    main()
