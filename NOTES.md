# xnuL — working notes (angelica)

## Active handoff — 2026-11-30: 0203 pmap reclaim lifetime fix

- Полный аудит `pmap_page_reclaim()` выявил конкретный use-after-free в mixed-page geometry.
  На ANGELICA один `pt_desc_t` описывает четыре аппаратные 4-КБ таблицы внутри одной
  16-КБ VM-страницы. `ppr_remove_pt_page()` проходил все четыре слота после
  `pmap_tte_deallocate()`, хотя `pmap_tte_deallocate()` через `pmap_tt_deallocate()`
  может при освобождении последней занятой таблицы освободить сам 16-КБ page, PTD и
  удалить PTD из `pt_page_list`. Следующая итерация цикла читала `ptdp->va[i]` уже
  через освобождённый PTD. Это объясняет правдоподобный путь к повреждению free-list,
  `tt_entry_free` и поздним падениям в shared-cache/devsw, хотя первый аппаратный
  write по логам напрямую не наблюдался.
- Подготовлен `xnu/patches/0203-angelica-pmap-reclaim-ptd-lifetime.patch`. Фикс
  минимален: после `pmap_tte_deallocate()` немедленно возвращает `KERN_SUCCESS`,
  не повторно захватывает и не использует потенциально освобождённый `ptdp`.
  Условия выбора кандидата и счётчики `0202` не изменены.
- Проверено фактическое применение 0203 поверх дерева с применённым 0202:
  `git apply --check` и `git apply` прошли; результат содержит только ранний
  `return` в `ppr_remove_pt_page()`.
- Локальная компиляция изменённого `pmap_data.c` с подготовленным CI command line
  прошла. Получен arm64 Mach-O object `/tmp/pmap_data-0203.o`, SHA-256
  `8e8981e6e01bcc4b829b5dd067ab7f90049d4cf8740d59380c3c34c262d2cd87`.
  Предупреждения совпадают с обычными предупреждениями XNU; новых ошибок нет.
- DMA-изменение в 0203 не добавлялось: полный просмотр MediaTek reference driver
  показывает, что его polled DMA path также завершает transfer по `XFER_COMPL`, а
  `DXFER_DONE` не входит в рабочую маску. Поэтому прежняя гипотеза «обязательно
  ждать DXFER_DONE» недостаточно обоснована и не должна смешиваться с этим
  подтверждённым pmap lifetime fix.
- CI и аппаратный прогон 0203 ещё не выполнялись. Следующий аппаратный workload —
  только DMA, после отдельного подтверждения прошивки нового образа только в
  `boot`.

## Active handoff — 2026-11-29 (Pi)

- Branch `angelica`, kernel commit `4881974` (patch 0200), GitHub Actions run
  `43728836344`, artifact `14167866865`. The incomplete original ZIP was
  preserved; the full `artifacts/2026-11-15/4881974/xnu-kernel-verified.zip`
  was recovered and checked against the GitHub artifact SHA-256. The kernel
  also passes its embedded `SHA256SUMS` in `artifacts/2026-11-15/4881974/kernel/`.
- Built `xnul/out/xnul-boot-0200-4881974-8cpu-a53-rw.img` locally (relative to
  `nexredmi-xnul/`), SHA-256
  `332d556d1caf0d14f04c26da99ec6befc05b635f43dcc094c957b5c3418f2615`.
  The image round-trips through the boot unpacker; its payload ADT and boot
  args match 0199 byte-for-byte (8 CPUs, `angelicamsdcmulti=0`). No phone was
  visible over fastboot/ADB during this session; 0200 has **not** booted on hardware.
- Current target is **iOS 16.7.16 (20H392)**, HFS+ root on eMMC `userdata`,
  XNU 8796.141.3, 4K hardware tables with 16K VM pages. Launchd starts and
  spawns system processes, including SpringBoard in earlier runs, but the
  current port has **not reached a GUI**. The 64K result below is a loader
  probe, not an XNU configuration in the tested boot images.
- Last tested image: `0199`/`7e460b8`, CI `43725759607`. At ~4 minutes,
  `logs/udplog-0199.out:96871` shows `pmap_tt_allocate: tt_entry_free=0xc900c900c9005b is not hardware-page aligned`.
  Older runs also show shared-cache slide overflow, text-page corruption and
  kernel data aborts. These identify symptoms, not the first bad write. In
  particular, the bad list head may have been copied from a corrupt `next`
  inside the previous free PT slot. 0196 checks the current head, but not
  `next` before publishing it. 0199's PTDP-on-allocation check did not fire.
  OpenCode found zero exact matches for the little-endian qword in the host
  v1 root image; this does not rule out eMMC I/O or an in-memory overwrite.
  Disabling multiblock still uses CMD17 DMA.
- `0200` is available as a baseline with UDP capture (port 5140, log to
  `logs/udplog-0200.out`). It moves the pmap snapshot into the panic string;
  it is diagnostic, not a fix. A future pmap audit could validate `next`
  before replacing the head, but the next planned experiment isolates eMMC
  transport instead of adding more pmap logging.

