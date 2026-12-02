# FSM Integration Playbook Design (fsm-compatible on Mock Pi)

Design doc for a Mock-playbook integration that drives Pi + fsm-compatible
through a real FSM workflow end to end on the Mock Pi runtime, then adds fuzzing.

## Log

## Step 0 — brief digested (Q fixed, not by me)

Q in one line: Pi 1.5.2 + fsm-compatible must behave exactly like the OC fork
(fmv3-beta.21) on all FSM dev 0.12.0 standard actions/behaviors/semantics, with
convincing evidence (green runs are not enough), human-readable playbooks, and
fuzzing built on mock2.mjs (not ad-hoc scripts).

Key accepted facts:
- Mock engine: /home/dev/workspace/ai-tools/mock-with-pi @ 37606d8, mock-llm-server built, playbook/mock2.mjs v2, pi-e2e2.mjs passes.
- Host under test: `pi -e <plugin>/src/index.ts`, plugin = my-plugins/fsm-compatible.
- Reference: OC fork v1.18.31-fmv3-beta.21; FSM = use-fsm @ 0faba1f (target/release binaries).
- Machine: 4 CPU / 5 GB / no swap → ONE heavy process group at a time; this run pace: one tool call at a time.
- Allowed edits: playbook/ in mock-with-pi (new playbooks/programs/tests), fsm-compatible only real defect fixes + unit tests. No commits.

Admitted gaps in current evidence (from convincing.md, per brief):
1. no plot calls agent_status; 2. watcher judge half never ran E2E; 3. no Pi-vs-OC CCA mock comparison; 4. only 6 plots; 5. nothing shows tests can catch an injected deviation.

My working hypothesis for P: a dual (same playbook run against Pi and OC, outputs
compared) + FSM-level invariant checks + fault-injection proof of detectability.
To validate before committing to it I must read: next-language docs, full-showcase,
moc18a integration, convincing.md, obligations map.

Next: read the five authoritative docs (one at a time).

## Step 1 — materials read (all of: overview/language/runtime/external-program-protocol/expectations docs, full-showcase + its programs/tests/transport, moc18a README+main/worker/aux+new_reply.py dispatcher, run-plot.mjs recipe, reference.json plot, convincing.md, SRC1 index)

Ground truths established:
- Model-visible tool surface (both hosts, from `fsm-compatible/data/hc-tool-schemas.json`, 27 tools): `agent*` (5: agent, agent_list, agent_send, agent_status, agent_stop), host tools (bash/edit/glob/grep/read/write), `fsm_*` (12: fsm_enter_fsm/exit, fsm_fsm_dispatch_subagent/enter/get_history/get_state/get_var_committed/get_var_pending/set_const_var/set_var/submit_self_check/try_transition), aux (question/skill/todowrite/webfetch).
- Proven Pi+FSM recipe (run-plot.mjs): real daemon (`mcp-server-fsm serve --data-dir <dir>`, socket wait 30s), `register-skill <yaml>` per workflow, real hook binary via `FSM_COMPATIBLE_HOOK`, real client via `FSM_COMPATIBLE_CLIENT`, plugin config `{dataDir, clientCommand, cwd, capacity 8, timeoutMs 120000, modelSource {}, allowedAgentNames [general,explore], maxDepth 3}`, Pi provider extension → mock mount, isolated HOME/XDG, git-init work dir.
- moc18a pattern: ONE mock mount whose command is a dispatcher that routes each request (by system-prompt shape/session/tag) to one of three thin playbooks; thin playbook = `user any` + `segment` streak program that returns the next `assistant` response from the real business state; loop back on `user`.
- full-showcase pattern: human-readable RV/User/Segment playbook where the model behavior itself (say + call blocks) is the artifact; program judges validate tool results.
- Existing 6 plots drive 4-agent workflows with cross-tree sends; covered: enter/exit, self-check, transitions incl. blocked, dispatch_subagent, agent create/stop/send/list, bash. NOT covered: `agent_status` call, watcher judge E2E, Pi-vs-OC same-mock comparison, fault-injection detectability proof.

## P — design properties (what the deliverable must satisfy)

