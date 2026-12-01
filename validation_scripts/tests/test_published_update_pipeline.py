"""Native published-update regression: synthetic editorial evidence, real CLI gates.

The fixture is a separate temporary git repository.  No production data or Run4
approvals are changed; synthetic source quotes and reviewer identities establish
machine-contract behavior, not an actual independent editorial approval.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from validation_scripts.published_update_contract import canonical_card_sha256
from validation_scripts.tests import test_stage_a_v4_required_docs_authority as stage_a_fixture
from validation_scripts.tests.test_content_enrichment_delta_contract import audit as density_audit

ROOT = Path(__file__).resolve().parents[2]
FACT = ('Previously planned at 1 GWh; commercial production started in 2026 at 2 GWh; '
        'target remains subject to certification.')
FIELDS = ('title', 'sub', 'fact', 'gate', 'implication')
B_VALIDATORS = ('stage_artifact_contract_check.py', 'stage_lineage_contract_check.py', 'stage_b_evidence_gate.py')
BUCKETS = {'A': 'update_specs', 'B': 'draft_cards', 'C': 'accepted_fact_safe',
           '0.4': 'addable_merge_safe', '0.5': 'evidence_complete_and_source_claim_covered',
           '0.6': 'content_enriched_and_language_polished', '0.7': 'publish_ready',
           '0.8': 'github_merge_ready'}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


class UpdatePipelineFixture:
    """Build a complete, independently executable contract example."""
    candidate_full_ref = 'runs/candidate/cards.full.json'
    candidate_lean_ref = 'runs/candidate/cards.json'
    run_audit_ref = 'runs/run-audit.json'

    def __init__(self, root, *, legacy=False, correction=False, grouped=False):
        self.root = Path(root)
        for folder in ('scripts', 'validation_scripts', 'schemas', 'docs', 'contracts'):
            shutil.copytree(ROOT / folder, self.root / folder,
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        self.before = {
            'id': '2026-08-15_GLOBAL_01', 'date': '2026-08-15',
            'title': 'Synthetic storage production starts',
            'sub': 'The named production program has entered operation.',
            'fact': FACT, 'gate': 'Target remains subject to certification.',
            'implication': ['Certification remains the next confirmation point.'],
            'cat': 'technology', 'sub_cat': 'commercialization', 'signal': 'high', 'region': 'GL',
            'urls': ['https://example.test/original'], 'related': [],
            'event_fingerprint': {'company': 'Synthetic', 'event': 'production_start', 'event_date': '2026-08-15'},
            'date_role': {'event_date': '2026-08-15', 'publication_dates': ['2026-08-15'], 'representative_date': '2026-08-15', 'date_role': 'event_date',
                          'earliest_same_event_date_checked': True, 'event_date_source_url': 'https://example.test/original',
                          'event_date_source_quote': 'Synthetic production began on 2026-08-15.'},
            'related_lineage': {'status': 'PASS', 'relation_type': 'new_unrelated_event', 'related_ids': [], 'same_event_checked': True, 'earliest_same_event_date_checked': True, 'reason': 'Synthetic standalone production event.'},
        }
        if not legacy:
            self.before['source_spec_id'] = 'ORIGINAL_PUBLISHED_SPEC'
        after_fact = FACT.replace('at 2 GWh', 'at 2.5 GWh') if correction else FACT
        self.source = {
            'source_id': 'SRC1', 'source_url': 'https://example.test/official/source',
            'source_quote': ' '.join([self.before['title'], self.before['sub'], after_fact,
                                     self.before['gate'], self.before['implication'][0]]),
            'source_quote_status': 'official_material_quote_verified', 'fetched': True,
            'supports': list(FIELDS), 'source_type': 'official',
        }
        self.after = copy.deepcopy(self.before)
        self.after.update(fact=after_fact, fact_sources=[self.source],
                          urls=self.before['urls'] + [self.source['source_url']],
                          source_discovery_ledger=[{'query': 'Synthetic original official source search', 'status': 'completed'}],
                          source_diversity_status='PASS_OFFICIAL_OR_PRIMARY_SINGLE_SOURCE_EXCEPTION',
                          single_source_exception={'allowed': True, 'reason': 'Original official body evidence is the source of record.', 'scope_limits': 'Synthetic original event only; no independent corroboration claimed.'})
        self.write('data/cards.full.json', {'updated': '2026-08-15T00:00:00Z', 'cards': [self.before]})
        # Only this synthetic repository's baseline is committed, never the user's branch.
        self.git('init', '-q')
        self.git('config', 'user.name', 'Synthetic contract fixture')
        self.git('config', 'user.email', 'fixture@invalid')
        self.git('add', 'docs', 'data/cards.full.json')
        self.git('commit', '-q', '-m', 'Synthetic locked update baseline')
        self.lock = {'run_id': 'SYNTHETIC_PUBLISHED_UPDATE',
                     'base_main_commit_sha': self.git('rev-parse', 'HEAD'),
                     'base_full_blob_sha': self.git('rev-parse', 'HEAD:data/cards.full.json')}
        self.identity = {'operation_type': 'update_published_card', 'update_spec_id': 'UPDATE_SOURCE_001',
                         'target_card_id': self.before['id'],
                         'target_source_spec_id': self.before.get('source_spec_id'),
                         'contributor_story_ids': ['STORY_UPDATE_A', 'STORY_UPDATE_B'] if grouped else ['STORY_UPDATE_A'],
                         'baseline_card_sha256': canonical_card_sha256(self.before)}
        self.spec = dict(self.identity, update_actions=['correct_fact', 'add_source'] if correction else ['add_source'],
                         reason='Add the original official body evidence to the same published event.',
                         evidence_needed_for_stage_b=['Read the official source body and confirm the already published capacity and production stage.'])
        self.artifacts = {}
        self.build_a()
        self.build_author_and_review()
        self.build_later_stages()
        self.build_run_and_governance()
        self.build_run_audit()

    def command(self, *args):
        return subprocess.run(list(args), cwd=self.root, text=True, capture_output=True)

    def git(self, *args):
        process = self.command('git', *args)
        if process.returncode:
            raise AssertionError(process.stderr or process.stdout)
        return process.stdout.strip()

    def write(self, relative, payload):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        return digest(path)

    def read(self, relative):
        return json.loads((self.root / relative).read_text(encoding='utf-8'))

    def stage(self, stage, row, **top):
        payload = dict(self.lock, stage=stage, status='PASS', **top)
        payload[BUCKETS[stage]] = [copy.deepcopy(row)]
        self.artifacts[stage] = payload
        return payload

    def save_stage(self, stage):
        refs = {'B': 'runs/author/stage_b.partition.json', 'C': 'runs/review/stage_c.partition.json'}
        ref = refs.get(stage, f'runs/stage-{stage}.json')
        self.write(ref, self.artifacts[stage])
        return ref

    def build_a(self):
        artifact = stage_a_fixture.StageAV4RequiredDocsAuthorityTest().active_full_artifact()
        # Reinforcement is a terminal A decision, not a new strict selection.
        reinforcement = {'story_id': self.identity['contributor_story_ids'][0],
                         'baseline_match': [self.before['id']],
                         'reason': self.spec['reason'],
                         'reinforcement_type': 'add_source',
                         'reason_not_new_card': 'The official source concerns the exact published event.',
                         'notes': 'Synthetic original-source reinforcement fixture.'}
        ledger = artifact['decision_ledger'][0]
        ledger.update(story_id=reinforcement['story_id'], ledger_decision='existing_reinforcement',
                      editorial_bucket='existing_reinforcement', spec_id=None,
                      baseline_match=[self.before['id']], reason=self.spec['reason'])
        if len(self.identity['contributor_story_ids']) > 1:
            reinforcement['grouped_story_ids'] = self.identity['contributor_story_ids'][1:]
            artifact['decision_ledger'] = [dict(copy.deepcopy(ledger), story_id=sid) for sid in self.identity['contributor_story_ids']]
        artifact.update(self.lock, stage='A', status='PASS', strict_passed_spec=[],
                        existing_reinforcement=[reinforcement], update_specs=[copy.deepcopy(self.spec)],
                        baseline_count=1, story_count=len(self.identity['contributor_story_ids']),
                        original_status_counts={'kept':len(self.identity['contributor_story_ids'])})
        summary = artifact['summary']
        summary.update(strict_passed_spec_count=0, existing_reinforcement_count=1,
                       duplicate_or_reinforcement_count=1, update_spec_count=1,
                       anchor_class_counts={}, structural_lens_coverage_counts={},
                       decision_value_classification_counts={}, technology_validation_gap_ids=[],
                       total_ledger_count=len(self.identity['contributor_story_ids']), decision_ledger_count=len(self.identity['contributor_story_ids']))
        artifact['next_call_recommendation'].update(
            recommended_next_call='Stage B update research',
            recommended_input_universe='Stage A update_specs[] only',
            reason='Research a governed existing-card source reinforcement.')
        self.artifacts['A'] = artifact
        self.save_stage('A')

    def base_row(self):
        row = dict(copy.deepcopy(self.after), **copy.deepcopy(self.identity))
        row.update(card_after=copy.deepcopy(self.after),
                   related_evidence_review={'status': 'PASS', 'reason': 'Same published event; no new Related edge.'},
                   source_diversity_measure={'independent_owners': 1}, source_diversity_roles=['official'],
                   source_synthesis_applied=True, source_synthesis_fields=['fact'],
                   source_synthesis_audit={'status': 'PASS'},
                   single_source_exception={'allowed': True, 'reason': 'Original official body evidence is the source of record.', 'scope_limits': 'Synthetic original event only; no independent corroboration claimed.'},
                   single_source_exception_reason='The exact original official source establishes the existing fact.',
                   source_published_date='2026-08-15', visible_quote_date='2026-08-15')
        return row

    def build_author_and_review(self):
        row = self.base_row()
        row.update(evidence_package={
            'sources': [copy.deepcopy(self.source)],
            'source_discovery_ledger': copy.deepcopy(self.after['source_discovery_ledger']),
            'source_discovery_status': 'completed_verified_source_found',
            'single_source_exception': {'allowed': True, 'reason': 'Original official body evidence is the source of record.', 'scope_limits': 'Synthetic original event only; no independent corroboration claimed.'},
            'single_source_exception_reason': 'Original official body evidence is the source of record.'})
        b = self.stage('B', row, update_specs=[copy.deepcopy(self.spec)], strict_passed_spec=[],
                       strict_passed_spec_count=0, update_spec_count=1,
                       stage_b_accounting_matches_strict_passed_spec_count=True,
                       stage_b_accounting_matches_update_spec_count=True,
                       update_spec_binding_preserved=True, lineage_integrity_status='PASS',
                       stage_a_validity_guard_applied=True, superseded_lineage_mixed=False,
                       manual_integrated_rule_mixed=False, previous_run_output_mixed=False,
                       stage_a_support_sources_attempted=[self.source['source_url']],
                       source_independence_ledger=[{'owner':'synthetic official'}],
                       source_unique_url_count=1, source_unique_domain_count=1,
                       source_independent_owner_count=1, source_role_coverage=['official'],
                       source_synthesis_plan='Use original body evidence for the existing event.')
        self.save_stage('B')
        snapshot_sha = self.write('runs/author/comparison_card.json', self.before)
        recommendation = {'route':'update_published_card', 'target_kind':'published_card',
                          'target_id':self.before['id'], 'new_fact':'Original source body independently confirms the published capacity and stage.',
                          'reason':self.spec['reason'], 'baseline_comparison_ref':'comparison_card.json',
                          'target_snapshot_sha256':snapshot_sha}
        research = dict(self.identity, researcher_id='synthetic-researcher',
                        sources=[self.source], editorial_recommendation=recommendation,
                        claim_catalogue=[{'claim_id':'Q1','fact':self.source['source_quote'],
                                          'scope':'Synthetic original official report', 'source_ids':['SRC1']}])
        research['spec_id'] = self.spec['update_spec_id']
        self.write('runs/author/selection_spec.json', self.spec)
        research_sha = self.write('runs/author/research.json', research)
        claims = []
        for field in FIELDS:
            value = self.after[field]
            leaves = [(field,value)] if isinstance(value,str) else [(f'{field}.{i}',x) for i,x in enumerate(value)]
            for path, text in leaves:
                claims.append({'claim_id':path, 'field':path, 'start':0, 'end':len(text),
                               'text':text, 'text_sha256':hashlib.sha256(text.encode()).hexdigest(),
                               'source_ids':['SRC1'], 'research_claim_ids':['Q1'],
                               'evidence_locators':[{'source_id':'SRC1','source_url':self.source['source_url'],'locator':'Synthetic paragraph 1'}]})
        changed_fields = sorted(key for key in self.before.keys() | self.after.keys()
                                if self.before.get(key) != self.after.get(key) or (key in self.before)!=(key in self.after))
        writing = dict(self.identity, spec_id=self.spec['update_spec_id'], writer_id='synthetic-writer',
                       author_execution_id='synthetic-author', research_sha256=research_sha,
                       draft={key:copy.deepcopy(self.after[key]) for key in FIELDS},
                       card_after=copy.deepcopy(self.after), claims=claims,
                       editorial_recommendation=recommendation,
                       field_changes=[{'field':key,'before_present':key in self.before,'after_present':key in self.after,
                                       'before':self.before.get(key),'after':self.after.get(key),'source_ids':['SRC1']}
                                      for key in changed_fields])
        self.write('runs/author/writing.json', writing)
        self.write_author_checks()
        source_first_sha = self.write('runs/review/source_first.json',
                                      {'synthetic_fixture': True, 'assessment':'Original source examined before the candidate text.'})
        decision = dict(self.identity, spec_id=self.spec['update_spec_id'], reviewer='synthetic-independent-reviewer',
                        outcome='accepted_fact_safe', source_first_precheck={'path':'source_first.json','sha256':source_first_sha})
        decision_sha = self.write('runs/review/decision.json', decision)
        crow = copy.deepcopy(row)
        crow.update(spec_id=self.spec['update_spec_id'], source_story_ids=self.identity['contributor_story_ids'],
                    stage_b_lineage={'status':'PASS'}, update_acceptance_guard_applied=True,
                    accepted_pool_lineage_status='PASS', state='accepted_fact_safe', stage_c_only=True)
        c = self.stage('C', crow, update_acceptance_guard_applied=True, accepted_pool_lineage_status='PASS',
                       reviewer='synthetic-independent-reviewer', reviewer_separate_from_B_authors=True,
                       input_artifact_refs=self.handoff_hashes(), independent_decision_binding={'decision':{'sha256':decision_sha}})
        self.save_stage('C')
        self.write_review_receipt()
        self.write('runs/update-handoff.json', {'schema':'published_update_handoff_v1',
                                              'author_dir':'runs/author','review_dir':'runs/review'})

    def handoff_hashes(self):
        return {'stage_b_file_sha256':digest(self.root/'runs/author/stage_b.partition.json'),
                'writing_file_sha256':digest(self.root/'runs/author/writing.json'),
                'research_file_sha256':digest(self.root/'runs/author/research.json')}

    def write_author_checks(self):
        hashes = self.handoff_hashes()
        self.write('runs/author/checks.json', {
            'selection_sha256':digest(self.root/'runs/author/selection_spec.json'),
            'research_sha256':hashes['research_file_sha256'],
            'writing_sha256':hashes['writing_file_sha256'], 'stage_b_sha256':hashes['stage_b_file_sha256'],
            'validators':[{'validator':name,'subject_sha256':hashes['stage_b_file_sha256'],'exit_code':0}
                          for name in B_VALIDATORS]})

    def write_review_receipt(self):
        hashes = self.handoff_hashes()
        csha = digest(self.root/'runs/review/stage_c.partition.json')
        def entries(names, subject, prefix):
            result=[]
            for i,name in enumerate(names):
                log = f'{prefix}{i}.log'
                path=self.root/'runs/review'/log
                path.write_text('Synthetic contract fixture receipt, not a production review.\n',encoding='utf-8')
                result.append({'validator':name,'subject_sha256':subject,'exit_code':0,
                               'log':{'path':log,'sha256':digest(path)}})
            return result
        self.write('runs/review/native_receipt.json',dict(self.identity,
            spec_id=self.spec['update_spec_id'], reviewer='synthetic-independent-reviewer',outcome='accepted_fact_safe',
            input_binding=hashes,C={'sha256':csha},
            B_checks=entries(B_VALIDATORS,hashes['stage_b_file_sha256'],'b'),
            C_checks=entries(B_VALIDATORS[:2],csha,'c')))

    def build_later_stages(self):
        row=self.base_row()
        self.stage('0.4', dict(row,addability_outcome='update_merge_safe'), lineage_guard='PASS')
        claim_coverage={'status':'PASS','visible_fact':{'claim':self.after['fact'],'supported_by_source_ids':['SRC1']},'unsupported_visible_claim_count':0}
        self.stage('0.5', dict(row,claim_source_coverage=claim_coverage),lineage_integrity_status='PASS')
        audit=density_audit([],no_change=True,supported=4,reason='The already published body expresses the prior state, changed state, quantity and certification boundary; this update adds original-source evidence.')
        self.stage('0.6',dict(row,content_enriched=True,language_terminology_polished=True,content_enrichment_audit=audit),
                   upstream_lineage_integrity='PASS',lineage_and_anchor_guard='PASS')
        self.stage('0.7',dict(row,final_qc_gates={'status':'PASS'}),lineage_and_anchor_guard='PASS')
        self.stage('0.8',dict(row,merge_prep={'status':'PASS'},materialized_card_sha256=canonical_card_sha256(self.after)),
                   github_main_sync_gate={'status':'PASS','baseline_locked':True,'main_unchanged_since_locked_preflight':True,'silent_rebase_performed':False},
                   lineage_merge_gate={'final_qc_lineage_passed':True,'anchor_path_lineage_passed':True,'github_ready_allowed':True,'anchor_path_hold_count':0})
        for stage in ('0.4','0.5','0.6','0.7','0.8'):
            self.save_stage(stage)

    def build_run_and_governance(self):
        changes=[]
        for key in sorted(self.before.keys() | self.after.keys()):
            if key not in self.after:
                changes.append({'op':'remove','path':'/'+key})
            elif key not in self.before or self.after[key]!=self.before[key]:
                changes.append({'op':'replace' if key in self.before else 'add','path':'/'+key,'value':self.after[key]})
        stage_refs=[self.save_stage(stage) for stage in ('A','B','C','0.4','0.5','0.6','0.7')]
        self.operation={'id':self.before['id'],'update_spec_id':self.spec['update_spec_id'],
                        'contributor_story_ids':self.identity['contributor_story_ids'],
                        'baseline_card_sha256':self.identity['baseline_card_sha256'],
                        'editorial_handoff_ref':'runs/update-handoff.json','changes':changes,
                        'reason':self.spec['reason'],'stage_artifacts':stage_refs,
                        'evidence_refs':['runs/author/research.json']}
        if self.before.get('source_spec_id'):
            self.operation['source_spec_id']=self.before['source_spec_id']
        self.run=dict(self.lock,schema='card_run_v1',expected_before=1,expected_after=1,
                      output_updated='2026-08-16T00:00:00Z',operations={'insert':[],'update':[self.operation],'related_add':[]},
                      audit_refs=['runs/stage-0.8.json'], document_universe_manifest_ref='runs/0.0d.json',
                      coverage_discovery_ref='runs/0.0c.json', independent_completeness_ref='runs/0.7c.json')
        registry=self.read('docs/llm_prompts/v1/GOVERNANCE_LIFECYCLE_REGISTRY.json')
        active=set(registry['active_canonical'])|set(registry['active_named_prompts'])
        validators=set(registry['active_validator_contracts'])
        remediation=set(registry['open_remediations'])|set(registry['activation_required_migrations'])
        reference=set(registry['superseded'])|set(registry['reference_only'])
        total=len(active|validators|remediation|reference)
        self.write('runs/0.0d.json',dict(self.lock,stage='0.0D',status='PASS',repository_head_sha=self.lock['base_main_commit_sha'],
            canonical_full_blob_sha=self.lock['base_full_blob_sha'],docs_inventory_count=total,classified_count=total,
            active_full_read_count=len(active|validators|remediation),active_canonical_paths=sorted(active),
            active_validator_contract_paths=sorted(validators),applicable_remediation_or_migration=sorted(remediation),
            superseded_or_reference_paths=sorted(reference),unclassified_paths=[],unread_active_paths=[],unresolved_dependencies=[],
            unresolved_conflicts=[],unregistered_active_looking_paths=[],unresolved_rule_conflicts=[],incomplete_universe_defects=[],
            active_override_or_addendum_count=0,stage_a_embedded_news_value_verified=True,all_docs_files_read_or_parsed=True,stage_0_0c_authorized=True))
        axes=self.read('schemas/workflow-v4-coverage-axes.json')
        candidates=self.identity['contributor_story_ids']
        self.write('runs/0.0c.json',dict(self.lock,stage='0.0C',status='PASS',original_input_accounted=True,stage_a_authorized=True,
            document_universe_manifest_ref=self.run['document_universe_manifest_ref'],original_input_ledger=[{'candidate_id':sid} for sid in candidates],
            discovered_missing_candidates=[],baseline_follow_up_candidates=[],existing_card_reinforcements=[{'candidate_id':sid} for sid in candidates],
            existing_card_update_candidates=[],correction_or_reversal_candidates=[],treasure_rescue_candidates=[],
            regional_coverage_matrix={key:{'status':'searched'} for key in axes['regions']},
            topic_coverage_matrix={key:{'status':'searched'} for key in axes['topics']},searched_but_no_material_event_ledger=[],
            source_universe_expansion_ledger=[{'candidate_id':sid,'origin':'original_input'} for sid in candidates],must_report_candidate_ledger=[],
            known_unknowns=[],residual_coverage_risks=[],terminal_discovery_disposition_ledger=[{'candidate_id':sid,'disposition':'stage_a_universe'} for sid in candidates]))
        terminal={'stage':'A','status':'PASS','run_id':self.lock['run_id'],'governed_stage_a_ledger_ref':'runs/stage-A.json',
                  'terminal_identity_total':len(candidates),'terminal_identity_accounted':len(candidates),'open_identity_count':0,
                  'disposition_counts':{'existing_reinforcement':len(candidates)},
                  'terminal_decisions':[{'identity':sid,'disposition':'existing_reinforcement',
                                        'basis':'stage_a_checker:existing_reinforcement:'+sid,'terminal':True} for sid in candidates]}
        self.write('runs/terminal.json',terminal)
        self.write_completeness()
        self.write('runs/card-run.json',self.run)

    def write_completeness(self):
        total=len(self.identity['contributor_story_ids'])
        op_hash=canonical_hash(self.run['operations'])
        refs=list(dict.fromkeys(self.operation['stage_artifacts']+['runs/update-handoff.json']+
             sorted(str(path.relative_to(self.root)) for folder in ('runs/author','runs/review')
                    for path in (self.root/folder).glob('*.json'))))
        hashes={ref:digest(self.root/ref) for ref in refs}
        names=('universe_accounting','baseline_duplicate_reinforcement_followup','event_stage_lineage',
               'fact_claim_completeness','news_value_scoring_caps_urgency','exclusion_rescue_red_team')
        c=dict(self.lock,stage='0.7C',status='PASS_WITH_DECLARED_RESIDUAL_RISK',completeness_status='PASS_WITH_DECLARED_RESIDUAL_RISK',
            document_universe_manifest_ref=self.run['document_universe_manifest_ref'],coverage_discovery_ref=self.run['coverage_discovery_ref'],
            source_universe_accounted=True,regional_search_complete=True,topic_search_complete=True,baseline_follow_up_review_complete=True,
            review_pool_rescue_complete=True,must_report_candidates_accounted=True,material_exclusions=[],known_unknowns=[],
            residual_risks=['Synthetic fixture proves machine bindings, not an actual editorial review or global source completeness.'],
            reviewer_independence='SEPARATE_PASS',prompt_0_8_authorized=True,reviewer_id='synthetic-completeness-reviewer',
            authoring_actor_ids=['synthetic-researcher','synthetic-writer','synthetic-author'],six_round_contract='SIX_ROUND_OPERATION_BINDING_V1',
            reviewed_operations_sha256=op_hash,terminal_identity_ledger_ref='runs/terminal.json',
            terminal_identity_ledger_sha256=digest(self.root/'runs/terminal.json'),
            universe_accounting={'terminal_identity_total':total,'terminal_identity_accounted':total,'duplicate_identity_count':0,'missing_identity_count':0},
            stage_a_revalidation={'disposition_counts':{'existing_reinforcement':total}},
            reinforcement_dispositions=[{'candidate_identity':sid,
                'target_decisions':[{'target_kind':'published_card','target_id':self.before['id'],'disposition':'published_update',
                                     'update_spec_id':self.spec['update_spec_id'],'reason':self.spec['reason'],'checked_artifact_refs':['runs/stage-A.json']}]} for sid in self.identity['contributor_story_ids']],
            six_round_review=[{'round':i+1,'name':name,'status':'PASS','finding':'Synthetic fixture review record for machine-contract testing.',
                               'reviewed_operations_sha256':op_hash,'checked_artifact_refs':refs,'checked_artifact_sha256':hashes} for i,name in enumerate(names)],
            operation_freeze={'status':'PASS','insert_count':0,'update_count':1,'related_add_count':0,
                              'expected_before':1,'expected_after':1,'reviewed_operations_sha256':op_hash})
        self.write('runs/0.7c.json',c)

    def build_run_audit(self):
        # Capture native output bytes without replacing the fixture's locked baseline.
        # These review declarations are synthetic machine-test inputs, not approval.
        report_ref = 'runs/candidate/apply-report.json'
        process = self.native('scripts/apply_card_run.mjs', '--run', 'runs/card-run.json',
                              '--apply', '--output', self.candidate_full_ref,
                              '--lean-path', self.candidate_lean_ref, '--report', report_ref)
        if process.returncode:
            raise AssertionError(process.stdout + '\n' + process.stderr)
        report = self.read(report_ref)
        operations = self.run['operations']
        self.write(self.run_audit_ref, dict(self.lock,
            schema='card_run_audit_v1', status='PASS_WITH_DECLARED_RESIDUAL_RISK',
            audit_complete=True, reviewer_independence='SEPARATE_PASS',
            reviewer_id='synthetic-run-audit-reviewer',
            residual_risks=['Synthetic fixture proves machine bindings, not an actual independent editorial approval.'],
            document_universe_manifest_ref=self.run['document_universe_manifest_ref'],
            coverage_discovery_ref=self.run['coverage_discovery_ref'],
            independent_completeness_ref=self.run['independent_completeness_ref'],
            expected_before=self.run['expected_before'], expected_after=self.run['expected_after'],
            reviewed_operations_sha256=canonical_hash(operations),
            inserted_ids=[operation['card']['id'] for operation in operations['insert']],
            updated_ids=[operation['id'] for operation in operations['update']],
            related_additions=[{key:operation[key] for key in ('source_id', 'target_id', 'direction')}
                               for operation in operations['related_add']],
            zero_deletion_assertion=report['delete_count'] == 0,
            zero_related_remove_assertion=(report['related_remove_count'] == 0 and report['existing_related_preserved']),
            full_output_sha256=digest(self.root/self.candidate_full_ref),
            lean_output_sha256=digest(self.root/self.candidate_lean_ref)))
        self.run['audit_refs'].append(self.run_audit_ref)
        self.write('runs/card-run.json', self.run)

    def native(self, script, *args):
        program='node' if script.endswith('.mjs') else sys.executable
        if script == 'scripts/apply_card_run.mjs':
            args = (*args, '--base-main-sha', self.lock['base_main_commit_sha'])
        return self.command(program,script,*args)


class PublishedUpdatePipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='published-update-native-')
        self.addCleanup(self.temp.cleanup)
        self.fixture=UpdatePipelineFixture(self.temp.name)

    def assertPass(self, process):
        self.assertEqual(process.returncode,0,process.stdout+'\n'+process.stderr)
        return process

    def assertBlocked(self, process, pattern=None):
        self.assertNotEqual(process.returncode,0,process.stdout+'\n'+process.stderr)
        if pattern:
            self.assertRegex(process.stdout+'\n'+process.stderr,pattern)

    def test_native_update_path_passes_without_strict_promotion(self):
        f=self.fixture
        self.assertEqual(f.artifacts['A']['strict_passed_spec'],[])
        for stage in BUCKETS:
            with self.subTest(stage=stage):
                ref=f.save_stage(stage)
                self.assertPass(f.native('validation_scripts/stage_artifact_contract_check.py',stage,ref,'--formal-run-binding','runs/card-run.json'))
        for stage in ('A','B','C'):
            self.assertPass(f.native('validation_scripts/stage_lineage_contract_check.py','stage_'+stage.lower(),f.save_stage(stage)))
        self.assertPass(f.native('validation_scripts/stage_b_evidence_gate.py',f.save_stage('B')))
        self.assertPass(f.native('validation_scripts/editorial_handoff_check.py','runs/author','--review','runs/review'))
        self.assertPass(f.native('scripts/validate_card_run_stage_artifacts.mjs','--run','runs/card-run.json'))
        self.assertPass(f.native('scripts/validate_card_run_v4_hardening.mjs','--run','runs/card-run.json'))
        self.assertPass(f.native('scripts/apply_card_run.mjs','--run','runs/card-run.json','--apply','--skip-lean'))
        self.assertEqual(f.read('data/cards.full.json')['cards'],[f.after])
        merge_prep_ref = self.assertPass(f.native('scripts/validate_prompt_0_8_semantic_gate.mjs',
            '--run','runs/card-run.json','--full','data/cards.full.json','--ledger','runs/ids.json')).stdout.strip()
        self.assertEqual(merge_prep_ref, 'runs/stage-0.8.json')
        self.assertEqual(f.read('runs/ids.json'), {
            'schema':'prompt_0_8_current_run_id_ledger_v1',
            'ids':[f.before['id']], 'operation_ids':[f.before['id']]})
        for script, flags in (
            ('related_lifecycle_check.py', ['--require-contract']),
            ('evidence_qc_v8_check.py', []),
            ('date_role_freshness_check.py', ['--require-date-role']),
        ):
            self.assertPass(f.native('validation_scripts/'+script, 'data/cards.full.json', *flags, '--new-id-file','runs/ids.json'))
        self.assertPass(f.native('validation_scripts/stage_artifact_contract_check.py','0.8',merge_prep_ref))
        self.assertPass(f.native('scripts/lean_cards.mjs'))
        self.assertPass(f.native('scripts/lean_cards.mjs','--check'))
        self.assertPass(f.native('scripts/validate_card_run_audits_dispatch.mjs','--run','runs/card-run.json',
                                '--full','data/cards.full.json','--lean','public/data/cards.json'))
        self.assertPass(f.native('scripts/apply_card_run.mjs','--run','runs/card-run.json','--verify'))

    def test_final_run_audit_requires_exact_operations_and_output_bytes(self):
        f=self.fixture
        args=('--run','runs/card-run.json','--full',f.candidate_full_ref,'--lean',f.candidate_lean_ref)
        audit_refs=list(f.run['audit_refs'])
        f.run['audit_refs']=['runs/stage-0.8.json']
        f.write('runs/card-run.json',f.run)
        self.assertBlocked(f.native('scripts/validate_card_run_audits_dispatch.mjs',*args),
                           'BLOCKED_RUN_AUDIT_MISSING')
        f.run['audit_refs']=audit_refs
        f.write('runs/card-run.json',f.run)
        self.assertPass(f.native('scripts/validate_card_run_audits_dispatch.mjs',*args))

        reason=f.operation['reason']
        f.operation['reason']='Changed after the synthetic final run audit'
        f.write('runs/card-run.json',f.run)
        self.assertBlocked(f.native('scripts/validate_card_run_audits_dispatch.mjs',*args),
                           'BLOCKED_RUN_AUDIT_OPERATIONS_MISMATCH')
        f.operation['reason']=reason
        f.write('runs/card-run.json',f.run)
        for ref in (f.candidate_full_ref, f.candidate_lean_ref):
            with self.subTest(output=ref):
                path=f.root/ref
                original=path.read_bytes()
                # Semantically identical JSON must still invalidate its exact-byte audit.
                path.write_bytes(original+b'\n')
                self.assertBlocked(f.native('scripts/validate_card_run_audits_dispatch.mjs',*args),
                                   'BLOCKED_RUN_AUDIT_OUTPUT_MISMATCH')
                path.write_bytes(original)

    def test_legacy_target_without_original_spec_passes(self):
        with tempfile.TemporaryDirectory(prefix='legacy-update-native-') as root:
            f=UpdatePipelineFixture(root,legacy=True)
            self.assertIsNone(f.identity['target_source_spec_id'])
            self.assertNotIn('source_spec_id',f.after)
            self.assertPass(f.native('scripts/validate_card_run_v4_hardening.mjs','--run','runs/card-run.json'))
            self.assertPass(f.native('scripts/apply_card_run.mjs','--run','runs/card-run.json','--apply','--skip-lean'))
            self.assertEqual(f.read('data/cards.full.json')['cards'],[f.after])
            self.assertPass(f.native('scripts/validate_prompt_0_8_semantic_gate.mjs','--run','runs/card-run.json','--ledger','runs/ids.json'))

    def test_two_contributors_share_one_reviewed_fact_correction(self):
        with tempfile.TemporaryDirectory(prefix='grouped-update-native-') as root:
            f=UpdatePipelineFixture(root,correction=True,grouped=True)
            self.assertEqual(len(f.operation['contributor_story_ids']),2)
            self.assertNotEqual(f.before['fact'],f.after['fact'])
            self.assertPass(f.native('scripts/validate_card_run_v4_hardening.mjs','--run','runs/card-run.json'))
            self.assertPass(f.native('scripts/apply_card_run.mjs','--run','runs/card-run.json','--apply','--skip-lean'))
            self.assertEqual(f.read('data/cards.full.json')['cards'],[f.after])

    def test_changed_target_and_contributors_block(self):
        f=self.fixture
        for field,value in [('target_card_id','UNREVIEWED_TARGET'),('contributor_story_ids',['UNREVIEWED_STORY'])]:
            with self.subTest(field=field):
                original=copy.deepcopy(f.artifacts['0.7'])
                f.artifacts['0.7'][BUCKETS['0.7']][0][field]=value
                f.save_stage('0.7')
                f.write_completeness()
                self.assertBlocked(f.native('validation_scripts/card_run_v4_binding_hardening.py','--run','runs/card-run.json'))
                f.artifacts['0.7']=original;f.save_stage('0.7')

    def test_stale_independent_c_cannot_cover_changed_research(self):
        f=self.fixture
        research=f.read('runs/author/research.json')
        research['research_note']='Changed after independent review'
        research_sha=f.write('runs/author/research.json',research)
        writing=f.read('runs/author/writing.json')
        writing['research_sha256']=research_sha
        f.write('runs/author/writing.json',writing)
        f.write_author_checks()
        self.assertPass(f.native('validation_scripts/editorial_handoff_check.py','runs/author'))
        f.write_completeness()
        self.assertBlocked(f.native('validation_scripts/card_run_v4_binding_hardening.py','--run','runs/card-run.json'), 'C input hash mismatch')

    def test_unreviewed_delta_and_no_op_cannot_publish(self):
        f=self.fixture
        before=copy.deepcopy(f.operation['changes'])
        for changes in ([{'op':'replace','path':'/title','value':'Unreviewed title'}],
                        [{'op':'replace','path':'/title','value':f.before['title']}],
                        [{'op':'replace','path':'/source_spec_id','value':'MUTATED_ORIGIN'}]):
            with self.subTest(changes=changes):
                f.operation['changes']=changes;f.write('runs/card-run.json',f.run)
                f.write_completeness()
                self.assertBlocked(f.native('validation_scripts/card_run_v4_binding_hardening.py','--run','runs/card-run.json'))
        f.operation['changes']=before

    def test_changed_operations_invalidate_six_round_review(self):
        f=self.fixture
        f.operation['reason']='Changed after six-round review'
        f.write('runs/card-run.json',f.run)
        self.assertBlocked(f.native('scripts/validate_card_run_stage_artifacts.mjs','--run','runs/card-run.json'), 'OPERATIONS_MISMATCH')

    def test_current_policy_cannot_opt_out_into_historical_update(self):
        f=self.fixture
        for field in ('update_spec_id','contributor_story_ids','baseline_card_sha256','editorial_handoff_ref'):
            f.operation.pop(field)
        f.write('runs/card-run.json',f.run)
        self.assertBlocked(f.native('validation_scripts/card_run_v4_binding_hardening.py','--run','runs/card-run.json'),
                           'locked published-update policy requires native update proposal binding')

    def test_six_round_review_must_hash_the_exact_reviewed_content(self):
        f=self.fixture
        for omitted in ('runs/stage-0.7.json','runs/author/research.json'):
            with self.subTest(omitted=omitted):
                f.write_completeness()
                complete=f.read('runs/0.7c.json')
                for round_ in complete['six_round_review']:
                    round_['checked_artifact_refs'].remove(omitted)
                    del round_['checked_artifact_sha256'][omitted]
                f.write('runs/0.7c.json',complete)
                self.assertBlocked(f.native('validation_scripts/card_run_v4_binding_hardening.py','--run','runs/card-run.json'))

    def test_same_id_different_final_card_invalidates_08(self):
        f=self.fixture
        self.assertPass(f.native('scripts/apply_card_run.mjs','--run','runs/card-run.json','--apply','--skip-lean'))
        candidate=f.read('data/cards.full.json')
        candidate['cards'][0]['title']='Changed while retaining the same canonical ID'
        f.write('data/cards.full.json',candidate)
        self.assertBlocked(f.native('scripts/validate_prompt_0_8_semantic_gate.mjs','--run','runs/card-run.json','--ledger','runs/ids.json'))


if __name__=='__main__':
    unittest.main()
