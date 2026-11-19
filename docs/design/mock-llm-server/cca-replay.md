# Strict CCA trace replay (preparation infrastructure)

This facility reuses the Rust server's unified Message script contract. It does not implement or invent a CCA API. Synthetic tests are infrastructure evidence only; real CCA/EqClass coverage remains unverified until a genuinely collected trace and operation manifest arrive.

## Data and trust contract

Import a complete, single-branch unified Message array, `{messages:[Message]}`, or capture JSONL (`{"capturedAt":...,"message":Message}` per line). A decoded request alone is not a complete conversation. OC exports use `{info,messages:[{info,parts}]}` with finalized `text`, `reasoning`, and completed/error `tool` parts; step-start/step-finish are structural. Assistant `info.finish` must be recorded as `stop` or `tool-calls`, and the final assistant must have an observed `stop`; missing/length/unknown finish reasons fail. Unsupported attachments, pending tools and unknown parts fail. OC requires `--prefix` containing actual system/tool context, as a Message array or decoded request envelope. A system-only prefix is accepted; a full initial request containing system+user is also accepted, but its user content must exactly match the beginning of the export. Historical assistant/tool messages are not allowed in that initial prefix. Exported messages must remain in chronological order. Tools become assistant toolCalls and matching real toolResults, preserving part order. OC timestamps are projected into the unified model; accounting stays in the unmodified export. Unified OC usage defaults to zero and is explicitly labeled as not a lossless billing conversion.

The importer independently validates tool IDs, names, result pairing, every outstanding call, terminal assistant stop, and nonempty conversation. It never fills a missing tool result. Import into a *new*, git-ignored directory below this repository; files use exclusive creation. Preserve original input and prefix, hashes, declared source kind (`real` or `synthetic`), import time and format. `real` is provenance attested by the collecting caller, not automatically verified by this program.

Bindings are JSON entries `{"WORKDIR":{"recorded":"/old/path","runtime":"/new/path","match":"substring"},"TASK":{"recorded":"old-id","runtime":"new-id","match":"exact"}}`. Names must be uppercase identifiers. Matching is explicit, string-only and recursive over values, not keys; substring bindings replace literal occurrences, exact bindings replace only whole values. Bindings must not overlap and each recorded value must occur. No regex, auto-detected paths, task IDs or wildcard transcript matching. Commands embedding an ID need an explicit substring binding. Bindings themselves remain private. Corpus templates use `@@CCA:NAME@@`; runtime values must be supplied before serving. Unknown IDs generated during a real init need a parent-specified result-binding adapter in the real-integration phase; this preparatory driver does not discover them or silently broaden result matching.

Replay compares role, content (including thinking), system sections/tool declarations, tool IDs/names/arguments, result content/isError. Single text strings and equivalent one-text-block arrays are normalized; non-assistant untagged text/image blocks emitted by the Rust unified model are explicitly normalized to the corresponding tagged form. Pi-messages uses `/messages` below the mount base URL. Timestamp, usage, provider/model and transport response metadata are not matching keys. This is a semantic transcript replay, not byte-identical provider metadata replay. Tool-result names absent on Completions are recovered only from the preceding exact call ID. Completions error results are rejected because this wire cannot preserve isError; use pi-messages for such corpora. Other vendor paths remain available through the existing server but are not attested by these focused tests.

An exact prefix yields the next recorded assistant; different content, missing/changed results, unexpected user turns, extra/unknown tool calls or exhausted traces return HTTP 409 `trace_mismatch`. The mount never executes tools and never supplies an invented generic final answer. The driver executes returned Bash calls only after `--allow-exec`; this is trusted local execution, not a sandbox. Read all commands in a real private corpus before authorizing it. It executes the actual command, captures UTF-8 stdout followed by stderr, records exit status, derives isError from nonzero exit, and verifies the returned result against the trace before the next request. The minimal Bash adapter has a 30-second/4-MiB limit and does not reproduce OC-specific output wrappers or tool metadata; use the actual OC host when those matter. Other tools must be hosted by OC or another real runner, not faked.

