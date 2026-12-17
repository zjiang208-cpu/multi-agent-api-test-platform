"""Summarize saved paired HTTP traces and price every attempt including invalid outputs."""
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'output/hmdp-multi-20261216'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def time_estimate(paths, bills):
    """Flash tariff checked 2026-12-16. Assume cache misses and peak for ambiguous boundaries."""
    china = timezone(timedelta(hours=8))
    starts, ends, periods = [], [], Counter()
    micro_cny = 0
    for path, bill in zip(paths, bills, strict=True):
        end = (datetime.fromisoformat(bill['finished_utc']).astimezone(china)
               if bill.get('finished_utc') else datetime.fromtimestamp(path.stat().st_mtime, china))
        start = (datetime.fromisoformat(bill['started_utc']).astimezone(china)
                 if bill.get('started_utc') else end - timedelta(seconds=bill['seconds']))
        starts.append(start)
        ends.append(end)
        # Weekday holidays without an independently verified calendar stay conservatively priced.
        peak = start.date() != end.date() or (start.weekday() < 5 and any(
            start.hour < stop and end.hour >= begin for begin, stop in ((9,12),(14,18))))
        periods['peak_or_uncertain' if peak else 'off_peak'] += 1
        micro_cny += (bill['prompt_tokens'] + 4 * bill['completion_tokens']) * (2 if peak else 1)
    return dict(start_beijing=min(starts).isoformat(timespec='seconds'),
                end_beijing=max(ends).isoformat(timespec='seconds'), periods=periods,
                timestamps_inferred=sum('finished_utc' not in b for b in bills),
                no_cache_estimate_cny=micro_cny/1_000_000)


def index(run, arm):
    cases = [item for item in run['cases'] if item['arm'] == arm]
    result = {(item['key'], item['id']): item for item in cases}
    if len(cases) != len(result) or not cases:
        raise ValueError('Empty arm or duplicate case identifier')
    return result


def summarize():
    paths = sorted(ROOT.glob('bill-*.json'))
    bills = [read(p) for p in paths]
    if any(row['status'] == 'reserved' for row in bills):
        raise ValueError('Incomplete usage record')
    total = sum(row['charged_upper'] for row in bills)
    if total > 2_000_000:
        raise ValueError('Over budget')
    runs = {}
    for name in ('control', 'blog-order', 'type-cache'):
        saved = read(ROOT / (name+'-check.json'))
        original = read(ROOT / (name+'.json'))['platform'][0]
        run = saved['platform'][0]
        if not (saved['rows_restored'] and saved['redis_empty'] and run['variant'] == name
                and run['scenario']['cleanup'] == 'passed'):
            raise ValueError('Invalid variant or failed cleanup')
        if original['pin'] != run['pin'] or original['scenario']['status'] != run['scenario']['status']:
            raise ValueError('Scenario reproduction failed')
        for arm in 'ABCD':
            if {k:v['status'] for k,v in index(original,arm).items()} != {
                    k:v['status'] for k,v in index(run,arm).items()}:
                raise ValueError('Baseline not reproducible')
        runs[name] = run
    if len({x['pin'] for x in runs.values()}) != 1:
        raise ValueError('Differing inputs')
    arms = {}
    for arm in ('A', 'B', 'C', 'D', 'B_fixed'):
        normal = index(runs['control'], arm)
        summary = dict(total=len(normal), operations=len({k for k,_ in normal}),
                       assertions=sum(c['assertions'] for c in normal.values()),
                       failed_assertions=sum(len(c['failed']) for c in normal.values()),
                       normal_status=Counter(c['status'] for c in normal.values()),
                       normal_failures=[i for (_,i),c in normal.items() if c['status']!='passed'])
        for name in ('blog-order', 'type-cache'):
            changed = index(runs[name], arm)
            if changed.keys() != normal.keys():
                raise ValueError('Unpaired input')
            summary[name] = [i for (k,i),c in normal.items()
                             if c['status']=='passed' and changed[k,i]['status']=='failed']
        arms[arm] = summary
    arms['E'] = dict(single_api_base='D', scenario={
        name: dict(status=r['scenario']['status'], cleanup=r['scenario']['cleanup'],
                   failures=[s['step'] for s in r['scenario']['steps'] if s['status']!='passed'])
        for name,r in runs.items()})
    return dict(calls=len(bills), usage=Counter(row['status'] for row in bills),
                time_estimate=time_estimate(paths, bills),
                input_tokens=sum(row['prompt_tokens'] for row in bills),
                output_tokens=sum(row['completion_tokens'] for row in bills),
                upper_cny=total/1_000_000, response_models=Counter(row['response_model'] for row in bills),
                explicit_versions=[v for v in {r['model_version'] for r in bills} if v],
                fingerprints=Counter(row['system_fingerprint'] for row in bills), arms=arms)


if __name__ == '__main__':
    print(json.dumps(summarize(), ensure_ascii=False, indent=2))
