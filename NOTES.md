# xnuL — working notes (angelica)

## Active handoff — 2026-12-05: native POST found a test bug; 0208 corrects it

- Physical **0207 / b004ff7 / CI 47524139556** selected and entered
  `pmap_test`: log has `TOC#25 name: xnu.pmap_test expected: 1 config: 0`
  and `Starting pmap_tests`. The phone then panicked with
  **`mixed pmap test: wrong physical subpage slot=0 sub=0 @pmap.c:14489`**.
  This is a failure in the newly added test, **not an established recurrence
  or explanation of the original 0206 free-list corruption**.
- Found a concrete inverted test condition: exact CI `pmap_test_access()`
  returns `(took_fault == should_fault)` at line 14085, so its wrapper
  `pmap_test_write()` returns **true on success**. The new 0207 test at
  line 14488 incorrectly panics when that return is true. Corrected only
  that call's condition to **`!pmap_test_write(...)`**, keeping the separate
  physical-word comparison intact. No allocator/PTE checks are weakened.
- Added **0208-angelica-pmap-test-access-success.patch**, SHA-256
  **b9d27a918aa9c60100a70a62f56d02cf3acefe9d9dbb215f22e92c607cd46c5c**.
  Applied to an isolated copy of the actual 0207 source; verified the sole
  change is one boolean inversion. Full `pmap.c` cross-compiles successfully
  to an arm64 Mach-O object, **652,792 bytes**. Commands/results:
  `logs/pmap-0208-local/`; isolated source `/tmp/opencode/pmap-0208-native-test/`.
  Full CI and a corrected physical test remain pending; no fix for the
  original corruption is claimed.
- Observer **27339 / sh_246835b6a0018Fg7SN1UtSvaPZ** finished normally on
  captured panic evidence. Its 0.029-second runtime is **not** device boot or
  test duration: it read already buffered boot bytes. The missing contiguous
  mixed-start marker is not evidence that the mixed routine never ran;
  the panic identifies that routine. Original and full post-flash snapshots
  each retain **40,113 bytes**, SHA-256
  **d7d05cf61116b28625609b880f45107868d722e588a14d6a267122fcce5cdf34**.
  Full snapshot: `logs/udplog-0207-b004ff7-native-pmap-post-full-20261205.out`;
  analysis in the flashed artifact folder's `first-native-test-analysis.json`.
- Keep unlimited receiver **5287 / UDP 5140 / duration 0** running. No QEMU,
  follow-up flash/reboot or other partition write. Use **angelica-dev**;
  preserve pre-existing worktree edits and untracked 0204.

## Active handoff — 2026-12-05: physical 0207 POST image flashed and rebooted

- User explicitly authorized this prepared image: **«делай»**. Reverified
  one fastboot device, product **angelica**, image SHA-256 and size, boot
  partition/download limits, and the existing unlimited UDP receiver.
- **`fastboot flash boot` succeeded**, sending **0.369 s**, writing
  **0.225 s**, total **0.603 s**. **`fastboot reboot` succeeded**, total
  **0.050 s**; flash completed **14:01:02 UTC**. Only `boot` was written.
  Image: `phone-0207-pmap-audit/pmap-post/` under the b004ff7 artifact folder,
  `xnul-boot-0207-b004ff7-pmap-post.img`, **16,764,928 bytes**, SHA-256
  **ec2304c506ca78e1b23b02d1d95cece24efab54b7e63f7cec2d3e17b4d7a5a3b**.
  `flash-result.json` and `package-manifest.json` read back: flashed=true,
  rebooted=true in the result. Text log:
  `logs/flash-0207-b004ff7-native-pmap-post-20261205.log`.
- Kept unlimited receiver **PID 5287 / UDP 5140 / duration 0** unchanged.
  The new boot starts at byte offset **1,888,621** of its append-only 0206
  named log; the observer copies only new bytes into
  `logs/udplog-0207-b004ff7-native-pmap-post-20261205.out`.
- Started an **event-driven inotify** native POST observer, **PID 27339**,
  shell **sh_246835b6a0018Fg7SN1UtSvaPZ**; 480-second observation window,
  no limit added to the receiver. Helper:
  `/tmp/opencode/observe-0207-native-post.py`. Result will be
  `logs/udplog-0207-b004ff7-native-pmap-post-observation.json`.
  Native test execution/pass/failure and boot progress are **not yet
  established**. Await its notification, inspect the new-boot evidence,
  and preserve any subsequent panic tail from the unlimited source log.
  No QEMU, NetworkManager changes, additional flash or other partition write.

## Active handoff — 2026-12-05: physical-only 0207 images ready, native POST selected

- User explicitly reiterates **no QEMU**. Do not launch it. This supersedes
  earlier suggestions to execute the 0207 regression in an emulator.
  Continue on the physical Redmi 9C; no new kernel build is needed to
  request its existing native `pmap_test`.
- Read the actual CI Mach-O symbol/data tables: **22 kernel POST tests**,
  followed by six BSD tests; `xnu.pmap_test` is BSD index **2**, native test
  number **25**, function **0xfffffff00742fc00**. Existing boot arguments
  **kernPOST=1 kernPOST_config=25** select it. Verified unchanged CI sources
  `startup.c`, `kernel_tests.c`, `bsd_tests.c` and `bsd_init.c`: kernel tests
  are listed first and BSD POST runs before `load_init_program()`.
  Selection evidence: artifact folder's `native-post-selection.json`.
- Packaged and read back two **eight-CPU**, **4-KiB hardware /
  16-KiB VM** images under
  `artifacts/2026-12-05/b004ff7/phone-0207-pmap-audit/`:
  - `normal/xnul-boot-0207-b004ff7-normal.img`, **16,764,928 bytes**,
    SHA-256 **205386d376a3b1976cd187460086c83feea5ffb4313868f3f5ee141fc1944257**.
  - `pmap-post/xnul-boot-0207-b004ff7-pmap-post.img`, same size,
    SHA-256 **ec2304c506ca78e1b23b02d1d95cece24efab54b7e63f7cec2d3e17b4d7a5a3b**.
    This is the candidate for the next physical regression run.
- Both compressed loaders are byte-identical to phone-verified 0206
  (**v_display=1**). All ten payload segments match genuine CI kernel
  bytes, boot-v2 unpack round trips pass, stock DTB and ADT are unchanged.
  The two payloads differ only in command-line storage. Preserve
  **angelicafb_text=1**, **angelicafb_noconsole=0**, **-enable_kprintf_spam**
  and **angelicamsdcwrite=1**; no emulator timeout overrides were added.
  Of 13 selected CI source files, only `pmap.c` differs from 0206, and it
  matches the locally compiled 0207 candidate. Packaging helper:
  `/tmp/opencode/package-0207-phone.py`; reports beside the images.
- Read-only preflight: device is in fastboot, product **angelica**, boot
  partition **67,108,864 bytes**, download limit **134,217,728 bytes**;
  both image hashes and sizes reverified. **Nothing flashed/rebooted**.
  Project AGENTS.md requires confirmation for each destructive operation;
  obtain confirmation for this concrete new image before `fastboot flash
  boot`, then reboot. Preserve all other partitions and existing backups.
- Unlimited UDP **5287 / 5140 / duration 0** is still alive and bound.
  Existing append-only log is **1,888,621 bytes** before any 0207 flash.
  Keep this receiver; record the exact start offset for the next boot rather
  than mixing old 0206 panic evidence with the new test. Expected native
  markers: `TOC#25 name: xnu.pmap_test`, `ANGELICA mixed pmap: start`,
  `ANGELICA mixed pmap: PASS rounds=32 tables=512 subpage_writes=4096`.
  Also inspect test failures and panics: generic `bsd_do_post` success alone
  is insufficient, since `xnupost_run_tests()` returns success regardless
  of individual recorded test results. Physical execution remains pending;
  no stability/root-cause fix is claimed.

## Active handoff — 2026-12-05: 0207 CI passed; consolidate development branches

- Verified **CI 47524139556** completed successfully at **13:24:51 UTC**
  for **b004ff7ee246984b3203e119a7c915cb998ddcc8**. Both `xnu-kernel`
  and `xnu-buildtree` artifacts are downloaded under
  `artifacts/2026-12-05/b004ff7/`. Both ZIP SHA-256 digests match GitHub's
  artifact digests and ZIP CRC checks pass. Kernel **17,266,616 bytes**,
  SHA-256 **db628ce721338ac3a8b7d325839b346dd5073af731b4d708a6702858444a5a7a**,
  matches its `SHA256SUMS`. CI buildtree `pmap.c` matches the locally
  compiled 0207 candidate byte-for-byte. Details: `verification.json`.
- At the user's explicit request, renamed remote
  `pmap-0207-mixed-reuse-20261205` to **angelica-dev** without changing its
  commit, and deleted remote `qemu-0205-rw-20261205` and
  `native-console-0206-20261205`. Both deleted tips are ancestors of 0207.
  Re-read GitHub branches: exactly **angelica**, **angelica-dev** and
  **angelica-15.8.8** remain. Use the existing development branch for future
  work rather than creating a branch for each diagnostic build.
- Mixed-page regression execution remains pending. No phone reboot, flash
  or partition write. Unlimited UDP receiver **5287 / 5140 / duration 0**
  is still running; preserve it and all pre-existing worktree changes.

## Active handoff — 2026-12-05: 0207 mixed-page regression and early evidence candidate

- User explicitly requests finding and fixing the pmap problem. Audited the
  exact **0206 / 9d55450 / CI 47516720080** source in an isolated buildtree:
  `/tmp/opencode/pmap-0207-audit/`. No root cause is proven and no claim of
  a completed stability fix is justified yet. No phone partition changed.
- Created **0207-angelica-pmap-mixed-reuse-audit.patch**. It preserves bad
  free-table links and contents **before** memset/head promotion, preserving
  the existing strict panic; also preserves four original PTEs before the
  existing compressed-PTE check can be preceded by an overwriting store.
  The free-link failure records table PA and its first eight words.
- Incorporated the relevant diagnostics from the pre-existing pending 0204
  into 0207 with extra page-word evidence. **The original untracked 0204
  file is unchanged and is not to be additionally applied/committed with
  0207**, because the corresponding hunks are now included there.
- Extended the existing native **pmap_test**, only on ANGELICA with a 4:1
  page ratio: **32 fresh pmaps, 512 leaf tables, 4096 actual MMU subpage
  writes**; replacement with a different physical page; checks all four PA,
  VA and wire descriptors; permuted removal order; verifies surviving
  mappings and free-node ownership/counts. Live mappings stay wired until
  removal so unrelated opportunistic reclaim cannot create false failures.
  These tests are not automatically run by a normal phone userland boot.
