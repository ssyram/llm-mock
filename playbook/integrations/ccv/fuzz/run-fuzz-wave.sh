#!/usr/bin/env bash
# Bounded independent axes; one seed failure stops only that axis's later cases.
set -euo pipefail
source "$(dirname "$BASH_SOURCE")"/../ccv-env.sh
snapshot_ensure
EXECUTE=0
SEEDS="1"
SIZES="16 32"
AXES="graph order requests versions callkind illegal worker"
while [ "$#" -gt 0 ]; do
  case "$1" in
    --execute) EXECUTE=1; shift ;;
    --seeds) SEEDS="$2"; shift 2 ;;
    --sizes) SIZES="$2"; shift 2 ;;
    --axes) AXES="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
WAVE_OUT="${CCV_FUZZ_WAVE_OUT:-$CCV_MOCK_ROOT/fuzz/results/fuzz/v2-$(date +%Y%m%dT%H%M%S)}"
mkdir "$WAVE_OUT"
export WAVE_OUT EXECUTE SEEDS SIZES AXES SNAPSHOT_DIR X86_RUNTIME CCV_MOCK_ROOT
python3 - <<'PY'
import concurrent.futures, json, os, pathlib, subprocess, sys
root=pathlib.Path(os.environ['CCV_MOCK_ROOT'])/'fuzz'
wave=pathlib.Path(os.environ['WAVE_OUT'])
execute=os.environ['EXECUTE']=='1'

def axis_runs(axis):
    rows=[]
    stopped=False
    for seed in os.environ['SEEDS'].split():
        for size in os.environ['SIZES'].split():
            name=f'{axis}-s{seed}-n{size}'
            plan=wave/f'plan-{name}.json'
            subprocess.run([sys.executable,str(root/'fuzz_plan.py'),'--axis',axis,'--seed',seed,
                            '--nodes',size,'--out',str(plan)],check=True)
            row={'run':name,'state':'planned','source':str(plan)}
            if stopped:
                row['state']='skipped-axis-first-failure'
            elif execute:
                out=wave/name
                command=[sys.executable,str(root/'fuzz_lane.py'),'--plan',str(plan),'--output',str(out),
                         '--fsm-bin',os.environ['X86_RUNTIME']+'/oi/bin/mcp-server-fsm',
                         '--snapshot',os.environ['SNAPSHOT_DIR']]
                with (wave/f'{name}.log').open('x') as log:
                    result=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT)
                verdict=json.loads((out/'verdict.json').read_text()) if (out/'verdict.json').exists() else {}
                row.update(state='passed' if result.returncode==0 and verdict.get('passed') else 'failed',
                           exit_code=result.returncode,verdict=str(out/'verdict.json'))
                stopped=row['state']=='failed'
            rows.append(row)
    return rows

with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    groups=list(pool.map(axis_runs,os.environ['AXES'].split()))
rows=[row for group in groups for row in group]
summary={'generator':'ccv-fuzz/2','mode':'execute' if execute else 'plan','runs':rows,
         'planned':len(rows),'executed':sum(r['state'] in ('passed','failed') for r in rows),
         'passed':sum(r['state']=='passed' for r in rows),'failed':sum(r['state']=='failed' for r in rows),
         'skipped':sum(r['state'].startswith('skipped') for r in rows)}
(wave/'wave.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
sys.exit(1 if summary['failed'] or summary['skipped'] else 0)
PY
