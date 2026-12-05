# Redmi 9C / MT6765 QEMU bring-up

## Native MT6765 machine

Use `--machine mt6765-angelica` for new Redmi 9C runs. This is an independent
QEMU machine, **not** a renamed `virt` machine. It models the post-LK boot
boundary used by the port, not Android's boot ROM/preloader/ATF sequence.
The ordinary XNU payload runs through QEMU's A53 MMU; no host replacement of
`pmap` or instruction patch is involved in a normal boot.

| Component | Native machine |
| --- | --- |
| CPU | Eight Cortex-A53, MPIDRs 0..3 / 0x100..0x103 |
| CPU startup | Nonsecure EL1, QEMU PSCI over SMC; secondaries initially off |
| DRAM | Starts at 0x40000000; selectable 2..4 GiB, default 4 GiB |
| Managed XNU RAM | Preserved from payload; current 0203 is 0x60000000..0xc0000000 (1.5 GiB) |
| GICv3 | GICD 0x0c000000, GICR 0x0c100000, 256 SPIs and 32 private IRQs |
| Generic timer | Exact 13,000,000-Hz counter, ceiling IRQ deadlines; virtual timer INTID 27 |
| MMU | A53 architectural translation/protection/TLBI; HW granules 4/64 KiB, no 16 KiB |
| XNU page ABI | Current kernel has 4-KiB HW tables and 16-KiB VM pages |
| SPM/MCUCFG | Limited NS snapshots, CPU power/cluster masks follow actual PSCI state |
| ARMPLL | Limited power/isolation/latch registers used by the existing driver |
| eMMC | MSDC0 at 0x11230000, QEMU native eMMC card, temporary write overlay |
| Display | Existing guest framebuffer at 0x5e605000, 720x1600 BGRA scanout |

The native ADT keeps the physical GIC addresses and 13 MHz timebase; `--virt`
must **not** be supplied. The input payload's managed-RAM budget is not
expanded merely because the emulated physical DRAM is larger. The saved
phone 0203 payload uses the same 1.5-GiB budget.

SPM/MCUCFG is a bounded register model based on the MT6765 register definitions
and recorded hardware bring-up observations. It does not execute secure ATF
power sequencing, emulate arbitrary NS power writes, or gate QEMU PSCI on an
analog PLL lock. The secure trampoline address is unavailable and explicitly
logged as such. Unsupported control reads return a bus error, rather than
being backed by anonymous writable RAM. Other unimplemented SoC MMIO remains
unmapped. `virt` PCI/virtio/PL011/PL031 devices and legacy GIC aliases are absent.

This is **not** a cycle-accurate MT6765 model. QEMU TCG does not reproduce
physical cache contents/coherency failures, DRAM-controller timing, DVFS,
DSI, PowerVR, USB or touch. The native machine opts into `patch-timer.py`'s
rational conversion: `floor(ns * Hz / 1e9)` for the counter and a ceiling
conversion for IRQ deadlines. This removes the upstream 76-ns period
rounding at 13 MHz; it does not model physical clock jitter. The legacy
virt machine retains its original generic-timer behavior.
A successful QEMU boot cannot establish that hardware PTE corruption is fixed.