P1 (real FSM E2E): a playbook run must drive a REAL fsm daemon (use-fsm release binaries) through a complete workflow on Pi+plugin: enter → work → set_var → self_check → try_transition (incl. a blocked attempt) → terminal → `_fsm_exit`, with hard-check guards and real file effects; subagent(s) created via host `agent` tool; cross-tree `agent_send`; `agent_list` + `agent_status` called (gap 1); a soft llm_review check whose judge session is ALSO served by the playbook (gap 2: judge half E2E, on the mock).
P2 (human readable): the main playbook is read as a scenario: prose headers explain each phase, `say` blocks are the model's actual utterances, `call` blocks show the real tool surface, `toolResult` cases state what receipts must contain. Program logic (deterministic business decisions) stays in small `.mjs` programs, one per concern.
P3 (oracle, layered):
  - O-a tool-receipt oracles: `toolResult` cases + judge programs assert receipt text/JSON per FSM semantics (this catches wrong receipt shape/content immediately);
  - O-b FSM-level end-state oracle: after the run, an independent checker queries the real daemon store/history (files + `fsm-history`) and asserts final state, committed vars, transition log — deviation at the state layer is detected even if receipts look right;
  - O-c dual oracle: same playbook + same workflow runs on the OC fork; a comparison program asserts the observable response streams (per-frontier assistant content: tool names, args, receipt texts) match between hosts modulo declared D1–D9. Deviation = any mismatch.
P4 (detectability proof): a fault-injection harness copies the plugin, injects one deviation (e.g. change a receipt text / drop a tool from the surface / alter a blocked-reason code), runs the same playbook, and asserts the run FAILS (oracle fires). Without this, green proves nothing.
P5 (fuzz on the playbook system): fuzz = segment programs that vary inputs within legal FSM semantics (invalid targets, wrong self-check tokens, ordering violations, Stop at non-terminal states, malformed args, cross-session sends to dead agents) and require the host to REJECT with the FSM-specified error shapes, never execute the invalid action. Tamper cases (per expectations.md 真实 Pi 对偶): mutate text/args/IDs/results of a captured valid run and require rejection.
P6 (machine): one heavy process group at a time; all runs sequential; artifacts under `target/` or `/tmp`; no commits.
P7 (scope): edits only under `mock-with-pi/playbook/integrations/fsm/` (+ its test wiring), and fsm-compatible only for real defects found, each with a unit test.

## D — design decisions

D-1: One integration dir `mock-with-pi/playbook/integrations/fsm/` containing:
  - `workflow.yaml` — the FSM workflow under test (my own, small: Compute→Review→Done with hard check + one soft check + finish script; subagent dispatch allowed);
  - `playbook.md` — the human-readable main playbook (root session);
  - `worker.md` — thin subagent playbook (child sessions; routed by dispatcher);
  - `judge.md` — thin playbook for soft-check judge + title/Stop aux requests (routed by shape like moc18a aux lane);
  - `programs/*.mjs` — one program per concern (route/dispatch, step decision for root, worker step, judge step, tamper/fuzz drivers);
  - `transport/mount-pi.mjs` — the mock mount command: dispatcher → mock2.mjs with the routed playbook;
  - `runner.mjs` — the lane runner: starts daemon, registers workflow, starts mock, runs Pi (or OC), collects evidence, runs oracles;
  - `oracle/*.mjs` — end-state checker + dual comparison + fault-injection harness;
  - `tests/*.test.mjs` — local suite entries.
D-2: Root playbook uses REAL RV units (say + call blocks with real tool names) — human readable as required by Q.I.3 — not a streak program like moc18a (that pattern is for frozen-business replays; here the scenario itself is the readable artifact). Child/judge sessions use thin segment-loop playbooks because their behavior is mechanical.
D-3: Oracle O-c compares captured per-request frontiers: for each provider request (from mock captures) → the reply the host actually sent → next message in host session log. Compare Pi vs OC on: assistant tool-call sequence (name+args), tool receipt text (normalized for D1–D9 declared differences only), final FSM state. NOT compared: run IDs, timestamps, session IDs, internal scheduling order (per expectations.md bisimulation clause).
D-4: Fault injection = copy plugin src to a lane dir, apply one textual mutation (list of mutations defined in oracle/faults.mjs), run playbook, expect failure. Mutations target: receipt text of enter/try_transition, tool surface (remove agent_status), blocked reason_code, self-check required flow.
D-5: Fuzz = fuzz segment program that, given a seed, produces variant call sequences (invalid target names, bad types, missing self-check, Stop mid-state, sends to unknown targets) and a validator that asserts each variant produces the FSM-documented rejection (no state change). Reuses the same lane runner with a `--fuzz` mode that swaps the root playbook's step program. All fuzzing goes through mock2.mjs (Q.I.4: fuzzing built on the playbook system).