- The changed full pmap.c **compiles to arm64 Mach-O successfully**, object
  **651,528 bytes**. Commands/logs: `logs/pmap-0207-local/`. Generated patch
  is **182 lines**, SHA-256
  **b0040777c87f45d5d7cc3b1c9a9517012ce7034506fac51b696423f1dcdf5699**;
  checked and applied to a separate copy of exact 0206, resulting source
  matches the compiled candidate byte-for-byte. Full kernel/QEMU tests are
  the next required checks; do not label this diagnostic candidate a fix.
- Read-only search of the two mounted source dyld data subcaches found no
  exact match for the bad free-link qword or unchanged page words 2..7:
  `logs/pmap-0207-dylddata-patterns.json`. This does not prove input integrity.
  An earlier whole 16-GiB image scan timed out at 120 seconds and produced
  **no valid negative result**; do not count it as a completed scan.
- Other pre-existing QEMU/tool and NOTES.md worktree edits remain intact.
  Keep unlimited UDP **PID 5287 / 5140 / duration 0** running. A new phone
  flash still requires explicit confirmation after a concrete image exists.

## Active handoff — 2026-12-05: screen identifies 0206 pmap free-list corruption

- **Causal clarification / mixed-granule audit:** user raises a cascade from
  pmap's **four 4-KiB hardware pages per 16-KiB VM page**. This is a valid
  unexcluded hypothesis. The observed invalid runtime state is not proof
  of an external scribbler, DMA fault, defective RAM or corrupted disk/cache
  file. An intrinsic pmap grouping, reference-accounting, mapping or reuse
  bug could create the invalid state; no specific such bug is proven yet.
- Re-read exact 0206 `pmap.c`: `write_pte_fast` **649-668** already writes
  four PTEs; `pmap_enter_pte` **5705-5726** requires the exclusive pmap lock
  for this path. Separately, allocation **3589, 3620-3634** splits a 16-KiB
  VM allocation into four independent 4-KiB hardware tables; deallocation
  **3673-3748** accounts for the four sub-tables before releasing the block.
  Both group coherency and sub-table ownership/lifetime need auditing.
  The panic detects the hardware-table free list, not a missing four-PTE
  implementation. Static inspection so far has not located the first fault.
- **Concrete diagnostic gap:** at **3574-3579** an otherwise validated
  free-list head's `next` is read, the table is cleared, and `next` becomes
  the new head without an alignment check on that next link. A bad link
  could thus be detected only on the following allocation. This is a
  possible propagation path, not proof that it happened in this run.
  The pre-existing untracked **0204** diagnostic patch audits that link
  before clearing it; these checks are **absent from actual 0206**. Do not
  mistake the pending diagnostic for a built fix or overwrite its owner work.
- **Chain overflow is not evidence of an out-of-bounds store:** exact 0206
  `vm_shared_region.c` **3043-3057, 3079-3095** and log arithmetic show this
  invocation accessed offsets **8..15**, decoded step **11732**, and obtained
  next offset **11740**. The loop guard blocks that next access; the special
  32-bit boundary fixup does not apply and the function returns KERN_FAILURE.
  Its eight-word dump is taken **after** the first in-place mask/slide write.
  This excludes an unchecked store at offset 11740 in this invocation; it
  does not prove the backing physical mapping or input bytes were correct.
  Interleaved output is not a causal ordering between CPUs. No kernel edit,
  CI build, phone reboot or flash was performed during this source audit.
- **User transcription clarification:** the latest manually deduplicated
  message is the authoritative transcription of the **same 0206 panic**,
  not a second crash or a changed pointer. Primary screen evidence is now
  `logs/panic-0206-user-screen-final-20261205.txt`; the original doubled
  transcription is retained separately. Its identifying free-head value
  remains **0x1ac16c022a0a481c**, matching the prior limited normalization.
  Preserve the other fields literally as supplied rather than silently
  repairing address lengths/prefixes or the printed source line. The text
  includes `refcnt=-1`; this merits investigation but does not by itself
  establish use-after-free. No register or backtrace block was supplied.
  The two panic-string renderings describe one event. This clarification
  does not establish a causal link to the adjacent shared-cache overflow.
- User supplied the physical panic-screen transcription, with duplicated
  characters. This **resolves the missing panic reason** in the previous
  handoff: `pmap_tt_allocate: tt_entry_free=0x1ac16c022a0a481c is not
  hardware-page aligned`. Kernel remains **0206 / 9d55450 / CI 47516720080**;
  no additional build, reboot or flash. This is confirmed pmap allocator
  metadata corruption, not merely an adjacent shared-cache warning.
- Checked the actual CI source retained at
  `artifacts/2026-12-05/9d55450/verified-sources/osfmk/arm/pmap/pmap.c`:
  lines **3534-3549** lock the pmap, obtain `pmap->tt_entry_free`, and panic
  on a non-page-aligned head; the next-link read begins at **3574**. The bad
  value has a **0x81c** offset within a 4-KiB page. Do not remove this check.
  It detects the corruption; the first incorrect write is still unknown.
- Preserve screen evidence outside git:
  `logs/panic-0206-user-screen-20261205.txt`, containing the raw supplied
  transcription plus a deliberately limited normalized excerpt. Other
  OCR-distorted addresses/fields/line numbers have not been normalized as
  established facts. The suspicious interleaved USB free-head value now has
  independent screen corroboration for its normalized value above.
- Historical comparison of **50 `udplog-*.out` files** found the same
  alignment-panic text in **0197** (`0xf5ed6a2af4b22249`, splitlines line
  **102655**) and **0199** (`0xc900c900c9005b`, line **96883**).
  **0202-dma**, line **100290**, already has
  `vm_shared_region_slide_page() offset overflow` in the data-abort panic
  capture. Neither old alignment-panic capture has an intact chain64 or
  shared-region offset-overflow marker. Thus this **combination** is newly
  observed in the checked captures; neither component is new to the port.
  SMP interleaving and missing captures limit claims about all port history.
- The exact 0206 kernel has `bl _panic` at **0xfffffff007425f74**, returning
  to **0xfffffff007425f78**, consistent with a conservative reading of the
  screen caller. This is additional binary corroboration, not a recovered
  backtrace or proof of the first corrupting instruction.
- Status: stable boot and the original corruption are **not fixed**. Joint
  shared-cache/table-list failures may share a cause, but ordering, a common
  writer, DMA involvement and pmap lifetime bugs remain unproven. Next work
  should preserve free-list links before use and audit their writers/owner
  lifetime, alongside identifying the failing shared-cache page. Character
  duplication on screen does not establish the writer of the bad pointer.
- Keep unlimited UDP capture **PID 5287 / port 5140 / duration 0** running.
  Native text console remains verified. Obtain explicit user confirmation
  before any further destructive phone operation.

## Active handoff — 2026-12-05: physical 0206 panic confirmed; stability unresolved

- User reports **«ля у нас паника..»**. Confirmed a fresh panic dump in the
  physical Redmi 9C **0206 / commit 9d55450 / CI 47516720080** capture.
  This supersedes earlier time-bounded observations of no panic. Native
  on-screen kprintf remains user-verified; the kernel is **not proven stable**.
- Unlimited log snapshot: **1,888,621 bytes / 25,744 splitlines**, last write
  **2026-12-05 12:20:43.765918 UTC**. Last captured heartbeat **50**, MSDC
  watchdog **75**; latest intact userspace timestamp **1969-12-31
  16:13:11.396019** is not an exact guest panic time. Original bounded log
  remains **5,661,597 bytes**. UDP receiver **PID 5287** still owns **5140**,
  duration argument **0**; leave it running without a time limit.
- Unlimited-log line **25687** reports `ANGELICA SR: chain64 overflow`
  with `page=0xfffffff06e818000 start=8 offset=11740 last=4088 delta=11732`.
  Line **25724** contains the eight-word page dump. Line **25730** reports
  `ANGELICA PANIC: early base=0 ptr=0 size=0 len=0`. Neither a panic string
  nor a panic caller/backtrace was captured. `early` names the first panic
  hook, not a claim that this failure occurred during early system boot.
- Checked the **actual 0206 CI buildtree archive**:
  `xnu/osfmk/vm/vm_shared_region.c:3043-3097`. The chain diagnostic belongs
  to `rebase_chain_64`, which adjusts shared-cache pointers. This overflow
  path returns **KERN_FAILURE**, not a direct panic; temporal proximity does
  not establish it as the panic cause. Do not suppress the check or call
  this a confirmed recurrence of the exact 0203 compressed-PTE panic.
- A nearby pmap diagnostic has a suspicious, SMP-interleaved
  `tt_entry_free` value: raw fragment
  `tt_entry_ANGELICA USB: uefree=0x1ac16c0220 rx 27 tx 9962 a0a481c`.
  Preserve it as evidence, **not a reliably reconstructed pointer**. No
  explicit compressed-PTE or over-unwire panic text appears in this capture.
  The original corruption remains unresolved; its exact relationship to
  this failure is unproven.
- Preserved the last 180 lines before the panic marker and remaining tail:
  `logs/panic-0206-native-console-20261205T122227262757Z.txt`. Original logs
  are retained. No reboot, flash, partition write, kernel change or tracking
  receiver restart was performed during this investigation.
- Next diagnostic need: recover the actual panic reason/caller and preserve
  the failing shared-cache page plus its file/page identity before modifying
  it. Compare captured page contents against the source cache and audit the
  suspect table-free-list value. Do not infer a DMA, pmap or disk root cause
  solely from the final adjacent log messages. Any further phone flash
  requires the user's explicit confirmation.

## Active handoff — 2026-12-05: unlimited physical-phone UDP capture active

- User explicitly requested restarting log capture **without any time limit**
  before explaining current activity. **Done.** Previous receiver **32754**
  was identified by its exact script/log argv and port ownership, then stopped
  with SIGTERM. Its notification is expected. Previous log preserved at
  **5,661,597 bytes**; no reboot, flash or NetworkManager action.
- Updated workspace helper `tmp/opencode/udplog.py`: duration **0 = unlimited**,
  negative durations rejected, finite deadlines use monotonic time. Default
  finite behavior remains 90 seconds. Active receiver **PID 5287**, argv
  `python3 -u .../tmp/opencode/udplog.py .../native-console-unlimited-20261205.out 0`.
  Started with `subprocess.Popen(start_new_session=True)` so it has no shell
  tool/background-job timeout. Verified its exact argv, its own session ID,
  UDP **5140** ownership and receipt of **239,268 bytes** in the fresh log.