## Live record-forward (real capture, not CCA coverage)

`scripts/mock-scripts/record-forward.mjs` is another client of the same unified script contract, not another server/API. An isolated launcher mounts it on the existing Rust server. Recording requires explicitly authorized real credentials; replay never does. Only `openai-completions` and `pi-messages` are in this capture scope. The script generates assistant/toolCall messages only: the caller executes every tool and returns observed results.

The installed Pi SDK is pinned to 1.4.0. Native `ModelRuntime`, `ModelRegistry` and read-only `ReadOnlyAuthStorage` read existing configuration; the model store is in-memory. The explicitly selected existing provider-profiles extension is loaded through the SDK loader only to register the selected provider. No default agent session, resource discovery, credential/config mutation, account rotation or endpoint inference occurs. The recording child passes a per-request `fetch` backed by the installed SDK dependency undici 8.10.2 and its documented `EnvHttpProxyAgent`, so native requests honor existing HTTP(S)_PROXY/NO_PROXY settings without global dispatcher/config mutation or endpoint changes. The dispatcher is closed after each request. A local fake-proxy test verifies actual HTTP request forwarding without any provider request; this host's Node flag alone did not make global fetch honor the proxy. Upstream provider/model are selected explicitly (`codex-002/gpt-6.1-sol` here), independently of OC provider IDs. Read-only credentials intentionally reject OAuth refresh when the native provider requires it (including the SDK's minimum-validity window); the owner must renew through their usual authorized channel outside this recorder.

Context conversion keeps message order and every supported field. Rust's untagged non-assistant text/image blocks gain their explicit Pi tags. System `content`, ordered named `sections` (null removes), `toolsRemoved` then `toolsAdded` pass unchanged to the SDK: its native transcript resolver appends instruction text, patches/removes named sections, removes tools by name and adds/replaces tools by name. Providers without mid-conversation system support use the SDK's documented collapsed current state. Guard instructions are never removed by the recorder. Tool-result IDs/names/error bits are preserved; missing Completions tool names are recovered only from exact preceding call IDs. Completions historical messages do not carry finish reasons: the Rust decoder initializes them to `stop`, so a historical assistant containing actual toolCalls is explicitly normalized to SDK `toolUse` (only on this wire). This does not manufacture a missing call/result or rewrite the captured original. Completions cannot represent error results and this entrance does not attest them. Only supported text/image, text/thinking/toolCall, ordinary JSON-schema tools, known roles/options and documented metadata are accepted; unknown shapes fail before a paid call. Provider-specific signed thinking transport is governed by the native SDK, not a claim of cross-protocol identity. String `toolChoice` values `auto`, `none` and `required` pass unchanged to `ModelRegistry.streamSimple`; `required` must never be dropped or weakened to `auto`. The pinned Codex Responses adapter forwards it as upstream `tool_choice`. Unsupported grammar tools, forced named/function-object choices and unknown options are still rejected before provider initialization. No shorthand systemPrompt/tools is added on top of the actual transcript.

The bridge compatibility revision is `cca-record-forward/1.1.0`; new pairs and failures carry `bridgeVersion`, and successful pairs retain observed upstream HTTP statuses. Older v1 records without these additive metadata fields remain valid for assembly/replay. A running mount starts a new script process for every request, so an owner-authorized same-service script upgrade applies to subsequently started script processes without restarting Rust or rewriting old records. Preserve pre-upgrade sources/hashes, all old request/pair/failure bytes and a timestamped run-local compatibility sidecar documenting source hashes and the activation boundary; the original run manifest continues to identify the same service and record directory.