### Why this detects deviations (honest)
- Receipt-level: exact/contains cases on every FSM tool receipt — M1/M2/M6/M7/M8-class defects (wrong tool table, stale descriptions, wrong receipt text) fire here.
- State-level: end-state oracle reads the REAL daemon store — a host that fakes receipts but leaves FSM in a wrong state fails here.
- Dual-level: per-frontier Pi-vs-OC comparison — semantic drift that stays textually plausible on one host fires here.
- Detectability proof: injected faults MUST make the suite red; if a mutation survives green, coverage has a hole and that mutation is documented as uncovered.
- What it does NOT cover: watcher real-time delivery (60s ticks — only the judge/verdict half on the mock), compaction paths, Claude Code host, multi-machine timing, OC TUI-only flows. Concurrency beyond capacity 8. Also any behavior where OC and Pi both deviate from FSM spec the same way (dual blind spot) — mitigated by O-b state oracle against FSM's own semantics, but only for invariants I encode.

Next: verify ground truth of request shapes with a live minimal Pi+plugin+mock run before writing the full playbook (child session + judge request shapes are load-bearing for routing).

## Step 2 — probe lane built and running

Files (all under mock-with-pi/playbook/integrations/fsm/):
- workflow.yaml (Sum42: Compute→[hard: committed amount=42]→Review→[soft llm_review on arithmetic.txt]→Done, finish script commits const finished=yes)
- worker.yaml (SumWorker: Work→[hard: committed product=42]→Done, finish commits worker_done) for the later subagent phase
- probe/playbook.md + probe/programs/step.mjs (thin streak, request dumps to $FSMPB_PROBE_OUT)
- transport/mount.mjs (mount command → mock2.mjs)
- runner.mjs (daemon+register-skill+mock+mount+Pi-with-plugin E2E, evidence to /tmp/fsm-pb/<label>-<id>/)

Probe goal: ground-truth request shapes for root/judge/child sessions + receipt
shapes for enter/set_var/self_check/try_transition/_fsm_exit, plus Stop-gate
behavior at end of turn. Iterating live now.

## Step 3 — first real defect found and fixed (M13-class)

Probe E2E on Pi 1.5.2 + real FSM daemon caught a defect the six fixed plots never fired:
- Symptom: root FSM tool calls fail mid-run with `FSM source read-back mismatch: cwd`
  (probe7: `fsm_fsm_get_var_committed`, `fsm_fsm_try_transition _fsm_exit`) exactly while a
  worktree subagent is concurrently active.
- Root cause: `NativeFsmPool` prepared per-child broker channels with
  `cwdFor(agentId) = directory.find(agentId)?.workdir?.path` while the root channel registers
  with `config.cwd`. The daemon keys `/session/register` by `(AgentKey, session_id)` and the
  child shares the parent ROOT session id (wire7 dispatch) → the child's worktree cwd
  OVERWRITES the root's registration; the root's per-call register→read-back confirm races
  with the child's re-registrations → hard tool-call failure.
- OC ground truth: the OC fork's plugin registers EVERY session (root, child, judge) with
  `agentCwd() = process.cwd()` — never a child worktree (fsm-plugin.js:1257, registrations at
  :1138/:1185/:1352/:1367). The failure mode cannot occur on OC.
- Fix (fsm-compatible, real defect fix + unit test): remove the per-child registration cwd
  override — child channels register the shared root session with the same `config.cwd` as
  the root channel (`src/children/native-fsm-pool.ts`, `src/runtime/owned-runtime.ts`).
  New test `test/native-fsm-pool.test.ts` (2 cases: root-cwd registration invariant incl.
  root confirm after child registration; per-child channel caching). tsc --noEmit 0 errors.
- D6 (roster header cwd=real child dir) is a different layer and untouched.

