#!/usr/bin/env python3
"""Run actual XNU console functions with a guarded host framebuffer.

Checks native mode selection, pixel alpha, cursor bounds and USB-ring input.
This does not validate the phone's display registers or replace a QEMU boot.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def function(source, name):
    matches = list(re.finditer(r'(?m)^(?:static )?(?:void|int)\n' + name + r'\(', source))
    if len(matches) != 1:
        raise ValueError(f'expected one definition of {name}')
    start = matches[0].start()
    end = source.index('{', matches[0].end()) + 1
    depth = 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


PREFIX = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define ISO_CHAR_WIDTH 8
#define ISO_CHAR_HEIGHT 16
#define ATTR_BOLD 1
#define ATTR_UNDER 2
#define ATTR_REVERSE 4
#define kPEGraphicsMode 1
#define kPETextMode 2
typedef bool boolean_t;
static struct {
    unsigned v_width, v_height, v_depth, v_rowbytes, v_rowscanbytes, v_rows;
    uintptr_t v_baseaddr;
} vinfo;
static uint32_t vc_color_fore, vc_color_back;
static unsigned char *vc_rendered_font;
static unsigned vc_rendered_char_size;
static _Alignas(uint32_t) unsigned char vc_rendered_char[16 * 8 * 4];
static unsigned char iso_font[256 * 16];
static unsigned checks, ring_chars, drawn_chars;
static char ring_char, drawn_char;
static void gc_clear_line(unsigned x, unsigned y, int which) {
    (void)x; (void)y; (void)which; assert(!"unexpected partial clear");
}
static struct { struct { unsigned long v_display; } video; } PE_state;
static int requested_mode, have_arg, arg_value;
static void check_for_panic_log(void) {}
static bool PE_parse_boot_argn(const char *name, void *out, unsigned size) {
    assert(!strcmp(name, "angelicafb_text") && size == sizeof(int));
    memcpy(out, &arg_value, size); return have_arg;
}
static void PE_initialize_console(void *video, int mode) {
    assert(video == &PE_state.video); requested_mode = mode;
}
#define kprintf(...) ((void)0)
static void angelica_log_append(const char *s, int n) {
    assert(n == 1); ring_chars++; ring_char = *s;
}
static void _cnputc(char c, bool poll) {
    assert(poll); drawn_chars++; drawn_char = c;
}
'''

SUFFIX = r'''
enum { WIDTH = 720, HEIGHT = 1600, PIXELS = WIDTH * HEIGHT };
static uint32_t guarded[PIXELS + 2];
static void colors(unsigned depth, int fore, int back) {
    vinfo.v_depth = depth;
    vc_update_color(fore, true); vc_update_color(back, false);
}
int main(void) {
    guarded[0] = guarded[PIXELS + 1] = 0x6765a53u;
    uint32_t *fb = guarded + 1;
    vinfo.v_width = WIDTH; vinfo.v_height = HEIGHT;
    vinfo.v_rowbytes = vinfo.v_rowscanbytes = WIDTH * 4;
    vinfo.v_rows = HEIGHT / ISO_CHAR_HEIGHT;
    vinfo.v_baseaddr = (uintptr_t)fb;
    for (unsigned i = 0; i < sizeof(iso_font); i++) iso_font[i] = (i * 73 + 41) & 255;
    for (int fg = 0; fg < 8; fg++) for (int bg = 0; bg < 8; bg++) {
        colors(32, fg, bg);
        for (unsigned attrs = 0; attrs < 8; attrs++) {
            vc_paint_char_32(WIDTH / 8 - 1, HEIGHT / 16 - 1, 'A', attrs, 0, 0);
            unsigned foreground = 0, background = 0;
            for (unsigned y = HEIGHT - 16; y < HEIGHT; y++) {
                for (unsigned x = WIDTH - 8; x < WIDTH; x++) {
                    uint32_t pixel = fb[y * WIDTH + x];
                    assert(pixel == vc_color_fore || pixel == vc_color_back);
                    foreground += pixel == vc_color_fore;
                    background += pixel == vc_color_back;
#ifdef ARM64_BOARD_CONFIG_ANGELICA
                    assert((pixel >> 24) == 255);
#else
                    assert((pixel >> 24) == 0);
#endif
                }
            }
            assert(foreground && background); checks++;
        }
    }
    colors(32, 7, 0);
    vc_clear_screen(0, 0, 0, HEIGHT / 16, 2);
    for (unsigned i = 0; i < PIXELS; i++) assert(fb[i] == vc_color_back);
    checks++;
    vc_reverse_cursor(WIDTH / 8 - 1, HEIGHT / 16 - 1);
    for (unsigned y = 0; y < HEIGHT; y++) for (unsigned x = 0; x < WIDTH; x++) {
        uint32_t wanted = vc_color_back;
        if (x >= WIDTH - 8 && y >= HEIGHT - 16) {
#ifdef ARM64_BOARD_CONFIG_ANGELICA
            wanted ^= 0x00ffffffu;
#else
            wanted = ~wanted;
#endif
        }
        assert(fb[y * WIDTH + x] == wanted);
    }
    vc_reverse_cursor(WIDTH / 8 - 1, HEIGHT / 16 - 1);
    for (unsigned i = 0; i < PIXELS; i++) assert(fb[i] == vc_color_back);
    assert(guarded[0] == 0x6765a53u && guarded[PIXELS + 1] == 0x6765a53u); checks++;
    for (unsigned depth = 8; depth <= 32; depth++) {
        if (depth != 8 && depth != 16 && depth != 30) continue;
        colors(depth, 7, 0);
        assert(vc_color_fore == vc_colors[7][vc_color_index_table[depth]]);
        assert(vc_color_back == vc_colors[0][vc_color_index_table[depth]]); checks++;
    }
    for (unsigned display = 0; display <= 1; display++) {
        for (have_arg = 0; have_arg <= 1; have_arg++) {
            for (arg_value = 0; arg_value <= 1; arg_value++) {
                PE_state.video.v_display = display;
                PE_create_console();
                bool text = !display;
#ifdef ARM64_BOARD_CONFIG_ANGELICA
                text |= have_arg && arg_value;
#endif
                assert(requested_mode == (text ? kPETextMode : kPEGraphicsMode));
                assert(PE_state.video.v_display == display); checks++;
            }
        }
    }
    const char *message = "kprintf\n";
    for (const char *p = message; *p; p++) {
        console_write_unbuffered(*p);
        assert(drawn_char == *p);
#ifdef ARM64_BOARD_CONFIG_ANGELICA
        assert(ring_chars == drawn_chars && ring_char == *p);
#else
        assert(!ring_chars);
#endif
        checks++;
    }
    printf("PASS %u native mode, pixel, cursor, bounds and ring checks\n", checks);
    return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('xnu', type=Path, help='patched XNU source directory')
    parser.add_argument('outdir', type=Path)
    parser.add_argument('--cc', default='clang')
    args = parser.parse_args()
    paths = {'video': args.xnu / 'osfmk/console/video_console.c',
             'platform': args.xnu / 'pexpert/arm/pe_init.c',
             'serial': args.xnu / 'osfmk/console/serial_console.c'}
    source = {key: path.read_text() for key, path in paths.items()}
    program = PREFIX
    for name in ['vc_color_index_table', 'vc_colors']:
        match = re.search(r'(?m)^static [^;]+\b' + name + r'\[[\s\S]+?\};', source['video'])
        if not match:
            raise ValueError(f'missing native palette {name}')
        program += '\n' + match.group()
    for name in ['vc_update_color', 'vc_render_char', 'vc_paint_char_32',
                 'vc_reverse_cursor', 'vc_clear_screen']:
        program += '\n' + function(source['video'], name)
    program += '\n' + function(source['platform'], 'PE_create_console')
    program += '\n' + function(source['serial'], 'console_write_unbuffered')
    args.outdir.mkdir(parents=True, exist_ok=True)
    path = args.outdir / 'native-console-probe.c'
    path.write_text(program + '\n' + SUFFIX)
    results = []
    for board in ['ANGELICA', 'generic']:
        binary = args.outdir / ('probe-' + board)
        command = [args.cc, '-std=gnu11', '-O1', '-g', '-Wall', '-Wextra',
                   '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                   str(path), '-o', str(binary)]
        if board == 'ANGELICA':
            command.append('-DARM64_BOARD_CONFIG_ANGELICA')
        build = subprocess.run(command, capture_output=True, text=True)
        (args.outdir / (board + '-build.log')).write_text(build.stdout + build.stderr)
        build.check_returncode()
        run = subprocess.run([str(binary.resolve())], capture_output=True, text=True, timeout=20)
        output = run.stdout + run.stderr
        (args.outdir / (board + '-probe.txt')).write_text(output)
        print(board + ': ' + output, end='')
        passed = re.findall(r'^PASS (\d+) ', output, re.M)
        results.append({'board': board, 'returncode': run.returncode,
                        'passed': int(passed[-1]) if passed else 0})
        run.check_returncode()
    report = {'results': results, 'sources': {
        key: {'path': str(path.resolve()), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        for key, path in paths.items()}, 'hardware_test': False}
    (args.outdir / 'result.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