- **Current log:**
  `logs/udplog-0206-9d55450-native-console-unlimited-20261205.out`.
  Receiver metadata/output:
  `logs/udplog-0206-9d55450-native-console-unlimited-receiver.{json,log}`.
  Metadata records duration_seconds=null, previous log and the receiver PID.
  Keep this capture running; do not restore the 1200-second limit.
- Latest physical-phone evidence: MSDC requests are changing ownership among
  processes and progressing through cmd-irq/data-dma/dma-stop. **SpringBoard
  PID 26 and backboardd PID 56** both appear in fresh storage operations;
  mediaserverd PID 28 also performs IO. Recent watchdog windows report
  **356/441 kbs**, and heartbeat reached **40**. pmap_expand diagnostics
  continue across multiple address spaces. No panic found in old+new captured
  data. These show active storage/page-table work, **not a completed GUI or
  the exact userspace function currently delaying backboardd**.
- The earlier 480-second marker observer completed normally and saw no panic.
  Its marker was absent and its fixed visibility=false field is obsolete:
  the user already directly confirmed physical on-screen kprintf on 0206.

## Active handoff — 2026-12-05: phone 0206 reached SpringBoard startup

- User asks the current stage. Re-read the **physical Redmi 9C 0206 USB
  log**, `logs/udplog-0206-9d55450-native-console-20261205.out`.
- HFS mounted (line 312); **DONE UMD_INIT** (line 7231); **Early boot
  complete** at guest local **1969-12-31 16:03:13.688879** (line 13692).
  Launchd reports **SpringBoard PID 26** spawned and service state running
  near **16:04:14.580181** (interleaved SMP lines around 21211–21230).
  **backboardd PID 56** was spawned through xpcproxy around **16:03:44.993522**
  (line 17220); this alone does not establish completed backboardd init.
- Inspected snapshot: **3,372,986 bytes / 46,193 lines**, latest intact
  timestamp **1969-12-31 16:04:14.581564**, alive heartbeat reached **25**.
  No observed kernel panic, compressed-PTE panic or over-unwire in that
  captured portion. UDP 5140 receiver remains bound. Some service lines are
  split by kernel output, so do not infer stalled progress from timestamps.
- User already confirmed physical on-screen kprintf. **Hello/first GUI frame
  is still unconfirmed**; present status is system-service/shell startup,
  not successful completion of graphical iOS boot. No new flash or code edit.

## Active handoff — 2026-12-05: physical Redmi 9C kprintf confirmed working

- **User confirms on-screen kprintf spam appeared on the real Redmi 9C:**
  **«спам появился!»**. This is actual physical-display confirmation for
  flashed **0206 / CI 47516720080 / commit 9d55450**, not a QEMU inference.
  The kernel fix is verified for visible text on this phone; the exact
  contribution of mode selection versus alpha was not independently isolated.
- Keep the working combination: original graphics loader **v_display=1**,
  kernel **0206**, **angelicafb_text=1**, **angelicafb_noconsole=0**, and
  **-enable_kprintf_spam**. Preserve the same eight CPUs, 4-KiB hardware /
  16-KiB VM pages, timer settings, ADT, USB-log path and MSDC setting. Do not
  return to the loader's FB_CONSOLE=1 override or remove patch 0184.
- Working phone image remains
  `artifacts/2026-12-05/9d55450/phone-0206-native-console/`
  `xnul-boot-0206-9d55450-native-console.img`, SHA-256
  **e0a7b507b1b480aa2b925aef2bf20f8d36fadedfe953b649c4e5a9cd02655a98**.
  Package manifest now records `hardware_console_verified=true` and the
  user's physical observation. No additional phone flash performed.
- USB logging also continues: inspected **1,383,901 bytes / 18,739 lines**,
  HFS mounted, launchd/process spawning and UMD_INIT activity observed, latest
  intact guest timestamp **1969-12-31 16:03:53.648002**. No observed kernel
  panic in that captured portion. Interleaved SMP output splits some lines.
  Visible text does **not** establish panic-free long-term operation or Hello.
- The exact early console-selection marker was not present in that inspected
  USB log, despite the user's confirmed physical text. The existing marker
  watcher may therefore time out; its hardcoded visibility=false field is
  not evidence against the subsequent direct user observation recorded here.
  UDP reader **32754 / sh_24619a87f001hher3t4oY3K3ME** remains the current
  receiver until its configured 1200-second duration ends. No NM changes.

## Active handoff — 2026-12-05: 0206 flashed to the physical Redmi 9C

- User explicitly authorized the new phone flash: **«шей шей»**. Reverified
  exactly one fastboot device and product **angelica**, the image hash,
  **64-MiB boot partition / 128-MiB download limit**, and the unchanged
  working graphics loader. Note: this bootloader prints partition size as
  bare hexadecimal **4000000**; the first decimal interpretation failed a
  read-only preflight. Corrected parsing to hexadecimal before any flash.
- **Done: `fastboot flash boot` OKAY**, sending **0.369 s**, writing
  **0.225 s**, total **0.602 s**; **`fastboot reboot` OKAY**, total **0.051 s**.
  Only `boot` was written. Image:
  `artifacts/2026-12-05/9d55450/phone-0206-native-console/`
  `xnul-boot-0206-9d55450-native-console.img`, **16,764,928 bytes**, SHA-256
  **e0a7b507b1b480aa2b925aef2bf20f8d36fadedfe953b649c4e5a9cd02655a98**.
  Original working **v_display=1** loader retained; same eight CPUs, 4-KiB
  hardware tables / 16-KiB VM pages, ADT and phone args plus
  **angelicafb_text=1**. Native-console opacity/mode change is kernel 0206.
- Fresh UDP 5140 receiver **started and verified listening before flashing**:
  PID **32754**, shell **sh_24619a87f001hher3t4oY3K3ME**, duration **1200 s**.
  Log: **`logs/udplog-0206-9d55450-native-console-20261205.out`**. No NM/profile
  actions. At the immediate post-reboot read it had **0 bytes**; no guest
  boot milestone or physical kprintf visibility is established yet.
- Flash/reboot outputs and hashes saved in the phone artifact folder's
  **`flash-result.json`**; `package-manifest.json` now has `phone_flashed=true`.
  Both successful results and the image SHA-256 were read back and checked.
  Text flash log: `logs/flash-0206-9d55450-native-console-20261205.log`.
- Event-driven first-observation watcher **PID 739**, shell
  **sh_2461a9a2e001FJGTB1UNpHyVPb**, waits up to **480 s** for the actual
  console-selection marker or a panic. It will notify automatically and save
  `logs/udplog-0206-9d55450-native-console-first-observation.json`; no polling.
  Marker sought: `ANGELICA console: native text requested, boot v_display=1`.
  Ask the user to observe whether physical on-screen kprintf appears; a ring
  marker proves the code path selected, not visibility on the phone panel.

## Active handoff — 2026-12-05: 0206 phone image ready, angelica in fastboot

- User reiterates that the target is the **physical Redmi 9C**, and objects
  to further focus on QEMU. Continue on the phone. Do not restart QEMU.
- **CI 47516720080 succeeded**, commit
  **9d554500910a33f755fd5c18503a95d08dc821af**; kernel and buildtree downloaded
  into workspace `artifacts/2026-12-05/9d55450/`. Kernel SHA-256:
  **fc6718c00d93c3d6fb7af3bd94bf2400d675ca89edab73e906a15cdba35e4f30**.
- Phone boot image built and verified:
  `artifacts/2026-12-05/9d55450/phone-0206-native-console/`
  **`xnul-boot-0206-9d55450-native-console.img`**, **16,764,928 bytes**,
  SHA-256 **e0a7b507b1b480aa2b925aef2bf20f8d36fadedfe953b649c4e5a9cd02655a98**.
  Android boot v2/2048-byte pages, stock DTB, all ten payload segments match
  the genuine CI Mach-O, image fits the phone's 64-MiB boot partition.
- Compressed loader is **byte-identical** to the working graphics-control
  phone image; **v_display=1** is retained. Same eight CPUs, 4-KiB hardware
  tables / 16-KiB VM pages, unchanged ADT, USB logging and MSDC write setting.
  Only native console mode/color sources changed. CI pmap, MSDC, AppleCLCD
  and unbuffered USB-ring console sources match 0205 byte-for-byte. Payload
  adds **angelicafb_text=1**, retains `-enable_kprintf_spam` and
  `angelicafb_noconsole=0`, and contains **no QEMU timeout overrides**.
- Package report: phone folder's `package-manifest.json` and `SHA256SUMS`.
  Original graphics rollback remains
  `artifacts/2026-12-05/13946b6/phone-0205-8cpu-msdcwrite-fbconsole/`
  `xnul-boot-0205-13946b6-graphics-control.img` (SHA-256 c28171db...cfbd21).
- Automatic pipeline packaged successfully. Its QEMU attempt exited before
  the first capture (**QEMU exit 0, runner exit 1**); cause not established.
  This is **not a passed QEMU boot** or evidence of a kernel panic. Logs:
  `artifacts/2026-12-05/9d55450/qemu-pipeline.log` and
  `logs/qemu-0206-native-8cpu-r1-console/`. Neither pipeline remains active.
- Latest read-only phone check: **exactly one fastboot device**, product
  **angelica**. Image/rollback loader equality and image hash reverified.
  **0206 not flashed, physical kprintf visibility not yet tested.** Next
  concrete action: obtain the required confirmation for this new boot flash,
  start a fresh UDP 5140 reader, then `fastboot flash boot` and reboot. Never
  `fastboot boot`; touch no other partition and make no NM/profile changes.

## Active handoff — 2026-12-05: native phone kprintf console repair prepared

- User confirms the graphics-control recovery restored the physical FB, but
  kprintf spam is still absent on-screen. Keep the working xnuL loader's
  **v_display=1 / FB_CONSOLE=0**. No new phone flash or NetworkManager action.
- Inspected actual CI 13946b6 console sources: they match the available 0203
  buildtree byte-for-byte. kprintf falls back to `console_write_unbuffered`,
  which still appends every character to the USB/persistent ring. With the
  graphics boot mode, native console acquisition disables text painting.
  Removing 0184 would restore a separate serial framebuffer backend and
  change this logging path; the new fix keeps the native console instead.
- Added **0206-angelica-native-console-opaque.patch**: explicit boot argument
  **angelicafb_text=1** selects native text mode in `PE_create_console`
  without changing the bootloader video structure. ANGELICA 32-bit text
  colors get alpha 255, and cursor inversion changes RGB only. AppleCLCD,
  USB, VM/pmap, MSDC, timers, CPU count and loader sources remain untouched.