Also confirmed live (probe runs):
- Stop-gate E2E works: judge StructuredOutput verdict → hook → block reason text reaches the
  model as a user message (gap 2's judge half, on the mock).
- Review judge (llm_review) request shape: system with "TRUSTED REVIEW CRITERIA",
  toolsAdded [read, grep, glob, StructuredOutput], first user "BEGIN UNTRUSTED REVIEW
  EVIDENCE" with review_artifact_roots; verdict via StructuredOutput
  {checks, overall_passed, blocking_issues, summary}.
- Stop judge: system with "Stop decision contract" + "Authoritative Stop facts" JSON;
  verdict {action enum, reason}.
- `agent` tool receipt: 'Started general agent "worker". session_id: ses_... name: worker
  working directory: ...'; completion arrives later as an inbox user message
  (`<agent id="ses_..." state="completed" ...>`).
- `agent_list` receipt is a TSV with the self row (D8) + child rows; `agent_status` receipt
  is a key:value block.
- Worktree subagents: `agent` without cwd still gets `.opencode/worktrees/agent_N`.

Remaining known issues in the probe lane: review-judge answers must be wired (currently
"APPROVE" text → soft-check infra rejects → try_transition reject); late agent-completion
user messages hit a mock2 protocol-order error; final Stop must be allowed after _fsm_exit.

## Step 4 — the mock2 user-input contract (a hard design constraint, discovered live)

mock2's interpreter (playbook/lang2/interp.mjs) rejects, hard:
- any user message while a tool batch is pending or a reply is owed
  ("宿主在续行回复未落地时发来 user 输入（协议外顺序）"/"批未完成时收到 user 输入");
- any two user messages without an intervening assistant echo.

In `pi --print` the model flow is always mid-batch between rounds, and
mid-run turn ends only continue via STOP-BLOCKED continuations (a legal pause
or an allowed stop ends the run; pi exits, killing in-process children).
Host-side message delivery to a BUSY session (the plugin's faithful HC inbox
steer replica: "完成通知走 inbox 通道（busy 时 steer）") therefore ALWAYS lands
adjacent to a tool receipt — the interpreter rejects it. Consequences for the
scenario design (honest, recorded):
- The worker reports through FILES (product.txt, worker.sent in its worktree;
  the root reads them with a glob), never via agent_send to the root.
- The worker never completes during the run (its last step holds in a long
  sleep), so the completion notification never fires mid-run and never breaks
  the walk. agent_status is called while the worker is demonstrably running.
- The only mid-run user inputs the root playbook consumes: the initial prompt
  and the Phase-3 stop-block continuation (which arrives alone, after the
  pause's pure say — proven clean in real3/4/5).
- agent_send happy-path delivery to a busy peer and the completion/cancel
  notification streams are NOT expressible in this playbook system E2E — an
  UNCOVERED area recorded in the final report (the six fixed plots cover them
  with the old plot engine; the new interpreter would need a steer-absorption
  rule to cover them).
- agent_send/agent_stop are still exercised as tool surfaces (receipts) at the
  end of the run where their side effects cannot break the walk (to be
  verified live; dropped if they emit notifications).

## Step 5 — final state (what was built, run, and proven)

### Deliverables (all under mock-with-pi/playbook/integrations/fsm/)
- `fsm.md` — the human-readable root playbook: enter→artifact→negative transition probe→const var→self-check→BLOCKED STOP (judge verdict→reason continuation)→hard-gated transition (finish script)→get_state→dispatch_subagent→agent (worktree child)→agent_list (D8 self row)→agent_status (gap 1)→worktree report readback→soft-gated transition (review judge reads the real artifact, gap 2's review half on the mock)→committed finish flag→_fsm_exit→agent_send→final message.
- `worker.md` + `programs/worker-step.mjs` — thin child playbook: claims the dispatched SumWorker, passes its own hard gate, exits its FSM, publishes product.txt/worker.sent in ITS worktree (obeying the host's "Your workspace:" instruction like a real model — OC's workdir is prompt-level, the child's tools run in the parent dir; files in the project root are OC-faithful behavior, NOT a plugin bug), then holds alive.
- `judge.md` + `programs/judge-step.mjs` — stop-judge verdicts (from the Authoritative Stop facts) and soft-review verdicts (read → StructuredOutput on the ACTUAL artifact content; an artifact ≠ 42 is honestly rejected).
- `fuzz/fuzz.md` — 10 invalid-operation probes, each validated as its documented rejection with a state re-read proving no side effects, then the regular completion.
- `fuzz/tamper.mjs` — replay-tamper: 21 captured root requests replay drift-free against mock2; 4 mutation classes (result text, call argument, call id, assistant text) each rejected.
- `transport/mount.mjs` — the mock mount: routes each request (stop judge / review judge / worker / root, FSMPB_ROOT_PLAYBOOK selects the root playbook for fuzz lanes).
- `runner.mjs` — the lane runner: real daemon (short /tmp socket), register-skill, mock server + mount, isolated Pi 1.5.2 with the plugin, evidence capture (session JSONL, captures, fsm-history, store, work files).
- `oracle/check-run.mjs`, `oracle/check-fuzz.mjs` — end-state oracles (receipt shapes, exact call sequence, daemon transitions for root AND worker, review pass, work files, request inventory).
- `oracle/faults.mjs` — fault injection: 4 mutations (M1/M8/M9/M12 classes), 4/4 detected.
- `workflow.yaml` (Sum42: hard check + soft llm_review + finish script), `worker.yaml` (SumWorker).
- `tests/fsm-integration.test.mjs` (4 tests), `tests/fsm-faults.test.mjs` (1 test).

### Language lessons baked into the playbooks (load-bearing)
- Same-batch tool calls are reordered by the host: every ordering-sensitive call is its own RV (a say before it). Two real failures came from violating this.
- toolResult cases are ordered first-match: ONE most-specific case per receipt; the oracle asserts the full shape (this was a coverage hole caught by F4 surviving until fixed).
- mock2's user-input contract: no user message may arrive while a batch is pending or a reply is owed, and never two user messages back-to-back — hence the file-based worker report and the held-alive worker.

### Runs (evidence)
- `target/fsm-pb/evidence-main-mx4boy3u5xnb` — main lane: pi exit 0, 19 root calls, 34 captured requests (root 21 / worker 10 / stop-judge 1 / review-judge 2), oracle ok.
- `target/fsm-pb/evidence-fuzz-mx4bpab65z76` — fuzz lane: pi exit 0, 26 calls, oracle ok.
- `target/fsm-pb/tamper-result.json` — 21/21 replays drift-free, 4/4 tampers rejected.
- `target/fsm-pb/fault-injection.json` — 4/4 faults detected.
- `node --test playbook/integrations/fsm/tests/fsm-integration.test.mjs` → 4/4 pass (22.5s); `tests/fsm-faults.test.mjs` → 1/1 pass (12.9s).
- Plugin: `npx tsc --noEmit` exit 0; `npm test` exit 0, 182 pass / 0 fail (12 groups, includes the new test:pool).

### Plugin defect fixed (with unit test)
NativeFsmPool per-child cwd registration → 'FSM source read-back mismatch: cwd' under
concurrent worktree children (M13). Fixed + test/native-fsm-pool.test.ts. See Step 3.

### Not covered (honest list)
1. **Pi-vs-OC dual of this playbook** — not run. The playbook is host-agnostic by design
   (real tool names, no Pi-specific shapes), but the OC side needs an OC transport adapter
   (request/response wire differences) + an OC lane runner (opencode + FSM plugin + mock
   provider). That build is designed but not executed this round.
2. **agent_send happy-path delivery to a busy peer and completion/cancellation
   notification streams** — structurally not expressible in mock2's current interpreter
   (steered user input adjacent to a pending batch is a hard protocol error). The six
   fixed plots cover these with the old plot engine; the new engine would need a
   steer-absorption rule. agent_send/agent_stop are covered only as receipt surfaces
   (agent_send accepted; agent_stop dropped entirely — its cancellation notice breaks
   the walk).
3. **Watcher delivery** (60s ticks) — only the stop-gate and review judge halves ran E2E.
4. Claude Code host, compaction paths, tool_permissions-restricted states (the fuzz
   probes do not include a permission-denied bash case), daemon restart mid-run.
5. GLM/real-model runs were not needed (the mock serves the model), so no quota was used.

### Why the evidence is convincing (and where it is weakest)
- Receipt layer: every tool call's receipt is validated (playbook single-case + oracle
  full-shape); M1/M2/M6/M7/M8/M12-class deviations fire here — PROVEN by F1/F2/F4.
- State layer: the oracle reads the real daemon history — a host that fakes receipts but
  leaves the FSM wrong fails (the worker's dispatch-claim + both transitions are checked).
- Detectability: 4/4 injected faults make the suite red; 4/4 replay tampers rejected;
  baseline replays are drift-free — the tests can fail, not just pass.
- Weakest point: no OC comparison yet (the dual is the only oracle against "both hosts
  wrong the same way"), and the notification/steer streams are outside the engine's
  current expressiveness.