### 0201 — isolate eMMC DMA from the corruption

- User approved the push and full GitHub Actions build. Commit `7ef00e0`
  is on `angelica`, [run `46278731928`](https://github.com/grayfox842/nexredmi-xnul/actions/runs/46278731928).
  The old remote redirects to `grayfox842/nexredmi-xnul`.

- `xnu/patches/0201-angelica-msdc-pio-read.patch` leaves pmap, framebuffer,
  page geometry, and CPU count unchanged. `angelicamsdcpio=1` makes the
  read-only root driver use CMD17 and drain the FIFO with the CPU, including
  for GPT and HFS reads. It never starts an MSDC DMA transfer in this mode.
  The MediaTek `ComboA/sd.c` reference supports PIO card reads and treats
  RXCNT as **bytes**. Pre-0115 XNU treated it as words and could read past
  the available data. 0201 bounds reads by both FIFO bytes and remaining
  sector bytes, and requires the full sector and `XFER_COMPL` before success.
- DMA remains the default. 0201 also returns `ETIMEDOUT` instead of
  programming a new DMA transfer or using its buffer if STOP did not make
  `DMA_CFG.STS` idle. This is a concrete error-path fix; it is **not** proof
  that DMA caused the earlier panic.
- The driver compiled locally to Mach-O arm64 with the `43713984462` XNU
  compile flags and saved build tree. The host test with mocked registers
  passed eight cases under ASan/UBSan (PIO completion before/after draining,
  short read, missing completion, CRC, DMA normal/stuck before/stuck after).
  Local `git apply` from pristine XNU applied 185/187 patches; only the known
  0031/0041 HFS patches lack their target files in that tree. The resulting
  MSDC source matches the compiled file.
- Full `DEVELOPMENT/ANGELICA` build on macOS-15 completed successfully.
  `artifacts/2026-11-29/7ef00e0/xnu-kernel.zip` (artifact `15317263272`)
  matches the GitHub ZIP SHA-256 `36987e31b66076e45b3f825a44aab2f03812118fca78f5c1910d45757f90c250`.
  The embedded `SHA256SUMS` validates the extracted arm64 Mach-O kernel
  (`10b5a7d07e9a8181cbe9877249e52d60de0d3c4549aeeef6d688b2a18981587a`).
  `logs/ci-46278731928-prefix.log` shows `Applying patch: ...0201-angelica-msdc-pio-read.patch`;
  the `angelicamsdcpio` option and PIO timeout diagnostic are in the kernel.
- Built and round-trip checked both local images from this exact kernel:
  `xnul/out/xnul-boot-0201-7ef00e0-dma-8cpu-a53-rw.img` and
  `xnul/out/xnul-boot-0201-7ef00e0-pio-8cpu-a53-rw.img` (inside `nexredmi-xnul/`).
  Loader, kernel, ADT and DTB match byte-for-byte; the ramdisks differ only
  in `angelicamsdcpio=0` versus `=1`. Checksums are in
  `artifacts/2026-11-29/7ef00e0/AB-BOOT-SHA256SUMS`. Both use 8 CPUs and
  `angelicamsdcmulti=0` like 0199.
- **0201 DMA control tested 2026-11-29.** Verified fastboot product `angelica`,
  flashed only `boot` (`logs/flash-0201-dma.log`, both writes and reboot OK),
  and received UDP from the phone via the temporary NetworkManager USB profile.
  `logs/udplog-0201-dma.out:241` confirms `transport=dma`, `:307` HFS root,
  `:378` launchd, `:27367` backboardd. Last timed userland message is
  `00:04:24.556379`; the panic packet at `:86538` contains only
  `ANGELICA PANIC: early base=0 ptr=0 size=0 len=0`, an empty panic string and
  no backtrace. No `DMA did not stop` report. This confirms the control
  still fails, but not the exact panic type. No GUI was reached.
- **0201 PIO tested 2026-11-29**, same `7ef00e0` kernel/ADT/8 CPUs/clock as
  the DMA control; flashed only `boot` (`logs/flash-0201-pio.log`).
  `logs/udplog-0201-pio.out:218` confirms `transport=pio` and no DMA bounce
  PA; `:290` HFS mounted, `:366` launchd, `:24543` backboardd. No CMD17 PIO
  error/timeout reported. Both tests reached comparable I/O load: final
  sampled cumulative read histogram totals 6,771 requests in DMA versus
  6,826 with PIO, not merely comparable wall time.
- PIO last userland timestamp `00:04:09.304153`, then exact panic at
  `logs/udplog-0201-pio.out:101446`: `pmap_enter(): over-unwire of ptdp
  0xfffffff04abc5a80 for pte 0xfffffff04b65b240 @pmap.c:6405`. The preceding
  controller snapshot has `dma=0x0`, `stage data-pio`. No GUI. This proves
  eMMC DMA is **not required** for this wired-count failure. The empty DMA
  panic cannot be identified as the same signature from the current logs.
- On 0201, phone last booted into the PIO panic. Keep PIO and the same boot
  args for the next test, and flash only `boot` after user confirmation.
- The packaged and passed DRAM budget in 0199 and 0200 is actually
  `[0x60000000, 0xc0000000)` (1.5 GiB), which differs from the older dynamic
  4 GB test described below. The installed loader only cross-checks the live
  FDT memory range; a live reservation dump is not in the current artifacts.

### 0202 — counter separation remains a defensive fix; PTD-size hypothesis rejected

- The original `0202` (`ce216b2`) separates temporary `pmap_enter` holds from
  real wired mappings, adds checked releases, and makes table reclaim respect
  both counts. Full macOS-15 CI run `46287076223` succeeded for source HEAD
  `ce216b227ac86d82b6868346f558bb52a7b237a8`; embedded kernel SHA-256
  `da064502d541fb15f9fa7a104621dd6be092948b1401b8eb8f582e970dcd330e` matches
  `artifacts/2026-11-29/ce216b2/kernel/SHA256SUMS`. This defensive change still
  does not identify the first corrupting operation.
- I tested the proposed PTD-metadata explanation against the actual ANGELICA
  configuration instead of assuming `__ARM_MIXED_PAGE_SIZE__` was enabled.
  `ANGELICA.h` selects 4-KB hardware tables; `arm_init.c` selects 16-KB VM
  pages at runtime. However `__ARM_MIXED_PAGE_SIZE__` is not defined for this
  build, so `pmap_data.h` takes `#elif (ARM_PGSHIFT == 12)` and already sets
  `PT_INDEX_MAX` to **4**. `ptd_get_index()` consequently has slots 0–3,
  matching the existing `ptd_info` and `va` allocations. The proposed
  `PT_INDEX_MAX` change would not affect this kernel and is not the root cause.
- The verified `0202` DMA image was flashed to `boot` only and rebooted after
  explicit user approval. Image SHA-256:
  `e7b78276a1525e86dd906954e282a089b9c21bf0f1575da9f4448b375a2479ee`.
  `logs/udplog-0202-dma.out` confirms `angelicamsdcpio=0`, `multi=0`, DMA
  transport, HFS mount, launchd, and `backboardd` exec. There is no
  `pmap_enter(): over-unwire`, `pmap_ptd: invalid release`, or pinned-table
  check failure before the first panic. At guest time `00:04:20.200`, PID 85
  (`bluetoothd`) hits a kernel data abort at `0xfffffff0079359bc`, symbolized
  as `_devsw_lock+0xbc`. Disassembly places the fault at `ldr w8, [x23,#0x18]`
  while traversing the BSD device-switch lock list. Immediately adjacent log
  output reports `vm_shared_region_slide_page()` chain offset overflow at
  page 3060. These indicate corrupted kernel/cache state; neither log proves
  the first writer. A 7z HFS listing reported zero size for an ordinary cache
  file and is discarded; no extraction or content comparison is based on it.
  The MSDC status reports the active DMA path but there is no DMA timeout or
  stop failure. No GUI was reached. Full capture SHA-256:
  `b38e185a880b963575d640d867c9c4cec0f01daa3aadf9545a5d9ce0fdf0059e`.
- Result: 0202 is no longer merely pending, and it did **not** solve the boot
  failure. The specific `over-unwire` signature is absent before this DMA panic,
  but the 0201 DMA control had an unclassified empty panic, so this does not
  establish that 0202 fixed the PIO-side accounting failure. The replacement
  failure is consistent with broader memory corruption. Best current hypothesis
  is a remaining mixed-page (`PAGE_RATIO_4`) VM/pmap lifetime or mapping bug;
  DMA-originated corruption remains possible because this was a DMA boot. No
  source change is yet justified by the first-panic evidence alone. The PTD-size
  hypothesis remains rejected.

[logs/review-15-summary-0202.md](../../logs/review-15-summary-0202.md).
The 0201 PIO boot panicked at `pmap_enter(): over-unwire` with DMA idle;
the 0202 DMA run instead reached `backboardd` and faulted in `_devsw_lock`
with a shared-region slide-chain overflow in the same panic capture. These
runs have different transport modes and do not establish whether 0202 fixed
the pmap accounting failure or whether DMA contributes to the corruption.

## 2026-11-15 — bare-metal MMU probe: 4K and 64K work, 16K does not (CONFIRMED)

Hardware evidence (xnuL-based minimal probe in xnul.c):

| VA bits | TG0 (low) | TG1 (high) | Stage         | Result |
|---------|-----------|------------|---------------|--------|
| 36/47/48 | 0b10 (16K) | 0b01 (16K) | L0/L1/L2 start | **frozen at SCLTR print, no MMI, no panic** — chip holds instruction fetch at the same VA where it faulted; exception vectors are unreadable |
| 39       | 0b00 (4K)  | 0b10 (4K)  | L1 start       | MMU_ON/MMU_OFF printed; L_VAL / H_VAL reads correct ✓ |
| 42       | 0b01 (64K) | 0b11 (64K) | L2 start (PMD) | MMU_ON/MMU_OFF printed; L_VAL / H_VAL reads correct ✓ |
| 48       | 0b01 (64K) | 0b11 (64K) | L1 start       | **frozen at SCLTR print** |

- TCR_EL1 — bit-exact Linux (arch/arm64/mm/proc.S for 64K pages):
  - IRGN0/1 = 1 (WBWA), ORGN0/1 = 1 (WBWA), SH0/1 = 3 (inner shareable)
  - TG0/TG1 chosen per granule (4K/16K/64K)
  - ASID16=1, TBI0=1, A1=1, IPS=PARANGE (bits[34:32] injected from
    ID_AA64MMFR0_EL1.PARANGE; Helio G35 is PARANGE=0x2 = 40-bit)
  - T0SZ/T1SZ = VA_BITS dependent (Linux defaults: VA_BITS=39 (4K), 47 (16K),
    36 or 42 (64K))
- **ID_AA64MMFR0_EL1 = 0x00001122** (PARANGE=0x2, ASID=0x2, BIGENDEL=1,
   SNSMEM=1):
  - TGRAN16 = bits[23:20] = 0x0 — Linux: `ID_AA64MMFR0_TGRAN16_NI` ("not
    implemented"), Apple-A-series feature only, no exception possibility
  - TGRAN64 = bits[27:24] = 0x0 — Linux: `TGRAN64_SUPPORTED`
  - TGRAN4  = bits[31:28] = 0x0 — Linux: `TGRAN4_SUPPORTED`
- SCTLR_EL1 reset value from LK = 0x30D00800 (matches Linux's RES1 subset for
  EL1 reset). After `MSR SCTLR_EL1, xN` with M bit set, the chip fetches the
  next instruction through the configured tables — if those are unsupported,
  the instruction cannot execute, the exception vector is also unreachable,
  and the CPU goes into an unrecoverable instruction-fetch loop. There is no
  software recovery for that state on an A53 — only reset (button or PSCI).

**Conclusion: use 64K (TG0=0b01, TG1=0b11) with VA_BITS=42 starting lookup at
L2.** 4K granule works and is the Apple-supplied path for ARM64 TM machines, but
per user preference 64K belongs in the next iOS image.


The sections below are historical. The long boot-by-boot bring-up log
(2026-10-14 … 2026-11-01) is in git history.

## 2026-11-14 — rebrand broke CI's patch application (fixed)

- The sweet→angelica rebrand (b696e98…c13b2fc, 2026-11-14) was done with
  hand-edited, inconsistent substitutions. CI's `git apply` is atomic per
  patch, so most of the series was silently skipped in CI (the kernel still
  built and ran, but without MSDC/USB/Framebuffer/SMP patches, ANGELICA.h and
  the MASTER config fixes).
- Fixed in **0a23547**: uniform global rename everywhere; MASTER.arm64.angelica
  created exactly once (0006) with the final content; 0082 contributes only
  ANGELICA.h (single ANGELICA define, SMP_MAX_CPUS=8, VTIMER_INTID=27, IPI_SGI=1);
  obsolete SMP_MAX_CPUS 6/8 hunks in 0065/0078 dropped; 0090 keeps only the real
  rename edits; 0181 (unbuffered log ring, previously always skipped) now applies.
- Verified exactly as CI does (`git apply` on a pristine xnu-8796.141.3 tarball,
  filename order): **172 of 174 patches apply**. The only two that cannot apply are
  0031/0041 (HFS read-write / catalog link notes for `bsd/angelica_hfs/core/*.c`,
  sources this tree never adds) — inert, keep them as-is or delete later.
- **0181/0183/0184 were never in any built image**: CI silently skipped them all.
  0184 already removed the FB-serial and fixed the log-ring path (committed
  0f96d63); the new kernel will contain it, so the missing `ANGELICA pmap_expand`
  / `ANGELICA EXC` prints should reach the USB ring via the console path.
- **CI run 43585212213** (kakaed3000/nexredmi-xnul, branch angelica, commit
  0a23547) is building the first kernel with the full series actually applied.
- The pre-rebrand verified series applied 171/177; only 0031/0041/0181 were
  skipped then as well. `backup-rebrand-broken` (c13b2fc) preserves the broken
  rebrand for reference.

## 2026-11-15 — boot crashes every process at dyld level
- Boot reaches SpringBoard spawn (launchd fine, exec fine), then every
  userspace process crashes at dyld stage: SpringBoard ns 6 code 0x9
  "file does not start with MH_MAGIC[_64]: 0xE931CA62 0xA870F060";
  sharingd exc 10 pc=0x1cee55b0c; navd ns 2 code 0xa; WirelessRadioManagerd
  exc 2/10 far=0x101288008; then kernel panics with Kernel data abort in
  _devsw_lock+0xbc (pc 0xfffffff0079346dc).
- All these processes die identically at dyld-load time on the SHARED CACHE
  page — same file, same offset, same bytes delivered: 0xE931CA62 vs
  the expected 64-bit dyld_v1 magic. MSDC either returns those bytes or the
  page cache got poisoned. The image on the host is sha256-verified
  (569ecf36…); all cached files on the image start with dyld_v1 arm64.
- 0189 (ANGELICA CS) will dump pid/vnode/offset/pa/first-64-bytes of the
  corrupted page on the next "Text page corruption detected" event — we will
  then know exactly which vnode/offset, and can compare against the host image.
- 0187 (exc-pmap-diag) and 0188 (tt page zero) removed at user request: they
  correlate with the super-early zone_require_ro panic that became dominant.

## 2026-11-14 (cont. II) — panic chain identified; 0185 adds panic backtrace

- Boot reached SpringBoard spawn and userland waves; the phone is alive until
  it isn't: chain is `logd_helper` SIGABRT (exc 10, e.g. pid 93) → kernel data
  abort in `_devsw_lock+0xbc` (0xfffffff0079346dc, caller `_devsw_lock+0x70`)
  walking `_devsw_locks` with a poisoned node (`x23=0xe049c4b09308920a`).
  Same heap-poisoning family as the 0182 OSUnserializeXML abort.
- The panic log DOES reach USB (`=== ANGELICA USB PANIC LOG ===`), but with no
  frame pointers there is no stack; we get pc/fp/lr/registers only.
- 0181 works: `ANGELICA pmap_expand:` diagnostics arrive over USB; values of
  `pmaps.next/prev` look sane in the current build (they were garbage in 0182),
  but the heap is still poisoned somewhere — same chain, different victim.
- **CI run 43590367256** (43ca446) builds 0185: `angelica_panic_bt()` walks the
  saved fp chain at panic time (monotonicity + alignment bounded, 48 frames)
  and kprintf's `ANGELICA BT:` — the next panic will name the caller chain.
- Phone at panic screen. To test: flash new image, boot, wait for the panic,
  read `logs/udplog-*.out`. udplog (300s) must run BEFORE boot.

## 2026-11-14 (cont.) — user-visible status to watch after this CI build

- Boot args unchanged (see below). Watch port **5140** (`udplog.py` must run
  before boot). Expected: same chain as the 0182 boot, plus now now-working
  unbuffered kprintf ring entries (`ANGELICA pmap_expand` path) via 0181+0184.
- The image to flash will need rebuilding from the new `xnu-kernel` artifact
  (`tools/mkpayload.py <kernel> <adt> out/xnul-boot-0a23547.img --cmdline "..."`),
  then `fastboot flash boot` (never `fastboot boot`).

Target: **Redmi 9C only** (`angelica`, MediaTek MT6765 / Helio G35, 8× Cortex-A53,
4K hardware page tables, 16K iOS software page ABI). No other phone is in scope.

## Current status

- The boot chain works end to end: stock LK → `fastboot flash boot` → xnuL →
  XNU 8796.141.3 (iOS 16.7.16 / 20H392) → iPhone X userland on internal eMMC.
- Kernel **0146** (`2fd5d86`) enables the big-cluster ARMPLL before `PSCI
  CPU_ON`; hardware test showed `requested=8 selected=8 start=8`,
  `ANGELICA PREPLL` for CPU4–7 and **8/8 CPUs initialized** in the first pass.
  There is no late-start thread when `startcpus` is absent.
- **Dynamic 4GB RAM works (kernel 0147).** `0147-angelica-bootstrap-table-size`
  raises `BOOTSTRAP_TABLE_SIZE` from 8 to 34 pages. The 8-page table only
  covered 2GB; the 3.5GB managed range overflowed into `topology_info` at
  `bootstrap_pagetables + 0x85a0` and panicked with
  `topology_info.boot_cpu == NULL`. Hardware log
  `logs/live-0147-bootstraptable.txt` shows `vm_page_bootstrap: 226084 free
  pages` (3.5GiB managed including wired), `requested=8 selected=8 start=8`,
  and all 8 CPUs alive. The earlier 2GB cap in xnuL was only an interim
  workaround and is removed.
- **No current GUI reference exists.** An earlier 2026-10-18 observation
  (kernel 0069 + image v14, `cpus=6`, `angelicafb_noconsole=1
  angelicafb_hz=30`) is historical only; that image/kernel combination is not
  preserved and cannot be used as a baseline.
- Current image is **v15**. It has not shown a GUI in the current tree. The
  current kernel is post-0069 and includes the 4K hardware-page port.
- Current boot is slow but not hung: `mount-phase-2` ~00:06:34, SpringBoard
  spawn ~00:10:56, backboardd ~00:10:58, boot tasks continue past 00:22.
  `ignition boot failed: 25` (no preboot) is non-fatal.
- **GUI failure:** SpringBoard and backboardd stall in the same early
  libsystem call; no `ANGELICA SURF create`, no `ANGELICA FB: swap`, no
  IOMobileFramebuffer setup from backboardd. The FB driver is not the wall.
- 6-CPU test (`diag6`, kernel 0146) reached the **same relative libsystem PC**
  as the 8-CPU run, so cluster1, CPU6–7 and first-pass 8-core startup are not
  the cause. The stall predates 0145.

## MSDC status after 0161 (static bounce + proper init/CRC)

- **0154** (`b3a311d`) added fast mode (div clock, 4-bit, 64K bounce, CMD18
  multi-block). Every fast build (0154-0160) panicked: apps died with
  PAC-farts inside the dyld cache, then the kernel lost a freed 48-byte
  zone element (`[task_id_token] element modified after free`, later
  `[data.kalloc.16384]`, `[kalloc.type2.48]`, `[kalloc.type13.48]`).
  0152b (slow, 1-bit, div 0x40) was stable for 26+ minutes.
- **Root cause was twofold, but only one was real:**
  1. **DMA scribble into arbitrary physical pages** - the 64K bounce was a
     plain kalloc'd buffer; `kmem_alloc_contig` does not guarantee
     contiguity, so DMA wrote into unrelated kernel pages
     (`compressed PTE ... corrupted?` panic).
  2. **Marginal MSDC timing** at high divider-free speed (div=4/8) corrupts
     data without the host CRC flagging, so iOS dies inside the dyld cache
     (`[task_id_token]`/`[data.kalloc.16384]` UAF afterwards).
- **0159 (`01cb63a`) and 0160 (`f956021`) were silently skipped in CI.**
  The DXB build applies `xnu/patches/*.patch` in order but tolerates patch
  failures and keeps going; a hand-built context in the 0159 hunk was
  mis-placed, both patches failed to apply ("Skipping patch ... patch
  failed: bsd/dev/angelica_msdc.c:1060"), and the build produced the
  un-fixed driver. **All div-test boots (div4/8/16, nomulti, safemsdc,
  w1fastdiv, 0159-div8/div4) therefore ran a driver without any of these
  fixes.** The panics we saw on those boots are explained by that.
- **0161** (`0161-angelica-msdc-fix.patch`) combines both fixes and is
  generated against the real upstream source so it applies cleanly and is
  verified locally with `patch -p1 --dry-run`. It contains:
  - the static, physically contiguous 64K bounce buffer (via `kvtophys`);
  - `MSDC_CFG_MODE = SDMMC` (was 0);
  - `msdc_set_mclk()` (mode 0 divisor / mode 1 no-divisor, hclk = 400 MHz
    from DTS `clk_src=1`);
  - sampling-edge boot-args (`angelicamscmd_edge`,
    `angelicamsdrdata_edge`, `angelicamdswdata_edge`, 0=rising 1=falling,
    default 0/0/0 as stock DTS);
  - a 3-retry loop on `MSDC_INT_CMDTMO` / `MSDC_INT_RSPCRCERR` /
    `MSDC_INT_DATCRCERR` / `MSDC_INT_DATTMO` (before, a CRC error silently
    returned EIO; a fast data error was never retried);
  - default operating clock 26 MHz (`angelicamsdcclk`), 1-bit width by
    default. Full HS200/HS400 autok is not implemented.
- **`boot` images must be rebuilt** after this lands; the previously
  flashed 0159-div4/div8/div16 images contain none of these fixes.

- **0150-0158 panic logger** (`0155-0158-*.patch`) catches the panic text
  over USB via `angelica_early_panic` + `angelica_usb_panic_log`: prints
  `ANGELICA PANIC: op=.. str=.. caller=.. msg=[..]` and the last 1 KB of
  the console ring. Empty text means `debugger_panic_str == NULL`, i.e.
  WDT/`Debugger()` rather than `panic()`; with real panics it shows the
  full format string.

## Active blocker: early libsystem stall

Sampler evidence from the 8-CPU run (`live-0146*.txt`):

```
SpringBoard[26]  pc=lr=0x1b53ebd08
  bt 0x1b54397b4 0x1b54061d8 0x1b53fdb3c 0x1b53fc2e0
backboardd[56]  pc=lr=0x1b53ec5b0 / 0x1b53efedc  (same caller chain)
```

From the 6-CPU `diag6` run (`live-diag6.txt`):

```
backboardd  pc=lr=0x1e5fe7d08
  bt 0x1e60357b4 0x1e60021d8 0x1e5ff9b3c 0x1e5ff82e0
```

The relative offsets are identical to the 8-CPU case (`+0x4daac` from the same
caller chain). `pc == lr` and the stable backtrace mean the threads are blocked
inside a syscall, not spinning. backboardd never reaches its main binary or
IOMKit, so the display path has no chance to create a surface.

Variables relative to the historical 2026-10-18 observation (not currently
reproducible):

1. image **v15** instead of v14;
2. kernel post-0069 (4K hardware pages, non-large layout, rebuild, AMFI/logging
   shims, 8-CPU ARMPLL path);
3. current boot flags (`cpus=8`, `angelicafb_noconsole=1`, `angelicafb_hz=30`);
4. userland shared-cache/page-in path, which cannot be inspected locally until
   the dyld cache is available again.

The stalled PC must be symbolized before guessing further. There is no local
dyld shared cache: the v1 root image contains 0-byte placeholders. The `ipsw`
tool can remote-extract the iPhone X 20H392 dyld cache; the earlier attempt
died with `/tmp`. Retry it into `/mnt/data`, never `/tmp`.

### 2026-11-03 correction: the old sampler PC is not a live syscall

The sampler reads `machine.upcb`, which is the **last saved user state**, not
the live PC of a running thread. `pc == lr` at a constant address is therefore
consistent with a preemption point; it does not by itself prove a syscall.
For the 8-CPU log (`slide=0x1270000`), `0x1b53ebd08 - 0x1270000` =
`0x1a4613d08`, which symbolizes to **dyld `MachOFile::forEachSection+52`**,
not libsystem. `libignition`/preboot is still non-fatal, and the display path
still never reaches surface creation.

Patch **0148** (`xnu/patches/0148-angelica-sampler-state.patch`, CI run
`41625485325`) adds `state`, `reason`, `block_hint`, `wait_event`,
`wait_result`, `kpcb/kpc/klr/ksp` to the same sampler so the next working
8-CPU boot can distinguish runnable/preempted from genuinely blocked threads.
Do not use the `ld64.lld` relink as a base: it changes segment order and
trips `arm_vm_init`/`topology_info`.

## Next actions

1. **Symbolize the stalled libsystem address.** Use the `ipsw` tool against
   iPhone10,3 build `20H392` (iOS 16.7.16) and extract the dyld shared cache to
   `/mnt/data`. Resolve `0x1b53ebd08` (8-CPU) and `0x1e5fe7d08` (6-CPU) and
   identify the syscall/function. If the cache cannot be fetched, add
   kernel-side all-thread PC/syscall diagnostics instead of changing FB.
2. **Separate the regression variables** with the smallest possible test on
   the current image v15 (with and without the 0069-style UI flags). Do not
   assume a v14 image is available; there is no current GUI reference. Keep 4K
   hardware pages: 16K hardware is impossible on this SoC.
3. **Rebuild the UI image.** The prepared `final8` image (kernel 0146, `cpus=8`,
   `angelicafb_noconsole=1 angelicafb_hz=30`) was lost with `/tmp`; rebuild it
   from HEAD before the next hardware test.
4. **Redo the heartbeat removal (0147).** `0121-angelica-heartbeat-forever` is
   still in the tree; the prepared 0147 patch/diff was lost with `/tmp`. Tested
   logs no longer show `ANGELICA alive`, but the source heartbeat remains.

## Reproduce the last boot

Kernel: HEAD `2fd5d86` (patch 0146). Build via CI and download
`kernel.development.angelica`.

```sh
python3 tools/mkadt.py xnul/out/angelica.adt
python3 tools/mkpayload.py xnu/out/kernel.development.angelica \
    xnul/out/angelica.adt xnul/out/payload.bin \
    --cmdline 'cpus=8 rd=msdcroot0 keepsyms=1 -enable_kprintf_spam debug=0x14c rootrw=1 angelicanull=all angelicausb=2 launchd_log_serial=1 angelicasample=SpringBoard,backboardd,launchd angelicascan=backboardd,SpringBoard angelicaiolog=backboardd angelicatouch=1 angelicafb_noconsole=1 angelicafb_hz=30'
cd xnul && OUT=out/xnul-boot-angelica.img ./build.sh ../xnul/out/payload.bin
```

Flash only `boot`:

```sh
fastboot devices                     # exactly one angelica
fastboot flash boot xnul/out/xnul-boot-angelica.img
fastboot reboot
```

Never `fastboot boot`. The iOS root is in `userdata` and is not touched by
flashing `boot`. The last tested phone state is unknown: a host/phone reboot
interrupted the `diag6` sample series, so check `fastboot devices` before
planning anything.

Logs: panel console + USB CDC-ECM UDP to host `192.168.7.1:5140` (phone
`192.168.7.2`). Saved under `/mnt/data/redmi9c-ios/logs/`.

## Hardware facts (project-relevant)

- **SoC:** MT6765, 8× Cortex-A53, no 16K hardware page granule. Use 4K hardware
  page tables with the 16K software page ABI.
- **Clusters/CPUs:** big cluster needs ARMPLL before CPU4–7 `PSCI CPU_ON`.
  `ANGELICA PREPLL` reads `CON0/CON3` and enables `CON0.PLL_EN`; without it
  CPU4–7 fail. Patch 0146 does this in `AngelicaCPU.cpp` before the SMC.
- **RAM:** xnuL loads at `phys_base=0x60000000`; the payload's fallback
  `mem_size` is 1.5 GiB, but `fdt_memory()` now derives the live span and XNU
  manages 3.5 GiB (4 GiB actual). Keep the framebuffer and firmware carve-outs
  below the kernel.
- **Display:** 720×1600 panel, LK video FB at `0x5e605000`, `rowBytes=2880`,
  32 bpp; XNU presents it as an iPhone X-sized display (1125×2436).
- **Storage:** internal eMMC via MSDC; iOS root is an HFS+ image in the existing
  `userdata` partition. Flashing `boot` leaves it alone.
- **Interrupts:** GICv3; timer is INTID 27 (PPI), routed through the IRQ path
  (`ICC_IAR1`/`ICC_EOIR1`), not FIQ.
- **Debug:** no serial UART. Framebuffer console plus USB CDC-ECM log; the
  loader also has early FB marker bands.
- **Userland:** iPhone X, iOS 16.7.16 `20H392`; ARMv8.0, plain arm64, no PAC,
  4K hardware pages / 16K software pages.

## Kernel / patch state

- HEAD: `7fbe9a5` — `xnu: size bootstrap page tables for 3.5GB angelica`
  (bootstrap-table 0147); parent `2fd5d86` is the ARMPLL 0146 change.
- `0144-angelica-sip-cluster-down.patch` — power cluster1 down through SIP
  before bring-up.
- `0145-angelica-late-cluster1.patch` — late cluster1 start experiment; not
  used in the final 8-CPU first-pass path.
- `0146-angelica-armpll-before-cpu-on.patch` — final ARMPLL fix; CI run
  `41315892846` succeeded.
- `0147-angelica-bootstrap-table-size.patch` — 34-page bootstrap tables; CI
  run `41454813125` succeeded.
- Heartbeat removal (the older planned 0147) is **not** in HEAD; `0121`
  heartbeat remains.
- The 0151–0153 framebuffer experiments were dropped; do not resurrect them.
- Kernel CI: `.github/workflows/xnu.yml`, branch `angelica`, artifact
  `xnu-kernel`; buildtree artifact `xnu-buildtree`.

## Artifacts and paths

- Last hardware log: `/mnt/data/redmi9c-ios/logs/live-0147-bootstraptable.txt`
  (dynamic-RAM test; `vm_page_bootstrap: 226084`, 8/8 CPUs).
- Earlier logs: `/mnt/data/redmi9c-ios/logs/live-diag6.txt` (6-CPU),
  `live-0146.txt`, `live-0146-0146d-full.txt.gz`,
  `live-0146-archive-0146abc.txt.gz`, `live-0146-freemb-2g.txt` (2GB cap).
- Kernel artifacts: `/mnt/data/redmi9c-ios/artifacts/2026-11-02/0147/kernel/`
  contains the 0147 build (sha256 `55df41f3…`).
- Surviving build tree: `/mnt/data/redmi9c-ios/artifacts/2026-10-31/xnu-buildtree-0143/`.
- Reconstructed 0146 source: `/mnt/data/redmi9c-ios/AngelicaCPU.cpp` (from the
  0143 build tree plus 0144→0145→0146). The byte-identical CI build tree was
  not preserved.
- Root image: `/mnt/data/redmi9c-ios/nexredmi-xnul/xnul/out/ios16-root-20H392-nojournal-v1.img`
  (v1, HFS+, 16 GB). v15 lives on the device; its source image is not in git.
- Current images: `xnul/out/payload-0147-bootstraptable-a53-rw.bin` and
  `xnul/out/xnul-boot-0147-bootstraptable-8cpu-a53-rw.img` (sha256
  `02c4cdc6…`). `payload-0146-a53-rw.bin` predates the 0146 ARMPLL change;
  older `xnul/out/` images are stale.
- The `diag6` and `final8` images and the 0146d image were in `/tmp` and are
  gone. Do not reference them as available.
- `ipsw` tool: `/mnt/data/redmi9c-ios/tmp/opencode/bin/ipsw`. iOS root/dyld
  source: iPhone10,3 build `20H392` (iOS 16.7.16); dyld extraction should be
  `--dyld --dyld-arch arm64` and must write to persistent storage.
- GitHub auth (do not print): `GIT_ASKPASS=/mnt/data/redmi9c-ios/tmp/opencode/askpass.sh`,
  token in `/mnt/data/redmi9c-ios/tmp/opencode/token-kakaed`.

## Constraints and safety

- User requirement: all 8 CPUs must work; any usable desktop is acceptable;
  do not change the FB driver (it is correct; iOS never reaches surface
  creation); keep kprintf spam in the USB log.
- Russian for conversation. Avoid long sleeps in automation.
- Flash only `boot`; never touch bootloader/recovery/modem/persist/partition
  table. Keep stock `boot.img` for rollback.
- Security model is intentionally open: permissive AMFI, stub AppleKeyStore,
  no sandbox/data protection. No personal data on the device.
- Commit/push only with explicit permission. `NOTES.md` is currently modified;
  do not commit it as part of an unrelated change.