Each request creates an exclusive 0700 directory under an ignored private run, with a 0600 credential-free decoded request snapshot before conversion/forwarding, including requests explicitly rejected by the converter. A completed pair additionally contains the actual SDK assistant, the wire-adapted assistant, exact request/prefix hashes, upstream identity/timing and allowlisted provider usage event fields. `keyId`, headers, authentication and raw failure text are never recorded. Wire `api/model/provider` are adapted to the requested mock identity; actual upstream identity remains separate. SDK usage is preserved, but token usage is called observed only when a provider usage event supplies finite input/output/total token counts; missing or partial accounting is explicitly not attested. SDK-calculated prices are not asserted to be billed charges. Failures create metadata-only failure records (fixed classified cause, upstream stop enum and HTTP status when observed, never raw error text) and a fixed MockError; they never become successful pairs or synthetic done messages. Stdout is exactly one assistant/MockError; SDK/extension console output is suppressed.

Assembly takes an explicitly selected terminal pair. It follows **complete semantic request prefixes plus exact tool IDs**, never session/title heuristics, and requires a unique parent at every assistant boundary; ambiguous duplicate roots fail with an explicit pair-selection requirement. Root/child/title requests remain separate records. The assembler validates all results and a terminal stop, preserves every original selected request/pair and SHA-256 in a provenance manifest, then calls the existing importer. `source.trace`, exact initial `source-prefix.json`, original tool IDs and accounting are retained; bindings affect only fixture templates. Auxiliary requests are not silently attached to a business branch. Source kind `real` is emitted only from successful native SDK captures; synthetic tests are labeled separately.

No result-binding/OC Bash wrapper adapter is guessed here. To add a small declarative adapter later, supply paired recorded/runtime **raw** init/get-next/reserve/context/update/finish/recover/complete/export CLI stdout+stderr+exit samples, corresponding OC toolResult wrapper objects, exact JSON field paths for generated IDs/times, equality relationships between calls, and business invariants (counts/reason/status/version/input). Keep raw sources/hashes untouched; only explicitly declared dynamic fields may bind, while all fixed business fields remain asserted. Broad regex or ignoring JSON output is forbidden.

## Commands (repository root)

```sh
cargo build
node --test scripts/cca-replay/tests/*.test.mjs
```

Do not run unrelated provider matrices or make real provider calls for these checks.

### Real recording commands (credentials required)

```sh
node --test scripts/cca-record/tests/*.test.mjs scripts/cca-replay/tests/*.test.mjs tests/mock-script-contract.test.mjs
# Optional private originals: directory containing the two diagnosed capture-pair UUIDs.
CCA_REQUIRED_CAPTURE_PAIRS=PRIVATE_CAPTURE_PAIRS node --test scripts/cca-record/tests/required.test.mjs
node scripts/cca-record/serve.mjs --provider codex-002 --model gpt-6.1-sol --allow-real --out .tmp-cca-record-NEW
```

The recorder prints its private manifest, loopback mount base URL and Rust PID. It reuses the existing isolated mount launcher with the Rust request capture disabled: that generic capture includes `keyId`, whereas this recorder deliberately omits it. Every request is still snapshotted in `records/<uuid>/request.json`. The default 180-second SDK timeout is configurable via `--timeout-ms` (maximum 600000); the existing replay client remains 30 seconds by default. No Rust timeout/default needed changing. Ctrl-C/SIGTERM stops only this launcher’s child.

For an **example task-local** OC configuration, replace the port with the printed port and merge only this provider/model selection into the task’s existing configuration (keep native agent/MCP/tool permissions and authorization). This uses the repository’s already-tested OC configuration shape, not a new API:

```json
{
  "provider": {
    "cca-record": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Task-local recording bridge",
      "options": {
        "baseURL": "http://127.0.0.1:PRINTED_PORT/record-forward/v1",
        "apiKey": "local-recording-only"
      },
      "models": {
        "trace-model": { "name": "Recording wire model", "limit": { "context": 128000, "output": 4096 } }
      }
    }
  },
  "model": "cca-record/trace-model",
  "small_model": "cca-record/trace-model"
}
```

