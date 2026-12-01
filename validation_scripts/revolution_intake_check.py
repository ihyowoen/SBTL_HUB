#!/usr/bin/env python3
"""Reconcile a Revolution all-status export through 0.0C and the Stage A ledger.

Identity/byte checks only; never certify editorial judgment, evidence, or release.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def jsonl(path):
    with path.open(encoding='utf-8-sig') as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def index(rows, key, label):
    out = {}
    for row in rows:
        identity = row.get(key)
        require(isinstance(identity, str) and identity.strip(), f'{label}: missing {key}')
        require(identity not in out, f'{label}: duplicate {key}: {identity}')
        out[identity] = row
    return out


def reconcile(raw_path, expected_sha, coverage_path=None, frozen_path=None, decisions_path=None):
    hashes = {'raw': digest(raw_path)}
    require(hashes['raw'] == expected_sha.lower(), 'raw SHA-256 mismatch')
    raw = json.loads(raw_path.read_bytes())
    meta = raw['meta']
    require(meta.get('schema') == 'final_news_llm_input_v3_all_status', 'unsupported export schema: map explicitly before use')
    require(meta.get('status_filter') is None, 'filtered export is not the full population')
    require(meta.get('integrity_exclusion_enabled') is False, 'integrity exclusions must be disabled')
    arrays = ('stories', 'document_review_holds')
    require(all(isinstance(raw.get(name), list) for name in arrays), 'raw record arrays missing')
    articles, documents = [index(raw[name], 'story_id', name) for name in arrays]
    require(raw['summary'].get('story_count') == len(articles), 'raw story count mismatch')
    status_counts = collections.Counter(x.get('triage_status') for x in articles.values())
    recovery = []
    packet_count = 0
    for identity, row in articles.items():
        packets = row.get('source_packets')
        reasons = []
        if not isinstance(packets, list):
            reasons.append('packet_array_missing_or_malformed')
            packets = []
        urls = {p.get('url') for p in packets if isinstance(p, dict) and p.get('url')}
        packet_count += len(packets)
        if not packets or len(urls) == 0:
            reasons.append('source_packet_missing')
        if not row.get('primary_url') or row.get('primary_url') not in urls:
            reasons.append('primary_url_not_bound_to_packet')
        if row.get('source_count') != len(packets):
            reasons.append('source_count_packet_count_mismatch')
        declared = row.get('source_urls')
        if not isinstance(declared, list) or set(declared) != urls:
            reasons.append('declared_url_packet_set_mismatch')
        if not str(row.get('usable_text') or '').strip():
            reasons.append('usable_text_empty')
        if reasons:
            recovery.append({'story_id': identity, 'raw_array': 'stories', 'reasons': reasons})
    keys = {(name, i) for name in arrays for i in range(len(raw[name]))}
    counts = {'articles': len(articles), 'document_records': len(documents), 'source_packets': packet_count,
              'legacy_status_counts': dict(status_counts), 'article_document_id_overlap': len(articles.keys() & documents.keys()),
              'article_recovery_rows': len(recovery)}

    def locator(row, candidate, check_urls=False):
        loc = row.get('raw_locator') or {}
        kind, pos = loc.get('raw_array'), loc.get('raw_index')
        require(kind in arrays and type(pos) is int and (kind, pos) in keys, f'{candidate}: invalid original locator')
        item = raw[kind][pos]
        require(item['story_id'] == loc.get('original_story_id'), f'{candidate}: original ID/index mismatch')
        if check_urls:
            primary = item.get('primary_url') if kind == 'stories' else item.get('url')
            require(row.get('primary_url') == primary, f'{candidate}: primary URL changed')
            if kind == 'stories':
                require(set(row.get('source_urls', [])) == set(item.get('source_urls', [])), f'{candidate}: source URL set changed')
        return kind, pos

    if coverage_path or frozen_path or decisions_path:
        require(coverage_path is not None and frozen_path is not None, 'coverage and frozen input are both required')
        hashes.update(coverage=digest(coverage_path), frozen=digest(frozen_path))
        coverage = json.loads(coverage_path.read_bytes())
        original = index(coverage['original_input_ledger'], 'candidate_id', 'original ledger')
        expanded = index(coverage['source_universe_expansion_ledger'], 'candidate_id', 'expanded ledger')
        terminal = index(coverage['terminal_discovery_disposition_ledger'], 'candidate_id', 'discovery terminal ledger')
        require(terminal.keys() == expanded.keys(), 'discovery terminal/expanded identity sets differ')
        require(all(str(row.get('disposition') or '').strip() for row in terminal.values()), 'empty discovery disposition')
        frozen = index(jsonl(frozen_path), 'candidate_id', 'frozen input')
        with frozen_path.open('rb') as handle:
            frozen_refs = {json.loads(line)['candidate_id']: (i, hashlib.sha256(line.rstrip(b'\r\n')).hexdigest())
                           for i, line in enumerate(handle, 1) if line.strip()}
        require(frozen == expanded, 'frozen input differs from expanded ledger')
        mapped = {key: locator(row, key) for key, row in original.items()}
        require(len(mapped) == len(keys) and set(mapped.values()) == keys, 'original raw identities lost/duplicated')
        require(all(original[k].get('story_id') == raw[a][i]['story_id'] for k, (a, i) in mapped.items()), 'original ledger story ID mismatch')
        require({k for k, v in frozen.items() if v.get('origin') == 'original_input'} == original.keys(), 'frozen original identities differ')
        for key, row in frozen.items():
            if key in original:
                require(locator(row, key, True) == mapped[key], f'{key}: frozen locator changed')
            else:
                require(row.get('origin') == 'discovered' and not row.get('raw_locator'), f'{key}: invalid discovery origin')
        counts.update(original_rows=len(original), expanded_rows=len(expanded), discovered_rows=len(expanded)-len(original), terminal_rows=len(terminal))
        if decisions_path:
            hashes['decisions'] = digest(decisions_path)
            seen = set()
            for row in jsonl(decisions_path):
                key = row.get('story_id')
                require(key in frozen and key not in seen, f'{key}: unknown or duplicate Stage A decision')
                seen.add(key)
                require(row.get('source_origin') == frozen[key].get('origin'), f'{key}: Stage A origin changed')
                require(row.get('judgment_status') == 'COMPLETE' and str(row.get('ledger_decision') or '').strip(), f'{key}: non-terminal Stage A decision')
                if key in original:
                    require(locator(row, key) == mapped[key], f'{key}: Stage A locator changed')
                else:
                    loc = row.get('raw_locator') or {}
                    if loc:
                        require(set(loc) == {'formal_input_row', 'source_row_sha256'} and
                                (loc['formal_input_row'], loc['source_row_sha256']) == frozen_refs[key],
                                f'{key}: invalid discovered-input row binding')
            require(seen == frozen.keys(), 'Stage A decisions do not cover frozen input')
            counts['stage_a_decisions'] = len(seen)
    return {'status': 'PASS_IDENTITY_ONLY', 'hashes': hashes, 'counts': counts, 'source_recovery_ledger': recovery,
            'document_recovery_ids': list(documents), 'editorial_or_publication_authorized': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raw', type=Path)
    p.add_argument('--expected-raw-sha256', required=True)
    p.add_argument('--coverage', type=Path)
    p.add_argument('--frozen', type=Path)
    p.add_argument('--decisions', type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    try:
        report = reconcile(a.raw, a.expected_raw_sha256, a.coverage, a.frozen, a.decisions)
    except (ValueError, TypeError, KeyError, OSError) as e:
        print(json.dumps({'status': 'BLOCKED', 'reason': str(e)}, ensure_ascii=False))
        return 1
    if a.out:
        a.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k not in ('source_recovery_ledger', 'document_recovery_ids')}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