- Source evidence for the alpha hypothesis: native XNU colors are X8RGB
  (zero alpha); the local MT6765 LK source configures its framebuffer layer
  as RGBA/BGRA8888 with alpha blending enabled. This explains a plausible
  QEMU-versus-phone difference but is **not yet verified from live phone
  display registers or a phone boot with 0206**.
- Both complete modified translation units cross-compiled for A53 using
  the actual 0205 CI commands and generated headers. Initial video compile
  lacked the adjacent `iso_font.c` include directory; adding the original
  source directory fixed the local harness. No compiler error remains.
- `tools/qemu/test-native-console.py` extracts and executes the actual native
  color, glyph, clear, cursor, mode-selection and unbuffered-log functions:
  **533 checks each for ANGELICA and generic**, with ASan+UBSan. Covers the
  720x1600 framebuffer edges, all foreground/background colors and text
  attributes, opacity/cursor restoration, other pixel depths, default mode,
  unchanged video flags and exactly one ring entry per unbuffered character.
  This is a host renderer test, **not hardware validation**. Evidence and
  compiled objects: `/tmp/opencode/0206-native-console/`.
- Console patch/test/docs committed as **9d554500910a33f755fd5c18503a95d08dc821af**;
  pushed only to **grayfox842/nexredmi-xnul / native-console-0206-20261205**.
  Existing unrelated working changes, including untracked **0204**, remain
  uncommitted and are absent from the CI tree. Negative-control renderer
  probe correctly fails against the original unmodified console sources.
- Full kernel **CI 47516720080** dispatched through `gh`. Background watcher
  **PID 26890 / sh_2460de3930013Kyvric2AsCvld** waits for completion and then
  downloads kernel/buildtree into `artifacts/2026-12-05/9d55450/` (workspace).
  Await its notification; do not poll or duplicate the watch. `github-cli`
  installed through pacman; credentials read through the existing askpass
  helper in memory, not saved or printed.
- Next: package the successful CI kernel with the original graphics loader
  and verify in QEMU with `angelicafb_text=1` and **without --fb-console**.
  Get explicit permission before any further `fastboot flash boot`.
- Automatic continuation **PID 28601 / sh_24611aa400018WWRUFa33P0yrk** waits
  on the existing CI watcher's pidfd (no polling). On success it runs
  `/tmp/opencode/package-0206-phone.py`, then
  `/tmp/opencode/run-0206-native-console.py`. Do not duplicate these stages.
  Packaging verifies CI hashes, unchanged pmap/MSDC/AppleCLCD/USB-ring source,
  all ten payload segments and the byte-identical working graphics loader.
  QEMU runs eight CPUs for 180 s, GTK, snapshot eMMC, 1-ns deferred DMA and
  existing QEMU-only timeout overrides. Host-only instrumentation records
  pixel alpha and decodes native 8x16 text; guest code is not patched.
- Preflight verified the QEMU builder emits **v_display=1** and the exact
  562-byte diagnostic cmdline, and rechecked the graphics-control rollback
  image SHA-256. Native console visibility on the real phone remains pending.
- Prior graphics-recovery UDP reader **20117** finished its configured
  1200-second collection window normally (automatic notification received).
  Its inspected log is **60,153 bytes / 908 lines**, no observed panic in
  that captured portion. Start a fresh UDP reader before any future reboot;
  leave NetworkManager profiles alone.

## Active handoff — 2026-12-05: user reports phone FB regression; recovery image ready

- User reports the newly flashed phone framebuffer is broken. The phone
  package added **boot video v_display=0 in xnuL**; the kernel/FB-driver bytes
  themselves are unchanged. Do not claim the mode change is proven to be the
  sole cause without observing the recovery, but it is an introduced change
  that must be removed for the hardware comparison. Do not carry the QEMU
  text-console mode onto the phone again without hardware validation.
- Existing **graphics-control image is ready**, in the same phone artifact
  folder: `xnul-boot-0205-13946b6-graphics-control.img`, **16,764,928 bytes**,
  SHA-256 **c28171dbb34d166478f731fa954f4f4f9c4a8aa2369bacc4b2223ac911cfbd21**.
  Its compressed xnuL loader matches the previously used physical 0203 boot
  image **byte-for-byte** (SHA-256
  `0c9339c66d9d6c64b8a5efa536524ece1f519b6f64dcb7aea998e9adeb7f4adc`).
  Graphics-control and flashed text-mode images contain **identical payloads**:
  same 0205 kernel, ADT and phone args, including visible-console permission
  `angelicafb_noconsole=0` and bounded MSDC writes. No kernel rebuild needed.
- **Not flashed yet:** `fastboot devices` currently reports **zero devices**.
  Phone needs to be put into fastboot before the loader-mode recovery can be
  written to `boot`. Keep current logs; no automatic second flash attempted.
- Phone continues booting despite the reported display problem: **1,417,196
  bytes** received, `DONE UMD_INIT`, **Early boot complete at local guest
  1969-12-31 16:03:17.294329**, latest timestamp **16:03:38.434202**, no observed
  panic at this read. Event-driven panic observer and UDP receiver remain
  active. User forbids NM/profile setup; read the existing log only.

## Active handoff — 2026-12-05: real phone booted with the exact QEMU 0205 kernel

- User explicitly requested packing the currently running QEMU kernel into
  xnuL and booting the real Redmi 9C, then explicitly instructed starting
  the log reader, flashing the kernel and rebooting. **Done:** `fastboot
  flash boot` and `fastboot reboot` both returned **OKAY**, without touching
  other partitions. Verified exactly one device, product **angelica**,
  unlocked bootloader, **64-MiB boot partition / 128-MiB download limit**.
- Source kernel remains the unmodified CI **13946b6 / run 47503064575**,
  SHA-256 **714d3a1c5b00ffa6b28949e02e8a6b915135e01486d70e6d5c82644485606d45**.
  All ten phone payload segments match r3's actual `ram.bin` input bytes;
  the payload differs from r3 only in the command-line field. ADT is identical.
  No 0204, kernel rebuild, granule change or guest framebuffer-driver change.
- Artifacts (workspace-relative):
  `artifacts/2026-12-05/13946b6/phone-0205-8cpu-msdcwrite-fbconsole/`.
  Flashed `xnul-boot-0205-13946b6-dma-8cpu-a53-rw-fbconsole.img`, **16,764,928
  bytes**, SHA-256 **1d19a65506342d4c1dfb90daff249b662d8f2fd217a4b9982ff4e7e35f8985e3**.
  Android boot v2, 2048-byte pages, stock DTB; both text and graphics-control
  images build and round-trip successfully. `package-manifest.json`,
  `flash-result.json`, `SHA256SUMS`, exact cmdline and build logs are there.
- Hardware args use the prior actual 0203 phone command line with
  `angelicafb_noconsole=0` and **`angelicamsdcwrite=1`**: eight CPUs, 4-KiB HW /
  16-KiB VM pages, DMA/multi=0, USB=2 and touch=1, kprintf/pmap spam retained.
  QEMU timeout overrides are absent. This run permits the bounded MSDC write
  path on the phone; the phone is no longer restricted to QEMU-only work.
- Added a default-preserving native loader build option **`FB_CONSOLE=1`**
  that sets only boot video `v_display=0`, matching QEMU `--fb-console`.
  Default remains graphics. Builder accepts only 0/1; shell syntax and
  rejection of an invalid value checked. Sources in `xnul/{build.sh,loader.c}`;
  README documents the option. Isolated artifact builds preserve xnul/out.
- UDP reader started **before flashing**: PID **16801**, background shell
  **sh_245f9a26e001Yuda7fgq7B3OWB**, 1200-second receiver,
  `logs/udplog-0205-13946b6-fbconsole-20261205.out`. Flash command results in
  `logs/flash-0205-13946b6-fbconsole-20261205.log`.
  Latest inspected log: **330,298 bytes / 4,654 lines**, guest timestamp
  **1970-01-01 00:01:47.648758**, HFS mounted, launchd and MSUEarlyBootTask
  exec observed, no observed panic in that portion; MSDC watchdog 536–954
  KiB/s in recent windows. Kernel printed the expected phone cmdline.
- **User explicitly forbids further NetworkManager/profile setup: just read
  the logs.** Attempt to activate old xnul-0201 profile failed due to MAC
  mismatch; UDP packets were already arriving independently. No profile was
  modified or newly created. Do not repeat NM changes.
- Event-driven inotify panic observer PID **18859**, shell
  **sh_245fc8581001bdL3Cny6IGLBk2**, monitors the phone log for up to 480 s.
  It will automatically report a panic and save
  `logs/udplog-0205-13946b6-first-panic-context.txt`; do not poll the job.
- QEMU r3 finished by its configured time limit, independently of the flash:
  **1800.425 host seconds**, **176 captures**, **3,181,190 bytes**, zero loss,
  eight 4-KiB-table CPUs, no observed panic, runner exit **0**. All evidence
  remains in r3. `framebuffer_status=blank_screen` is a known false result
  for the text-console images; SpringBoard PID 26 was independently verified
  despite the interleaved-log detector missing its exec. No Hello established.

## Active handoff — 2026-12-05: measured GTK/BQL boot slowdown

- User requested the actual cause of the slow r3 boot. Installed **perf
  7.3.5-2 / libpfm 4.14.1-1 through pacman**, then measured the running QEMU
  without restarting it, changing the guest/FB driver or disabling kprintf.
  Original backing disk and phone were untouched.
- Eight-second CPU-clock profile: **2,844 samples, zero lost**, with **44.97%
  of total sampled QEMU CPU time in Pixman on the main thread**. Evidence in
  r3: `perf-slowboot-03.data`, `perf-slowboot-03-{flat,calls,by-library}.txt`.
  CPU share alone was insufficient to establish the boot delay; direct wait
  tracing below resolves that earlier uncertainty.
- **7.985562 seconds / 551,859 events**, no lost-event messages: GTK completed
  **473 measured draws taking 6.530940 seconds** total, median **13.212827 ms**,
  p99 **21.930503 ms**. All **474 draw entries** occurred with an observed BQL
  acquisition still held. Each vCPU spent **6.514865–6.823674 seconds waiting
  to acquire BQL**, of which **5.536834–5.777694 seconds overlapped GTK drawing**.
  Source confirms `util/main-loop.c` reacquires BQL before GLib dispatch;
  `ui/gtk.c:gd_draw_event` performs Cairo software scaling/painting there.