The local marker is **not** an upstream credential. Do not send a real provider key to loopback. Set `OPENCODE_CONFIG_CONTENT` to the task-local merged JSON, or use the host’s task-local config path; do not modify global auth/config. For example, from the authorized task work directory: `OPENCODE_CONFIG_CONTENT="$(cat TASK_LOCAL_CONFIG.json)" opencode run -m cca-record/trace-model 'AUTHORIZED_TASK'`. Do not run that example as a formal CCA seed until the parent is ready. This selection does not disable OC title/summary calls: disable them using the actual host’s established task settings, or keep them as separately recorded roots. They may incur real calls and must not be mixed into the chosen business chain. The recorder does not substitute or execute OC tools. The parent’s native fork tool remains `agent` with required `description/prompt/subagent_type` and explicit `cwd` for the intended directory; MCP tool names remain host-provided, not synthesized by the bridge.

A deliberately tiny **real facility proof**, not CCA coverage, makes two model calls and actually executes the model’s one Bash call, then imports and replays it in another isolated directory:

```sh
node scripts/cca-record/prove.mjs --url PRINTED_MOUNT_BASE_URL --records PRINTED_RUN_DIRECTORY/records --out .tmp-cca-proof-NEW --allow-real --allow-exec
```

It requires an exact model-generated printf/write/read command, observes the actual stdout/exit/file contents, feeds that real result back, requires a true terminal assistant, and checks the existing replay driver’s exact tool result and exhausted-trace rejection. It never manufactures assistant/toolResult messages. A successful first pair can be resumed explicitly with `--resume-first ACTUAL_PAIR_UUID --marker ACTUAL_PROOF_MARKER`; the first paid model call is not repeated, and the original capture is retained. The resumed command is revalidated before execution. The proof’s replay client intentionally reconstructs metadata placeholders; **only `pair.json`/provider usage events are accounting evidence**, never client placeholder usage.

After an actual authorized host run, inspect each `pair.json` privately and choose the business branch’s final `stop` pair explicitly. Then assemble through the existing importer:

```sh
node scripts/cca-record/assemble.mjs --records PRINTED_RUN_DIRECTORY/records --terminal ACTUAL_TERMINAL_UUID --label actual-host-run --out .tmp-cca-recorded-fixture-NEW
node scripts/cca-replay/serve.mjs --fixture .tmp-cca-recorded-fixture-NEW/fixture.json
node scripts/cca-replay/drive.mjs --url PRINTED_REPLAY_BASE_URL --fixture .tmp-cca-recorded-fixture-NEW/fixture.json --cwd NEW_ISOLATED_WORKDIR --bash-tool bash --command-key command --allow-exec --api openai-completions --out .tmp-cca-replayed-NEW
```

For explicit path/task literal substitutions, add the existing `--bindings PRIVATE_BINDINGS.json` to assembly and supply its generated `runtime-bindings.json` to replay/driver. Ambiguous duplicate requests require `--chain FIRST_PAIR_UUID,...,TERMINAL_UUID` to select exactly one observed chain. `capture-manifest.json` hashes the unmodified request and pair originals stored in `capture-pairs.json`; `source.trace` and `source-prefix.json` remain complete. A genuine OC wrapper/CLI JSON difference must fail until a sample-driven declared adapter exists, not be normalized with a broad regex. Replay never invokes the Pi SDK or reads credentials.

Collect outside the replayer using the real CCA host. Put sensitive exports in a newly created `.tmp-cca-source-*` directory (0700; files 0600). Example after the genuine OC run:

```sh
umask 077
mkdir .tmp-cca-source-example
opencode export REAL_SESSION_ID > .tmp-cca-source-example/session.json
```

Use the actual host's legal existing provider configuration; no credentials need enter these commands or be printed. Collect the actual initial decoded system/tools prefix separately as `.tmp-cca-source-example/prefix.json` (not fabricated). For the legacy unified capture path, reuse the existing [corpus capture](corpus-capture.md) mechanism. The importer does not load extensions; live record-forward loads only the already-installed provider-profiles registration described above, not the corpus-capture extension or an agent session.