Example (append the project's normal 8-CPU boot arguments with `--cmdline`):

```sh
python3 tools/qemu-angelica.py PAYLOAD NEW_OUTDIR \
    --qemu /path/to/qemu-11.1.3/build-angelica/qemu-system-aarch64 \
    --machine mt6765-angelica --smp 8 --ram-mib 4096 \
    --emmc /path/to/emmc.img --kernel MATCHING_MACHO \
    --display gtk --tcg-thread multi --capture-interval 10 \
    --stop-on-panic --trace guest_errors,unimp --secs 1200
```

Each native checkpoint includes `mmu.json` with read-only snapshots of every
CPU's actual TCR_EL1, TTBR0_EL1, TTBR1_EL1 and SCTLR_EL1. `result.json` reports
whether all CPUs have MMU enabled with TG0/TG1 both 4 KiB. `run.json` records
the physical model, unchanged managed-RAM budget and known omissions.
An existing run directory is rejected to preserve earlier evidence. SIGINT
or SIGTERM to the runner requests a final capture before closing its guest.
`snapshot.py RUN_DIR KERNEL NEW_CHECKPOINT --quit` also saves then closes one
guest explicitly, before opening a replacement window.

### Read-only process snapshots

`process-snapshot.py` briefly pauses a running native guest and follows its
actual kernel and user page tables through QMP physical reads. It saves the
process list, selected threads' saved registers and backtraces, open vnode
name chains, and current kernel CPU stacks. It never writes guest memory.
The guest resumes in a `finally` block if it was running at attachment.
Only DRAM reads and this port's 39-bit VA / 4-KiB TG0/TG1 geometry are allowed.
Existing output files and a kernel hash differing from `build-manifest.json`
are rejected. A missing/nonresident user page ends that stack walk; the tool
does not fault pages in or establish that a process is hung from one sample.

```sh
python3 tools/qemu/process-snapshot.py RUN_DIR NEW_PROCESS_SNAPSHOT.json \
    --kernel MATCHING_MACHO --offsets MATCHING_OFFSETS.json \
    --names backboardd,SpringBoard,logd,logd_helper,containermanagerd,launchd
```

Compile `process-offsets.c` separately to assembly using the matching
kernel build's BSD flags with `-DOFFSETS_BSD=1`, and its OSFMK flags without
that define. Replace the saved compiler invocation's `-c`, source and output
with `-S`, this source and a new `.s` file respectively. Do not combine BSD
and OSFMK header flags. The helper is never linked into the guest kernel.
Merge the two assembly files' constants into the offsets JSON, for example:

```python
import json, re
from pathlib import Path
offsets = {}
for filename in ("bsd-offsets.s", "osfmk-offsets.s"):
    offsets.update({name: int(value, 0) for name, value in re.findall(
        r"(?m)^_off_(\w+):[^\n]*\n\s*\.quad\s+(0x[0-9a-f]+|\d+)",
        Path(filename).read_text())})
Path("offsets.json").write_text(json.dumps(offsets, indent=2) + "\n")
```

XNU's `queue_iterate` uses element-base links for task threads; subtracting
the link-field offset produces an incorrect reader. Vnode parent chains do
not cross mount points, so `vnode_path` is a name chain, not necessarily a
complete filesystem path. Snapshot bounds are recorded in the output.
Run `python3 tools/qemu/test-process-snapshot.py` to check the reader's actual
page-walk, block-leaf, DRAM-bound and stack-termination helpers.

`test-mmu.py` builds a standalone AArch64 EL1 guest with clang/lld, separate
from XNU. It executes independent 4-KiB walks within a 16-KiB group, high-half
TTBR1, break-before-make, RO/PXN/invalid-PTE faults, ASID switching, PSCI
startup, and real broadcast TLBI against warmed mappings on seven secondary
CPUs. It also arms each CPU's physical and virtual timers and verifies that
their actual GIC interrupts wake WFI after CVAL. All 61 checks run under
single-threaded and multi-threaded TCG; `--threading single --icount 0`
provides a deterministic comparison and records timer delivery ticks.
These are architectural tests, not a substitute for XNU pmap workload.

```sh
python3 tools/qemu/test-mmu.py QEMU NEW_MMU_LOG_DIR
python3 tools/qemu/test-mmu.py QEMU NEW_ICOUNT_LOG_DIR --threading single --icount 0
python3 tools/qemu/test-topology.py QEMU NEW_MAP_LOG_DIR --machine mt6765-angelica
python3 tools/qemu/test-msdc.py QEMU NEW_MSDC_LOG_DIR --machine mt6765-angelica
python3 tools/qemu/test-fb.py QEMU NEW_FB_LOG_DIR --machine mt6765-angelica
```

On native XNU diagnostic runs, use a finite `tlto_us` override if required
for slow TCG execution. `ml_init_lock_timeout()` replaces `TLockTimeOut` with
half of `LockTimeOut` unless `tlto_us` is explicitly provided, so the former
`ml-timeout-ticket-lock-scale=100` experiment did **not** change the effective
3,000,000-tick budget. Such overrides belong only in recorded QEMU runs.

## MSDC device and legacy virt comparison

`mt6765-msdc.c` provides MSDC0 at the phone's physical address `0x11230000`.
It uses QEMU's existing **native eMMC card model** for card commands and media.
The XNU MSDC driver executes its normal MMIO, PIO and basic-DMA paths.
This does not emulate the rest of the MediaTek SoC. Descriptor DMA,
interrupt delivery, tuning and cycle-accurate MSDC timing are unsupported.
The Angelica driver uses polling and basic DMA, so those omitted features
are not required for its current root-device path.

The controller supports write-one-to-clear interrupt status, RX FIFO byte
counts, clock-stable/reset behavior, block counts, high DMA address bits,
asynchronous DMA completion, and STOP cancellation. DMA writes go through
QEMU's guest physical address space. Unsupported descriptor DMA and malformed
basic-DMA lengths return a data error instead of silently succeeding.

## Build and controller tests

Use a separate, extracted QEMU **11.1.3** source tree. The build helper copies
the device and minimal board configuration into that tree, adds one Meson
source entry, and instantiates MSDC0 on the virt board. The native eMMC card
attaches to its `angelica-msdc` bus. The system QEMU executable is preserved.

```sh
sh tools/qemu/build.sh /path/to/qemu-11.1.3
python3 tools/qemu/test-msdc.py \
    /path/to/qemu-11.1.3/build-angelica/qemu-system-aarch64 \
    /path/to/test-logs
python3 tools/qemu/test-fb.py \
    /path/to/qemu-11.1.3/build-angelica/qemu-system-aarch64 \
    /path/to/framebuffer-test-logs
python3 tools/qemu/test-topology.py \
    /path/to/qemu-11.1.3/build-angelica/qemu-system-aarch64 \
    /path/to/topology-test-logs
python3 tools/qemu/test-console.py
```

The tests use qtest to issue the same register transactions as the driver.
They cover card initialization, SWITCH, PIO/FIFO, single/multi-block DMA,
addresses above 4 GiB, malformed transfer length, DMA STOP, temporary
snapshot writes, and rejection of descriptor DMA.
The framebuffer test checks pixel color order, alpha handling, padded row
stride, the last pixel, and read-only scanout through QEMU's screendump path.
On the native machine it also checks read-only MMU properties and exact
counter values at fractional nanosecond boundaries using the qtest clock.

## Prepare the emulated eMMC disk

`mkemmc.py` checks that the raw HFS+/HFSX source is complete, creates a new
sparse disk with valid primary/backup GPT CRCs, and copies the rootfs into
the sole `userdata` partition at LBA 2048. It refuses to overwrite an
existing destination. The original rootfs is opened read-only.

```sh
python3 tools/qemu/mkemmc.py /path/to/ios16-root-20H392.img /path/to/emmc.img
```

Use the iOS 16.7.16 / 20H392 root for this port. The stand's `--emmc` option
always requests QEMU `snapshot=on`, so writes remain in a temporary overlay
and both source images are preserved. That overlay is discarded at shutdown.

### Writable-root experiment

Kernel 0203's BSD MSDC driver rejects writes even with `rootrw=1`; enabling
QEMU's writable snapshot backend alone cannot make that kernel writable.
Patch 0205 adds an explicit `angelicamsdcwrite=1` opt-in to the kernel.
Without that argument the device remains read-only. The opt-in implements
single-block CMD24 DMA writes bounded by the selected GPT partition,
partial-sector read/modify/write, card-programming completion and cache
synchronization. PIO writes are unsupported. Keep this experiment on the
stand's temporary snapshot disk until the complete kernel path is verified.

The buffering test compiles the actual patched strategy/write-buffer
functions against a memory disk and runs ASan/UBSan checks. It complements
the real QEMU eMMC protocol tests; it does not establish DMA correctness:

```sh
python3 tools/qemu/test-msdc-write-driver.py \
    /path/to/patched/xnu/bsd/dev/angelica_msdc.c NEW_WRITE_TEST_LOG_DIR
```

## Boot

```sh
python3 tools/qemu-angelica.py PAYLOAD OUTDIR \
    --qemu /path/to/qemu-11.1.3/build-angelica/qemu-system-aarch64 \
    --virt --emmc /path/to/emmc.img --kernel MATCHING_MACHO --secs 300 \
    --cmdline 'cpus=1 rd=msdcroot0 keepsyms=1 -enable_kprintf_spam debug=0x14c rootrw=1 angelicanull=all angelicausb=0 angelicakeys=0 angelicatouch=0 angelicalog=0 launchd_log_serial=1 angelicasample=- angelicascan=- angelicaiolog=- angelicafb_noconsole=0 angelicafb_hz=30 dtrace_dof_mode=0 text_corruption_panic=1 cs_bypass_boot=1 zzc_skip=1 diag_pmap=1 diag_exc=1 angelicamsdcmulti=0'
```

`--virt` adapts the ADT GIC addresses, timer frequency and CPU count to QEMU.
`--smp 2` or `--smp 4` keeps that many CPUs from the first MT6765 cluster.
`--smp 8` keeps both four-core clusters, with MPIDRs 0..3 and 0x100..0x103,
matching Redmi 9C. Also set the matching `cpus=N` in the command-line override.
The local board selects QEMU's native PSCI-over-SMC conduit to match the
existing Angelica CPU driver. No guest PSCI instructions are patched.
This models CPU affinity, timers and GIC interrupts; MediaTek cluster power
sequencing, cache effects and real SoC clock frequencies remain outside it.
Phone-only USB, touch and button MMIO is disabled by the shown boot arguments.
The input payload and Mach-O kernel files are not changed. `run.json` records
the actual QEMU command and `guest-patches.json` records diagnostic guest
code patches (empty in an ordinary eMMC boot).

`kernel-log.txt` contains the captured kernel console ring.
`qemu-stderr.txt` contains controller diagnostics, `qemu.log` the CPU exception
trace, and `fb.png`/`regs.txt` the final framebuffer and register snapshot.
`result.json` reports an observed panic, framebuffer decoding separately, and
the boot events seen in the text ring. It records whether the ring wrapped;
early boot events can disappear from a wrapped ring. Absence of a panic is
not proof that iOS reached userland or a GUI.

For long runs, add `--capture-interval 10 --stop-on-panic`. This saves numbered
`checkpoints/` with a consistent paused screen, CPU registers and console ring,
then resumes the guest. Newly captured bytes are appended to
`kernel-log-full.txt`; boot observations use that accumulated log. Any interval
that loses bytes is reported by `console_capture_lost_bytes` and an explicit
capture-gap marker, so a wrapped ring cannot silently erase the boot history.
The guest finishes at the first captured panic or at `--secs`, whichever comes
first. `--trace guest_errors,unimp` omits the large per-exception trace.

`--tcg-thread multi` explicitly selects concurrent host CPU threads. For an
additional timing comparison use `--tcg-thread single --icount 3`: there are
still eight virtual CPUs with `--smp 8`, but their execution is serialized and
virtual time is based on instruction count. That comparison cannot rule out
hardware SMP races, cache-coherency bugs or peripheral DMA problems.

Development XNU's interrupt-masking budget can expire under software emulation.
QEMU-only experiments may append `ml-timeout-interrupt-masked-scale=100` and
`ml-timeout-interrupt-masked-b-scale=100` to the command-line override. Both are
needed because BSD initialization reloads the timeout with the `-b` suffix.
These increase the finite budget without disabling the strict PTE or text
corruption checks. Keep such overrides out of phone payloads. Passing this
stand is not evidence that the physical Redmi 9C's late PTE corruption is fixed.

## Live Redmi 9C screen

The local build includes GTK and the `mt6765-fb` RAM scanout device. Add
`--display gtk` to the boot command to open a window titled
`Redmi 9C - iOS 16.7.16 - N CPUs (QEMU)`. It shows the guest's actual 720x1600,
32-bit framebuffer at the address/stride read from the payload ADT. GTK
scales the image to the window; use View / Zoom To Fit if resizing it.
An active desktop session (`DISPLAY` or `WAYLAND_DISPLAY`) is required.

This models scanout of the framebuffer supplied by the bootloader. It does
not emulate the DSI panel command sequence, the PowerVR GPU, or touchscreen
input. Any console text or graphical surface visible is drawn by the guest.
The display adds no guest code patches. `--secs` still sets the capture and
shutdown deadline, so choose a longer duration for an interactive viewing
session. Closing the QEMU window also ends that guest run.
Before launching a replacement visible run, save the old guest's evidence and
close its QEMU window. Keep a single framebuffer window on the desktop.

To attach a screen to an existing headless run without restarting the guest:

```sh
python3 tools/qemu/view-fb.py /path/to/OUTDIR/mon.sock
```

This optional viewer needs Python PyGObject/GTK 3 and samples guest RAM through
QMP at 4 Hz. It never stops the guest or writes guest memory. Closing the
viewer leaves QEMU running. If QEMU exits, the window retains the last frame
and marks itself disconnected. The default geometry matches the current
Redmi 9C payload; command-line overrides support other framebuffer layouts.

For the separate early native pmap test, `--pmap-selftest` redirects only the
guest's `bsd_init` call to calendar initialization to the compiled-in
`pmap_test`. This skips calendar initialization/RTC waiting and is recorded
as a guest code patch. Do not use that mode as an unmodified userland boot
comparison.
