# CCA business Mock boundary

## Scope and provenance

The business driver uses real OC interface/failure traces as contract anchors, derives external FSM/OC dependency states, and executes the real H `scripts/cca_state.py` subprocesses. It does not replay a complete successful real CCA conversation. Original micro has zero accepted Analysis/EqClass reports; model stop does not mean phase completion. The normal source is an exact private copy of the real two-function input; report drafts and deliberate source-mutation cases are derived. They test state machinery, not operator reasoning quality.

Import reads only the supplied micro manifest, evidence summary, owned capture index, Root/child native SQL-row exports, and explicitly selected owned capture pairs/failures. Copies are byte-preserved, SHA-256 indexed, private, and never repaired into successful exchanges. Import does not search historical recording directories. Runtime artifacts must be new ignored directories in this repo (0700/0600); snapshots do not store authentication headers or credentials. Raw originals remain private; public samples contain only field names and shapes, never raw messages, authentication headers or credential values.

The public declarative contract records real MCP `tool/state/input/output` shapes and separate derived HTTP routes required by H. A real MCP observation is not proof of a captured internal HTTP exchange. Committed variable values (capacity/workspace/source/framework/FSM names) are explicitly rebound to isolated fixture values. Task IDs, task directories, operation IDs and host-child IDs are generated per run and equality-checked against actual SQL/queue state; business counts/reasons/statuses/versions/input content are not wildcarded.

## Mock dependencies

FSM requests use a new private Unix socket. OC requests use a new random loopback port. Neither uses the running recorder, real OC/FSM, mounts, or micro workdir. Known methods, exact parameter keys, current session/agent identity and state are checked. Authentication is a per-run synthetic token, never a real credential. HTTP GET bodies, duplicate query keys, unknown routes, missing or extra fields, invalid FSM names, unregistered tasks, duplicated delivery and unknown actor IDs are errors. Dispatch/cancel consumes a previously acquired single-use Main identity permit. Queue consumption binds an actor to one real persisted task. Busy/unknown/query-failed executions cannot be reported quiet by default.

The host does not return `done`; it only implements enumerated dependency contracts. SUT does actual parsing, extraction, SQLite transactions, input freezing, authorization, acceptance, export and publication. Derived host faults are explicit toggles, recorded in the run evidence, not silent fallbacks.

## Execution and assertions

Reuse the H fixture's `init/update/draft` interfaces, not its permissive server or its original test invocation. Every real subprocess is archived before checking its exit/result. Result references are hash/length verified. Every operation snapshots read-only SQL state, source hashes, frozen inputs and accepted/publication files; SQL integrity and source immutability are checked throughout normal scenarios. Intentionally corrupted frozen inputs in guard cases must block acceptance and be restored exactly by actual export.

The executed command set must exactly equal the SUT parser's public choices: init, get-next, reserve, get-task-context, get-task-status, update, claim, record-launch, finish, recover, complete, export. Additional guard cases cover invalid para/phase/identity, operation replay and conflict, unknown task/host, unknown launch capacity retention, graph evidence provenance, stale EqClass base, frozen-input tampering and EqClass merge preserving Analysis content/version.

Artifacts retain exact argv, actual exit/stdout/stderr, result JSON, request/draft inputs, state snapshots and assertion outcomes. Completion requires all assertions, actual accepted results and SQL/publication checks; an unexpected subprocess or evidence mismatch fails. No live model call is permitted.

## Invocation

From this repository root (Python 3.11+, the read-only H checkout and its existing local extraction dependencies):

```bash
H=/Users/ssyram/workspace/work-fv/c-code-verify/.local/analysis-decouple
MICRO=/Users/ssyram/cca-runs/cca-reform-20261102-215346-micro
E=.tmp-cb-evidence-$(date +%s)
R=.tmp-cb-run-$(date +%s)
python3 -B scripts/cca-business/import_evidence.py --micro "$MICRO" --out "$E"
python3 -B scripts/cca-business/run_business.py --home "$H" --corpus "$E" --out "$R" --repeat 2
python3 -B -m unittest discover -s scripts/cca-business -p 'test_*.py' -v
CCA_REQUIRED_CAPTURE_PAIRS="$MICRO/evidence/capture-pairs" node --test scripts/cca-replay/tests/*.test.mjs scripts/cca-record/tests/*.test.mjs
```

Every output directory is exclusive; choose a new ignored path on every import or run. The driver starts only its own strict Unix FSM and random-loopback OC Mock endpoints, runs the actual CLI, then closes only those endpoints. `host-contract.json` is the declarative dependency example; `contract_server.py` is its stateful server implementation. No real service startup, mount edits or credentials are needed. To replay again, reuse the verified private corpus and choose a fresh `--out` directory. Do not use the public `shapes.json` as a replay corpus.

`$E/index.json` contains each private original's source path, SHA-256 and byte length. Fourteen byte-preserved originals and one derived projection are indexed; selected request/pair hashes are also checked against the owned source index, including exact session ownership and pair requestHash. The two original required conversion failures retain `failed-no-success-pair`, never a successful pair. `$E/shapes.json` is a non-executable public structure audit, not an original transcript.

`$R/report.json` is the machine summary. Each `rNN/{all,args,unknown,busy,inputs,graph}/` retains `operations/` (actual argv/exit/stdout/stderr and input/draft snapshots), `results/`, `snapshots/` (SQL state, integrity, source/frozen-input/archive/publication hashes), `assertions/`, `host/`, explicit `bindings.json` and endpoint metadata. Operations are labeled `real-interface-anchor`, `derived-success` or `derived-negative`; the report labels the mixed boundary explicitly. Full frozen inputs and accepted archive bytes/hashes are checked after every operation, with only a named derived-corruption case permitting the expected damaged input. All private descendants are sealed to 0700/0600 after endpoint shutdown; captured SUT content hashes remain unchanged.

The completed local validation used `.tmp-cb-sealed-evidence-1103` and `.tmp-cb-acceptance-1103`; the machine report is authoritative for counts and SUT/Mock source fingerprints. Both imported native session ancestry and exact MCP committed-variable wrappers are checked. Internal HTTP routes are derived from H `fsm_transport.py`, not falsely represented as real HTTP captures. The original imported native exports contain eight CLI observations across five command names and no accepted reports; successful coverage of all twelve commands is derived dependency execution, not a claim of successful real CCA replay.

The existing recorder/replay test glob currently discovers 25 tests; with the two private required inputs enabled all 25 pass without skips. The task's earlier count of 26 is not reproduced by the current discovery set; no existing tests are deleted or weakened.