- Actual MSDC callbacks were fast in this trace: **136 DMA requests**, median
  start-to-callback **0.038678 ms**, p99 **0.200601 ms**; callback execution
  median **0.006041 ms**, maximum **0.021001 ms**. Low observed throughput is
  not evidence that the backing storage itself only sustains a few KiB/s.
  The demonstrated major bottleneck is long GTK rendering under the global
  QEMU lock, preventing guest progress despite spare host cores.
- Artifacts in r3: `perf-waits-02.data`,
  `perf-waits-02-{events.txt,analysis.json,record.log}` and
  **`slowboot-diagnosis.json`**. Uprobes add overhead, so these describe the
  instrumented interval; no display A/B test or speedup factor is claimed.
  All diagnostic probes (including leftover return probes from a failed
  initial setup) were removed and the temporary tracefs mount unmounted.
- Latest inspected capture **130 / 1331.701 host seconds**: **2,034,340 console
  bytes**, zero loss, eight 4-KiB-table CPUs and no observed panic. **Early
  boot completed** at guest local timestamp **1969-12-31 16:14:58.948057**.
  Read-only `processes-slowboot-01.json` decoded **62 processes** in **0.879 s**
  paused and confirms **SpringBoard PID 26** exists. Exec output is interleaved
  with pmap spam; the automatic `springboard_exec=false` misses that evidence.
  No Hello frame established. A remedy should address host GTK/BQL rendering
  while preserving guest framebuffer output and the user's visible kprintf.

## Active handoff — 2026-12-05: r3 framebuffer verified, UMD init completed

- Current QEMU-only run: `logs/qemu-0205-native-8cpu-r3-fb-console-1ns/`
  (workspace-relative), PID 32435 at inspection. Verified run configuration:
  eight CPUs, multi TCG, GTK, `--fb-console`, `angelicafb_noconsole=0`,
  `-enable_kprintf_spam`, deferred MSDC DMA delay **1 ns**, snapshot eMMC,
  and **no guest code patches**. Do not restart just to check progress.
- Opened `checkpoints/0048/fb.png`: actual framebuffer visibly contains
  kprintf/pmap/MSDC text. The automatic `framebuffer_status=blank_screen`
  classification is wrong for this image; do not report a blank display.
- Capture **65**, at **665.121 host seconds**, recorded **666,359 console
  bytes**, zero loss, all eight CPUs using 4-KiB tables, HFS and launchd
  observed, no observed kernel panic. Early boot completion/SpringBoard exec
  were not yet observed at this checkpoint; no Hello frame established.
- Live console subsequently inspected at the same milestone contains
  `DONE UMD_INIT` and usermanagerd **exit 0**. It created mobile UID 501,
  reported `diskSaveUserSessions Success`, and registered kernel personas.
  Foreground/commpage and notification-registration errors were also logged;
  exit 0 does not establish that every initialization operation succeeded.
  `dirs_cleaner` and `xpcroleaccountd` exec followed. Continue through early
  boot and inspect actual backboardd initialization before claiming a fix.
- Slow-boot measurements at **579.09 host seconds**: QEMU consumed **662.76
  CPU seconds** (114.4% of one host core), main thread **459.11 CPU seconds**,
  versus about **201.63 CPU seconds** across eight vCPU threads. Host has
  eight available CPUs, load average then 2.58. 7,234/8,048 console lines
  were pmap_expand diagnostics. MSDC watchdog windows reported **3–208 KiB/s**
  and command diagnostics still show 512-byte CMD17 transfers. These are
  observations, not a sampled attribution of main-thread CPU time to GTK,
  storage or framebuffer logging. `perf` is unavailable; no profile obtained.
  No performance change or framebuffer-driver edit made in this inspection.

## Active handoff — 2026-12-05: completed 0205 r1, extended r2 diagnostics

- 0205 r1 finished **900.292 host seconds**, **89 captures**, **14,466,120
  console bytes**, **zero loss**, all eight CPUs using 4-KiB TG0/TG1. HFS,
  launchd and SpringBoard exec observed; no observed kernel panic or surface
  creation/swap. Last printed guest timestamp **1969-12-31 16:14:40.145358**
  (guest timezone moved back eight hours). Source eMMC size/mtime/inode
  unchanged. Evidence `logs/qemu-0205-native-8cpu-r1-msdcwrite/`.
- r4/r1 comparison saved as `comparable-milestones.json` in r1. r4 first
  HFS node-1 error near printed **00:12:28.620113**; nil-path exception near
  **00:13:55.130518**. r1 has neither, but **this does not prove the nil path
  fixed**: symbolication of r1's final main-thread sample at printed local
  **16:14:01.166417** shows `getdirentries64 -> readdir -> CFBundle` directory
  scanning inside `IOHIDPlugInLoadBundles/IOHIDLoadBundles`, before the old
  window-server failure. Several preceding samples waited on logd firehose
  registration. `backboardd-last-sample-symbols.json` records exact 20H392
  addresses and symbols. Missing GPU is not established as the first blocker.
- **Active r2**: `logs/qemu-0205-native-8cpu-r2-msdcwrite-long/`, identical
  verified CI 13946b6 kernel/payload/QEMU hashes, eight CPUs, multi TCG, GTK,
  **1800-second limit**, captures every 10 seconds, panic stop, snapshot eMMC.
  Started with `/tmp/opencode/run-0205-r2.py`; await its completion notification.
  No phone commands, guest code patches or framebuffer-driver changes.
- On-demand read-only process/thread inspection now works via a paused QMP
  physical-memory/page-table walk. Reusable sources are now
  `tools/qemu/process-{snapshot.py,offsets.c}`. Matching offsets, separate
  BSD/OSFMK compiler commands, assembly and logs are in
  `logs/qemu-0205-process-offsets/` (workspace-relative). BSD compile had no
  diagnostics; OSFMK completed with existing include/reserved-name warnings.
  Snapshots `processes-01` through `processes-07.json` are in r2.
  **01/02 have an identified reader error** (incorrect queue-link
  interpretation), not guest corruption; **03 corrected** and shows launchd
  waiting for early-boot seputil. XNU `queue_iterate` stores element bases;
  do not subtract `offsetof(thread, task_threads)` from those links. Snapshot
  03 took 0.215 seconds paused and decoded three launchd threads successfully.
  07 decoded **92 processes**, containermanagerd, SpringBoard and launchd
  threads with no per-process error in **0.969 seconds** paused; those first
  two services were still in dyld. Vnode parent chains omit mount points.
  New helper rejects physical reads outside DRAM, incompatible translation
  geometry, mismatched kernel hashes and reused output files. **15 helper
  checks passed**, along with actual reused-output/wrong-kernel failures,
  Python compilation and diff whitespace checks.
- Saved r2's early `overlay-midboot/emmc-overlay.qcow2` after pausing/flushing
  its block backend. `snapshot.json` records the explicit backing graph and
  SHA-256; original backing metadata unchanged. Read-only HFS catalog scan
  traversed **19,502 leaf nodes / 321,356 files and folders** successfully;
  writeCount=**37**, attributes tree still depth/root/records=0. This is an
  early unclean disk checkpoint, not final filesystem state. Helper
  `/tmp/opencode/inspect-0205-hfs.py`; report `hfs-catalog-analysis.json`.
- Armed a **QEMU TCG hardware breakpoint** after BaseBoard's call to
  `container_system_path_for_identifier`: unslid **0x18dd9e9d4**, actual r2
  slide **0x39dc4000**, runtime **0x1c7b629d4**. QEMU 11.1.3's TCG source
  confirms this uses `cpu_breakpoint_insert(..., BP_GDB)` without writing
  guest instruction bytes. Background GDB script
  `/tmp/opencode/0205-container-catch.gdb` writes `container-lookup-return.json`
  if reached and then removes the breakpoint/detaches. Log
  `container-catch-gdb.log`; await completion, do not start another debugger.
  It coordinates routine QMP SIGINT stops with inotify result-file close
  events, preserving periodic paused captures. Do not issue unnecessary
  additional manual stops while it is armed. No return/error captured yet.
- Continue r2 and inspect live logd/containermanagerd/backboardd after they
  exec. Preserve a later eMMC overlay for attributes/container-directory
  inspection, then compare actual initialization phases before attributing
  disappearance of r4's exception to writable root. 0204 remains untracked
  and separate. Do not flash the phone.

## Previous handoff — 2026-12-05: r4 first-throw evidence and opt-in MSDC writes

- Completed QEMU implementation committed as **87a7328**. Unfinished 0204
  PTE diagnostics remain untracked and were not included. All work remains
  QEMU-only; no phone commands or framebuffer-driver modifications.
- Native r4 exact-timer run completed its full **900.771 host seconds**:
  **89 captures**, **19,798,084 console bytes**, **zero loss**, all 8 CPUs
  using 4-KiB TG0/TG1. Final guest log timestamp **00:14:43.708910**. No
  kernel panic, no surface creation or FB swap, and no Hello frame.
- **Exact backboardd exception now captured**, not inferred from abort:
  `NSInvalidArgumentException`, `-[NSURL initFileURLWithPath:]: nil string
  parameter`. First-throw stack resolves to BaseBoard's
  `-[BSSystemContainerForCurrentProcessPathProvider libraryPath]` and
  `cachesPath`, then backboardd main-binary **0x10001d858** during its
  window-server initialization phase. Evidence in r4:
  `completion-analysis.json`, `backboardd-first-throw-symbolicated.txt`,
  `kernel-log-full.txt:220539..220545`. Do not attribute this exception to a
  missing GPU. The failed system-container path is the observed first cause;
  why its provider returns nil still needs an integration test.
- Confirmed mismatch: 0203's `rootrw=1` requests a writable HFS root, but the
  BSD MSDC open/strategy/raw-write paths return EROFS and DKIOCISWRITABLE=0.
  Original HFS and eMMC attributes forks match: valid empty B-tree, depth=0,
  rootNode=0, records=0, 8192-byte nodes, node 1 all zero. Source image mtime
  matches mkemmc metadata; header/initial-tree hashes match. An attempt to
  populate the empty tree without block writes is a hypothesis for later HFS
  node-1 errors, not evidence of a DMA overwrite. Read-only report:
  `logs/qemu-root-v2-attribute-tree.json`.
- Prepared **0205-angelica-msdc-opt-in-write.patch**, isolated from 0204:
  default remains read-only; `angelicamsdcwrite=1` permits partition-bounded
  CMD24 DMA writes, partial-sector RMW, raw writes, writable-disk ioctls,
  programming-completion checks and cache synchronization. PIO writes are
  rejected. Card cache state is read from EXT_CSD; an enabled cache is flushed
  using its actual command, with failures propagated. No guest code patches
  by the emulator and no changes to pmap/FB. Only temporary eMMC overlays may
  be used for integration testing.
