#!/usr/bin/env python3
"""Check exact per-candidate research/writing/B/C custody, not editorial truth."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
from validation_scripts import published_update_contract as _updates
from validation_scripts.stage_b_evidence_gate import native_accounting_findings

FIELDS = ('title', 'sub', 'fact', 'gate', 'implication')
MATERIAL_FIELDS = FIELDS + ('urls', 'fact_sources', 'date', 'related', 'cat', 'signal', 'related_evidence_review', 'source_discovery_ledger')
B_CHECKS = {'stage_artifact_contract_check.py', 'stage_lineage_contract_check.py', 'stage_b_evidence_gate.py'}
C_CANONICAL_BUCKETS = ('accepted_fact_safe', 'revise_required', 'rejected', 'support_source_only', 'deferred_review_pool')
C_LEGACY_BUCKETS = ('accepted_fact_safe_with_warnings', 'review_pool_deferred')
C_BUCKETS = C_CANONICAL_BUCKETS + C_LEGACY_BUCKETS


def native_c_alias_findings(payload):
    native = 'update_acceptance_guard_applied' in payload or any(
        _updates.is_published_update(row)
        for key in C_BUCKETS for row in (payload.get(key, []) if isinstance(payload.get(key, []), list) else [payload.get(key)]))
    if not native:
        return []
    errors = []
    for key in C_LEGACY_BUCKETS:
        if payload.get(key) not in (None, [], {}):
            errors.append(f'native published update requires canonical C dispositions; populated alias {key} is not allowed')
    for key in C_CANONICAL_BUCKETS:
        if key in payload and (not isinstance(payload[key], list) or any(not isinstance(row, dict) for row in payload[key])):
            errors.append(f'native C {key} must be an array of objects')
    ids = [row.get('update_spec_id') for key in C_CANONICAL_BUCKETS
           for row in (payload.get(key, []) if isinstance(payload.get(key, []), list) else [])
           if _updates.is_published_update(row)]
    if any(not isinstance(identity, str) or not identity for identity in ids) or len(ids) != len(set(ids)):
        errors.append('native C update identity must occur exactly once across every disposition')
    return errors


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def canonical_sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def same_json(left, right):
    """JSON value equality distinguishes booleans from numeric metadata."""
    return _updates.json_equal(left, right)


def audit(author, review=None, historical=False):
    names = {'research': 'research.json', 'writing': 'writing.json', 'selection': 'selection_spec.json', 'B': 'stage_b.partition.json', 'checks': 'checks.json'}
    docs = {k: read(author / n) for k, n in names.items()}
    hashes = {k: sha(author / n) for k, n in names.items()}
    r, w, s, b, checks = (docs[k] for k in ('research', 'writing', 'selection', 'B', 'checks'))
    native_update = _updates.is_published_update(s)
    identity_key = 'update_spec_id' if native_update else 'spec_id'
    sid = s.get(identity_key)
    need(bool(sid) and r.get(identity_key) == w.get(identity_key) == sid, 'research/writing/selection identity mismatch')
    if native_update:
        need(not historical, 'native update handoff cannot use historical audit as authority')
        accounting = native_accounting_findings(b)
        need(not accounting, '; '.join(accounting))
        need(b.get('stage') == 'B' and b.get('update_specs') == [s] and b.get('strict_passed_spec', []) == [], 'B update selection differs from exact submitted spec')
        for label, obj in [('selection', s), ('research', r), ('writing', w)]:
            findings = _updates.update_identity_findings(obj, label)
            need(not findings, '; '.join(findings))
            need(_updates.identity_matches(obj, s), label + ' update binding differs from selection')
    else:
        need(b.get('stage') == 'B' and b.get('strict_passed_spec') == [s], 'B selection differs from exact submitted spec')
    drafts = b.get('draft_cards', [])
    draft_key = 'update_spec_id' if native_update else 'source_spec_id'
    need(len(drafts) == 1 and drafts[0].get(draft_key) == sid, 'B draft identity mismatch')
    draft = drafts[0]
    if native_update:
        findings = _updates.update_identity_findings(draft, 'B draft')
        need(not findings, '; '.join(findings))
        need(_updates.identity_matches(draft, s), 'B update binding differs from selection')
        need(isinstance(w.get('card_after'), dict) and same_json(w['card_after'], draft.get('card_after')), 'writing/B full card_after mismatch')
    need(all(k in w['draft'] and k in draft and w['draft'][k] == draft[k] for k in FIELDS), 'writing/B visible copy mismatch')
    need((same_json(r.get('sources'), draft.get('fact_sources')) if native_update else r.get('sources') == draft.get('fact_sources')) and bool(r.get('sources')), 'research/B source catalogue mismatch')
    sources = {x['source_id']: x for x in r['sources']}
    need(len(sources) == len(r['sources']), 'duplicate source identity')
    for k, key in [('research','research_sha256'), ('B','stage_b_sha256'), ('writing','writing_sha256')]:
        for obj in (checks, w, b):
            if key in obj:
                need(obj[key] == hashes[k], f'{key} mismatch')
    records = checks.get('validators', checks.get('checks'))
    if isinstance(records, dict):
        records = [dict(v, validator=k) for k, v in records.items()]
    need(isinstance(records, list) and {x.get('validator') for x in records} == B_CHECKS and len(records) == len(B_CHECKS), 'B native receipts missing or duplicated')
    for x in records:
        need(x.get('subject_sha256') == hashes['B'] and type(x.get('exit_code', x.get('exit'))) is int and x.get('exit_code', x.get('exit')) == 0, 'B native receipt stale or failed')
    gaps = []
    if not r.get('researcher_id') or not w.get('writer_id'):
        gaps.append('explicit researcher/writer role identities absent')
    if any(checks.get(key) != hashes[k] for k,key in [('research','research_sha256'),('writing','writing_sha256'),('B','stage_b_sha256')]):
        gaps.append('checks receipt does not bind all three exact artifacts')
    if checks.get('selection_sha256') not in (hashes['selection'], canonical_sha(s)):
        gaps.append('checks receipt lacks an exact selection binding')
    if w.get('research_sha256') != hashes['research']:
        gaps.append('writer has no direct exact research hash binding')
    claims = w.get('claims', [])
    if not claims:
        gaps.append('no structured claim-span catalogue; field-level locators are not equivalent')
    else:
        if historical:
            need(claims == r.get('claims'), 'historical research/writing claim catalogue mismatch')
        else:
            catalogue = r.get('claim_catalogue', [])
            anchors = {x['claim_id']: x for x in catalogue}
            need(anchors and len(anchors) == len(catalogue), 'research claim catalogue missing or duplicated')
            for claim in catalogue:
                need(claim.get('fact') and claim.get('scope') and claim.get('source_ids') and set(claim['source_ids']) <= sources.keys(), 'research fact/scope/source missing')
            for claim in claims:
                refs = claim.get('research_claim_ids', [])
                need(refs and set(refs) <= anchors.keys(), 'writing claim not bound to research anchor')
                need(set(claim['source_ids']) <= {s for ref in refs for s in anchors[ref]['source_ids']}, 'writing exceeds research source authority')
        ids = set()
        covered = {}
        for c in claims:
            cid = c['claim_id']; field = c['field']; v = w['draft']
            need(cid not in ids, 'duplicate claim identity'); ids.add(cid)
            for part in field.split('.'):
                v = v[int(part)] if isinstance(v, list) else v[part]
            need(isinstance(v, str) and type(c['start']) is int and type(c['end']) is int and 0 <= c['start'] < c['end'] <= len(v), 'invalid claim span')
            need(v[c['start']:c['end']] == c['text'] and hashlib.sha256(c['text'].encode()).hexdigest() == c['text_sha256'], 'claim span/hash mismatch')
            refs = c['source_ids']; locs = c['evidence_locators']
            need(bool(refs) and len(set(refs)) == len(refs) and set(refs) == {x['source_id'] for x in locs} and set(refs) <= sources.keys(), 'claim source binding mismatch')
            need(all(x.get('locator') and x.get('source_url') == sources[x['source_id']]['source_url'] for x in locs), 'claim locator missing or URL mismatch')
            covered.setdefault(field, set()).update(range(c['start'], c['end']))
        for field in FIELDS:
            value = w['draft'][field]
            leaves = [(field, value)] if isinstance(value, str) else [(f'{field}.{i}', x) for i,x in enumerate(value)]
            for path, text in leaves:
                need(isinstance(text, str) and all(i in covered.get(path, set()) for i,ch in enumerate(text) if not ch.isspace()), 'visible claim span coverage incomplete: ' + path)
    recommendation = r.get('editorial_recommendation')
    if not recommendation:
        gaps.append('no explicit research recommendation and target kind')
    else:
        route = recommendation.get('route'); kind = recommendation.get('target_kind'); target = recommendation.get('target_id')
        valid = {'new_card': 'none', 'distinct_follow_up': 'published_card_or_current_candidate', 'program_lineage': 'published_card_or_current_candidate', 'reinforce_current_candidate': 'current_candidate', 'update_published_card': 'published_card'}
        need(route in valid and (kind == valid[route] or valid[route] == 'published_card_or_current_candidate' and kind in ('published_card','current_candidate')), 'invalid recommendation route/target kind')
        need((kind == 'none' and target is None) or (kind != 'none' and isinstance(target, str) and target.strip()), 'missing or invalid recommendation target')
        need(all(isinstance(recommendation.get(k),str) and recommendation[k].strip() for k in ('new_fact','reason','baseline_comparison_ref')), 'research recommendation incomplete')
        need(w.get('editorial_recommendation') == recommendation, 'writer silently changed recommendation')
        if native_update:
            need(route == 'update_published_card' and kind == 'published_card' and target == s.get('target_card_id'), 'update recommendation differs from selected published target')
        if route in ('reinforce_current_candidate', 'update_published_card'):
            snapshot = author / 'comparison_card.json'
            need(snapshot.is_file() and sha(snapshot) == recommendation.get('target_snapshot_sha256'), 'exact reinforcement target snapshot missing or mismatched')
            before = read(snapshot)
            target_key = 'id' if kind == 'published_card' else 'source_spec_id'
            need(before.get(target_key) == target, 'reinforcement target identity mismatch')
            delta = w.get('field_changes')
            need(isinstance(delta,list) and delta and all(x.get('field') and 'before' in x and 'after' in x and ((not same_json(x['before'], x['after']) if native_update else x['before'] != x['after']) or native_update and x.get('before_present') != x.get('after_present')) and x.get('source_ids') and set(x['source_ids']) <= sources.keys() for x in delta), 'reinforcement field delta/evidence absent')
            after = draft['card_after'] if native_update else draft
            if native_update:
                need(_updates.canonical_card_sha256(before) == s.get('baseline_card_sha256'), 'update baseline card hash mismatch')
                for field in ('id', 'source_spec_id'):
                    need((field in before) == (field in after) and before.get(field) == after.get(field), 'update cannot mutate canonical identity/provenance')
                need(before.get('source_spec_id') == s.get('target_source_spec_id'), 'update original source identity mismatch')
                expected = {k for k in before.keys() | after.keys() if (k in before) != (k in after) or not same_json(before.get(k), after.get(k))}
                need(all(type(x.get('before_present')) is bool and type(x.get('after_present')) is bool and x['before_present'] == (x['field'] in before) and x['after_present'] == (x['field'] in after) for x in delta), 'update delta must bind exact field presence')
            else:
                expected = {k for k in MATERIAL_FIELDS if before.get(k) != draft.get(k)}
            need(len(delta) == len(expected) and {x['field'] for x in delta} == expected, 'reinforcement material delta incomplete or overdeclared')
            need(all((same_json(x['before'], before.get(x['field'])) and same_json(x['after'], after.get(x['field']))) if native_update else (x['before'] == before.get(x['field']) and x['after'] == after.get(x['field'])) for x in delta), 'reinforcement before/after values mismatch')
    outcome = 'C_PENDING'
    if review:
        c, decision, receipt = [read(review / name) for name in ('stage_c.partition.json','decision.json','native_receipt.json')]
        if native_update:
            aliases = native_c_alias_findings(c)
            need(not aliases, '; '.join(aliases))
        need(c.get('stage') == 'C' and all(c.get(k) == b.get(k) and b.get(k) for k in ('run_id','base_main_commit_sha','base_full_blob_sha')), 'C run/baseline binding mismatch')
        binding = {'stage_b_file_sha256':hashes['B'],'writing_file_sha256':hashes['writing'],'research_file_sha256':hashes['research']}
        for obj in (c.get('input_artifact_refs',{}), receipt.get('input_binding',{})):
            need(all(obj.get(k) == v for k,v in binding.items()), 'C input hash mismatch; review is stale')
        need(decision.get(identity_key) == receipt.get(identity_key) == sid, 'C decision candidate mismatch')
        cb = c.get('independent_decision_binding',{})
        need(cb.get('decision',{}).get('sha256') == sha(review / 'decision.json') and receipt.get('C',{}).get('sha256') == sha(review/'stage_c.partition.json'), 'C decision/receipt file mismatch')
        reviewer = decision.get('reviewer')
        need(reviewer and reviewer == c.get('reviewer') == receipt.get('reviewer', reviewer) and reviewer not in (w.get('author_execution_id'), r.get('author_execution_id'), r.get('researcher_id'), w.get('writer_id')) and c.get('reviewer_separate_from_B_authors') is True, 'C reviewer identity/independence declaration mismatch')
        outcome = decision.get('outcome')
        need(outcome in C_BUCKETS and receipt.get('outcome') == outcome, 'C disposition mismatch')
        rows = [(k,x) for k in C_BUCKETS for x in c.get(k,[])]
        need(len(rows) == 1 and rows[0][0] == outcome and rows[0][1].get(draft_key) == sid, 'C candidate accounting mismatch')
        need(all(rows[0][1].get(k) == draft.get(k) for k in MATERIAL_FIELDS), 'C altered reviewed visible copy or evidence')
        if native_update:
            reviewed = rows[0][1]
            findings = _updates.update_identity_findings(reviewed, 'C reviewed update')
            need(not findings, '; '.join(findings))
            need(_updates.identity_matches(reviewed, draft) and same_json(reviewed.get('card_after'), draft.get('card_after')), 'C altered full reviewed update or target/contributor binding')
        for key, expected, subject in [('B_checks', B_CHECKS, hashes['B']), ('C_checks', B_CHECKS - {'stage_b_evidence_gate.py'}, sha(review/'stage_c.partition.json'))]:
            entries = receipt.get(key, [])
            need(len(entries) == len(expected) and {x.get('validator') for x in entries} == expected, 'independent native receipts missing or duplicated')
            for x in entries:
                need(x.get('subject_sha256') == subject and type(x.get('exit_code')) is int and x['exit_code'] == 0, 'independent native receipt stale or failed')
                log = x.get('log', {})
                path = review / Path(log['path']).name
                need(path.is_file() and sha(path) == log.get('sha256'), 'independent native log hash mismatch')
        pre = decision.get('source_first_precheck')
        if pre:
            path = review / Path(pre['path']).name
            need(path.is_file() and sha(path) == pre.get('sha256'), 'source-first record hash mismatch')
        else:
            gaps.append('current C decision lacks a directly hash-bound source-first record')
    if gaps and not historical:
        raise ValueError('; '.join(gaps))
    return {'status':'HISTORICAL_BINDING_ONLY' if historical else 'PASS_HANDOFF_BINDING_ONLY','spec_id':sid,'hashes':hashes,'source_count':len(sources),'claim_count':len(claims),'recorded_C_outcome':outcome,'open_requirements':gaps,'native_receipts_replayed_by_this_checker':False,'publication_authorized':False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('author',type=Path)
    p.add_argument('--review',type=Path)
    p.add_argument('--historical-audit',action='store_true',help='read-only historical compatibility; never authorizes a new stage')
    a = p.parse_args()
    try:
        report = audit(a.author,a.review,a.historical_audit)
    except (ValueError,KeyError,TypeError,IndexError,OSError,AttributeError) as e:
        print(json.dumps({'status':'BLOCKED','reason':str(e)},ensure_ascii=False));return 1
    print(json.dumps(report,ensure_ascii=False,indent=2));return 0


if __name__ == '__main__':
    raise SystemExit(main())
