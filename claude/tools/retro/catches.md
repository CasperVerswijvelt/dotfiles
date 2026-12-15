# Catches

Value guard for retros. The value reviewer appends this retro's catches and escapes. A class
with repeated real catches is marked keep, and is not proposed for cutting without evidence
against it. A removed check that shows up under Escaped is proposed for restoring.

Severity: blocker, major, minor. Only real catches count: a confirmed bug or rule break, not
a style nit. Classes: each review area, plan-close review, live check, goldens, UI pairs,
gate, and any other named check.

## Caught

| date | project | class | what it caught | severity |
|---|---|---|---|---|
| 2026-10-21 | gym-app | correctness review | M3e T1 same-day weigh-ins sorted by random id | major |
| 2026-10-21 | gym-app | correctness review round 2 | M3e T4 account-switch left the old account's pull alive | major |
| 2026-10-21 | gym-app | correctness review | M3e T7b uploaded workout vanished when the pull after PUT failed | major |
| 2026-10-21 | gym-app | plan-close review correctness | M3e close, 5 s upload timeout wrapped the whole pull | major |
| 2026-10-21 | gym-app | correctness review round 2 | M3f T4 dependent mutations applied after retryLater | major |
| 2026-10-21 | gym-app | correctness review | M3g T2 owed full pull after refusal not persisted | major |
| 2026-10-21 | gym-app | correctness review | M3g T3 deleting a refused workout never queued DeleteWorkout | major |
| 2026-10-21 | gym-app | UI and product inside correctness | M3e T7a failed first pull left screens blank | major |
| 2026-10-21 | gym-app | UI and product inside all-areas | M3g T5 "Update the app to sync" hidden when outbox empty, found reading the pair | major |
| 2026-10-21 | gym-app | UI and product | M3g T7 demo server refused the first weigh-in of the day, unasked behaviour | major |
| 2026-10-21 | gym-app | architecture review | M3e close DTO-to-row write existed 3 times | major |
| 2026-10-21 | gym-app | architecture review | M3e T6 writeDtos in app not store | major |
| 2026-10-21 | gym-app | plan-close architecture | M3f close ReviewWorkout minted random ids so replays diverged | major |
| 2026-10-21 | gym-app | tests-gap check | 7 rubric majors for missing tests (M3e T4, T6; M3f T4 per-user isolation; M3g T1, T4, T5, T7) | major |
| 2026-10-21 | gym-app | docs review | M3 answers commit exposed a held item on STATUS and roadmap | major |
| 2026-10-21 | gym-app | gate | M3b spike broke the Space spacing rule | minor |
| 2026-10-21 | gym-app | goldens (check-all) | M3a slot_sheet re-render | minor |
| 2026-10-21 | gym-app | mockup (Casper) | Sync log moved into Data as "Server sync log" (product) | major |
| 2026-10-21 | gym-app | summary | about 150 minors, mostly stale plan text and test nits | minor |
| 2026-10-21 | gym-app | correctness review | M3j T1 adopt skipped parent and reference checks | blocker |
| 2026-10-21 | gym-app | correctness review | M3j T2 adopt gave 500 on a malformed row, now 400 | major |
| 2026-10-21 | gym-app | correctness review | M3j T3 connect did not log out on a failed connect, no re-entry guard, phone-only check not exact | major |
| 2026-10-21 | gym-app | plan-close review correctness | M3j close: adopt refused local- photo names, phone photos lost on connect | blocker |
| 2026-10-21 | gym-app | correctness review | M3i T3 photo edits did not share the outbox queue rule after sign-out | major |
| 2026-10-21 | gym-app | correctness review | M3i T2 a linked account with a lost token could not sign in | major |
| 2026-10-22 | gym-app | plan-close review correctness | M3h close: History detail page read every workout | major |
| 2026-10-22 | gym-app | correctness review | M3h T4a History lost its order with old queued edits and hid a failed older read | major |
| 2026-10-22 | gym-app | correctness review round 3 | M4b T3 reopening the weight sheet in lb and tapping Done rewrote stored kg (1.25 became 1.27) | major |
| 2026-10-21 | gym-app | goldens (check-all) | M3i close: catalog harness rendered the unlinked UI | minor |
| 2026-10-22 | gym-app | goldens (check-all) | M3h close: catalog workout page needed its entry provider overridden | minor |
| 2026-10-22 | gym-app | correctness review (all areas) | M4b T5 hero weight stepper showed a hard-coded "kg" beside an lb value | major |
| 2026-10-22 | gym-app | plan-close review correctness | M4b close slot sheet chips converted the shown lb value twice (45 lb read 99.2) | blocker |
| 2026-10-22 | gym-app | correctness review | M4c T3 trained-day Semantics dropped the tap action, TalkBack could not open a day | major |
| 2026-10-22 | gym-app | plan-close review correctness | M4d close recovery read the clock once, Stats kept "Fatigued" after 48 h | major |
| 2026-10-22 | gym-app | correctness review (UI inside) | M4e T4 nothing-logged page was blank with a nameless row; exercise row blanked on pick | major |
| 2026-10-22 | gym-app | plan-close review correctness | M4e close right-only per-side set read "9/9" and drew two lines | major |
| 2026-10-22 | gym-app | correctness review | M5b T2 updated-routine row summary was not the changed count (decision) | major |
| 2026-10-22 | gym-app | correctness review | M5b T3 failed Undo mark left the row stuck "changed since"; workout note reused as title | major |
| 2026-10-22 | gym-app | correctness review | M5b T5 propose_routine tool text still said "saved" next to Apply (ticket requirement) | major |
| 2026-10-22 | gym-app | correctness and architecture review | M5b T7 importer titles over 80 chars refused the whole session; start sheet ignored the title | major |
| 2026-10-22 | gym-app | plan-close review correctness | M5b close Apply after Undo of a new routine was refused, blocking Apply all | major |
| 2026-10-22 | gym-app | correctness review round 2 | M5b close fix overwrote a live routine edited on another device | major |
| 2026-10-22 | gym-app | plan-close review correctness | M4g close neglected sort duplicated in the widget; Stats progress row read the head twice | major |
| 2026-10-22 | gym-app | UI and product inside correctness | M4d T4 recovery subtitle "last 7 days" did not match the 48 h logic | minor |
| 2026-10-22 | gym-app | live coach check | M5a lb replies echoed "(6 kg)"; fixed in the prompt (tests fake the model) | major |
| 2026-10-22 | gym-app | live coach check | M5b close live-coach seed lacked the new title after schema 27 | minor |
| 2026-10-22 | gym-app | mockup / milestone shots (Casper) | M4 milestone notes: Home placeholder removed and freestyle card, muscle rows too spaced, all workouts listed (became M4g) | major |
| 2026-10-22 | gym-app | mockup (Casper) | M5c suggestion rows need own leading icons; M5d plus icon and sheet; M6 undo placeholder, non-destructive alignment | major |
| 2026-10-22 | gym-app | goldens (check-all) | M4f close stale stats_recovery golden re-rendered | minor |
| 2026-10-22 | gym-app | summary | about 90 minors in per-task and close reviews, mostly plan ticks, stale comments, test gaps | minor |
| 2026-10-23 | gym-app | audit auditors (correctness) | audit C1: a phone pulling a routine that dropped an exercise deleted elsewhere failed every pull for good (FK order), A1 | major |
| 2026-10-23 | gym-app | audit auditors (correctness, state) | audit C3/C4/S5: after a long offline spell edits were refused one per cycle, a 5xx dropped queued photos, A2 | major |
| 2026-10-23 | gym-app | audit auditors (state, security, quality) | S2 stuck busy coach slot (A14), Q1 unbounded sign-in challenge map on a public host (A9), adopt library-id clash gave 500 (A3), restore mid-push (A3) | minor |
| 2026-10-23 | gym-app | audit verifiers | 3 of 20 verified claims rejected (C2, X1, P3); also confirmed C1, C3, P1 as real | minor |
| 2026-10-23 | gym-app | audit tests and CI auditor | CLAUDE.md claimed repo rules (radii, const new, no disabled lints) the test did not enforce; hooks check read local git config (A7) | minor |
| 2026-10-23 | gym-app | audit architecture auditor | arch-A1 to A3 notes were used by the M6 plan (photo queue with a kind, no eviction, backup, sweep folder) | minor |
| 2026-10-23 | gym-app | audit product-fit and undo auditor + its verifiers | P1 to P9 became A12 and A13 (about $7.3, 65 agent-min), removed the next morning by Coach Undo in place (948 lines gone): NIL value | nil |
| 2026-10-23 | gym-app | correctness review | A2 in-memory retry lost on restart (B round 1) | major |
| 2026-10-23 | gym-app | correctness review (UI inside) | A4 48 dp rest-close hit box moved the card content (B round 1) | major |
| 2026-10-23 | gym-app | correctness review | M5d T5 pending item type read stale, photo numbering per message not per conversation, sheet closed mid-correction written to (B round 1) | major |
| 2026-10-23 | gym-app | correctness review | M6 T1 connect summary ignored progress photos, fit values unbounded (2 rounds); M6 T5 single-photo Undo (B round 1) | major |
| 2026-10-23 | gym-app | correctness review (round 1 and round 2) | M6 T7b scrub row flickered on crossing a dot; round 2 found the fix froze the rows after a failed weight read | major |
| 2026-10-23 | gym-app | correctness review (rounds 1 to 3) | M6 T3 GPS removal failed open on a truncated JPEG; rebuilt from an allowlist, fail closed | major |
| 2026-10-23 | gym-app | plan-close review correctness and architecture | M5c close: exercise Undo after a failed marker, archived routine blocking Undo (code removed 2026-10-23); M6 close: duplicated photo route helper, plan text vs code | major |
| 2026-10-23 | gym-app | gate | repo_rules_test failed every land once core.hooksPath became absolute (M5c); A7 fixed the test | minor |
| 2026-10-23 | gym-app | mockup (Casper) | M6 T7b first mockup stacked two segmented controls; one app bar toggle instead (decision 176) | major |
| 2026-10-23 | gym-app | simplification review (5 lenses + judge) | 5 of 5 proposals approved by Casper; about 10.8k net lines out (REST routes, 20 walks, overwrite notices, Settings invites, Docker image stage) for $6.4 plus $17.2 to execute | major |
| 2026-10-23 | gym-app | summary | most per-task reviews (about 30 of 40) gave A or A- with minors only; no live-check or golden catch in this window | minor |
| 2026-10-24 | gym-app | correctness review (round 3) | picker-sheet T1: showAppSheet disposed its controller on a finger-down drag to 0, release left a stuck sheet with the barrier up | blocker |
| 2026-10-24 | gym-app | correctness review | picker-sheet T1 round 1: sheet header did not use the shared blur (one concept, one look) | major |
| 2026-10-24 | gym-app | correctness review (2 rounds) | audit-p2b: photo lost on retry; round 2 refusal branch untested | major |
| 2026-10-24 | gym-app | correctness review | audit-p5 T2: workout when-title still MMMEd, bypassing formatDate | major |
| 2026-10-24 | gym-app | correctness review round 2 | audit-p12 T1 doc comment wrong, T3 goal-weight sheet | major |
| 2026-10-24 | gym-app | correctness and architecture review | arch-audit T9a row-write rule missed update/delete; T10 start=1 retry while signed out; T2 theme wording | major |
| 2026-10-24 | gym-app | correctness review (2 fix waves) | arch-audit T6: duplicate page key crash in Save as routine (pre-existing), round 2 found it again via the sub-route | major |
| 2026-10-24 | gym-app | correctness review | coach-tokens T2 stub dropped pending proposal ids; thinking-experiment usage.log grep fatal in the EXIT trap | major |
| 2026-10-24 | gym-app | plan review | invites-cli: dead ApiErrorCode.forbidden | major |
| 2026-10-24 | gym-app | mockup / APK verdicts (Casper) | picker see-through header; weighted pull-up showed only the rep counter (became the added-weight decision); P12 T5 side figure and align guide ugly | major |
| 2026-10-24 | gym-app | audit verifiers | 31 verifiers for about $3.5 confirmed the audit's real majors | minor |
| 2026-10-24 | gym-app | summary | about 30 of the other per-task reviews gave A or A- with minors only; no live-check or golden catch in this window | minor |
| 2026-10-24 | gym-app | all-areas review | home-redesign T2: rest-day calendar cells had no fill (B round 1, A round 2) | major |
| 2026-10-24 | gym-app | all-areas review | audit-lane A5 sign-out spinner swap (B round 1, A round 2) | major |
| 2026-10-24 | gym-app | all-areas review | logging-and-picker T2: second route for one routine page, Delete from it, fix waves 1 and 2 | major |
| 2026-10-24 | gym-app | all-areas review | quick-sheet T1: perf_test tapped a removed control (not in the gate) | minor |
| 2026-10-24 | gym-app | plan preflight | history-tab: a new chat's first send `go('/coach/<id>')` drops Home from the stack; pinned by a test, fixed with replace before T2 | major |
| 2026-10-24 | gym-app | audit 2026-10-24 (15 auditors, 22 verifiers, planner) | 121 reported, 2 real majors (COR-1 restore on a phone that synced ignored the epoch, STA-1 a proxy 403 refused the sync), 62 kept in PRs, mostly copy, widget and test-rule minors; about $30 audit plus about $17 execution in the window | major |
| 2026-10-24 | gym-app | plan-close review | home-redesign, schedule-polish, picker-sheet closes: A or A-, only plan text and minors | nil |
| 2026-10-24 | gym-app | all-areas review | schedule-polish T1 to T4: 48 dp tap target, semantics label, Reveal leak guard | minor |
| 2026-10-24 | gym-app | tidy review | dead audit link, missing walk-base worktree reported as pruned | minor |
| 2026-10-24 | gym-app | mockup / phone verdicts (Casper) | schedule layout (Edit schedule row back, 16 dp align) and calendar cells (day number on every cell) changed after he saw the built UI; "Motion feels good" on cycle rows | major |
| 2026-11-05 | Sonority | correctness review | #192 round 1: Trueplay badges lost after an op that wrote nothing; detail row showed "Not tuned" after an aborted op | major |
| 2026-11-05 | Sonority | review (all areas) | #193 rescan path lacked a test; #199, #201, #203 minors only (direct, PR bodies) | minor |
| 2026-11-05 | Sonority | summary | #202, #204, #205, #206, #198 reviewed A or A- with no majors; capture agents ($69, $61 of it one mockup agent) caught nothing in the PR bodies | nil |
| 2026-11-05 | gym-app | summary (inferred from commit subjects, not transcripts) | about 12 "review minors/wave" commits on main since 10-24; no majors verified in this retro | minor |
| 2026-11-08 | gym-app | correctness review | session-dates T2/T3: a session date on a rest slot was ignored (schedule_plan.dart:134); pick mode not tied to the schedule still being a Cycle (schedule_view.dart:94) | major |
| 2026-11-08 | casper-ui | correctness review | sheet back caret wiped on a step swap (SheetBackRegistrar disposed after the new body mounted), found in fix round 2 | major |
| 2026-11-08 | casper-ui | correctness review | AppRow below slot popped 12 dp on the first frame of an expanding slot (row-bottom-space, round 1 B) | major |
| 2026-11-08 | Sonority | UI and product / correctness | #213 failed scan on the no-system page showed no error; Diagnostics footer overflowed at large text, then still scrolled behind the navbar (round 2) | major |
| 2026-11-08 | Sonority | review of trim (round 1) | #213 trim deleted the only test pinning the menu anchor on the button; restored in fb2e2c18 | major |
| 2026-11-08 | gym-app + Sonority + casper-ui | review (docs and rules) | about 8 majors were docs contradicting code or decisions (decisions.md:69 headings, GUIDE rows line, RowVariant doc, Settings headings), 1 raw Sync log icon row, 1 missed subtitle adoption; no bug | minor |
| 2026-11-08 | gym-app + Sonority + casper-ui | review verify / round 2 | 44 verifier agents (about $5): every round-1 B went to A or A-; no verifier refuted a finding | minor |
| 2026-11-08 | gym-app + Sonority | per-consumer bump reviews | 15 reviews of casper_ui version bumps ($1.8): {findings: []} or minors on the bump diff, nothing real | nil |
| 2026-11-08 | gym-app + Sonority | gate / tests | about 25 failing full runs in the window were all test updates after a deliberate UI change or TDD red; no failure was a real bug | nil |
| 2026-11-08 | gym-app + Sonority + casper-ui | summary | 66 review reports with a grade: 0 blockers, 10 B round 1 (1 to 3 majors each), 27 A with zero majors | minor |
| 2026-12-08 | Sonority | correctness and security review | PR 286 `_clean` threw RangeError on the public unauthenticated hello (found by 2 reviewers), 8 MiB frames and unbounded speakers on the relay (judge major), ws payload cap bounds nothing, log coalescing mixed speakers | blocker |
| 2026-12-08 | Sonority | all-areas review | fitter optimisation (#263) was 6x faster but up to 7.4 dB off between fit points, found by measuring 209 curves; round 2 found a new major in the fix | blocker |
| 2026-12-08 | Sonority | all-areas review | Sub delay hide: an unread Sub still showed Delay, the ticket's problem reachable (unread-Sub state untested) | major |
| 2026-12-08 | Sonority | all-areas review | EQ page: Apply stayed enabled after a partial apply (2 majors); #269 re-read picked an offline speaker, about 100 s stall | major |
| 2026-12-08 | Sonority | plan-close review (whole branch) and judge | pair-HT shortcut sheets confirmable while a tuning read was pending, clearing a tuning with no warning; judge overruled a REFUTED verifier | major |
| 2026-12-08 | Sonority | round-2 verifier | casper_ui roll-start fade: leaving glyph popped (new major in fixed code); umik-bridge Recorder lock race | major |
| 2026-12-08 | Sonority | plan review (16 plans) | every plan had wrong facts or blocking gaps (sealed class across files, ProgramArguments index shift, outbox PutSettings); none left for the implementer | major |
| 2026-12-08 | Sonority | live check (hardware) | PR 258 retests: stale definition not removed (zone currently active), swap plus add needed a re-issue; fixed and re-verified live | major |
| 2026-12-08 | Sonority | TalkBack pass (T4) | EQ sliders read in thumb-height order, axis labels extra stop, unlabelled controls, 5+ bugs fixed in T5a/T5b | major |
| 2026-12-08 | Sonority | audit pre-build and final (46 agents, $35.6) | 0 majors; real fixes: cert pinned to dialled IP, rename wiped an apply token, one busy guard for all bond ops | minor |
| 2026-12-08 | Sonority | review of merges of main (15) and casper_ui bumps (3) | all A, no findings, about $7.4 | nil |
| 2026-12-08 | Sonority | round-2 verifier on minors-only fixes | 9 verifiers, $1.3, nothing found | nil |
| 2026-12-08 | dev-workspace | correctness review | T9 Z2M sensor stayed available with the bridge down, so one alert named all 46 devices | major |
| 2026-12-08 | gym-app | plan review | profile plan: old queued PutSettings would throw FormatException on upgrade, 3 majors | major |
| 2026-12-15 | Sonority | audit before build (remote-support, 6 auditors, 11 verifiers, planner, about $6.5) | 12 verified findings, 14 fixes: relay frame DoS, terminal injection via speaker XML, ungated lr_audiotest stop, log spoof; 1 claim refuted | major |
| 2026-12-15 | Sonority | all-areas review, judge | PR 286 C round 1: case-duplicate headers split log from request, code sent from the same phone ended the session; docs contradicted code twice | major |
| 2026-12-15 | Sonority | round-2 verifier | PR 286: Android share target ends a waiting session; TCP reset (1002) ended a held session | major |
| 2026-12-15 | Sonority | correctness review | tart-runner: timeout-minutes does not cover queue time, so docs promised a failure that never comes; duplicated workflow jobs | major |
| 2026-12-15 | Sonority | correctness and architecture review | website: compatJson `<` escape was a no-op, test vacuous (2 reviewers); dual-Sub presets 2 majors; Sub numbering missed take cards | major |
| 2026-12-15 | Sonority | plan review (website) | 33 items, task-order collisions, .gitignore against tracked files | major |
| 2026-12-15 | couch-link | plan review (v1, latency) | session-switch replay hijack, nonce direction, key-up packet missing | major |
| 2026-12-15 | couch-link | all-areas review | auto-clip Ctrl+C trap in a subshell (reproduced); stale decision 15; dead prev_px | major |
| 2026-12-15 | couch-link | live hardware runs | Wi-Fi sleep latency spikes (keep-alive 5 ms), Mouse Keys cursor, SendInput stalls | major |
| 2026-12-15 | dev-workspace | plan and correctness review | rc: empty selection widens to work projects; cmd_carry left truncated copies; HA T12a queued runs used frozen variables | major |
| 2026-12-15 | sonority-tools | plan review, closing judgement | finance double-count at deploy; add_receipt race; `²²²²` gave 500; Play net shown gross | major |
| 2026-12-15 | Sonority, couch-link, sonority-tools | summary | per-change reviews of docs, copy and config: 8 at $1.7, no finding; 12 round-2 verifiers after minors-only fixes: nothing; pair shots: nothing; main-merge review: 1, nothing | nil |

## Escaped

Bugs found later (by Casper, a later plan, the live app) that an existing or removed check
would have caught.

| date found | project | bug | found by | check that would have caught it | check state (existing / removed) |
|---|---|---|---|---|---|
| 2026-10-22 | gym-app | M3j demo snapshot test dated its weigh-in local tomorrow; the server refuses it between 00:00 and 02:00 Brussels | a landing run (flake) | a test that pins the clock | existing (no check caught it) |
| 2026-10-22 | gym-app | M3h perf test counted the 2 s watchPerformance flush as History load (read 2.1 s, real ~100 ms) | the implementer in T4d | a review of the measurement start point | existing (no check caught it) |
| 2026-10-22 | gym-app | settings golden stale from M4b T1 (08:51) to M4b T6 (11:12): weight-unit row added, no re-render; reviewers and a scout spent time on it | a reviewer and a scout at M4c/M4e | goldens in landing (just land runs only just check) | removed (goldens run at plan close only) |
| 2026-10-22 | gym-app | stats_recovery golden stale after 1f829c96 caption change, failed task gates until M4f close | a reviewer (M4e T4) and a scout | goldens in landing | removed (goldens run at plan close only) |
| 2026-10-22 | gym-app | M4g T2 muscle rows: plan said "normal 56 row", implementer only cut a gap, rows looked unchanged; the 36 px dense row took two more commits | Casper on the status page pair | a reviewer reading the after shot against the milestone note | existing (T2 all-areas review gave 3 minors) |
| 2026-10-22 | gym-app | Muscle list top and bottom padding off after the dense rows (DenseRows) | Casper | a reviewer reading the after shot | existing (no check caught it) |
| 2026-10-22 | gym-app | M4e exercise progress: Last 5 rows not tappable, row label said exercise type instead of what the chart plots | Casper on the preview | the M4e mockup check | existing (mockup approved it) |
| 2026-10-22 | gym-app | Exercise photo PUT carried no sync epoch, so a queued photo could upload after a backup restore | main reading sync code, fixed in task/photo-epoch (finder not in transcripts, unverified) | an M3 sync correctness review | existing (no check caught it) |
| 2026-10-23 | gym-app | M5d T5 built one profile row with unsure items as extra rows, not the per-item rows of Casper's approved mockup (progress.md ruling; he said work independently, re-shoot skipped); his verdict on the built UI is not in the notes (unverified) | the orchestrator's own ruling | a reviewer reading the built UI against the approved mockup shots | removed (no per-task pairs since 2026-10-19) |
| 2026-10-23 | gym-app | M6 T7b mockup stacked two segmented controls | Casper on the mockup | a UI-rules pass on the mockup (one concept, one look) | existing (no check caught it) |
| 2026-10-23 | gym-app | audit A12 and A13 built Undo dependency checks; Casper: "the persisted version grew too complex", removed next morning | Casper | the audit judge asking "does this fix add state at mvp" against the Undo principle (decisions 173, 177, 210) | existing (no check) |
| 2026-10-23 | gym-app | audit rejected D1 (unused entity REST routes) and D2 (one-off walks) as minor; the simplification review found them the top cut (about 6.9k lines) | the simplification review | an architecture or simplification lens in the whole-repo audit | existing (audit has none at mvp) |
| 2026-10-23 | gym-app | A7 injected clocks into route tests and added a demo path test that simplification T1 deleted within 50 minutes (ordering) | simplification T1 | run deletions before hardening on the same files | existing (no ordering rule) |
| 2026-10-23 | gym-app | A9 global challenge cap of 10,000 let one visitor lock every sign-in; per-visitor limit added a day later | the A9 review follow-up and main | a security verifier asked about abuse of the cap itself | existing (verifier accepted the cap) |
| 2026-10-23 | gym-app | walk scenarios rotted: walk-local start, weight-live, walk-offline fail on stale UI text on main; live-coach apply mode clicks "Apply" but the UI says "Apply all" | simplify-1 T1 and M5c close | the on-request walks run once per plan | removed (walks cut until release) |
| 2026-10-24 | gym-app | P12 T5 three photos on one day could not change pose, a bug that reached APK 3 under review A- | Casper on APK 3 | a UI and product reviewer using the built flow as a first-time user (swap a pose) | existing (whether it ran is not in the notes) |
| 2026-10-24 | gym-app | picker-sheet blocker (stuck sheet on finger-down drag) passed T1 round 1 and rounds 1 to 2, found only in fix wave 3 | review round 3 | a test that drags past the bottom with the finger down, then releases, written with the sheet | existing (no check caught it earlier) |
| 2026-10-24 | gym-app | several sessions' full test runs at once overloaded the 10-core machine; gates failed on time caps for about 10 h (7 gate/land fixes, ~15 agent-hours blocked) | landing and gate failures | a machine-wide test-run limit sized to cores, measured before changing gate placement | existing (no check) |
| 2026-10-24 | gym-app | weighted pull-up showed only the rep counter, no weight control | Casper on the phone | a mockup or review of added-weight exercises against the spec | existing (no check caught it) |
| 2026-10-24 | gym-app | rest card label moved three times in 3 h (7767dcad, 798ee7fd, b98521a2), 5 agents, about $4.7, reversing each other | Casper on the phone | a layout test pinning the label offset and tap area, written with the first change | existing (no check caught it) |
| 2026-10-24 | gym-app | 535f3a75 changed the shared Space.hair for one joined-run gap; calendars, heatmap and hero outline changed look, restored 6 h later (dafad5d5, new Space.joined) (finder not in notes, unverified) | a follow-up task | a reviewer listing the users of a token before changing its value (one token, one use) | existing (no check caught it) |
| 2026-10-24 | gym-app | overload again: 746 gate calls 10:14 to 22:47, 53 passed, 542 refused "test slots busy" (1650 busy call-minutes after the 15:08 capacity rule, 449 before); hold file never used | gate failures | the contract's one-plan-at-once cap actually held by main (about 5 sessions ran), or a gate wait that blocks to the 9 min attach point instead of failing at 180 s | existing (rule R41 unenforced) |
| 2026-10-24 | gym-app | calendar look: ring-today built 11:00 from an approved mockup, cells redesigned 15:28 (day number on every cell, filled done, rest dimmed) and fixed again 17:25 (row height at any text scale) | Casper on the preview | a mockup of the whole month with all four cell states and text scale 1.3 | existing (mockup approved the partial look) |
| 2026-11-05 | gym-app | Catalog Home goldens never finished the marked-days read (regression from 50e9cb63) | commit subject (inferred) | goldens in landing | removed (goldens run at plan close only) |
| 2026-11-05 | gym-app | An idle coach list row has no trailing (regression from 7eb82af7) | commit subject (inferred) | a reviewer reading the after shot | existing (did not catch it) |
| 2026-11-08 | gym-app + Sonority | faint teal glow behind the nav bar (blur read pixels about 54 dp above the bar): passed PR 213 reviews, fixed twice (casper_ui v0.7.4, v0.7.5), about $3.5 | Casper on the built app | a pixel or golden check of the bar over a coloured footer button, or a UI pair read by a reviewer | existing (pairs were shot, none caught it) |
| 2026-11-08 | casper-ui | sheet X position took 4 rounds (v0.3.1 band, v0.3.3 title edge, v0.3.4 24/24, #25 trailing end), about 15 agents | Casper on the built UI | a mockup of the sheet head with X, title, Back and trailing together before the build | existing (mockups were per option, not whole) |
| 2026-11-08 | casper-ui | row padding and compact row churned across v0.7.0, 0.7.1, 0.7.2 (76 to 72, 8 to 12, text sizes) | Casper on shots and the APK | a mockup of one list page at the final padding on the real UI | existing (no check caught it) |
| 2026-11-08 | gym-app | weight stepper in the workout screen lacked its fixed decimals (0e031650) | Casper | a test of a stepper in the workout screen with a whole-number weight | existing (no check caught it) |
| 2026-11-08 | Sonority | PR 213 carried scan-first apply and scan-error flow, unrelated to the UI overhaul; Casper had it split into #214 | Casper | an architecture or scope reviewer comparing the diff to the ticket | existing (no review flagged scope) |
| 2026-11-08 | Sonority | PR 213 first opened from gym-app's UI branch (#208 and #209 combined); Casper: revert and reopen, a 103 min orchestrator at about $1.25 | Casper | a plan step stating who merges which PRs | existing (no check) |
| 2026-12-08 | Sonority | 0.12.0 release CI red (v0.12.0-3): 6 Linux-only contrast test failures from the accessibility plan's pixel-sampling check, rebuilds -4 and -5 plus a casper_ui v0.8.1 fix, about $2 and 4 agents | CI failure mail to Casper | the contrast tests run once on Linux before the plan closed | existing (gate runs on macOS only) |
| 2026-12-08 | Sonority | #303 release build broke on lint 32.3 (AGP 9.3.1) after the Flutter 3.50 plan; a local full appbundle build passed, only the lint task fails | release CI | an Android lint task in the plan's gate | existing (no check) |
| 2026-12-08 | Sonority | #300 height-capable bars (Arc Ultra) failed "didn't join" after the bond landed; the live rig had only a Beam Gen 2 | a user diagnostics bundle | a live or fake-bar test with a height-token bar written with #258 | existing (live retests ran on a bar without height) |
| 2026-12-08 | Sonority | Sub-has-no-delay (29aa6883, 1a708c6e) built and reviewed (unread-Sub major), reverted 3 days later; EQ "Apply enables only on a real change" took 2 majors before #265 pinned it always on | Casper (reverts) | a spec question to Casper before the build | existing (no check) |
| 2026-12-08 | Sonority | EQ guide: after 11 mockup rounds the built guide needed about 8 more commits (page slide, Back/Next, menu centring, swipe distance, demo auto-open) | Casper on the preview | one whole-flow mockup on the real UI before the build | existing (mockups were per option) |
| 2026-12-08 | Sonority | iOS 27 launch crash (missing UIScene manifest, #298) reached main after the Xcode 27 switch (#281); Casper says no released version had it | the iOS 27 simulator repro (trigger unclear, unverified) | an iOS 27 simulator launch step in the Xcode 27 task | existing (no check) |
| 2026-12-15 | couch-link | Phone clip pickup trusted file times (1970 mtimes, AirDrop) and the LED pick counted changed frames; 5+ follow-up commits after A- and B reviews | live run | a live run with a real AirDropped clip at task time | existing (ran after review) |
| 2026-12-15 | Sonority | dual-Sub presets and save block, "Sub / Sub" numbering, EQ apply resetting Sub phase | tester bug reports, about $6.8 of triage | UI and product review with a two-Sub fixture | existing (no check) |
| 2026-12-15 | Sonority | product render fix rounds (5, about $14, up to 35 products each): after a compaction an unlabelled size in a prompt overwrote verified data, acceptance was "recognizable" with no measurable check, rounds too big for one context, rounds 2 to 5 self-graded | critique agent | a scripted size check against the stored spec | existing (no check) |
| 2026-12-15 | sonority-tools | 6 reviewers hit 5-hour or weekly limits; closing judgement waited about 14 h | quota | n/a | quota only |