- Complete modified BSD driver **cross-compiled successfully with zero
  diagnostics** using the saved 0203 BSD flags and generated headers.
  `logs/msdc-0205-compile/{command.json,cwd.txt,clang.log}`;
  object `/tmp/opencode/angelica_msdc-0205.o`. Do not reuse OSFMK pmap flags
  for BSD compilation: they omit BSD_BUILD/BSD_KERNEL_PRIVATE.
- **213 buffering/bounds/error tests passed under ASan+UBSan**, compiling the
  actual driver strategy/write-buffer functions with a memory-backed transport;
  not a hardware DMA test. Read-only default, partial sectors, 64-KiB chunk
  boundaries, negative/overflow offsets, end bounds, errors and normal reads
  covered. QEMU native eMMC protocol **12/12** including EXT_CSD PIO and CMD13
  ready/TRAN status after CMD24, with snapshot backing unchanged.
- GitHub CLI was absent; a checksum-verified local copy is now in
  `/tmp/opencode/github-cli/gh`. Wrapper `run-gh.py` loads the existing
  askpass credential in memory and never prints it. Always specify
  **`-R grayfox842/nexredmi-xnul`** for this project's CI. The `kakaed` remote
  redirects there; origin is a different repo and `agent` is unavailable.
  Kernel patch set at 87a7328 is byte-identical to artifact commit 0bda34d.
- 0205 and its tests committed as **13946b6** and pushed only to the isolated
  CI branch **qemu-0205-rw-20261205** on grayfox842/nexredmi-xnul. The remote
  angelica/default branches were not changed. Explicitly dispatched **xnu CI
  47503064575**, DEVELOPMENT / ANGELICA / macOS source 13.5, keep_going=false.
  **Full kernel build succeeded 2026-12-05 09:22:23 UTC.** Downloaded both
  matching kernel and buildtree to `artifacts/2026-12-05/13946b6/` relative to
  the workspace root. Kernel SHA-256 is
  `714d3a1c5b00ffa6b28949e02e8a6b915135e01486d70e6d5c82644485606d45`,
  matching CI's SHA256SUMS. Saved full job log as `ci-build-job.log` there;
  `gh api .../actions/jobs/145621198210/logs --allow-escape-sequences=true`
  works around gh's refusal to emit the log's ANSI sequences. Full CI has
  warnings; the earlier zero-diagnostic result refers to the local compile.
- Verified sources directly inside the downloaded CI buildtree:
  **pmap.c, pmap_data.c and pmap_data.h are byte-identical to actual 0203**;
  MSDC matches the separately tested 0205 source byte-for-byte. 0204 is absent.
  Report `artifacts/2026-12-05/13946b6/verification.json`.
- Built **payload-0205-13946b6-msdcwrite.bin**, 16,654,800 bytes, using this
  genuine CI kernel and the ADT extracted unchanged from the 0203 payload.
  All ten payload segments match the CI Mach-O bytes. Payload SHA-256
  `dad7bd0064ff11004498871743f4a5a7be84d5adb91170808c2fc33c83d06aeb`.
  `payload-manifest.json` records hashes, preserved ADT, segment layout and
  exact boot arguments: same r4/r5 QEMU overrides plus `angelicamsdcwrite=1`,
  544 bytes within the 607-byte usable field. No phone boot image created.
- **Completed r5 comparison**:
  `logs/qemu-0203-native-8cpu-r5-exact-icount3/`, eight CPUs, single TCG +
  icount=3, normal read-only 0203. Finished **900.455 host seconds**, 89
  captures, **4,735,553 console bytes with zero loss**, no observed kernel
  panic, no surface creation/swap. Guest launchd's last printed timestamp
  was only **1970-01-01 00:02:02.342705**; early boot completed at
  **00:01:13.757837**. Thus absence of r4's much later backboardd exception
  does not establish a fix. Final evidence retained, QEMU closed normally;
  `completion-analysis.json` records the comparison.
- **Active real 0205 write integration**:
  `logs/qemu-0205-native-8cpu-r1-msdcwrite/`, eight CPUs, native machine,
  multi TCG, GTK, exact timer, 900-second limit, 10-second captures and panic
  stop. Started after r5 exited, leaving one visible QEMU. Uses the genuine
  downloaded CI kernel/payload, unchanged ADT and original eMMC backing with
  `snapshot=on`; **no guest code patches**. All eight CPUs/SGI1, HFS, launchd
  and SpringBoard exec observed; early boot completed at printed local guest
  timestamp **1969-12-31 16:01:54.360864** after a timezone change. Match both
  1969-12-31 and 1970-01-01 when extracting guest timestamps from this run.
- **Actual writes confirmed from disk bytes**, not just `copy-write` logs:
  paused briefly, flushed the block backend and saved its temporary qcow2
  file in `overlay-checkpoint-early/emmc-overlay.qcow2`, then resumed. The
  early copy has 851,968 bytes of allocated guest clusters, **145,740 differing
  bytes in 382 sectors**; every allocated cluster lies inside the selected
  root partition. HFS volume writeCount rose **2 -> 130**. Original empty
  attributes B-tree is still empty in this early on-disk checkpoint; do not
  claim its creation yet. Reports `write-verification.json` and
  `hfs-attributes-analysis.json` in that checkpoint directory.
- QEMU's native emmc backend bypasses ordinary block accounting: even reads
  report zero in `info blockstats`/`query-blockstats`; zero counters do not
  imply missing I/O. The anonymous snapshot qcow2 header also omits its
  runtime backing-file name. Read the saved copy with the exact backing
  graph from `overlay-checkpoint-early/write-verification.json`'s
  `image_descriptor`, rather than treating its unallocated clusters as zero.
- User explicitly requires continuing the work after downloads and switching
  straight from r5 to 0205. Continue analysing this live boot and its saved
  screens/console; compare the system-container failure and HFS node-1 errors
  at comparable guest progress, then diagnose the next actual blocker.
  Writable support is not yet shown to fix the nil path or reach Hello.
  Keep 0204 separate and preserve the final temporary overlay before closing
  the guest when useful for filesystem inspection. Do not flash this image.

## Active handoff — 2026-12-05: exact native timer and r4 comparison

- QEMU-only work continues; the target remains a real iOS Hello frame with
  eight CPUs. No phone access, guest binary patches or framebuffer-driver
  changes in this phase. Original payload, kernel and eMMC backing preserved.
- Fixed the pending timer build failure: QEMU 11.1.3 has no
  `object_property_add_uint64()` getter helper. The native board now uses
  `object_property_add()` with a read-only uint64 visitor. Build succeeded:
  `logs/qemu-build-native-exact-timer-r3.log`.
- Native CPUs now opt into rational generic-counter conversion via
  `x-exact-counter=true`: floor(ns * 13,000,000 / 1e9), with ceiling inverse
  deadlines through `timer_mod_ns()`. Physical/virtual timer and WFE event
  scheduling use the same inverse. Legacy virt keeps its original path.
  `tools/qemu/patch-timer.py` is repeatable and checks exact source anchors.
- Added actual physical/virtual timer IRQ/WFI checks on all eight CPUs to
  the standalone MMU probe. Results in `logs/qemu-exact-timer-r3-*`:
  native MMU/timer **61/61** in both single and multi TCG, and **61/61** with
  single TCG + icount=0. At a requested 13,001-tick delay, deterministic IRQ
  delivery took 13,001 ticks on every physical timer; virtual timers took
  13,001..13,003 ticks. Native FB/QOM/exact-clock **6/6**, topology **10/10**,
  MSDC **11/11**. Legacy FB **4/4**, topology **4/4**, MSDC **11/11**.
  Console **56 cases**; Python compilation, shell syntax and diff checks pass.
- Closed native r3 deliberately before replacing its visible window. Final
  checkpoint `logs/qemu-0203-native-8cpu-r3-scan/checkpoint-before-exact-timer/`:
  console counter **12,327,614**, complete recovered stream of exactly that
  length, **zero loss**. Last guest timestamp **00:14:48.215649**; early boot
  completed **00:01:54.085762**; 8/8 SGI1, HFS, launchd, SpringBoard and
  backboardd exec observed. No observed panic/PTE-corruption/surface create/
  framebuffer swap. Top-level `qemu_exited` is the explicit replacement.
  See `replacement-analysis.json`, `kernel-log-complete-at-replace.txt`.
- Symbolicated r3 samples against the exact 20H392 cache. Backboardd was
  first in ObjC category initialization (`prepareMethodLists`), then in
  `openat -> _os_trace_read_file_at -> _os_log_preferences_load` during
  CoreAccessories initialization. It had not reached window-server startup
  in those samples. Earlier r5's window-server abort is a separate observed
  failure; absence of GPU emulation is NOT yet proof of r3's first blocker.
  r3 logd SIGSEGV is `pthread_mutex_lock(NULL+0x40)` from `readdir`, after an
  unchecked `fdopendir` return at main-binary 0x100014534. Why fdopendir fails
  is unconfirmed. Evidence: r3 `backboardd-logd-symbolicated.txt` and
  `cpu-symbols-at-replace.json`. Seven CPUs were idle in the final snapshot;
  CPU0 was in `ml_get_timebase` called by ledger accounting, not a proven hang.
- **Active run**: `logs/qemu-0203-native-8cpu-r4-exact-timer/`, GTK, 8 CPUs,
  multi TCG, 900-second limit, 10-second captures, stop on panic. Same 0203
  payload/kernel, snapshot eMMC, diagnostic sampling and finite timeout args
  as r3; only the host timer model changed. Await its completion notification.
  `build-manifest.json` records exact binary/payload/kernel SHA-256 values.
  Early boot completed **00:02:13.565329**, 8/8 SGI1 and backboardd exec seen.
  `timer-observed.json` is a paused read from the actual XNU run: all eight
  CPU counters equal **4,312,668,041** at virtual time **331,743,695,490 ns**;
  CNTFRQ=13,000,000 and exact mode true on all eight, matching the rational
  conversion exactly. This verifies the emulator clock, not a hardware fix.
- Plain extraction of QuartzCore and libsystem_c from 20H392 succeeded.
  Avoid ipsw's ObjC/stub markup: extraction with `--objc --stubs`, and default
  `dyld disass` analysis, hit a parser allocation failure requesting ~20 GiB.
  Use plain `dyld extract --slide`, `llvm-nm`, `llvm-objdump` or quiet disassembly.
