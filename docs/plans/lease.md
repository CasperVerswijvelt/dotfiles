# Plan: one `lease` tool for Android, iOS Simulator and OrbStack

Branch: `docs/close-stop-sim-orb` (PR #22, held until this plan closes). Sonority PR #420 depends on it.
Dotfiles has no Workflow contract: `~/.claude/CLAUDE.md` and `my-feature-flow` apply. Tests run directly
(`python3 -m unittest discover -s claude/tools -p 'test_*.py'`, about 20 s); no other gate. Tasks run in order (they share
`claude/tools/lease`); each commits on this branch and pushes.

## Goal

One machine-wide tool, `claude/tools/lease`, that starts heavy local tools when work needs them and stops
them when the last user is done, so idle simulators and VMs stop holding memory (seen: iOS Simulator
~14 GB idle for 2 days; the `flt` OrbStack machine is the big one, OrbStack itself is about 64 MB idle).

## Scope

In:
- `lease <resource> acquire|release|status|run` with resources `android`, `ios`, `orb`.
- Two kinds: **exclusive** (android, ios: one owner per device, slots) and **shared** (orb: many holders,
  stop after the last).
- `emulator-lease` and `orb-lease` become thin shims, so gym-app's justfile, Sonority's pr-screenshots
  skill and Sonority PR #420 keep working unchanged.
- `my-feature-flow` rule lines updated to name `lease`.
Out:
- Changing callers in other repos (shims cover them). Follow-up: Sonority pr-screenshots uses the shared
  owner word `pr-screenshots`.
- Quitting Simulator.app, any GUI, launchd job or background reaper.

## Decisions (Casper, 2026-12-21)

1. PR #22 and Sonority #420 are held until the unified tool is done; it lands on PR #22.
2. Android and iOS share one device budget: at most `MAX` phone devices at once of any kind (2 when
   RAM >= 32 GB, else 1, from `resources.py`; `LEASE_MAX`, and `EMULATOR_LEASE_MAX` still honoured).
   OrbStack is outside the budget.
3. iOS device: one default (`iPhone 18 Pro`, env `LEASE_IOS_DEVICE`), overridable with `--device`.
4. iOS state is kept between owners; `acquire --wipe` erases the device first.
5. The lease may adopt a device or OrbStack the user started by hand and stops it when its last user is
   done. Replaces PR #22's "never stop an OrbStack the lease did not start". Applies to all three.
6. When all slots are busy: FIFO queue, wait, then exit 75 ("busy, run again"). OrbStack never queues.
7. Both usage forms stay: `run <name> -- cmd` for scripts, acquire/release with a unique owner for agents.
8. `lease orb` leases an OrbStack machine, not the OrbStack engine. Measured: OrbStack itself is about 64 MB
   idle; the memory is in the `flt` Linux machine. (The earlier 9 GB "VM" was a Tart CI runner, not OrbStack;
   out of scope.)

## Defaults (from plan review; decide-yourself rules)

- **Queue place:** a ticket is dropped when the command exits (today's behaviour); a waiter does not keep
  its place between calls.
- **Time budget:** one deadline per command, `LEASE_WAIT` default 60 s, covering lock, queue and boot
  together (`EMULATOR_LEASE_WAIT`, `ORB_LEASE_WAIT` still honoured, so gym-app `perf` can ask for more;
  note this in the PR body). The boot gets the time left, capped near 100 s, so the worst case stays under
  about 170 s. Out of time mid-boot: leave the device booting, exit 75; the next acquire adopts it. Every
  external call (`adb`, `simctl`, `orb`) has its own time limit.
- **Staleness:** as orb-lease at a6621ea for all resources: pid holders stale when the pid is dead or
  after 24 h, pidless after 1 h. Lock wait limited for all.
- **State dirs:** `~/.cache/lease/phone/` holds the shared `state.lock`, `queue/` and counter for android
  and ios; `~/.cache/lease/<resource>/` holds lease files and logs; orb keeps its own lock. The first
  command per resource takes the old dir's lock (`~/.cache/emulator-lease`, `~/.cache/orb-lease`), moves
  live leases or holders (with pids) into the new dir and removes the old files. One test per resource.
- **Slots:** numbered per resource; the budget counts live leases across android and ios. Android slot 0
  stays on port 5554. Lease files above MAX are still scanned so lowering MAX orphans nothing.
- **Shims:** `exec` `lease` from the shim's own resolved directory (not PATH), so pids seen by `run` and
  the signal tests are the `lease` process.
- **Output kept word for word:** android status (`slot N: free` / `a, emulator-5554, 12s`), stderr texts
  the tests and gym-app match ("emulator busy, run again", "holds no lease", "lease of a kept",
  "console port 5554", "emulator binary not found"; prefix may become `lease android:`). Orb status keeps
  `started by lease: yes/no`, now meaning "lease will stop it". `lease status` without a resource: exit 2.
- **stdout of acquire:** android the serial, ios the UDID, orb nothing.
- **`run` on exclusive resources:** the child gets `ANDROID_SERIAL` (android) or `LEASE_UDID` and
  `SIMULATOR_UDID` (ios); the id goes to stderr only.
- **Same owner, different `--device`:** keep the held device, warn; release first to switch.
- **iOS device resolution:** exact name among available devices, newest runtime; a UDID is accepted;
  the lease stores the UDID; no match exits 2.
- **iOS slot N > 0:** a device created on first need with `simctl create "<device> (lease N)"
  <devicetype> <runtime>` from the source's type and runtime, kept for reuse (no clone of a booted source).
- **iOS adoption:** only the slot's own UDID. Other booted simulators are not counted or stopped. The
  header says a simulator booted in Xcode for that same device is adopted and shut down on release.
- **`--wipe`:** on a booted or adopted device: shut down, erase, boot. On the same owner's repeat acquire:
  ignored with a stderr note. Erase failing: exit 1, no lease written.
- **iOS release:** `simctl shutdown`, then read the state; not `Shutdown` within the stop wait: exit 1,
  lease kept. `xcrun` missing: exit 1 with a message.

## Tasks

### T1a. Core and android port (Model: opus) [done]
Goal: `claude/tools/lease` with the resource registry, exclusive and shared kinds, `run`, android ported;
`emulator-lease` becomes a shim.
Files: `claude/tools/lease` (new), `claude/tools/leaselib.py`, `claude/tools/emulator-lease`,
`claude/tools/test_emulator_lease.py` → moved into `claude/tools/test_lease.py`.
Interface: a resource defines `kind`, `is_up(slot)`, `start(slot, opts)`, `stop(slot)`, `slot_id(slot)`.
Tests:
- The emulator tests move into `test_lease.py`, loading `lease` as a module with the same fakes under new
  names. Edits forced by decisions 5, 6 or the staleness and time defaults are named in the commit
  (e.g. `test_max_age_lease_is_reclaimed`).
- `test_emulator_shim_interface`: subprocess through the shim: argv, serial on stdout, exit 75 text.
- `test_run_exclusive_releases_on_exit`: android `run` acquires, sets `ANDROID_SERIAL`, releases, stops.
- `test_adopts_running_device`: an emulator up on the slot port with no lease is adopted (`boots == []`)
  and stopped on release.
Acceptance: green; gym-app's `emulator-lease` calls see the same output.

### T1b. Shared phone budget, time budget, migration [done]
Goal: the phone dir with one lock and queue for android and ios; per-command deadline; staleness defaults;
migration from the old dirs.
Files: `claude/tools/lease`, `claude/tools/resources.py`, `claude/tools/test_lease.py`.
Tests:
- `test_budget_shared_across_resources`: MAX=1, android held, a second phone acquire (fake resource)
  queues and exits 75 at the deadline.
- `test_deadline_covers_lock_queue_and_boot`: a slow fake boot exits 75 within the deadline and the next
  acquire adopts the booting device.
- `test_migrates_old_emulator_lease_dir` and `test_migrates_old_orb_lease_dir`: a live lease or holder in
  the old dir is honoured, not adopted by a second owner.
Acceptance: green.

### T2. OrbStack onto the core [done]
Goal: orb as the shared resource; `orb-lease` becomes a shim; adoption per decision 5.
Files: `claude/tools/lease`, `claude/tools/orb-lease`, `claude/tools/test_orb_lease.py`.
Tests: the orb tests run through the shim (subprocess, fake `orb`); the "never stop one we did not start"
tests become `test_adopts_running_orbstack_and_stops_after_last`; failed start, failed stop and signal
tests kept.
Acceptance: green; Sonority's `orb-lease run <name> -- cmd` argv and exit codes unchanged.

### T3. iOS Simulator [done]
Goal: `lease ios` as an exclusive resource on the shared budget, per the iOS defaults above.
Files: `claude/tools/lease`, new `claude/tools/test_lease_ios.py` with a fake `xcrun`.
Tests:
- `test_ios_boot_and_shutdown`: acquire prints the UDID and boots; release shuts down and verifies.
- `test_ios_name_resolves_exact_newest_runtime`: `iPhone 18 Pro` under two runtimes picks the newest,
  never `iPhone 18 Pro Max`.
- `test_ios_second_slot_creates_device`.
- `test_ios_wipe_erases_while_shut_down` and `test_ios_wipe_ignored_on_heartbeat`.
- `test_ios_adopts_booted_device`.
- `test_ios_unknown_device_exits_2`.
- `test_budget_android_and_ios`: MAX=1, android held, ios exits 75.
Acceptance: green; one real smoke run by an agent (acquire, `simctl list devices booted` shows it,
release, it is shut down), only on a device that was shut down before.

### T4. Docs and rules [done]
Goal: one header in `lease` documenting resources, kinds, usage forms, env and exit codes; shims get a
one-line header; `my-feature-flow` Plan close and Device checks name `lease android|ios|orb` and `run`.
Files: `claude/tools/lease`, `claude/tools/emulator-lease`, `claude/tools/orb-lease`,
`claude/skills/my-feature-flow/SKILL.md`.
Acceptance: no rule text says a tool never stops what it did not start; the plan-close line no longer
says `xcrun simctl shutdown all` (it would stop simulators other agents hold); plain style, no dashes.

### T5. Orb leases a machine [done]
Goal: `lease orb --machine NAME` (default `flt`, env `LEASE_ORB_MACHINE`) leases one OrbStack machine per
decision 8. State dir, holders and lock per machine (`~/.cache/lease/orb/<machine>/`); the old `orb-lease`
holders migrate to the `flt` dir. State read from `orb list -f json`; start with `orb start NAME`, stop with
`orb stop NAME`, never a bare `orb stop`, never the engine. Unknown machine exits 2. A running machine with
no holders is adopted (decision 5). `orb-lease` shim keeps its argv and defaults to `flt`.
Files: `claude/tools/lease`, `claude/tools/orb-lease`, `claude/tools/test_orb_lease.py`,
`claude/skills/my-feature-flow/SKILL.md`.
Tests: fake `orb` with per-machine state; `test_orb_machine_flag_and_env_default`,
`test_orb_stops_only_its_machine`, `test_orb_unknown_machine_exits_2`.
Acceptance: green.

## Close

Real smoke runs of android and orb (ios is in T3), a review of the whole branch per `my-review`, PR #22
body rewritten to the final state (including the 60 s default note for gym-app `perf`), this plan file
deleted in the last commit. Casper merges PR #22, then Sonority #420.

Status: done: review A round 2, android and ios smoke, PR body, follow-up issues #23 and #24.
Left: orb real smoke (skipped, OrbStack was in use), then delete this plan file.
