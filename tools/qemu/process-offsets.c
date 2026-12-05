/*
 * Standalone offset constants for process-snapshot.py; never linked into XNU.
 * Compile to assembly twice using the matching build's saved compiler commands:
 * BSD flags with -DOFFSETS_BSD=1, then OSFMK flags without OFFSETS_BSD.
 * Replace -c with -S, the input source with this file, and the output with a
 * new .s file. Merge _off_* .quad constants from the two assembly outputs into
 * one JSON object. Keep BSD and OSFMK flags separate to avoid type conflicts.
 */
#ifdef OFFSETS_BSD
#include <sys/proc_internal.h>
#include <sys/file_internal.h>
#include <sys/vnode_internal.h>
#else
#include <kern/task.h>
#include <kern/thread.h>
#include <vm/vm_map.h>
#include <vm/pmap.h>
#include <vm/vm_shared_region.h>
#endif

#define O(name, type, member) const unsigned long off_##name = __builtin_offsetof(type, member)
#ifdef OFFSETS_BSD
O(proc_next, struct proc, p_list.le_next);
O(proc_ro, struct proc, p_proc_ro);
O(proc_pid, struct proc, p_pid);
O(proc_name, struct proc, p_name);
O(ro_task, struct proc_ro, pr_task);
O(proc_fd, struct proc, p_fd);
O(fd_ofiles, struct filedesc, fd_ofiles);
O(fd_nfiles, struct filedesc, fd_nfiles);
O(fp_glob, struct fileproc, fp_glob);
O(fg_ops, struct fileglob, fg_ops);
O(fg_data, struct fileglob, fg_data);
O(fileops_type, struct fileops, fo_type);
O(vnode_name, struct vnode, v_name);
O(vnode_parent, struct vnode, v_parent);
O(vnode_type, struct vnode, v_type);
#else
O(task_threads, struct task, threads);
O(task_map, struct task, map);
O(task_shared_region, struct task, shared_region);
O(task_mach_header, struct task, mach_header_vm_address);
O(thread_next, struct thread, task_threads.next);
O(thread_task_threads, struct thread, task_threads);
O(thread_upcb, struct thread, machine.upcb);
O(thread_kpcb, struct thread, machine.kpcb);
O(thread_state, struct thread, state);
O(thread_wait_event, struct thread, wait_event);
O(thread_wait_result, struct thread, wait_result);
O(thread_block_hint, struct thread, block_hint);
O(map_pmap, struct _vm_map, pmap);
O(pmap_ttep, struct pmap, ttep);
O(shared_region_slide, struct vm_shared_region, sr_slide);
O(ss_fp, arm_saved_state_t, ss_64.fp);
O(ss_lr, arm_saved_state_t, ss_64.lr);
O(ss_sp, arm_saved_state_t, ss_64.sp);
O(ss_pc, arm_saved_state_t, ss_64.pc);
#endif