- Next: inspect r4's final console/crash heap scan/screens. If it still fails
  before rendering, isolate the first observed userland failure. Retain
  serialized eight-CPU `--tcg-thread single --icount 3` as a comparison.
  Keep unfinished 0204 diagnostics out of the completed QEMU commit.

## Active handoff — 2026-12-05: QEMU-only native MT6765 machine

- **Current user instruction supersedes hardware next steps below:** work
  only in QEMU, model Redmi 9C CPU/RAM/4-KiB translation as closely as possible,
  and reach an actual iOS Hello frame before discussing physical-phone tests.
  Do not flash or otherwise operate on the phone in this phase.
- Added **`-M mt6765-angelica`**, an independent MachineState, not a renamed
  virt subclass. Source `tools/qemu/mt6765-angelica.c`; reproducible integration
  via `tools/qemu/build.sh`. Native map: DRAM 0x40000000 (2..4 GiB, default 4),
  GICD 0x0c000000, GICR 0x0c100000, 13-MHz CNTFRQ, Cortex-A53 MPIDRs
  0..3 / 0x100..0x103, PSCI SMC at post-LK NS EL1. No virt devices or GIC
  aliases. `--machine mt6765-angelica` retains the original payload GIC/timer
  ADT; **do not combine with `--virt`**. Current 0203 managed RAM remains
  0x60000000..0xc0000000 (1.5 GiB), as in the phone payload; physical 4 GiB
  and managed 1.5 GiB are distinct budgets, not an alleged RAM expansion.
- Initial native boot `logs/qemu-0203-native-8cpu-r1/` caught an external data
  abort before CPU1: missing SPM register at offset 0x180, reached through
  `angelica_reg_read`/SMP snapshots. This is a real model gap that virt did
  not expose. Added bounded SPM/MCUCFG NS snapshot registers and ARMPLL
  power/isolation/latch state. CPU/cluster power bits follow QEMU PSCI states;
  NS writes cannot manufacture powered-on CPUs. Register layouts come from
  the local MT6765 reference headers, and boot encodings from saved traces.
  Secure firmware trampoline address is explicitly unavailable, not forged.
- Latest tests: native topology/map/SPM/PLL **10/10**
  (`logs/qemu-native-topology-r3/`), native MSDC **11/11**
  (`logs/qemu-native-msdc-r3/`), executed native MMU **45/45**
  (`logs/qemu-native-mmu-r3/`), framebuffer **4/4** before the additional QOM
  property test (`logs/qemu-native-fb-r3/`). MMU guest exercises four separate
  4-KiB leaves within 16 KiB, TTBR1, RO/PXN/invalid-leaf faults, ASIDs,
  break-before-make and broadcast TLBI against warmed translations on all
  seven secondaries, plus actual PSCI power-state snapshots. The standalone
  probe does not modify XNU or substitute for the real pmap workload.
- Native `r2` booted **8/8 CPUs with SGI1**, mounted HFS, exec'd launchd,
  completed early boot at **00:01:57.220772** and exec'd SpringBoard. It was
  explicitly checkpointed/closed at about 300 host seconds to replace it
  with crash-string diagnostics. It did not reach a GUI. Periodic console
  stream retained 10,928,590 bytes with zero loss; final snapshot counter
  10,945,585 is in `checkpoint-before-crash-scan/` (tail saved separately).
  Top-level `qemu_exited` denotes this explicit close, not a panic.
- **Active**: `logs/qemu-0203-native-8cpu-r3-scan/`, 8 CPUs, MTTCG, one native
  GTK window, 1200-second limit, checkpoints every 10 s, panic stop. Uses
  `angelicasample=SpringBoard,backboardd`,
  `angelicascan=backboardd,SpringBoard` for the pre-existing heap-string
  diagnostic. Normal 0203 kernel/payload and snapshot eMMC, no guest code
  patches. QEMU-only finite timeout args: both interrupt-masked scales 100,
  `slto_us=60000000 tlto_us=30000000`. Await the completion notification.
- **Actual XNU MMU evidence**, not inferred from options: r3 checkpoint 0004
  `mmu.json` shows TCR_EL1 **0x22a5192519** on all eight CPUs, TG0=TG1=4096,
  SCTLR.M=1. Native read-only QOM properties expose TCR/TTBR0/TTBR1/SCTLR;
  runner saves them paused in every checkpoint. Later runner versions also
  summarize this in `result.json` (`mmu_observed`).
- `r6-ticket100` completed with the **same 3,000,000-tick** `pset0` ticket
  timeout, 10,365,595 console bytes, zero capture loss. Root cause of the
  ineffective override is now known: `ml_init_lock_timeout()` replaces
  TLockTimeOut with half of LockTimeOut unless **`tlto_us`** is explicitly
  supplied. Do not keep raising `ml-timeout-ticket-lock-scale` alone.
- Symbolicated r5's backboardd SIGABRT against the exact 20H392 cache:
  Objective-C/C++ terminate through dispatch_once, main return addresses
  0x100009334 and 0x100009a00. Extracting the rootfs backboardd and resolving
  its chained constant pointers identifies the failing initialization phase
  as **"window server"**. Exact exception text is still needed; r3 enables
  the existing scanner for that reason. Evidence:
  `logs/qemu-backboardd-r5-symbolicated.txt`,
  `logs/backboardd-init-disassembly.txt` (Apple binaries remain outside git).
- Original v2 HFS image is mounted **read-only** at
  `tmp/opencode/v2-root-ro/` for userland inspection. Both original rootfs
  and emulated eMMC backing remain protected; every QEMU disk uses snapshot=on.
- Fidelity limits remain explicit: no physical cache-coherency/DRAM timing,
  analog PLL lock or secure power-sequencer execution, DVFS, DSI, PowerVR,
  USB/touch. Generic timer rounds a 13-MHz period to 76 ns in stock QEMU;
  exact rational time conversion is not implemented yet. Do not describe
  this as a complete/cycle-accurate Redmi 9C or a proven hardware fix.
- Runner now rejects a reused run directory. SIGINT/SIGTERM requests final
  evidence before termination; `snapshot.py --quit` saves a consistent
  checkpoint then closes a guest. Snapshot milestone analysis now includes
  retained history when the ring has wrapped. Finish regression tests and
  commit complete QEMU work without including unfinished 0204.

## Active handoff — 2026-12-05: eight-core comparison and 0204 evidence

- Target remains the **physical Redmi 9C**, MT6765, eight Cortex-A53 CPUs,
  4-KB hardware tables and 16-KB VM pages, iPhone X 20H392 userland. QEMU is
  a diagnostic stand; a QEMU boot does not establish a hardware fix. User
  explicitly requested closing the previous framebuffer window before each
  new visible run. Save evidence, close that QEMU, then open the replacement.
- Eight-core QEMU now has MPIDRs `0..3,0x100..0x103`, PSCI-over-SMC and a
  live GICR alias at `0x0c100000`. `test-topology.py`: **4/4**, MSDC **11/11**,
  framebuffer **4/4** on this build. All eight guest CPUs initialize and pass
  SGI1. CPU4's original data abort was the missing physical GICR alias.
- `8cpu-screen-r2` panicked on interrupt masking at 14.15 ms against a 13.63-ms
  budget, before HFS. Its evidence is under `checkpoint-panic/`; it was
  explicitly closed, so its top-level `qemu_exited` result is not the panic
  diagnosis. `8cpu-screen-r3-timeout100` increased only the early budget using
  `ml-timeout-interrupt-masked-scale=100`: HFS, launchd, early boot completion,
  SpringBoard exec, then a 21.43-ms interrupt-handler panic. XNU resets the
  timeout in `machine_timeout_bsd_init()` with suffix `-b`; the first scale
  does not survive that transition. No guest instruction patches were used.
- `8cpu-r4-icount3`: eight CPUs with `--tcg-thread single --icount 3` and
  unchanged timeout defaults reached HFS, launchd, early boot completion and
  SpringBoard without an observed panic by the final replacement checkpoint.
  Fifteen periodic captures retained 1,441,556 console bytes with zero loss;
  `checkpoint-before-replace/` retains 1,464,186 bytes and all 8 CPUs. This
  mode serializes guest CPU execution and cannot exclude real SMP races.
  It was explicitly closed before r5 to respect the single-window request.
- Runner now supports `--capture-interval`, `--stop-on-panic`, `--tcg-thread`,
  `--icount`, and `--trace`. It appends `kernel-log-full.txt` before the ring
  wraps, saves numbered FB/register/console checkpoints, and records any lost
  bytes explicitly. `test-console.py`: **56 cases passed**, including retained
  early boot evidence and a late panic after ring wrap. Python compile checks
  and shell syntax checks passed. `--trace guest_errors,unimp` avoids massive
  per-exception logs. Input payload, kernel and eMMC remain unchanged.
- **Completed run**: `logs/qemu-0203-virt-emmc-8cpu-r5-timeout-b100/`, native GTK,
  multi-threaded TCG with eight CPUs and snapshot eMMC. It stopped on a panic
  at 825.349 host seconds, guest log reaching **00:13:19.247504**. 82 captures
  preserved **24,908,214 console bytes with zero loss** despite ring wrapping.
  HFS, launchd, SpringBoard and backboardd ran; there were no compressed-PTE,
  text-corruption or slide-chain-overflow reports. There were 468 HFS node-error
  matches and eight backboardd crash-report lines, with no surface-present log.
  Panic: `Ticket spinlock[0xfffffff007b98880] timeout after 8161497 ticks`,
  budget 3000000 ticks, caller `0xfffffff007aab7cc`. The lock address is
  `_pset0+0x100`; the caller is `hw_lck_ticket_timeout_panic`. This is a
  scheduler-lock timeout, not the phone's PTE signature. Its cause remains
  unconfirmed. The runner saved final evidence and closed the window.
  Both `ml-timeout-interrupt-masked-scale=100` and
  `ml-timeout-interrupt-masked-b-scale=100` are QEMU command-line overrides;
  no kernel or phone boot image includes them.
- **Active run**: `logs/qemu-0203-virt-emmc-8cpu-r6-ticket100/`, same multi-threaded
  eight-CPU setup, 900-second limit, periodic captures, plus the finite QEMU-only
  `ml-timeout-ticket-lock-scale=100` experiment. No guest code patches. This
  run captures **all eight CPUs' registers** (`info registers -a`) to improve
  a repeated lock-timeout diagnosis. Only its single framebuffer window is
  active. Inspect completion evidence; do not assume that raising this limit
  fixes a real scheduler deadlock or the phone's corruption.
