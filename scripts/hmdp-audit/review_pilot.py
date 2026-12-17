"""Offline check against the current local Java API docs. No service or LLM access."""
import argparse
import hashlib
import json
from pathlib import Path

import yaml

from platform_pilot import ROOT, align_blog_contract, load_suite
from app.cases.contract_review import path_audit, readback_plan
from app.models.documents import StoredRequirementDocument
from app.requirements.api_discovery import ApiDiscoveryService


def audit(project):
    docs = (project / 'docs/api').resolve()
    manifest = ROOT / 'evals/datasets/baseline_v1/manifest-v1.2.yaml'
    catalog = {}
    hashes = {}
    for item in yaml.safe_load(manifest.read_text(encoding='utf-8'))['operations']:
        source = (docs / item['source_reference']).resolve()
        if not source.is_relative_to(docs):
            raise ValueError('Document outside API catalog')
        data = source.read_bytes()
        text = data.decode('utf-8')
        document = StoredRequirementDocument(
            document_id=item['operation_id'], filename=source.name, format='md',
            media_type='text/markdown', content=text, char_count=len(text),
            line_count=len(text.splitlines()), sha256=hashlib.sha256(data).hexdigest())
        key = item['method']+' '+item['path']
        matched, = [op for op in ApiDiscoveryService().discover(document) if op.operation_key == key]
        catalog[key] = matched
        hashes[key] = document.sha256
    cases = load_suite()
    def findings(case):
        blocked, notes = path_audit(case, catalog[case.requirement_id])
        return dict(case=case.case_id, blocked=sorted(blocked), notes=notes) if blocked or notes else None
    reads = {key: plans for key, op in catalog.items() if (plans := readback_plan(op, catalog.values()))}
    return dict(operations=len(catalog), cases=len(cases), source_sha256=hashes,
                original=[row for case,_ in cases if (row := findings(case))],
                aligned=[row for case,_ in cases if (row := findings(align_blog_contract(case)))],
                readback_candidates=reads)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    options = parser.parse_args()
    result = audit(options.project)
    with options.output.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2)
    print({k: v for k,v in result.items() if k!='source_sha256'})