```sh
node scripts/cca-replay/import-trace.mjs --input .tmp-cca-source-example/session.json --prefix .tmp-cca-source-example/prefix.json --bindings .tmp-cca-source-example/bindings.json --out .tmp-cca-import-example --kind real --label cca-tiny-eqclass
node scripts/cca-replay/serve.mjs --fixture .tmp-cca-import-example/fixture.json --bindings .tmp-cca-import-example/runtime-bindings.json
```

The launcher prints an isolated run directory and loopback URL. `run.json` contains the actual base URL and PID, `server.log` contains only this server's log, and `capture/` contains requests for this lifecycle. Ctrl-C stops only its own child. The run directory is new on every launch; do not reuse capture directories on server restart.

For a unified corpus omit `--prefix`. `--bindings` is optional only when no dynamic values need rebinding. For OC, point a dedicated client config's OpenAI-compatible baseURL at `PRINTED_BASE_URL/v1`; disable unrelated title/summary model requests or collect them as separate traces. Unknown auxiliary requests fail deliberately; do not add an always-success fallback. The actual OC system prompt/tool schema must match the supplied recorded prefix.

Drive the same mount without a CLI host (Bash tools only):

```sh
node scripts/cca-replay/drive.mjs --url PRINTED_BASE_URL --fixture .tmp-cca-import-example/fixture.json --bindings .tmp-cca-import-example/runtime-bindings.json --cwd EXPLICIT_ISOLATED_WORKDIR --bash-tool bash --command-key command --allow-exec --api openai-completions --coverage PRIVATE_OPERATION_MANIFEST.json --out .tmp-cca-driver-example
```

`--api pi-messages` retains tool-error flags. Driver output is private and includes actual executions, tool results, per-operation assertions and an exhausted-trace probe. `events.jsonl` is appended before result assertions, retaining observed outputs even when a later mismatch fails; `report.json` exists only on success. The Bash working directory must resolve inside this repository. It does not itself assert CCA product state or filesystem semantics beyond what actual tools and supplied assertions demonstrate.

The manifest is a replay-test mapping, **not a CCA API definition**: `{"required":["init","get-next",...],"operations":[{"name":"init","call":0,"tool":"bash","commandIncludes":"actual recorded CLI subcommand","expectedExitCode":0,"outputIncludes":"actual observed output marker"}]}`. Call ordinals are zero-based across the transcript. Every required label must map to a genuinely executed call, with the exact tool and command substring, explicit expected exit code, optional output marker, observed result and matching transcript. Add multiple entries for repeated operations. The parent supplies final labels/command fragments after its actual interface settles; do not invent them. Without `--coverage`, the report explicitly says business coverage is unverified.

Create a *non-executable structural* publication sample only after private inspection:

```sh
node scripts/cca-replay/publish-sample.mjs --fixture .tmp-cca-import-example/fixture.json --out NEW_PUBLIC_SAMPLE.json
```

All free-text strings, IDs, commands, paths, names and values become stable placeholders; only protocol enums are retained. Source labels/hashes and private paths are omitted. `replayable:false` forbids mounting the sample. Manually review keys and remaining structure before publication: automatic substitution cannot certify that arbitrary user-chosen JSON keys or numeric data are non-sensitive.

## Real acceptance still required

Parent must provide a genuinely new tiny CCA→EqClass run with final assistant, all assistant toolCalls and actual toolResults, exact initial system/tool request context, source provenance, dynamic path/task bindings, CLI/tool-output formatting, settled CCA interface and operation-to-call manifest. Real host execution must then verify init/get-next/reserve/context/update/finish/recover/complete/export and product postconditions. Synthetic protocol tests, importing history and structural redaction cannot substitute for that run.