- Real phone comparison: `0201-pio` last timestamp 00:04:09.304153, over-unwire;
  `0202-dma` 00:04:20.200269, `_devsw_lock` abort plus slide-chain overflow;
  `0203-dma` 00:04:18.691461, caller `0xfffffff0074263d0`, strict compressed-PTE
  extra-bits panic. None of these logs show an IOSurface creation/FB swap.
  Comparison counts are in `logs/qemu-hardware-comparison-0203.json`. Absence
  of a SpringBoard exec line in a UDP capture is not proof it never exec'd.
- The 600-second one-CPU r2 result has no observed panic in its retained tail,
  but its 4-MiB ring wrapped. That tail includes backboardd activity, no surface
  creation/present, and six HFS errors: attributes-file node 1, 8-KiB block,
  zero offset/zero records. The same base disk's attribute-tree node 1 is all
  zero on the host; this is not evidence of a random DMA overwrite. The MSDC
  guest driver is read-only although `rootrw=1` requests a writable HFS mount;
  further investigation is needed before attributing those errors to pmap.
- Prepared **0204**, `xnu/patches/0204-angelica-pmap-preserve-corruption-evidence.patch`.
  This is diagnostic, **not a corruption fix**: audit the free table's link
  and otherwise-zero contents before allocator memset erases them; log all
  four original PTEs and invoke the original strict compressed-PTE panic before
  `write_pte_fast` overwrites the group. Existing post-commit checks remain.
  Applied cleanly to an isolated copy of the actual 0203 source and compiled
  the complete `pmap.c` to arm64 Mach-O with saved CI ANGELICA flags. Object:
  `/tmp/opencode/pmap-0204.o`; command/log: `logs/pmap-0204-compile/`.
  No full 0204 kernel build or hardware test has completed yet.
- `fastboot devices` returned no devices during this work. No phone partition
  was written. Preserve original roots, Android/recovery/firmware and backups;
  obtain explicit confirmation before any `fastboot flash boot`.

## Active handoff — 2026-12-05: QEMU pmap and native MSDC/eMMC stand

- Hardware 0203 **was** built and tested, superseding the pending status below.
  Kernel/payload/boot artifacts are in `artifacts/2026-12-01/0bda34d/` relative
  to the workspace root. `logs/udplog-0203-dma.out:100659` reports panic caller
  `0xfffffff0074263d0`. Disassembly of that exact kernel shows a `bl _panic`
  at `0xfffffff0074263cc` for the `ARM_PTE_IS_COMPRESSED` extra-bits check in
  `pmap_enter_pte` (pmap.c:5742). Thus this hardware panic is specifically the
  corrupted compressed-PTE check, although the first corrupting write and the
  bad PTE value are still absent from the USB capture. 0203 did not fix boot.
- Correction to the earlier agent checkpoint: **0191 restores** the strict
  compressed-PTE panic by removing the ANGELICA softening. The actual 0203
  build tree agrees with 0191; the asserted patch/build-tree mismatch was a
  misreading of the patch's deleted lines. Do not suppress this check.
- `tools/qemu-angelica.py` now understands the payload's actual eight-byte
  `ANGELICA` magic and the current framebuffer at `0x5e605000`. `--virt`
  adapts the payload ADT's GIC addresses, timebase and CPU count to QEMU virt;
  `--cmdline` changes guest boot arguments only. With `--kernel`, it captures
  the 4-MiB kernel console ring as `kernel-log.txt` as well as FB/registers.
- Observed baseline: QEMU Cortex-A53, one CPU, 0203, `--virt`, no MSDC model
  passes VM/pmap and BSD initialization. The original short capture stopped
  in `cpu_idle` while waiting for RTC; it was not a pmap hang. A 120-second
  run reaches `rd=msdcroot0` and panics because the absent MSDC registers read
  `0xffffffff` (`err=60 stage=dma-stop-timeout`). See
  `logs/qemu-0203-virt-a53-120s-r2/kernel-log.txt:450-468`.
- Added `--pmap-selftest`: redirects exactly one guest `bsd_init` BL from
  `IOKitInitializeTime` to the already compiled-in `pmap_test`. The input
  payload/kernel remain untouched, and `guest-patches.json` records the
  changed instruction. This intentionally skips calendar setup/RTC waiting
  and is **not** an unmodified userland boot. Observed result in
  `logs/qemu-0203-virt-pmap-selftest/kernel-log.txt:314-373`: the native pmap
  read/write/protect/ref-mod/disconnect/teardown test completes successfully,
  with no KTEST failures. The later panic is again missing MSDC, not pmap.
- User explicitly requested actual eMMC emulation. Implementing the MSDC0
  controller in `tools/qemu/mt6765-msdc.c`, using QEMU's native **emmc card**
  for card state/commands/media. Supports the polled PIO/basic-DMA register
  paths exercised by the existing Angelica driver; descriptor DMA, IRQ
  delivery, tuning and cycle-accurate timing are not implemented. The device
  maps at `0x11230000` without guest driver hooks. `tools/qemu/test-msdc.py`
  supplies MMIO/DMA qtests, `build.sh` and `angelica.mak` a minimal build.
- Separate upstream source: `tmp/opencode/qemu-local/qemu-11.1.3/`, build
  directory `build-angelica/`. The local build of `qemu-system-aarch64` and
  `qemu-img` succeeded. The final board integration instantiates MSDC0 as a
  native sysbus device and exposes the `angelica-msdc` SD bus. Native emmc
  attaches to that bus; an earlier CLI/QOM bus-path attempt failed before
  any guest ran and was replaced by explicit board wiring.
- `logs/qemu-msdc-qtest-r3/result.json`: **11/11 checks passed**: clock/reset,
  native eMMC card initialization, SWITCH/ready, byte-counted PIO/FIFO/W1C,
  single/multi-block DMA, high DMA address above 4 GiB, invalid length,
  STOP cancellation, snapshot-only writes, rejected descriptor DMA. The
  controller has been exercised against the native emmc model; this is not
  yet proof that XNU userland boots or that the hardware corruption is fixed.
- `tools/qemu/mkemmc.py` created
  `tmp/opencode/qemu-local/ios16-20H392-emmc-gpt.img` from the complete local
  `xnul/out/ios16-root-20H392-nojournal-v2.img` (16 GiB). It opens the source
  read-only and refuses an existing output. New disk: 17,181,966,336 bytes,
  GPT `userdata` LBA 2048..33556479. Primary/backup GPT header and entry CRCs
  and the HFSX header at the partition offset have been verified. A complete
  `cmp --ignore-initial=0:1048576 --bytes=17179869184 SOURCE DISK` **passed**;
  all 16 GiB of the copied root match the source byte-for-byte. `--emmc`
  always uses QEMU `snapshot=on` for guest writes.
- Normal 0203 one-CPU DMA boot (without `--pmap-selftest` or any guest code
  patch), 180 seconds: **HFS mounted, launchd ran, early boot completed,
  SpringBoard exec observed, no panic observed**. Exact console evidence in
  `logs/qemu-0203-virt-emmc-dma/kernel-log.txt`: HFS line 495, launchd exec
  success 552, early boot complete 13987, SpringBoard exec (PID 25) 14673.
  USB/touch/buttons are disabled; pmap/MSDC code is unchanged. This is a
  one-CPU QEMU result, not a reproduction or fix of the eight-CPU phone panic.
  `result.json` originally said `incomplete_decode` due to framebuffer glyphs;
  the complete 1,259,166-byte kernel ring did not wrap and is readable.
  `boot-analysis.json` records the separate console/screen observations.
- The first 600-second repeat (`logs/qemu-0203-virt-emmc-dma-600s/`) lost its
  final capture: the attached viewer held QEMU's sole QMP client connection,
  so the runner timed out waiting for a greeting and killed the guest. There
  is no final console dump/result for that run; do not count it as a panic-free
  ten-minute boot. The viewer now opens/closes QMP for each frame. Regression
  `logs/qemu-0203-virt-emmc-dma-600s-r2/viewer-qmp-regression.json` confirms eight
  frame captures interleaved with eight successful independent control clients.
  Runner capture errors now write `status: capture_failed`; the injected timeout
  test in `logs/qemu-capture-failure-selftest/` passed and reaped the guest.
- A fresh 600-second repeat is running in
  `logs/qemu-0203-virt-emmc-dma-600s-r2/`; wait for its completion notification.
- User additionally requested a live Redmi 9C screen window on this PC.
  Wayland/Xwayland is available (`DISPLAY=:1`, monitor 1920x1080). Added
  `tools/qemu/mt6765-fb.c` for actual guest RAM scanout (720x1600 BGRA) and
  `--display gtk` in the runner. No DSI/GPU/input emulation or guest code
  patches. `build.sh` enables GTK/pixman; both rebuilds passed. First configure
  failed because GTK requires explicit pixman with `--without-default-features`;
  corrected to enable both. `test-fb.py` passes all four native display checks:
  RGB colors/alpha, dimensions, padded stride/last pixel, unchanged guest RAM.
  Final tests: `logs/qemu-fb-qtest-smp/` 4/4 and `logs/qemu-msdc-qtest-smp/` 11/11.
- A real native GTK window was opened, resized to 420x950, and all 720x1600
  pixels from QEMU screendump were compared to the paused guest framebuffer:
  **every pixel matches** (`logs/qemu-0203-virt-emmc-screen/display-verification.json`,
  `live-screen.png`). Guest was resumed. That visible run later exited with
  QEMU code 0 before its 1800-second limit; no final console capture survived.
  This exit is not evidence of a kernel panic or successful GUI startup.
  Optional `tools/qemu/view-fb.py OUTDIR/mon.sock` can show an existing headless
  run at 4 Hz; it releases QMP after every frame and preserves the last image
  when QEMU disconnects. Closing the viewer does not stop its guest.
- Added `--smp {1,2,4}` and matching ADT CPU/timer adaptation. The local QEMU
  board uses native PSCI-over-SMC for the existing guest driver (no guest code
  patches). First-cluster affinity is preserved; eight CPUs are not supported
  yet. A 300-second four-CPU native GTK run is active in
  `logs/qemu-0203-virt-emmc-4cpu-screen/`. `checkpoint-early/kernel-log.txt`
  confirms all four CPUs initialized and passed SGI1, with CPU_ON rc=0 and no
  observed panic at that early checkpoint. HFS/userland had not started then.
- Next: analyze the two longer boot results, fixing actual emulation mismatches
  before treating any guest failure as a hardware reproduction.
  Preserve original roots and all phone partitions. No phone flashing or
  push has been performed during this QEMU work.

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
