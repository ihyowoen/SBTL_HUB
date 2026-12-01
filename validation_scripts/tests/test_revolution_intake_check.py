"""Regression fixtures for the Revolution raw/0.0C/Stage A identity boundary."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from validation_scripts.revolution_intake_check import digest, reconcile


class RevolutionIntakeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.raw = {
            'meta': {'schema': 'final_news_llm_input_v3_all_status', 'status_filter': None,
                     'integrity_exclusion_enabled': False},
            'summary': {'story_count': 2},
            'stories': [
                {'story_id': 'original-1', 'triage_status': 'DROPPED', 'primary_url': 'https://example.com/one',
                 'source_urls': ['https://example.com/one'], 'source_count': 1,
                 'source_packets': [{'url': 'https://example.com/one'}], 'usable_text': ''},
                {'story_id': 'original-2', 'triage_status': 'KEEP', 'primary_url': 'https://example.com/two',
                 'source_urls': ['https://example.com/two'], 'source_count': 1,
                 'source_packets': [{'url': 'https://example.com/two'}], 'usable_text': 'excerpt'}
            ],
            'document_review_holds': [{'story_id': 'document-1', 'url': 'https://example.com/document'}]
        }
        self.expanded = [
            {'candidate_id': key, 'origin': 'original_input', 'primary_url': url, 'source_urls': urls,
             'raw_locator': {'raw_array': arr, 'raw_index': pos, 'original_story_id': original}}
            for key, url, urls, arr, pos, original in [
                ('A', 'https://example.com/one', ['https://example.com/one'], 'stories', 0, 'original-1'),
                ('B', 'https://example.com/two', ['https://example.com/two'], 'stories', 1, 'original-2'),
                ('D', 'https://example.com/document', [], 'document_review_holds', 0, 'document-1')]
        ] + [{'candidate_id': 'N', 'origin': 'discovered'}]
        self.original = [
            {'candidate_id': r['candidate_id'], 'story_id': r['raw_locator']['original_story_id'],
             'raw_locator': copy.deepcopy(r['raw_locator'])}
            for r in self.expanded if r['origin'] == 'original_input']
        self.decisions = [
            {'story_id': r['candidate_id'], 'source_origin': r['origin'], 'raw_locator': copy.deepcopy(r.get('raw_locator', {})),
             'judgment_status': 'COMPLETE', 'ledger_decision': 'support_source_only'} for r in self.expanded]

    def run_fixture(self):
        raw, coverage, frozen, decisions = [self.root / name for name in ('raw.json', 'coverage.json', 'frozen.jsonl', 'decisions.jsonl')]
        raw.write_text(json.dumps(self.raw), encoding='utf-8')
        coverage.write_text(json.dumps({'original_input_ledger': self.original,
                                      'source_universe_expansion_ledger': self.expanded,
                                      'terminal_discovery_disposition_ledger': [
                                          {'candidate_id': r['candidate_id'], 'disposition': 'carried'} for r in self.expanded]}), encoding='utf-8')
        frozen.write_text(''.join(json.dumps(r) + '\n' for r in self.expanded), encoding='utf-8')
        decisions.write_text(''.join(json.dumps(r) + '\n' for r in self.decisions), encoding='utf-8')
        return reconcile(raw, digest(raw), coverage, frozen, decisions)

    def test_all_status_and_documents_preserved(self):
        report = self.run_fixture()
        self.assertEqual(report['counts']['original_rows'], 3)
        self.assertEqual(report['counts']['stage_a_decisions'], 4)
        self.assertEqual(report['source_recovery_ledger'][0]['story_id'], 'original-1')
        self.assertFalse(report['editorial_or_publication_authorized'])

    def test_filtered_export_blocks(self):
        self.raw['meta']['status_filter'] = ['KEEP']
        with self.assertRaisesRegex(ValueError, 'filtered export'):
            self.run_fixture()

    def test_silent_omission_even_when_derived_ledgers_agree_blocks(self):
        self.original.pop(0)
        self.expanded.pop(0)
        self.decisions.pop(0)
        with self.assertRaisesRegex(ValueError, 'original raw identities lost'):
            self.run_fixture()

    def test_duplicate_raw_id_blocks(self):
        self.raw['stories'][1]['story_id'] = 'original-1'
        with self.assertRaisesRegex(ValueError, 'duplicate story_id'):
            self.run_fixture()

    def test_primary_source_swap_blocks(self):
        self.expanded[0]['primary_url'] = 'https://example.com/two'
        with self.assertRaisesRegex(ValueError, 'primary URL changed'):
            self.run_fixture()

    def test_original_locator_swap_blocks(self):
        self.decisions[0]['raw_locator'] = copy.deepcopy(self.expanded[1]['raw_locator'])
        with self.assertRaisesRegex(ValueError, 'Stage A locator changed'):
            self.run_fixture()

    def test_missing_stage_a_decision_blocks(self):
        self.decisions.pop()
        with self.assertRaisesRegex(ValueError, 'Stage A decisions do not cover'):
            self.run_fixture()

    def test_discovered_exact_frozen_row_binding(self):
        row_hash = hashlib.sha256(json.dumps(self.expanded[-1]).encode()).hexdigest()
        self.decisions[-1]['raw_locator'] = {'formal_input_row': 4, 'source_row_sha256': row_hash}
        self.assertEqual(self.run_fixture()['status'], 'PASS_IDENTITY_ONLY')
        self.decisions[-1]['raw_locator']['source_row_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'invalid discovered-input row binding'):
            self.run_fixture()


if __name__ == '__main__':
    unittest.main()
