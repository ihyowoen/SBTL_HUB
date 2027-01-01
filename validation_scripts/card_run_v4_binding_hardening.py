#!/usr/bin/env python3
from __future__ import annotations
import argparse, copy, hashlib, json, os, re, subprocess, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from validation_scripts import content_enrichment_core as _content_core
from validation_scripts import content_semantic_atoms as _semantic_atoms
from validation_scripts import content_claim_relations as _claim_relations
from validation_scripts import published_update_contract as _updates
REGISTRY = ROOT / "docs/llm_prompts/v1/GOVERNANCE_LIFECYCLE_REGISTRY.json"
COVERAGE_AXES_PATH = Path(os.environ.get(
    "WORKFLOW_V4_COVERAGE_AXES_PATH",
    str(ROOT / "schemas/workflow-v4-coverage-axes.json"),
)).resolve()
ALIASES = {"a":"A","stage_a":"A","0.1":"A","b":"B","stage_b":"B","0.2":"B","c":"C","stage_c":"C","0.3":"C","0.4":"0.4","0.5":"0.5","0.6":"0.6","0.7":"0.7"}
BUCKETS = {"A":["strict_passed_spec","update_specs"],"B":["draft_cards","draft_card"],"C":["accepted_fact_safe"],"0.4":["addable_merge_safe"],"0.5":["evidence_complete_and_source_claim_covered"],"0.6":["content_enriched_and_language_polished"],"0.7":["publish_ready"]}
STAGES = tuple(BUCKETS)
ALLOWED_RELATED_ADD_TYPES = {"distinct_follow_up", "program_lineage"}
ALLOWED_STAGE_A_TERMINAL_DISPOSITIONS = {
    "legacy_keep",
    "strict_passed_spec",
    "candidate_review_pool",
    "watchlist_context_pool",
    "watchlist_or_support_context",
    "reject_or_support_only_pool",
    "rejected",
    "existing_reinforcement",
    "existing_reinforcement_or_same_event",
    "reinforcement",
    "support_source_only",
    "split_parent_decomposed",
}
STAGE_A_GOVERNED_POOLS = (
    "legacy_keep",
    "strict_passed_spec",
    "candidate_review_pool",
    "watchlist_context_pool",
    "reject_or_support_only_pool",
    "rejected",
    "existing_reinforcement",
    "support_source_only",
)
IDENTITY_ROOT = "source_spec_id"
VISIBLE_COPY_FIELDS = _content_core.VISIBLE_COPY_FIELDS
CONTENT_BASELINE_ORDER = ("0.5", "0.4", "C")
EVIDENCE_BASELINE_ORDER = ("0.5", "0.4", "C", "B")
SOURCE_CONTAINERS = ("fact_sources", "source_discovery_ledger")
SOURCE_SUPPORT_KEYS = ("visible_claim_support", "visible_fields_supported", "visible_supports", "supports")
CONTENT_BASELINE_STRATEGY = _content_core.CONTENT_BASELINE_STRATEGY
PROMPT_06_PATH = "docs/llm_prompts/v1/08_PROMPT_0_6_Content_Polish.md"
PRESENTATION_HTML_TAG_RE = _content_core.PRESENTATION_HTML_TAG_RE
ARRAY_INDEX_RE = re.compile(r"^(?:0|[1-9]\d*)$")
QUANT_SIGNAL_RE = _semantic_atoms.QUANT_SIGNAL_RE
# Quote verification applies only to literal source excerpts. Editorial claims
# (including ambiguous free-form evidence_text) remain bound package metadata;
# preserving that metadata must never let it supply its own grounding facts.
GROUNDING_QUOTE_TEXT_KEYS = ("source_quote", "quote", "source_excerpt", "excerpt")
EVIDENCE_TEXT_KEYS = (
    "source_quote", "quote", "claim", "source_claim", "claim_text",
    "visible_claim", "evidence_text", "source_excerpt", "excerpt",
)
EVIDENCE_VERIFICATION_KEYS = (
    "source_quote_status", "quote_status", "claim_status", "evidence_status",
    "fetch_status", "resolved_article_matches_quote", "fetched",
    "headline_only", "rss_or_snippet_only", "claim_use", "evidence_role",
)
USABLE_QUOTE_STATUSES = {
    "body_quote_verified",
    "official_material_quote_verified",
    "document_quote_verified",
}
FETCH_METADATA_KEYS = {
    "fetched", "fetched_at", "checked_at", "body", "body_text",
    "document_text", "official_material_text",
}
NON_REALIZED_CHANGED_STATE_PREFIX_RE = _semantic_atoms.NON_REALIZED_CHANGED_STATE_PREFIX_RE
TENTATIVE_CHANGED_STATE_PREFIX_RE = _semantic_atoms.TENTATIVE_CHANGED_STATE_PREFIX_RE
NON_REALIZED_CHANGED_STATE_SUFFIX_RE = _semantic_atoms.NON_REALIZED_CHANGED_STATE_SUFFIX_RE
CLAUSE_BOUNDARY_RE = _semantic_atoms.CLAUSE_BOUNDARY_RE
COORDINATING_NEW_SUBJECT_RE = _semantic_atoms.COORDINATING_NEW_SUBJECT_RE
CLAUSE_NEGATION_RE = _semantic_atoms.CLAUSE_NEGATION_RE
FACTUAL_IDENTITY_TOKEN_RE = re.compile(
    r"\b(?:[A-Z][A-Za-z0-9&._-]{2,}|[a-z][A-Za-z0-9&._-]*[A-Z][A-Za-z0-9&._-]*|[A-Z]{2,}[A-Z0-9&._-]*)\b"
)
MULTIWORD_PROPER_IDENTITY_RE = re.compile(
    r"\b(?P<proper>"
    r"(?:[A-Z][A-Za-z0-9&._-]{1,}|[a-z][A-Za-z0-9&._-]*[A-Z][A-Za-z0-9&._-]*)\s+"
    r"(?:Corp(?:oration)?|Group|AG|Ltd|LLC|Inc|Co|PLC)"
    r")\b"
)
LOCATION_PHRASE_RE = re.compile(
    r"\b(?:at|in|near|from|to|with|by)\s+(?:the\s+)?([A-Za-z][A-Za-z0-9&._-]{2,})\b",
    re.IGNORECASE,
)
KOREAN_IDENTITY_RE = re.compile(
    r"(?<![가-힣])([가-힣]{2,}(?:공장|시설|법인|시|도|군|구|읍|면|리))(?![가-힣])"
)
DIGIT_LEADING_NAMED_SUBJECT_RE = re.compile(
    r"(?<![A-Za-z0-9])(?P<subject>[0-9]+[A-Z][A-Za-z0-9&._-]*)\s+"
    r"(?=(?:may|might|could|can|will|shall|would|should|must|"
    r"is|are|was|were|has|have|had|does|do|did|"
    r"start(?:ed|ing)?|begin|began|begun|commence(?:d)?|approve(?:d)?|"
    r"delay(?:ed)?|complete(?:d)?|resume(?:d)?|restart(?:ed)?|"
    r"suspend(?:ed)?|cancel(?:led|ed)?|sign(?:ed)?|launch(?:ed)?|ship(?:ped|ping)?|"
    r"capacity|output|revenue|profit|sales|investment|cost|margin)\b)"
)
COMMON_NOUN_COORDINATED_SUBJECT_RE = re.compile(
    r"\b(?P<group>"
    r"(?:the|a|an|this|that|these|those)\s+"
    r"(?:(?:[A-Za-z][A-Za-z0-9&._-]*\s+){0,2})"
    r"[A-Za-z][A-Za-z0-9&._-]*"
    r"(?:"
    r"\s*(?:,\s*|and\s+|or\s+|&\s*)"
    r"(?:(?:the|a|an|this|that|these|those)\s+)?"
    r"(?:(?:[A-Za-z][A-Za-z0-9&._-]*\s+){0,2})"
    r"[A-Za-z][A-Za-z0-9&._-]*"
    r")+"
    r")\s+"
    r"(?=(?:may|might|could|can|will|shall|would|should|must|"
    r"is|are|was|were|has|have|had|does|do|did)\b)",
    re.IGNORECASE,
)
COMMON_NOUN_SUBJECT_RE = re.compile(
    r"\b(?P<subject>(?:the|a|an|this|that|these|those)\s+"
    r"(?:(?:[A-Za-z][A-Za-z0-9&._-]*\s+){0,2}?)"
    r"(?P<head>[A-Za-z][A-Za-z0-9&._-]*))\s+"
    r"(?=(?:may|might|could|can|will|shall|would|should|must|"
    r"is|are|was|were|has|have|had|does|do|did|"
    r"start(?:ed|ing)?|begin|began|begun|commence(?:d)?|approve(?:d)?|"
    r"delay(?:ed)?|complete(?:d)?|resume(?:d)?|restart(?:ed)?|"
    r"suspend(?:ed)?|cancel(?:led|ed)?|sign(?:ed)?|launch(?:ed)?|ship(?:ped|ping)?)\b)",
    re.IGNORECASE,
)
FACTUAL_IDENTITY_STOPWORDS = {
    "the","this","that","these","those","project","capacity","investment",
    "production","commercial","previously","target","site","plant","facility",
    "company","according","battery","energy","market","supply","demand","source",
    "usd","eur","gbp","krw","cny","rmb","jpy","aud","cad","chf","hkd","sgd",
    "mw","gw","gwh","mwh","kwh","tpa","kt","mt","sqm","km","tons","tonnes",
    "january","february","march","april","may","june","july","august",
    "september","october","november","december",
}
FACTUAL_PREDICATE_RE = re.compile(
    r"\b(?:uses?|using|contains?|containing|includes?|including|comprises?|"
    r"relies\s+on|sources?|supplies?|owns?|operates?|employs?|produces?|"
    r"manufactures?|recycles?|acquires?|acquired|selects?|selected|"
    r"partners?\s+with|partnered\s+with|contracts?\s+with|contracted\s+with|"
    r"built\s+with|made\s+with|located\s+in|based\s+in|powered\s+by)"
    r"\s+(?P<tail>[^.;:!?]{1,120})",
    re.IGNORECASE,
)
GENERIC_FACTUAL_PREDICATE_RE = re.compile(
    r"(?:"
    r"\b(?:and|but|while|whereas)\s+"
    r"(?:(?P<subject_after_connector>"
    r"(?:it|they|he|she|we|you|this|that|these|those)"
    r"|(?:the\s+)?(?:[A-Z][A-Za-z0-9&._-]{1,}|[a-z][A-Za-z0-9&._-]*[A-Z][A-Za-z0-9&._-]*)"
    r")\s+)?"
    r"(?P<verb_after_connector>[A-Za-z][A-Za-z-]{2,}(?:s|ed|ing))\b"
    r"\s+(?P<tail_after_connector>[^.;:!?]{1,120})"
    r"|(?:^|[.;:!?]\s*)"
    r"(?P<subject>(?:[A-Z][A-Za-z0-9&._-]{2,}|[a-z][A-Za-z0-9&._-]*[A-Z][A-Za-z0-9&._-]*))\s+"
    r"(?P<verb_after_subject>[A-Za-z][A-Za-z-]{2,}(?:s|ed|ing))\b"
    r"\s+(?P<tail_after_subject>[^.;:!?]{1,120})"
    r")",
)
SENTENCE_PROPER_FACTUAL_RE = re.compile(
    r"(?:^|[.;:!?]\s+)"
    r"(?!(?i:the|a|an|this|that|these|those)\b)"
    r"(?P<sentence_proper_subject>"
    r"(?:[A-Z][A-Za-z0-9&._-]{1,}|[a-z][A-Za-z0-9&._-]*[A-Z][A-Za-z0-9&._-]*)"
    r"(?:\s+[A-Z][A-Za-z0-9&._-]{1,}){0,3}"
    r"(?:(?:'s|’s)\s+[A-Za-z][A-Za-z0-9&._-]{1,})?"
    r")\s+"
    r"(?P<sentence_proper_verb>[A-Za-z][A-Za-z-]{1,})\b"
    r"(?:\s+(?P<sentence_proper_tail>[^.;:!?]{1,120}))?"
    r"(?=[.;:!?]|$)",
)
SENTENCE_PRONOUN_FACTUAL_RE = re.compile(
    r"(?:^|[.;:!?]\s+)"
    r"(?P<sentence_pronoun>it|they|he|she|we|you|this|that|these|those)\s+"
    r"(?P<sentence_pronoun_verb>[A-Za-z][A-Za-z-]{1,})\b"
    r"(?:\s+(?P<sentence_pronoun_tail>[^.;:!?]{1,120}))?"
    r"(?=[.;:!?]|$)",
    re.IGNORECASE,
)
EXPLICIT_SUBJECT_FACTUAL_PREDICATE_RE = re.compile(
    r"\b(?:and|but|while|whereas)\s+"
    r"(?P<explicit_subject>"
    r"(?:it|they|he|she|we|you|this|that|these|those)"
    r"|(?:the\s+)?[A-Za-z][A-Za-z0-9&._-]{1,}"
    r")\s+"
    r"(?P<explicit_verb>[A-Za-z][A-Za-z-]{1,})\b"
    r"\s+(?P<explicit_tail>[^.;:!?]{1,120})",
    re.IGNORECASE,
)
MODAL_FACTUAL_PREDICATE_RE = re.compile(
    r"\b(?:can|could|may|might|will|would|must|should|shall)\s+"
    r"(?:not\s+)?(?P<verb>[A-Za-z][A-Za-z-]+)\b"
    r"\s+(?P<tail>[^.;:!?]{1,120})",
    re.IGNORECASE,
)
COMMA_PARTICIPIAL_FACTUAL_RE = re.compile(
    r",\s*(?!(?:using|containing|including)\b)"
    r"(?P<verb>[A-Za-z][A-Za-z-]{2,}ing)\b"
    r"\s+(?P<tail>[^.;:!?]{1,120})",
    re.IGNORECASE,
)
DETERMINER_SENTENCE_FACTUAL_RE = re.compile(
    r"(?:^|[.;:!?]\s+)"
    r"(?P<sentence_subject>"
    r"(?:the|a|an|this|that|these|those)\s+"
    r"(?:(?:[A-Za-z][A-Za-z0-9&._-]*)\s+){0,2}?"
    r"[A-Za-z][A-Za-z0-9&._-]*"
    r")\s+"
    r"(?P<sentence_verb>[A-Za-z][A-Za-z-]{1,})\b"
    r"(?:\s+(?P<sentence_tail>[^.;:!?]{1,120}))?"
    r"(?=[.;:!?]|$)",
    re.IGNORECASE,
)
COMMA_INDEPENDENT_FACTUAL_RE = re.compile(
    r",\s*"
    r"(?P<comma_subject>"
    r"(?:the|a|an|this|that|these|those)\s+"
    r"(?:(?:[A-Za-z][A-Za-z0-9&._-]*)\s+){0,2}?"
    r"[A-Za-z][A-Za-z0-9&._-]*"
    r")\s+"
    r"(?P<comma_verb>[A-Za-z][A-Za-z-]{1,})\b"
    r"(?:\s+(?P<comma_tail>[^.;:!?]{1,120}))?"
    r"(?=[.;:!?]|$)",
    re.IGNORECASE,
)
CONTRACTED_AUX_FACTUAL_RE = re.compile(
    r"(?:^|[.;:!?]\s+)"
    r"(?P<contracted_subject>"
    r"(?:it|they|he|she|we|you|this|that|these|those)"
    r"|(?:the|a|an|this|that|these|those)\s+"
    r"(?:(?:[A-Za-z][A-Za-z0-9&._-]*)\s+){0,2}?[A-Za-z][A-Za-z0-9&._-]*"
    r"|[A-Z][A-Za-z0-9&._-]{1,}(?:\s+[A-Z][A-Za-z0-9&._-]{1,}){0,3}"
    r")\s+"
    r"(?P<contracted_aux>is|are|was|were|has|have|had|does|do|did)n['’]t\b"
    r"(?:\s+(?P<contracted_tail>[^.;:!?]{1,120}))?"
    r"(?=[.;:!?]|$)",
    re.IGNORECASE,
)
FACTUAL_CONTENT_WORD_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9_-]{1,}\b|[가-힣]{2,}")
FACTUAL_CONTENT_STOPWORDS = FACTUAL_IDENTITY_STOPWORDS | {
    "and","or","but","yet","with","from","into","onto","over","under","through",
    "for","per","via","in","on","at","to","by","of","as","if","up","no","so",
    "its","their","our","his","her","new","same","current",
    "planned","approved","started","delayed","completed","commercial","remains",
    "remain","will","would","could","may","might","uses","using","contains",
    "containing","includes","including","comprises","relies","sources","supplies",
    "owns","operates","employs","produces","manufactures","recycles","acquires",
    "acquired","selects","selected","partners","partnered","contracts","contracted",
    "built","made","located","based","powered",
    "am","is","are","was","were","be","been","being",
    "has","have","had","do","does","did",
    "begin","began","begun","commence","commenced","resume","resumed",
    "restart","restarted","suspend","suspended","cancel","cancelled","canceled",
    "sign","signed","launch","launched","ship","shipped","shipping",
}
DIMENSION_CANONICAL_SIGNAL_RES = {
    "prior_state": {
        "prior_state": re.compile(r"\b(?:previous(?:ly)?|prior|earlier|before|formerly|versus|vs\.?|compared\s+with|year[- ]ago|last\s+year)\b|(?:이전|종전|기존|직전|전년|과거|당초)", re.IGNORECASE),
    },
    "changed_state": {
        "production_operation": re.compile(r"\b(?:commercial\s+production|commission(?:ed|ing)?|operational|in\s+operation|produc(?:ing|ed))\b|(?:상업생산|가동|양산)", re.IGNORECASE),
        "construction": re.compile(r"\b(?:broke\s+ground|groundbreak(?:ing)?|under\s+construction|construction\s+(?:began|started|commenced|completed|is\s+underway))\b|(?:착공|건설\s*(?:중(?!단|지)|시작|완료))", re.IGNORECASE),
        "shipment_launch": re.compile(r"\b(?:ship(?:ped|ping)?|launch(?:ed)?)\b|(?:출하|출시)", re.IGNORECASE),
        "commencement": re.compile(r"\b(?:start(?:ed|ing)?|begin|began|begun|commence(?:d|ment)?)\b|(?:개시|시작)", re.IGNORECASE),
        "completion": re.compile(r"\b(?:complete(?:d)?)\b|(?:완공)", re.IGNORECASE),
        "ramp": re.compile(r"\b(?:ramp(?:ed|ing)?|ramp[- ]?up)\b|(?:증설|램프업)", re.IGNORECASE),
        "restart": re.compile(r"\b(?:resume(?:d)?|restart(?:ed)?)\b|(?:재개|재가동)", re.IGNORECASE),
        "suspension": re.compile(r"\b(?:suspend(?:ed)?)\b|(?:중단|중지)", re.IGNORECASE),
        "delay": re.compile(r"\b(?:delay(?:ed)?)\b|(?:지연)", re.IGNORECASE),
        "cancellation": re.compile(r"\b(?:cancel(?:led|ed)?)\b|(?:취소)", re.IGNORECASE),
        "approval": re.compile(r"\b(?:approve(?:d)?)\b|(?:승인)", re.IGNORECASE),
        "agreement": re.compile(r"\b(?:sign(?:ed)?)\b|(?:체결)", re.IGNORECASE),
    },
    "boundary_or_uncertainty": {
        "plan_target": re.compile(r"\b(?:plan(?:ned)?|target(?:ed)?|proposal|proposed)\b|(?:계획|목표|제안)", re.IGNORECASE),
        "expectation_estimate": re.compile(r"\b(?:expect(?:ed)?|estimate(?:d)?|forecast|guidance)\b|(?:예정|전망|추정)", re.IGNORECASE),
        "uncertain_conditional": re.compile(r"\b(?:preliminary|may|might|could|subject\s+to|not\s+yet)\b|(?:잠정|가능성|미확정|아직)", re.IGNORECASE),
        "reported_attribution": re.compile(r"\b(?:reported|according\s+to)\b|(?:보도)", re.IGNORECASE),
    },
    "transmission_path": {
        "causal": re.compile(r"\b(?:because|due\s+to|therefore|driv(?:e|es|en)|lead(?:s|ing)?\s+to|impact(?:s|ed)?|affect(?:s|ed)?)\b|(?:때문|영향)", re.IGNORECASE),
        "demand_supply": re.compile(r"\b(?:demand|supply|supply\s+chain)\b|(?:수요|공급(?!가액))", re.IGNORECASE),
        "economics": re.compile(r"\b(?:pressure|cost|price|margin|procurement)\b|(?:압력|원가|비용|가격|마진|조달)", re.IGNORECASE),
    },
    "next_watchpoint": {
        "generic_watch": re.compile(r"\b(?:next|watch|milestone)\b|(?:향후|다음|확인|마일스톤)", re.IGNORECASE),
        "qualification_certification": re.compile(r"\b(?:qualification|certification)\b|(?:인증|고객승인)", re.IGNORECASE),
        "future_execution": re.compile(r"\b(?:commissioning|ramp[- ]?up|by\s+q[1-4]|by\s+20\d{2}|expected\s+(?:by|in)|scheduled\s+(?:for|in))\b|(?:가동예정|양산예정|출하예정)", re.IGNORECASE),
    },
}
DENSITY_DIMENSIONS = _content_core.DENSITY_DIMENSIONS
_MISSING = object()

class Blocked(Exception): pass

def load(path: Path): return json.loads(path.read_text(encoding="utf-8-sig"))
def repo_json(ref: str) -> Path:
    if not isinstance(ref,str) or not ref or not ref.endswith(".json") or ref.startswith("/") or ".." in Path(ref).parts: raise Blocked(f"invalid repository JSON ref: {ref}")
    p=(ROOT/ref).resolve()
    if not p.is_file() or ROOT not in p.parents: raise Blocked(f"missing repository JSON ref: {ref}")
    return p

def strings(v,label,allow_empty=False):
    if not isinstance(v,list): raise Blocked(f"{label} must be string array")
    if not v and not allow_empty: raise Blocked(f"{label} must be non-empty string array")
    if any(not isinstance(x,str) or not x.strip() for x in v): raise Blocked(f"{label} must contain only non-empty strings")
    out=[x.strip() for x in v]
    if len(out)!=len(set(out)): raise Blocked(f"{label} contains duplicates")
    return set(out)

def coverage_axes():
    try:
        payload=json.loads(COVERAGE_AXES_PATH.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise Blocked(f"workflow-v4 coverage axes contract is unreadable: {exc}") from exc
    if not isinstance(payload,dict) or payload.get("schema")!="workflow_v4_coverage_axes_v1":
        raise Blocked("workflow-v4 coverage axes contract has unexpected schema id")
    regions=strings(payload.get("regions"),"workflow-v4 coverage axes regions")
    topics=strings(payload.get("topics"),"workflow-v4 coverage axes topics")
    return regions,topics

def _registry_lifecycle_paths(registry):
    fields=(
        "active_canonical","active_named_prompts","active_validator_contracts",
        "open_remediations","activation_required_migrations","superseded","reference_only",
    )
    paths=set()
    for field in fields:
        values=registry.get(field,[])
        if not isinstance(values,list):
            raise Blocked(f"lifecycle registry {field} must be array")
        for value in values:
            if not _nonempty_text(value):
                raise Blocked(f"lifecycle registry {field} contains non-string/empty path")
            value=value.strip()
            if value in paths:
                raise Blocked(f"lifecycle registry classifies path more than once: {value}")
            paths.add(value)
    return paths


def _locked_docs_tree_paths(base_main_commit_sha):
    if not isinstance(base_main_commit_sha,str) or not re.fullmatch(r"[0-9a-fA-F]{40}",base_main_commit_sha):
        raise Blocked("locked base_main_commit_sha required to validate docs/** inventory")
    output=_git(["ls-tree","-r","--name-only",base_main_commit_sha,"docs"])
    return {line.strip() for line in output.splitlines() if line.strip()}


def _locked_lifecycle_registry(base_main_commit_sha):
    if not isinstance(base_main_commit_sha,str) or not re.fullmatch(r"[0-9a-fA-F]{40}",base_main_commit_sha):
        raise Blocked("locked base_main_commit_sha required to resolve lifecycle registry")
    try:
        raw=_git(["show",f"{base_main_commit_sha}:docs/llm_prompts/v1/GOVERNANCE_LIFECYCLE_REGISTRY.json"])
        payload=json.loads(raw)
    except Exception as exc:
        raise Blocked(f"cannot read lifecycle registry from locked commit {base_main_commit_sha}: {exc}") from exc
    if not isinstance(payload,dict) or payload.get("status")!="ACTIVE_VALIDATOR_CONTRACT":
        raise Blocked("locked lifecycle registry must be ACTIVE_VALIDATOR_CONTRACT")
    return payload


def validate_preflight(run):
    a=load(repo_json(run["document_universe_manifest_ref"])); r=_locked_lifecycle_registry(run.get("base_main_commit_sha"))
    expected_c=set(r.get("active_canonical",[]))|set(r.get("active_named_prompts",[]))
    expected_v=set(r.get("active_validator_contracts",[]))
    expected_m=set(r.get("open_remediations",[]))|set(r.get("activation_required_migrations",[]))
    registry_paths=_registry_lifecycle_paths(r)
    docs_tree=_locked_docs_tree_paths(run.get("base_main_commit_sha"))
    if registry_paths!=docs_tree:
        unclassified=sorted(docs_tree-registry_paths)
        stale=sorted(registry_paths-docs_tree)
        raise Blocked(f"lifecycle registry must classify exact locked docs/** tree; unclassified={unclassified} stale={stale}")
    if a.get("docs_inventory_count")!=len(docs_tree):
        raise Blocked(f"0.0D docs_inventory_count must equal locked docs/** tree count ({len(docs_tree)})")
    if a.get("classified_count")!=len(docs_tree):
        raise Blocked(f"0.0D classified_count must equal locked docs/** tree count ({len(docs_tree)})")
    if strings(a.get("active_canonical_paths"),"0.0D.active_canonical_paths")!=expected_c: raise Blocked("0.0D active_canonical_paths != current registry active set")
    if strings(a.get("active_validator_contract_paths"),"0.0D.active_validator_contract_paths")!=expected_v: raise Blocked("0.0D active_validator_contract_paths != current registry validator set")
    if strings(a.get("applicable_remediation_or_migration"),"0.0D.applicable remediation/migration",allow_empty=True)!=expected_m: raise Blocked("0.0D applicable remediation/migration != current registry set")
    expected_sr=set(r.get("superseded",[]))|set(r.get("reference_only",[]))
    if strings(a.get("superseded_or_reference_paths"),"0.0D.superseded_or_reference_paths",allow_empty=True)!=expected_sr: raise Blocked("0.0D superseded_or_reference_paths != current registry reference set")
    required=len(expected_c|expected_v|expected_m)
    if a.get("active_full_read_count")!=required: raise Blocked(f"0.0D active_full_read_count must equal exact active/dependency closure ({required})")

def axis_matrix(v,required,label):
    if not isinstance(v,dict): raise Blocked(f"{label} must be object")
    missing=sorted(required-set(v))
    if missing: raise Blocked(f"{label} missing axes: {missing}")
    for key in required:
        row=v[key]
        if not isinstance(row,dict) or row.get("status") not in {"searched","blocked"}: raise Blocked(f"{label}.{key}.status must be searched|blocked")
        if row["status"]=="blocked" and (not isinstance(row.get("reason"),str) or not row["reason"].strip()): raise Blocked(f"{label}.{key}.reason required when blocked")

def validate_coverage(run):
    regions,topics=coverage_axes()
    a=load(repo_json(run["coverage_discovery_ref"])); axis_matrix(a.get("regional_coverage_matrix"),regions,"0.0C.regional_coverage_matrix"); axis_matrix(a.get("topic_coverage_matrix"),topics,"0.0C.topic_coverage_matrix")

def _nonempty_text(value):
    return isinstance(value,str) and bool(value.strip())

def _stage_a_story_ids(item,pool):
    if not isinstance(item,dict): return []
    out=[]
    if pool=="strict_passed_spec":
        values=item.get("source_story_ids")
        if isinstance(values,list): out.extend(x.strip() for x in values if _nonempty_text(x))
    else:
        if _nonempty_text(item.get("story_id")): out.append(item["story_id"].strip())
        grouped=item.get("grouped_story_ids")
        if isinstance(grouped,list): out.extend(x.strip() for x in grouped if _nonempty_text(x))
        source_ids=item.get("source_story_ids")
        if isinstance(source_ids,list): out.extend(x.strip() for x in source_ids if _nonempty_text(x))
    return list(dict.fromkeys(out))

def checker_validated_stage_a_decisions(source):
    review_pool=source.get("review_pool")
    if not isinstance(review_pool,list):
        raise Blocked("checker-validated Stage A review_pool must be an array")
    if review_pool:
        raise Blocked("checker-validated Stage A review_pool must be empty before terminal authority; use canonical review partitions")

    governed={}
    for pool in STAGE_A_GOVERNED_POOLS:
        values=source.get(pool)
        if not isinstance(values,list):
            raise Blocked(f"checker-validated Stage A output pool {pool} must be an array")
        for index,item in enumerate(values):
            if not isinstance(item,dict):
                raise Blocked(f"checker-validated Stage A {pool}[{index}] must be an object")
            spec_id=item.get("spec_id") if _nonempty_text(item.get("spec_id")) else None
            identities=_stage_a_story_ids(item,pool)
            if not identities:
                raise Blocked(f"checker-validated Stage A {pool}[{index}] has no governed story identity")
            for identity in identities:
                if identity in governed:
                    raise Blocked(f"checker-validated Stage A identity {identity} appears in multiple output dispositions")
                basis=f"stage_a_checker:{pool}:{spec_id or identity}"
                governed[identity]=(pool,basis)
    return governed

def validate_reinforcement_dispositions(source, dispositions, operations, baseline_cards, check_ref=repo_json):
    """Account for every governed reinforcement without promoting duplicates to strict inserts.

    Native updates additionally bind every contributing story to its exact
    update proposal and target. This is accounting, not editorial approval;
    all evidence, custody and materialization gates still apply afterwards.
    """
    if not isinstance(dispositions,list):
        raise Blocked("0.7C reinforcement_dispositions must be an array")
    existing={}
    for row in source.get("existing_reinforcement",[]):
        matches=row.get("baseline_match")
        if not isinstance(matches,list) or any(not _nonempty_text(x) for x in matches):
            raise Blocked("reinforcement Stage A baseline_match must be exact card ID array")
        for identity in _stage_a_story_ids(row,"existing_reinforcement"):
            if identity in existing: raise Blocked(f"duplicate reinforcement identity {identity}")
            existing[identity]=set(matches)
    baseline_ids=[card.get("id") for card in baseline_cards if isinstance(card,dict)]
    if any(not _nonempty_text(x) for x in baseline_ids) or len(baseline_ids)!=len(set(baseline_ids)):
        raise Blocked("baseline card IDs must be nonempty and unique")
    baseline_ids=set(baseline_ids)
    strict_specs={row.get("spec_id") for row in source.get("strict_passed_spec",[]) if isinstance(row,dict) and _nonempty_text(row.get("spec_id"))}
    inserted_specs={op.get("card",{}).get("source_spec_id") for op in operations["insert"]}
    update_ids={op.get("id") for op in operations["update"]}
    native_updates={op.get("id"):op for op in operations["update"] if _updates.is_update_operation(op)}
    reviewed_contributors={cid:set() for cid in native_updates}
    recorded_updates=set()
    reviewed=set()
    for row in dispositions:
        identity=row.get("candidate_identity") if isinstance(row,dict) else None
        if not _nonempty_text(identity) or identity not in existing or identity in reviewed:
            raise Blocked(f"0.7C reinforcement identity unknown or duplicated: {identity!r}")
        reviewed.add(identity)
        decisions=row.get("target_decisions")
        if not isinstance(decisions,list) or not decisions:
            raise Blocked(f"{identity}: nonempty target_decisions required")
        covered_baseline=set()
        seen_targets=set()
        for decision in decisions:
            if not isinstance(decision,dict):
                raise Blocked(f"{identity}: invalid target decision")
            kind=decision.get("target_kind")
            target=decision.get("target_id")
            action=decision.get("disposition")
            if kind not in {"published_card","current_run_spec","unresolved_target"}:
                raise Blocked(f"{identity}: invalid target_kind")
            if kind=="unresolved_target":
                if target is not None or action!="deferred":
                    raise Blocked(f"{identity}: unresolved target can only be deferred with null target_id")
            else:
                if not _nonempty_text(target):
                    raise Blocked(f"{identity}: exact target_id required")
                if kind=="published_card":
                    if target not in baseline_ids:
                        raise Blocked(f"{identity}: published target not in locked canonical full: {target}")
                    covered_baseline.add(target)
                    if action not in {"already_reflected","support_only","comparison_only","deferred","published_update"}:
                        raise Blocked(f"{identity}: invalid published-card disposition")
                    if action=="published_update":
                        if target not in update_ids:
                            raise Blocked(f"{identity}: reviewed published_update missing exact operation target {target}")
                        recorded_updates.add(target)
                        if target in native_updates:
                            operation=native_updates[target]
                            if decision.get("update_spec_id")!=operation.get("update_spec_id"):
                                raise Blocked(f"{identity}: published_update decision must bind exact update_spec_id")
                            contributors=operation.get("contributor_story_ids")
                            if not isinstance(contributors,list) or identity not in contributors:
                                raise Blocked(f"{identity}: published_update is not a declared operation contributor")
                            reviewed_contributors[target].add(identity)
                else:
                    if target not in strict_specs or action not in {"current_run_reinforcement","support_only","comparison_only","deferred"}:
                        raise Blocked(f"{identity}: invalid current-run representative or disposition")
                    if action=="current_run_reinforcement" and target not in inserted_specs:
                        raise Blocked(f"{identity}: current-run reinforcement lacks inserted representative {target}")
            if (kind,target) in seen_targets:
                raise Blocked(f"{identity}: duplicate target decision {(kind,target)}")
            seen_targets.add((kind,target))
            if not _nonempty_text(decision.get("reason")):
                raise Blocked(f"{identity}: concrete disposition reason required")
            refs=decision.get("checked_artifact_refs")
            if not isinstance(refs,list) or not refs or any(not _nonempty_text(x) for x in refs) or len(refs)!=len(set(refs)):
                raise Blocked(f"{identity}: checked_artifact_refs required")
            for ref in refs: check_ref(ref)
            if action=="deferred" and not _nonempty_text(decision.get("reopen_if")):
                raise Blocked(f"{identity}: deferred target requires explicit reopening condition")
        omitted=existing[identity]-covered_baseline
        if omitted:
            raise Blocked(f"{identity}: Stage A baseline comparison targets not accounted: {sorted(omitted)}")
    if reviewed!=set(existing):
        raise Blocked(f"0.7C reinforcement accounting missing {len(set(existing)-reviewed)} identities: {sorted(set(existing)-reviewed)[:5]}")
    if recorded_updates!=update_ids:
        raise Blocked(f"0.7C update target accounting mismatch: unreviewed={sorted(update_ids-recorded_updates)}")
    for cid,operation in native_updates.items():
        contributors=operation.get("contributor_story_ids")
        if not isinstance(contributors,list) or set(contributors)!=reviewed_contributors[cid]:
            raise Blocked(f"0.7C update contributor accounting mismatch for {cid}")
    return {"reinforcement_candidates":len(existing),"reviewed_candidates":len(reviewed),"published_update_targets":len(recorded_updates)}


def governed_stage_a_decisions(run,ledger,reinforcement_dispositions=None):
    ref=ledger.get("governed_stage_a_ledger_ref") or ledger.get("prior_partial_ledger_ref")
    if not _nonempty_text(ref):
        raise Blocked("Stage A terminal identity ledger must reference its governed Stage A decision ledger")
    source_path=repo_json(ref.strip())
    source=load(source_path)
    raw_stage=source.get("stage")
    if not _nonempty_text(raw_stage) or ALIASES.get(raw_stage.strip().lower())!="A" or source.get("run_id")!=run.get("run_id"):
        raise Blocked("governed Stage A decision ledger stage/run_id mismatch")
    authority=source.get("authority") if isinstance(source.get("authority"),dict) else source
    for field in ("base_main_commit_sha","base_full_blob_sha"):
        if authority.get(field)!=run.get(field):
            raise Blocked(f"governed Stage A decision ledger {field} mismatch")
    if ledger.get("status")!="PASS":
        raise Blocked("terminal decision binding requires a PASS terminal identity ledger")
    checker=ROOT / "validation_scripts/stage_lineage_contract_check.py"
    proc=subprocess.run(
        [sys.executable,str(checker),"stage_a",str(source_path)],
        text=True,capture_output=True,
    )
    if proc.returncode!=0:
        detail=(proc.stderr or proc.stdout or "Stage A checker failed").strip().replace("\n"," ")
        raise Blocked(
            "passing terminal ledger requires governed Stage A decision ledger to pass the full Stage A checker: "
            + detail[:600]
        )
    governed=checker_validated_stage_a_decisions(source)
    if reinforcement_dispositions is not None:
        validate_reinforcement_dispositions(source,reinforcement_dispositions,run["operations"],baseline_canonical(run)["cards"])
    return governed

def validate_terminal_decision_binding(entries,governed):
    if not isinstance(entries,list):
        raise Blocked("Stage A terminal identity ledger terminal_decisions must be an array")
    terminal_ids=[]; dispositions=[]
    for index,row in enumerate(entries):
        identity=row.get("identity") if isinstance(row,dict) else None
        disposition=row.get("disposition") if isinstance(row,dict) else None
        basis=row.get("basis") if isinstance(row,dict) else None
        if not _nonempty_text(identity): raise Blocked(f"Stage A terminal_decisions[{index}].identity required")
        if disposition not in ALLOWED_STAGE_A_TERMINAL_DISPOSITIONS: raise Blocked(f"Stage A terminal_decisions[{index}].disposition is not an allowed terminal disposition")
        if not _nonempty_text(basis): raise Blocked(f"Stage A terminal_decisions[{index}].basis required")
        if row.get("terminal") is not True: raise Blocked(f"Stage A terminal_decisions[{index}] must declare terminal=true")
        identity=identity.strip(); basis=basis.strip()
        expected=governed.get(identity)
        if expected is None: raise Blocked(f"Stage A terminal_decisions[{index}] identity={identity} has no governed Stage A decision")
        if expected!=(disposition,basis): raise Blocked(f"Stage A terminal_decisions[{index}] disposition/basis does not match checker-validated Stage A output")
        terminal_ids.append(identity); dispositions.append(disposition)
    if len(terminal_ids)!=len(set(terminal_ids)):
        raise Blocked("Stage A terminal identity ledger contains duplicate identities")
    return terminal_ids,dispositions

def validate_completeness(run):
    a=load(repo_json(run["independent_completeness_ref"]))
    if a.get("stage")!="0.7C": raise Blocked("0.7C stage must be explicit")
    if a.get("status")!="PASS_WITH_DECLARED_RESIDUAL_RISK" or a.get("completeness_status")!=a.get("status"): raise Blocked("0.7C status/completeness_status must both be PASS_WITH_DECLARED_RESIDUAL_RISK")
    risks=a.get("residual_risks")
    if not isinstance(risks,list) or not risks or any(not isinstance(x,str) or not x.strip() for x in risks): raise Blocked("0.7C PASS_WITH_DECLARED_RESIDUAL_RISK requires non-empty residual_risks strings")
    for field in ("run_id","base_main_commit_sha","base_full_blob_sha"):
        if a.get(field)!=run.get(field): raise Blocked(f"0.7C {field} must match card run")
    if a.get("document_universe_manifest_ref")!=run.get("document_universe_manifest_ref"): raise Blocked("0.7C document_universe_manifest_ref must match card run")
    if a.get("coverage_discovery_ref")!=run.get("coverage_discovery_ref"): raise Blocked("0.7C coverage_discovery_ref must match card run")

    ledger_ref=a.get("terminal_identity_ledger_ref")
    if not isinstance(ledger_ref,str) or not ledger_ref.strip():
        raise Blocked("0.7C terminal_identity_ledger_ref is required")
    ledger_path=repo_json(ledger_ref)
    recorded_sha=a.get("terminal_identity_ledger_sha256")
    actual_sha=hashlib.sha256(ledger_path.read_bytes()).hexdigest()
    if recorded_sha!=actual_sha:
        raise Blocked("0.7C terminal_identity_ledger_sha256 does not match referenced bytes")
    ledger=load(ledger_path)
    if ledger.get("status")!="PASS" or ledger.get("stage")!="A":
        raise Blocked("0.7C terminal identity ledger must be a passing Stage A ledger")
    if ledger.get("run_id")!=run.get("run_id"):
        raise Blocked("0.7C terminal identity ledger run_id mismatch")
    # The stage-artifacts runtime gate requires this marker under the new
    # locked 0.7C policy. Keep the historic contract untouched for old runs.
    if a.get("six_round_contract")=="SIX_ROUND_OPERATION_BINDING_V1":
        if not isinstance(a.get("reinforcement_dispositions"),list):
            raise Blocked("0.7C reinforcement_dispositions required by six-round contract")
        governed=governed_stage_a_decisions(run,ledger,a["reinforcement_dispositions"])
    else:
        governed=governed_stage_a_decisions(run,ledger)

    coverage=load(repo_json(run["coverage_discovery_ref"]))
    coverage_rows=coverage.get("source_universe_expansion_ledger")
    if not isinstance(coverage_rows,list):
        raise Blocked("0.0C source_universe_expansion_ledger must be an array")
    coverage_ids=[]
    for index,row in enumerate(coverage_rows):
        candidate_id=row.get("candidate_id") if isinstance(row,dict) else None
        if not isinstance(candidate_id,str) or not candidate_id.strip():
            raise Blocked(f"0.0C source_universe_expansion_ledger[{index}].candidate_id required")
        coverage_ids.append(candidate_id.strip())
    if len(coverage_ids)!=len(set(coverage_ids)):
        raise Blocked("0.0C source_universe_expansion_ledger contains duplicate identities")

    entries=ledger.get("terminal_decisions")
    terminal_ids,dispositions=validate_terminal_decision_binding(entries,governed)
    if set(terminal_ids)!=set(coverage_ids):
        missing=sorted(set(coverage_ids)-set(terminal_ids))
        unknown=sorted(set(terminal_ids)-set(coverage_ids))
        raise Blocked(f"Stage A terminal identity ledger does not exactly reconcile 0.0C; missing={missing[:5]} unknown={unknown[:5]}")
    if set(governed)!=set(coverage_ids):
        missing=sorted(set(coverage_ids)-set(governed))
        unknown=sorted(set(governed)-set(coverage_ids))
        raise Blocked(f"checker-validated Stage A outputs do not exactly reconcile 0.0C; missing={missing[:5]} unknown={unknown[:5]}")

    universe=a.get("universe_accounting")
    if not isinstance(universe,dict): raise Blocked("0.7C universe_accounting must be an object")
    total=len(coverage_ids)
    if universe.get("terminal_identity_total")!=total or universe.get("terminal_identity_accounted")!=total: raise Blocked("0.7C terminal identity totals must equal the exact identity ledger cardinality")
    if universe.get("duplicate_identity_count")!=0 or universe.get("missing_identity_count")!=0: raise Blocked("0.7C duplicate/missing identity counts must both be zero")
    if ledger.get("terminal_identity_total")!=total or ledger.get("terminal_identity_accounted")!=total: raise Blocked("Stage A terminal identity ledger cardinality fields are inconsistent")
    if ledger.get("open_identity_count")!=0: raise Blocked("Stage A terminal identity ledger open_identity_count must be zero")

    actual_counts=dict(sorted(Counter(dispositions).items()))
    if ledger.get("disposition_counts")!=actual_counts: raise Blocked("Stage A terminal identity ledger disposition_counts do not match identity rows")
    revalidation=a.get("stage_a_revalidation")
    if not isinstance(revalidation,dict) or revalidation.get("disposition_counts")!=actual_counts: raise Blocked("0.7C stage_a_revalidation.disposition_counts must match the identity ledger")
    return governed

def stage(payload,label):
    raw=payload.get("stage")
    if not isinstance(raw,str) or not raw.strip(): raise Blocked(f"{label}.stage required")
    s=ALIASES.get(raw.strip().lower())
    if not s: raise Blocked(f"{label}.stage={raw} is not an ordinary stage; 0.2R/0.3R cannot substitute")
    return s

def validate_stage_binding(payload,run,label):
    for field in ("run_id","base_main_commit_sha","base_full_blob_sha"):
        value=payload.get(field)
        if not isinstance(value,str) or not value.strip(): raise Blocked(f"{label}.{field} required")
        if value!=run.get(field): raise Blocked(f"{label}.{field} stale or mismatched")

def stage_rows(payload,s):
    rows=[]
    for bucket in BUCKETS[s]:
        v=payload.get(bucket)
        if isinstance(v,list): rows.extend(row for row in v if isinstance(row,dict))
        elif isinstance(v,dict): rows.append(v)
    return rows

def row_spec_id(row,s):
    x=row.get("update_spec_id") if _updates.is_published_update(row) else (row.get("spec_id") if s=="A" else row.get("source_spec_id"))
    return x.strip() if isinstance(x,str) and x.strip() else None

def matching_rows(payload,s,expected): return [row for row in stage_rows(payload,s) if row_spec_id(row,s)==expected]
def spec_ids(payload,s): return {x for row in stage_rows(payload,s) if (x:=row_spec_id(row,s))}

def governed_strict_spec_identities(governed):
    prefix="stage_a_checker:strict_passed_spec:"
    result={}
    for identity,(disposition,basis) in governed.items():
        if disposition!="strict_passed_spec": continue
        if not isinstance(basis,str) or not basis.startswith(prefix) or not basis[len(prefix):]: raise Blocked(f"checker-validated strict Stage A identity {identity} has malformed derived basis")
        result.setdefault(basis[len(prefix):],set()).add(identity)
    return result

def validate_governed_stage_a_operation(rows_by_stage,expected,strict_specs,label):
    governed_ids=strict_specs.get(expected)
    if not governed_ids: raise Blocked(f"{label} source_spec_id={expected} is not a checker-validated strict Stage A outcome")
    actual_ids=set()
    for row in rows_by_stage.get("A",[]): actual_ids.update(_stage_a_story_ids(row,"strict_passed_spec"))
    if actual_ids!=governed_ids: raise Blocked(f"{label} Stage A operation binding disagrees with terminal authority for {expected}; governed={sorted(governed_ids)} actual={sorted(actual_ids)}")

def _git(args):
    proc=subprocess.run(["git","-C",str(ROOT),*args],text=True,capture_output=True)
    if proc.returncode!=0: raise Blocked(f"git {' '.join(args)} failed: {(proc.stderr or proc.stdout).strip()}")
    return proc.stdout

def baseline_canonical(run):
    sha=run.get("base_main_commit_sha"); blob=run.get("base_full_blob_sha")
    if not isinstance(sha,str) or len(sha)!=40 or not isinstance(blob,str) or len(blob)!=40: raise Blocked("declared baseline SHA/blob required")
    actual=_git(["rev-parse",f"{sha}:data/cards.full.json"]).strip()
    if actual!=blob: raise Blocked(f"declared baseline blob mismatch: {actual} != {blob}")
    try: data=json.loads(_git(["show",f"{sha}:data/cards.full.json"]))
    except Exception as exc: raise Blocked(f"declared baseline canonical JSON unreadable: {exc}") from exc
    if not isinstance(data,dict) or not isinstance(data.get("cards"),list): raise Blocked("declared baseline canonical cards array required")
    return data

def canonical_map_from_data(data):
    return {c["id"].strip():c["source_spec_id"].strip() for c in data.get("cards",[]) if isinstance(c,dict) and isinstance(c.get("id"),str) and c["id"].strip() and isinstance(c.get("source_spec_id"),str) and c["source_spec_id"].strip()}

def validate_no_identity_mutation(op,label):
    for i,change in enumerate(op.get("changes",[]) if isinstance(op,dict) else []):
        if not isinstance(change,dict): continue
        path=change.get("path")
        if isinstance(path,str) and (path==f"/{IDENTITY_ROOT}" or path.startswith(f"/{IDENTITY_ROOT}/")): raise Blocked(f"{label}.changes[{i}] cannot mutate {IDENTITY_ROOT}; operation.source_spec_id is binding metadata only")

def validate_insert_identities(insert_ops,known):
    baseline_specs=set(known.values()); seen=set()
    for i,op in enumerate(insert_ops):
        card=op.get("card") if isinstance(op,dict) else None
        spec=card.get("source_spec_id") if isinstance(card,dict) else None
        if not isinstance(spec,str) or not spec.strip(): raise Blocked(f"insert[{i}].card.source_spec_id required")
        spec=spec.strip()
        if spec in seen: raise Blocked(f"insert[{i}] reuses source_spec_id={spec} within the same run")
        if spec in baseline_specs: raise Blocked(f"insert[{i}] reuses baseline source_spec_id={spec}")
        seen.add(spec)

def op_spec(kind,op,known,inserted,label):
    if kind=="insert":
        x=(op.get("card") or {}).get("source_spec_id")
        if not isinstance(x,str) or not x.strip(): raise Blocked(f"{label}.card.source_spec_id required")
        return x.strip()
    if kind=="update":
        validate_no_identity_mutation(op,label)
        cid=op.get("id"); old=known.get(cid); declared=op.get("source_spec_id")
        declared=declared.strip() if isinstance(declared,str) and declared.strip() else None
        if old and declared and old!=declared: raise Blocked(f"{label}.source_spec_id conflicts with declared-baseline identity")
        if _updates.is_update_operation(op):
            if not old and declared:
                raise Blocked(f"{label}.source_spec_id cannot invent legacy target provenance")
            proposal=op.get("update_spec_id")
            if not _nonempty_text(proposal) or proposal!=proposal.strip() or proposal==old:
                raise Blocked(f"{label}.update_spec_id must be a distinct exact current proposal identity")
            return proposal
        if old: return old
        if not declared: raise Blocked(f"{label}.source_spec_id required for legacy card without baseline source_spec_id")
        return declared
    sid,tid=op.get("source_id"),op.get("target_id"); ss=inserted.get(sid) or known.get(sid); ts=inserted.get(tid) or known.get(tid); declared=op.get("source_spec_id"); ident=op.get("identity_card_id")
    declared=declared.strip() if isinstance(declared,str) and declared.strip() else None
    if isinstance(ident,str) and ident.strip() not in {sid,tid}: raise Blocked(f"{label}.identity_card_id must equal source_id or target_id")
    if ss or ts:
        if declared and declared not in {x for x in (ss,ts) if x}: raise Blocked(f"{label}.source_spec_id does not match a governed endpoint")
        return declared or ss or ts
    if not declared or not isinstance(ident,str) or not ident.strip(): raise Blocked(f"{label} requires source_spec_id + identity_card_id when both legacy endpoints lack source_spec_id")
    return declared

def relation_type(obj):
    if not isinstance(obj,dict): return None
    for key in ("relation_type","final_relation_type","proposed_relation_type","proposed_type"):
        value=obj.get(key)
        if isinstance(value,str) and value.strip(): return value.strip()
    return None

def identifier_tokens(obj):
    tokens=set()
    if not isinstance(obj,dict): return tokens
    for key,value in obj.items():
        lower=str(key).lower()
        identity_key=(lower.endswith("_id") or lower.endswith("_ids") or "candidate" in lower or "target" in lower or lower in {"related","related_ids"})
        if identity_key:
            if isinstance(value,str) and value.strip(): tokens.add(value.strip())
            elif isinstance(value,list): tokens.update(x.strip() for x in value if isinstance(x,str) and x.strip())
        if isinstance(value,dict): tokens.update(identifier_tokens(value))
        elif isinstance(value,list):
            for row in value:
                if isinstance(row,dict): tokens.update(identifier_tokens(row))
    return tokens

def relation_reason(obj):
    if not isinstance(obj,dict): return None
    for key in ("reason","relation_reason","lineage_reason"):
        value=obj.get(key)
        if isinstance(value,str) and value.strip(): return value.strip()
    return None

def endpoint_context(op,known,inserted,expected,label):
    sid,tid=op.get("source_id"),op.get("target_id")
    if not isinstance(sid,str) or not isinstance(tid,str) or not sid or not tid: raise Blocked(f"{label} source_id/target_id required")
    ss=inserted.get(sid) or known.get(sid); ts=inserted.get(tid) or known.get(tid)
    ident=op.get("identity_card_id")
    if isinstance(ident,str) and ident.strip(): governed=ident.strip()
    else:
        matches=[cid for cid,spec in ((sid,ss),(tid,ts)) if spec==expected]
        if len(matches)!=1: raise Blocked(f"{label} cannot unambiguously bind source_spec_id={expected} to one Related endpoint; identity_card_id required")
        governed=matches[0]
    other=tid if governed==sid else sid
    other_spec=ts if governed==sid else ss
    target_tokens={other}
    if isinstance(other_spec,str) and other_spec: target_tokens.add(other_spec)
    return governed,target_tokens

def require_target_and_type(review,op,target_tokens,label,require_reason=False):
    if not isinstance(review,dict): raise Blocked(f"{label} relation review object required")
    if review.get("status") not in (None,"PASS"): raise Blocked(f"{label}.status must be PASS when present")
    actual_type=relation_type(review)
    if actual_type!=op.get("relation_type"): raise Blocked(f"{label} relation_type={actual_type} != operation {op.get('relation_type')}")
    if not (identifier_tokens(review)&target_tokens): raise Blocked(f"{label} does not identify the declared Related counterpart {sorted(target_tokens)}")
    if require_reason:
        reason=relation_reason(review)
        if reason!=op.get("lineage_reason"): raise Blocked(f"{label} lineage reason does not match operation.lineage_reason")
    direction=review.get("direction")
    if direction is not None and direction!=op.get("direction"): raise Blocked(f"{label}.direction does not match operation.direction")
    event_stage=review.get("event_stage_relationship")
    if event_stage is not None and event_stage!=op.get("event_stage_relationship"): raise Blocked(f"{label}.event_stage_relationship does not match operation")

def validate_related_semantics(op,expected,rows_by_stage,known,inserted,label):
    if op.get("relation_type") not in ALLOWED_RELATED_ADD_TYPES: raise Blocked(f"{label}.relation_type must be distinct_follow_up or program_lineage for related_add")
    _,target_tokens=endpoint_context(op,known,inserted,expected,label)
    arows=rows_by_stage.get("A",[]); a_ok=False
    for row in arows:
        pre=row.get("related_prepass")
        if not isinstance(pre,dict) or pre.get("status")!="PASS": continue
        candidates=pre.get("relation_candidates")
        if not isinstance(candidates,list): continue
        for candidate in candidates:
            if isinstance(candidate,dict) and relation_type(candidate)==op.get("relation_type") and (identifier_tokens(candidate)&target_tokens): a_ok=True; break
        if a_ok: break
    if not a_ok: raise Blocked(f"{label} Stage A related_prepass does not review the declared counterpart/type")
    brows=rows_by_stage.get("B",[])
    if not any(isinstance(row.get("related_evidence_review"),dict) and _relation_review_matches(row["related_evidence_review"],op,target_tokens,False) for row in brows): raise Blocked(f"{label} Stage B related_evidence_review does not resolve the declared counterpart/type")
    for s in ("C","0.4","0.5","0.6","0.7"):
        rows=rows_by_stage.get(s,[])
        if not any(isinstance(row.get("related_lineage"),dict) and _relation_review_matches(row["related_lineage"],op,target_tokens,True) for row in rows): raise Blocked(f"{label} stage {s} related_lineage does not preserve the declared counterpart/type/reason")

def _relation_review_matches(review,op,target_tokens,require_reason):
    try:
        require_target_and_type(review,op,target_tokens,"relation review",require_reason=require_reason)
        return True
    except Blocked: return False

def _single_bound_row(rows_by_stage, stage_name, label):
    rows=rows_by_stage.get(stage_name, [])
    if len(rows)!=1:
        raise Blocked(f"{label} stage {stage_name} requires exactly one bound row for content delta; found {len(rows)}")
    return rows[0]


def _prompt_06_version(row):
    if not isinstance(row,dict):
        return None
    for key in ("prompt_provenance_0_6","prompt_provenance"):
        provenance=row.get(key)
        if not isinstance(provenance,dict):
            continue
        version=provenance.get("prompt_version")
        if isinstance(version,str) and version.startswith("PROMPT_0_6_"):
            return version
    return None


def _locked_prompt_06_version(base_main_commit_sha):
    if not isinstance(base_main_commit_sha,str) or len(base_main_commit_sha)!=40:
        raise Blocked("locked base_main_commit_sha required to resolve Prompt 0.6 contract")
    text=_git(["show",f"{base_main_commit_sha}:{PROMPT_06_PATH}"])
    match=re.search(r"\*\*Version:\*\*\s*`?([^\s`]+)",text)
    if not match:
        raise Blocked(f"locked Prompt 0.6 version marker missing at {base_main_commit_sha}:{PROMPT_06_PATH}")
    return match.group(1).strip()


def _requires_v5_content_audit(row, locked_prompt_version=None):
    declared=_prompt_06_version(row)
    if locked_prompt_version is not None:
        if declared is not None and declared!=locked_prompt_version:
            raise Blocked(
                f"0.6 item prompt version {declared} does not match locked baseline Prompt 0.6 version {locked_prompt_version}"
            )
        version=locked_prompt_version
    else:
        version=declared
    return not (isinstance(version,str) and version.startswith("PROMPT_0_6_V4_"))


def _effective_upstream_visible_value(rows_by_stage, field, label):
    for stage_name in CONTENT_BASELINE_ORDER:
        row=_single_bound_row(rows_by_stage, stage_name, label)
        if field in row and _normalized_visible_value(field,row[field]) is not None:
            return row[field], stage_name
    return _MISSING, None


_strip_paired_presentation_markup = _content_core._strip_paired_presentation_markup


_normalize_text = _content_core._normalize_text


_normalized_visible_value = _content_core._normalized_visible_value


def _source_supported_visible_fields(source):
    if not isinstance(source,dict):
        return set()
    if source.get("supporting_context_only_not_visible_claim_support") is True:
        return set()
    if str(source.get("role") or "").strip().lower()=="checked_not_used_for_visible_claims":
        return set()
    if str(source.get("evidence_role") or "").strip().lower() in {
        "not_used","context_only","support_only","supporting_context_only",
        "duplicate_document_access",
    }:
        return set()
    explicit_keys=SOURCE_SUPPORT_KEYS
    present=[key for key in explicit_keys if key in source]
    if present:
        declared=[]
        for key in present:
            values=source.get(key)
            if not isinstance(values,list):
                return set()
            declared.append({x for x in values if x in VISIBLE_COPY_FIELDS})
        supported=set(declared[0])
        for fields in declared[1:]:
            supported.intersection_update(fields)
        return supported
    return set(VISIBLE_COPY_FIELDS)


def _evidence_tokens(source):
    tokens=set()
    if not isinstance(source,dict):
        return tokens
    for key in ("id","source_id","url","source_url","canonical_url"):
        value=source.get(key)
        if _nonempty_text(value):
            tokens.add(value.strip())
    return tokens


def _row_source_records(row):
    """Detached source-bearing records; presence is NOT grounding authority.

    Container is part of identity: discovery metadata must not silently become a
    fact_source. Tokenless discovery/search notes remain outside this map.
    """
    records = []
    if not isinstance(row, dict):
        return records
    for container in SOURCE_CONTAINERS:
        sources = row.get(container)
        if not isinstance(sources, list):
            continue
        for source in sources:
            if isinstance(source, dict) and _evidence_tokens(source):
                records.append({"container": container, "source": copy.deepcopy(source)})
    return records


def _source_record_identity(record):
    normalized = copy.deepcopy(record)
    source = normalized["source"]
    # These are identifier/text wrappers or set-valued field declarations, not
    # substantive edits. Do not coerce booleans, missing metadata or quote lists.
    for key in ("id", "source_id", "url", "source_url", "canonical_url") + EVIDENCE_TEXT_KEYS + EVIDENCE_VERIFICATION_KEYS:
        if isinstance(source.get(key), str):
            source[key] = source[key].strip()
    for key in SOURCE_SUPPORT_KEYS:
        value = source.get(key)
        if isinstance(value, list) and all(isinstance(field, str) for field in value):
            source[key] = sorted(set(value))
    return json.dumps(normalized, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def _upstream_source_records(rows_by_stage, label):
    """Freeze the nearest declaration for each transitive source identity.

    A declared but unverified/context-only source stops fallback just as a
    verified source does. Never attach an older quote to a newer metadata row.
    Select all distinct records at that stage, including negative ledger rows.
    """
    rows = [_single_bound_row(rows_by_stage, name, label) for name in EVIDENCE_BASELINE_ORDER]
    aliases = _evidence_alias_groups(rows)
    claimed = set()
    selected = {}
    for row in rows:
        declared = set()
        for record in _row_source_records(row):
            tokens = _expand_evidence_aliases(_evidence_tokens(record["source"]), aliases)
            if tokens & claimed:
                continue
            declared.update(tokens)
            selected.setdefault(_source_record_identity(record), record)
        # Do not let one record suppress other declarations in this same row.
        claimed.update(declared)
    return [selected[key] for key in sorted(selected)]


def _has_positive_fetch_metadata(source):
    if not isinstance(source,dict):
        return False
    if source.get("fetched") is False:
        return False
    status=str(source.get("fetch_status") or "").strip().lower()
    if re.search(
        r"fail|error|timeout|timed_out|blocked|unavailable|not_fetched|"
        r"pending|unknown|queued|in_progress|processing|not_started|unresolved",
        status,
    ):
        return False
    if source.get("fetched") is True:
        return True
    return any(
        key!="fetched" and bool(source.get(key))
        for key in FETCH_METADATA_KEYS
    )


def _source_evidence_is_usable(source):
    if not isinstance(source,dict):
        return False
    for flag in (
        "fetched","resolved_article_matches_quote","headline_only","rss_or_snippet_only"
    ):
        if flag in source and not isinstance(source.get(flag),bool):
            return False
    present_statuses=[]
    for key in ("source_quote_status","quote_status"):
        if key not in source:
            continue
        value=source.get(key)
        if not _nonempty_text(value):
            return False
        present_statuses.append(value.strip())
    if not present_statuses:
        return False
    if any(status not in USABLE_QUOTE_STATUSES for status in present_statuses):
        return False
    if len(set(present_statuses))!=1:
        return False
    if not _has_positive_fetch_metadata(source):
        return False
    if source.get("resolved_article_matches_quote") is False:
        return False
    if source.get("headline_only") is True or source.get("rss_or_snippet_only") is True:
        return False
    return bool(_source_evidence_texts_raw(source))


def _source_evidence_texts_raw(source):
    texts=[]
    if not isinstance(source,dict):
        return texts
    for key in GROUNDING_QUOTE_TEXT_KEYS:
        value=source.get(key)
        if _nonempty_text(value):
            texts.append(value.strip())
        elif isinstance(value,list):
            texts.extend(x.strip() for x in value if _nonempty_text(x))
    return list(dict.fromkeys(texts))



def _source_evidence_texts(source):
    if not _source_evidence_is_usable(source):
        return []
    return _source_evidence_texts_raw(source)


def _source_evidence_package(source):
    if not isinstance(source,dict) or not _source_evidence_is_usable(source):
        return {}
    package={
        "__effective_visible_support__": sorted(_source_supported_visible_fields(source)),
        "__support_declarations__": {
            key: sorted({
                value for value in source.get(key,[])
                if value in VISIBLE_COPY_FIELDS
            })
            for key in (
                "visible_claim_support","visible_fields_supported","visible_supports","supports"
            )
            if key in source and isinstance(source.get(key),list)
        },
    }
    for key in EVIDENCE_TEXT_KEYS + EVIDENCE_VERIFICATION_KEYS:
        if key not in source:
            continue
        value=source.get(key)
        if isinstance(value,str):
            value=value.strip()
        if value in (None,"",[]):
            continue
        package[key]=copy.deepcopy(value)
    return package


def validate_v5_stage_05_handoff_row(row,label):
    """Validate the 0.5 -> V5 0.6 grounding handoff without inventing evidence.

    This is deliberately narrower than a general claim-entailment engine. It
    requires the visible fact carried by a passing 0.5 row to be linked to
    explicit, field-authorized literal source excerpts with real fetch/quote
    verification metadata. Preserved context-only/paraphrase-only records may
    remain in the row, but they cannot satisfy this grounding handoff.
    """
    if not isinstance(row,dict):
        raise Blocked(f"{label} V5 0.5 handoff row must be object")
    fact=row.get("fact")
    if _normalized_visible_value("fact",fact) is None:
        raise Blocked(f"{label} V5 0.5 handoff requires non-empty visible fact")
    sources=row.get("fact_sources")
    if not isinstance(sources,list) or not sources or any(not isinstance(source,dict) for source in sources):
        raise Blocked(f"{label} V5 0.5 handoff requires non-empty fact_sources objects")

    coverage=row.get("claim_source_coverage")
    if not isinstance(coverage,dict) or coverage.get("status")!="PASS":
        raise Blocked(f"{label} V5 0.5 handoff requires claim_source_coverage.status=PASS")
    visible_fact=coverage.get("visible_fact")
    if not isinstance(visible_fact,dict):
        raise Blocked(f"{label} V5 0.5 handoff requires claim_source_coverage.visible_fact")
    claim=visible_fact.get("claim")
    if _normalized_visible_value("fact",claim)!=_normalized_visible_value("fact",fact):
        raise Blocked(f"{label} V5 0.5 visible_fact.claim must match the carried fact")
    refs=visible_fact.get("supported_by_source_ids")
    if not isinstance(refs,list) or not refs or any(not _nonempty_text(ref) for ref in refs):
        raise Blocked(f"{label} V5 0.5 supported_by_source_ids must be a non-empty string array")
    normalized_refs=[ref.strip() for ref in refs]
    if len(normalized_refs)!=len(set(normalized_refs)):
        raise Blocked(f"{label} V5 0.5 supported_by_source_ids contains duplicates")
    if coverage.get("unsupported_visible_claim_count")!=0:
        raise Blocked(f"{label} V5 0.5 unsupported_visible_claim_count must be 0")

    token_index={}
    for index,source in enumerate(sources):
        tokens=_evidence_tokens(source)
        if not tokens:
            raise Blocked(f"{label} V5 0.5 fact_sources[{index}] requires source identity token")
        for token in tokens:
            token_index.setdefault(token,[]).append((index,source))

    for ref in normalized_refs:
        matches=token_index.get(ref,[])
        if len(matches)!=1:
            raise Blocked(f"{label} V5 0.5 evidence ref {ref!r} must resolve to exactly one fact_source; found {len(matches)}")
        index,source=matches[0]
        explicit_support=[key for key in SOURCE_SUPPORT_KEYS if key in source]
        if not explicit_support:
            raise Blocked(f"{label} V5 0.5 grounding source {ref!r} requires explicit visible-field support")
        if "fact" not in _source_supported_visible_fields(source):
            raise Blocked(f"{label} V5 0.5 grounding source {ref!r} is not authorized for fact")
        if source.get("fetched") is not True:
            raise Blocked(f"{label} V5 0.5 grounding source {ref!r} requires fetched=true")
        if not _source_evidence_is_usable(source):
            raise Blocked(f"{label} V5 0.5 grounding source {ref!r} requires a verified literal quote and usable fetch metadata")
        if not _source_evidence_texts_raw(source):
            raise Blocked(f"{label} V5 0.5 grounding source {ref!r} has no literal source excerpt")

def _evidence_package_identity(package):
    if not isinstance(package,dict) or not package:
        return None
    return json.dumps(
        package,sort_keys=True,ensure_ascii=False,separators=(",",":")
    )


def _evidence_ref_identity(ref,packages_by_ref):
    packages=packages_by_ref.get(ref,[]) if isinstance(packages_by_ref,dict) else []
    if len(packages)!=1:
        return None
    return _evidence_package_identity(packages[0])


def _duplicate_evidence_ref_aliases(refs,packages_by_ref):
    seen={}
    duplicates={}
    for ref in refs:
        identity=_evidence_ref_identity(ref,packages_by_ref)
        if identity is None:
            continue
        if identity in seen and seen[identity]!=ref:
            duplicates.setdefault(seen[identity],[]).append(ref)
        else:
            seen[identity]=ref
    return duplicates


def _unique_evidence_refs_by_identity(refs,packages_by_ref):
    unique=[]
    seen=set()
    for ref in refs:
        identity=_evidence_ref_identity(ref,packages_by_ref)
        key=("package",identity) if identity is not None else ("ref",ref)
        if key in seen:
            continue
        seen.add(key)
        unique.append(ref)
    return unique


def _row_evidence_token_packages(row):
    packages={}
    if not isinstance(row,dict):
        return packages
    containers=[]
    if isinstance(row.get("fact_sources"),list):
        containers.extend(row["fact_sources"])
    if isinstance(row.get("source_discovery_ledger"),list):
        containers.extend(row["source_discovery_ledger"])
    for source in containers:
        if not isinstance(source,dict):
            continue
        fields=_source_supported_visible_fields(source)
        if not fields:
            continue
        if source in (row.get("source_discovery_ledger") or []):
            outcome=str(source.get("outcome") or "").strip().lower()
            if not any(
                key in source
                for key in ("visible_claim_support","visible_fields_supported","visible_supports","supports")
            ) and outcome not in {"used_in_fact_sources","used_for_visible_claims","accepted_visible_evidence"}:
                continue
        package=_source_evidence_package(source)
        if not package:
            continue
        for token in _evidence_tokens(source):
            packages.setdefault(token,[]).append(package)
    deduped={}
    for token,items in packages.items():
        seen=set()
        unique=[]
        for package in items:
            key=json.dumps(package,sort_keys=True,ensure_ascii=False,separators=(",",":"))
            if key in seen:
                continue
            seen.add(key)
            unique.append(package)
        deduped[token]=unique
    return deduped


def _row_evidence_token_texts(row):
    token_texts={}
    if not isinstance(row,dict):
        return token_texts
    for source in row.get("fact_sources",[]) if isinstance(row.get("fact_sources"),list) else []:
        if not isinstance(source,dict) or not _source_supported_visible_fields(source):
            continue
        texts=_source_evidence_texts(source)
        for token in _evidence_tokens(source):
            if texts:
                token_texts.setdefault(token,[]).extend(texts)
    for entry in row.get("source_discovery_ledger",[]) if isinstance(row.get("source_discovery_ledger"),list) else []:
        if not isinstance(entry,dict):
            continue
        fields=_source_supported_visible_fields(entry)
        outcome=str(entry.get("outcome") or "").strip().lower()
        if not any(
            key in entry
            for key in ("visible_claim_support","visible_fields_supported","visible_supports","supports")
        ) and outcome not in {"used_in_fact_sources","used_for_visible_claims","accepted_visible_evidence"}:
            fields=set()
        if not fields:
            continue
        texts=_source_evidence_texts(entry)
        for token in _evidence_tokens(entry):
            if texts:
                token_texts.setdefault(token,[]).extend(texts)
    return {token:list(dict.fromkeys(texts)) for token,texts in token_texts.items()}


def _add_evidence_tokens(token_support, source, fields):
    if not fields:
        return
    for key in ("id","source_id","url","source_url","canonical_url"):
        value=source.get(key) if isinstance(source,dict) else None
        if _nonempty_text(value):
            token_support.setdefault(value.strip(),set()).update(fields)


def _evidence_alias_groups(rows):
    """Join source identifiers transitively, including aliases in older stages."""
    groups=[]
    for row in rows:
        for key in ("fact_sources","source_discovery_ledger"):
            for source in row.get(key,[]) if isinstance(row.get(key),list) else []:
                tokens=_evidence_tokens(source)
                if not tokens:
                    continue
                separate=[]
                for group in groups:
                    if group & tokens:
                        tokens.update(group)
                    else:
                        separate.append(group)
                groups=separate+[tokens]
    return groups


def _expand_evidence_aliases(tokens,groups):
    expanded=set(tokens)
    for group in groups:
        if group & expanded:
            expanded.update(group)
    return expanded


def _row_evidence_token_state(row, alias_groups=None, *, include_claim_coverage=True):
    """Resolve field authority without confusing it with quote availability.

    Explicit scope is a ceiling across all aliases in a row. Coverage names a
    claim/source association; it cannot widen that ceiling or undo exclusion.
    The existing ledger outcome vocabulary is deliberately unchanged here.
    """
    token_support = {}
    explicitly_excluded = set()
    explicitly_scoped = {}
    if not isinstance(row, dict):
        return token_support, explicitly_excluded
    groups = _evidence_alias_groups([row]) if alias_groups is None else alias_groups
    for container in SOURCE_CONTAINERS:
        records = row.get(container)
        if not isinstance(records, list):
            continue
        for source in records:
            if not isinstance(source, dict):
                continue
            tokens = _expand_evidence_aliases(_evidence_tokens(source), groups)
            fields = _source_supported_visible_fields(source)
            has_scope = any(key in source for key in SOURCE_SUPPORT_KEYS)
            if has_scope:
                for token in tokens:
                    if token in explicitly_scoped:
                        explicitly_scoped[token].intersection_update(fields)
                    else:
                        explicitly_scoped[token] = set(fields)
            if container == "source_discovery_ledger" and not has_scope:
                outcome = str(source.get("outcome") or "").strip().lower()
                if outcome not in {"used_in_fact_sources", "used_for_visible_claims", "accepted_visible_evidence"}:
                    fields = set()
            if not fields:
                explicitly_excluded.update(tokens)
            else:
                for token in tokens:
                    token_support.setdefault(token, set()).update(fields)
    coverage = row.get("claim_source_coverage")
    if include_claim_coverage and isinstance(coverage, dict):
        visible = coverage.get("visible_fact")
        refs = visible.get("supported_by_source_ids") if isinstance(visible, dict) else None
        if isinstance(refs, list):
            for ref in refs:
                if not _nonempty_text(ref):
                    continue
                for token in _expand_evidence_aliases({ref.strip()}, groups):
                    if token not in explicitly_excluded and (
                        token not in explicitly_scoped or "fact" in explicitly_scoped[token]
                    ):
                        token_support.setdefault(token, set()).add("fact")
    for token in list(token_support):
        if token in explicitly_scoped:
            token_support[token].intersection_update(explicitly_scoped[token])
        if token in explicitly_excluded or not token_support[token]:
            explicitly_excluded.add(token)
            token_support.pop(token, None)
    return token_support, explicitly_excluded


def _row_evidence_token_support(row):
    support,_=_row_evidence_token_state(row)
    return support


def _upstream_evidence_token_support(rows_by_stage,label):
    resolved_support={}
    resolved_tokens=set()
    aliases=_evidence_alias_groups([
        _single_bound_row(rows_by_stage,stage_name,label)
        for stage_name in EVIDENCE_BASELINE_ORDER
    ])
    for stage_name in EVIDENCE_BASELINE_ORDER:
        row=_single_bound_row(rows_by_stage,stage_name,label)
        stage_support,stage_excluded=_row_evidence_token_state(row,aliases)
        for token in stage_excluded:
            if token not in resolved_tokens:
                resolved_tokens.add(token)
        for token,fields in stage_support.items():
            if token not in resolved_tokens:
                resolved_support[token]=set(fields)
                resolved_tokens.add(token)
    return resolved_support


def _package_texts(package):
    # Use the same quote-only projection as the standalone row path. Packages
    # retain editorial fields for exact identity/preservation, not grounding.
    return _source_evidence_texts_raw(package)


def _nearest_upstream_evidence_packages(rows_by_stage,label,allowed_evidence_support):
    allowed=set(allowed_evidence_support)
    resolved={}
    unresolved=set(allowed)
    rows=[
        _single_bound_row(rows_by_stage,stage_name,label)
        for stage_name in EVIDENCE_BASELINE_ORDER
    ]
    aliases=_evidence_alias_groups(rows)
    for stage_name,row in zip(EVIDENCE_BASELINE_ORDER,rows):
        if not unresolved:
            break
        stage_support,stage_excluded=_row_evidence_token_state(row,aliases)
        stage_packages=_row_evidence_token_packages(row)
        for token in sorted(unresolved):
            if token in stage_excluded:
                unresolved.remove(token)
                continue
            if token in stage_support:
                package_tokens=_expand_evidence_aliases({token},aliases)
                packages=[]
                seen=set()
                for package_token in sorted(package_tokens):
                    for package in stage_packages.get(package_token,[]):
                        identity=_evidence_package_identity(package)
                        if identity in seen:
                            continue
                        seen.add(identity)
                        packages.append(package)
                if len(packages)>1:
                    raise Blocked(
                        f"{label} nearest authoritative evidence token {token} is ambiguous: "
                        f"multiple distinct usable quote/claim packages at stage {stage_name}"
                    )
                if packages:
                    resolved[token]=packages
                unresolved.remove(token)
    return resolved


def _upstream_evidence_token_texts(rows_by_stage,label,allowed_evidence_support):
    packages=_nearest_upstream_evidence_packages(
        rows_by_stage,label,allowed_evidence_support
    )
    return {
        token:_package_texts(items[0])
        for token,items in packages.items()
        if items and _package_texts(items[0])
    }


def _upstream_evidence_token_packages(rows_by_stage,label,allowed_evidence_support):
    return _nearest_upstream_evidence_packages(
        rows_by_stage,label,allowed_evidence_support
    )


def _validate_dimension_evidence(
    density,row_06,label,true_dimensions,
    allowed_evidence_support,allowed_evidence_packages
):
    mapping=density.get("dimension_evidence")
    if not isinstance(mapping,dict) or set(mapping)!=set(true_dimensions):
        raise Blocked(
            f"{label} 0.6 density_audit.dimension_evidence must map exactly true dimensions {sorted(true_dimensions)}"
        )
    if allowed_evidence_support is None:
        raise Blocked(f"{label} 0.6 dimension_evidence validation requires explicit bound upstream evidence support")
    evidence_support={token:set(fields) for token,fields in allowed_evidence_support.items()}
    if not evidence_support:
        raise Blocked(f"{label} 0.6 requires bound upstream source evidence support for dimension_evidence")
    for name in true_dimensions:
        entry=mapping.get(name)
        if not isinstance(entry,dict):
            raise Blocked(f"{label} zero-delta 0.6 dimension_evidence.{name} must be an object")
        fields=entry.get("fields")
        valid_fields=(
            isinstance(fields,list)
            and bool(fields)
            and all(isinstance(x,str) for x in fields)
        )
        if not valid_fields or len(fields)!=len(set(fields)) or any(x not in VISIBLE_COPY_FIELDS for x in fields):
            raise Blocked(f"{label} zero-delta 0.6 dimension_evidence.{name}.fields must be a non-empty unique visible-field subset")
        for field in fields:
            if _normalized_visible_value(field,row_06.get(field,_MISSING)) is None:
                raise Blocked(f"{label} zero-delta 0.6 dimension_evidence.{name} references empty/missing field {field}")
        refs=entry.get("evidence_refs")
        if not isinstance(refs,list) or not refs or any(not _nonempty_text(x) for x in refs):
            raise Blocked(f"{label} zero-delta 0.6 dimension_evidence.{name}.evidence_refs must be non-empty strings")
        normalized_refs=[x.strip() for x in refs]
        if len(normalized_refs)!=len(set(normalized_refs)):
            raise Blocked(f"{label} zero-delta 0.6 dimension_evidence.{name}.evidence_refs must be unique after normalization")
        alias_duplicates=_duplicate_evidence_ref_aliases(
            normalized_refs,allowed_evidence_packages
        )
        if alias_duplicates:
            raise Blocked(
                f"{label} 0.6 dimension_evidence.{name}.evidence_refs contain aliases "
                f"for the same resolved source/evidence package {alias_duplicates}"
            )
        unknown=[x for x in normalized_refs if x not in evidence_support]
        if unknown:
            raise Blocked(f"{label} 0.6 dimension_evidence.{name} has unbound evidence refs {unknown}")
        scope_issues = _content_core.field_evidence_ref_issues(entry)
        if scope_issues:
            raise Blocked(f"{label} {scope_issues[0].rule_id}: {scope_issues[0].message}")
        field_refs = _content_core.dimension_field_refs(entry)
        unsupported = {
            ref: sorted(field for field in fields if ref in field_refs[field]
                        and field not in evidence_support.get(ref, set()))
            for ref in normalized_refs
            if any(ref in field_refs[field] and field not in evidence_support.get(ref, set())
                   for field in fields)
        }
        if unsupported:
            raise Blocked(
                f"{label} 0.6 dimension_evidence.{name} refs do not support mapped visible fields {unsupported}"
            )


_visible_value_text = _content_core._visible_value_text


_canonical_numeric_text = _semantic_atoms._canonical_numeric_text

MAGNITUDE_CANONICAL = _semantic_atoms.MAGNITUDE_CANONICAL

_quantitative_signal_from_match = _semantic_atoms.quantitative_signal_from_match

def _quantitative_signal_kind(signal):
    match=re.fullmatch(
        r"(?:(?:<=|>=|<|>|~))?[+-]?(?P<currency>[$€£¥₩]?)(?P<number>\d+(?:\.\d+)?)(?:\s+(?P<suffix>.+))?",
        signal,
    )
    if not match:
        return None
    suffix=list((match.group("suffix") or "").lower().split())
    if suffix and suffix[0] in {"k","m","bn","tn"}:
        suffix=suffix[1:]
    return ((match.group("currency") or "").lower(),tuple(suffix))



_changed_state_match_strength = _semantic_atoms.changed_state_match_strength

def _changed_state_match_is_realized(text,match):
    return _changed_state_match_strength(text,match)>0


def _signal_strength_occurrences(dimension,text):
    occurrences={}
    if dimension!="changed_state":
        for signal,count in _signal_counter(dimension,text).items():
            occurrences[signal]=[1]*count
        return occurrences
    for occurrence in _canonical_changed_state_occurrences(text):
        occurrences.setdefault(occurrence["marker"],[]).append(occurrence["strength"])
    return {marker:sorted(values) for marker,values in occurrences.items()}


def _signal_strengths(dimension,text):
    return {
        marker:max(strengths)
        for marker,strengths in _signal_strength_occurrences(dimension,text).items()
        if strengths
    }


def _governed_copy_dimension_strength_occurrences(dimension,normalized_by_field):
    occurrences={}
    for field in VISIBLE_COPY_FIELDS:
        for marker,strengths in _signal_strength_occurrences(
            dimension,_visible_value_text(normalized_by_field.get(field))
        ).items():
            occurrences.setdefault(marker,[]).extend(strengths)
    return {marker:sorted(values) for marker,values in occurrences.items()}


def _governed_copy_dimension_strengths(dimension,normalized_by_field):
    return {
        marker:max(strengths)
        for marker,strengths in _governed_copy_dimension_strength_occurrences(
            dimension,normalized_by_field
        ).items()
        if strengths
    }


def _strength_deepening_count(upstream,current):
    before=sorted(upstream)
    after=sorted(current)
    return sum(1 for old,new in zip(before,after) if new>old)


_strength_multiset_covers = _content_core._strength_multiset_covers



def _is_calendar_may(text,match):
    if match.group(0).casefold()!="may":
        return False
    prefix=text[:match.start()]
    suffix=text[match.end():]
    if re.match(
        r"\s+\d{1,2}(?:st|nd|rd|th)?\b(?:,?\s+(?:19|20)\d{2}\b)?",
        suffix,re.IGNORECASE,
    ):
        return True
    if re.match(
        r"\s+(?:19|20)\d{2}\b",
        suffix,re.IGNORECASE,
    ):
        return True
    if match.group(0)=="May" and re.search(
        r"\b(?:in|since|from|during|by|through|until|around)\s*$",
        prefix,re.IGNORECASE,
    ):
        return True
    return False


def _dimension_match_is_valid(dimension,marker,text,match):
    if (
        dimension=="boundary_or_uncertainty"
        and marker=="uncertain_conditional"
        and _is_calendar_may(text,match)
    ):
        return False
    if (
        dimension=="next_watchpoint"
        and marker=="generic_watch"
        and match.group(0).casefold()=="next"
        and re.match(r"\s+to\b",text[match.end():],re.IGNORECASE)
    ):
        return False
    if dimension=="changed_state" and not _changed_state_match_is_realized(text,match):
        return False
    return True


def _canonical_changed_state_marker(text,marker,match):
    if marker=="commencement":
        prefix=text[max(0,match.start()-48):match.start()]
        if re.search(r"\b(?:commercial\s+)?production\s*$",prefix,re.IGNORECASE):
            return "production_commencement"
    if marker=="production_operation":
        matched=match.group(0)
        suffix=text[match.end():min(len(text),match.end()+48)]
        if (
            re.search(r"\bproduction\b",matched,re.IGNORECASE)
            and re.match(r"\s+(?:has\s+|have\s+|had\s+)?(?:started|began|begun|commenced)\b",suffix,re.IGNORECASE)
        ):
            return "production_commencement"
    return marker


def _canonical_changed_state_occurrences(text):
    occurrences=[]
    for marker,pattern in DIMENSION_CANONICAL_SIGNAL_RES["changed_state"].items():
        for match in pattern.finditer(text):
            strength=_changed_state_match_strength(text,match)
            if strength<=0:
                continue
            canonical=_canonical_changed_state_marker(text,marker,match)
            entry={
                "marker":canonical,
                "original_marker":marker,
                "start":match.start(),
                "end":match.end(),
                "strength":strength,
                "match":match,
            }
            if canonical=="production_commencement":
                merged=False
                for existing in occurrences:
                    if existing["marker"]!="production_commencement":
                        continue
                    if existing["original_marker"]==marker:
                        continue
                    gap=max(
                        0,
                        max(existing["start"],entry["start"])
                        - min(existing["end"],entry["end"]),
                    )
                    if gap<=48:
                        existing["start"]=min(existing["start"],entry["start"])
                        existing["end"]=max(existing["end"],entry["end"])
                        existing["strength"]=max(existing["strength"],entry["strength"])
                        merged=True
                        break
                if merged:
                    continue
            occurrences.append(entry)
    return sorted(occurrences,key=lambda item:(item["start"],item["end"],item["marker"]))


def _signal_counter(dimension,text):
    counts=Counter()
    if dimension=="quantitative_anchor":
        for signal in _semantic_atoms.quantitative_signals(text):
            counts[signal]+=1
        return counts
    if dimension=="changed_state":
        for occurrence in _canonical_changed_state_occurrences(text):
            counts[occurrence["marker"]]+=1
        return counts
    patterns=DIMENSION_CANONICAL_SIGNAL_RES.get(dimension,{})
    for marker,pattern in patterns.items():
        for match in pattern.finditer(text):
            if not _dimension_match_is_valid(dimension,marker,text,match):
                continue
            counts[marker]+=1
    return counts


def _signal_values(dimension, text):
    return set(_signal_counter(dimension,text))


def _governed_copy_dimension_signal_counts(dimension,normalized_by_field):
    counts=Counter()
    for field in VISIBLE_COPY_FIELDS:
        counts.update(
            _signal_counter(dimension,_visible_value_text(normalized_by_field.get(field)))
        )
    return counts


def _governed_copy_dimension_signals(dimension, normalized_by_field):
    return set(_governed_copy_dimension_signal_counts(dimension,normalized_by_field))



def _mask_temporal_period_spans(text):
    if not isinstance(text,str):
        return text
    chars=list(text)
    for start,end,_ in _semantic_atoms.temporal_period_spans(text):
        for index in range(start,end):
            chars[index]=" "
    return "".join(chars)


def _mask_temporal_period_structure(text):
    """Mask periods and their paired wrapper commas for structural parsing."""
    masked=_mask_temporal_period_spans(text)
    if not isinstance(masked,str):
        return masked
    return re.sub(
        r",(?P<gap>\s*),",
        lambda match: " " + match["gap"] + " ",
        masked,
    )


def _factual_identity_counter(text):
    counts=Counter()
    if not isinstance(text,str):
        return counts
    text=_mask_temporal_period_spans(text)
    for match in FACTUAL_IDENTITY_TOKEN_RE.finditer(text):
        token=match.group(0).strip(".,;:()[]{}").casefold()
        if token and token not in FACTUAL_IDENTITY_STOPWORDS:
            counts[token]+=1
    for match in LOCATION_PHRASE_RE.finditer(text):
        token=match.group(1).strip(".,;:()[]{}").casefold()
        if token and token not in FACTUAL_IDENTITY_STOPWORDS:
            counts[token]+=1
    for match in KOREAN_IDENTITY_RE.finditer(text):
        token=match.group(1)
        if token:
            counts[token]+=1
    return counts


def _lexical_predicate_after_auxiliary(tail):
    if not isinstance(tail,str):
        return None,None,False
    match=re.match(
        r"^\s*(?P<negated>not\s+)?"
        r"(?:(?:be|been|being|have|has|had|do|does|did)\s+){0,3}"
        r"(?P<verb>[A-Za-z][A-Za-z-]{1,})\b"
        r"\s*(?P<tail>.*)$",
        tail,re.IGNORECASE,
    )
    if not match:
        return None,None,False
    return match.group("verb"),match.group("tail"),bool(match.group("negated"))


def _copular_factual_polarized_tokens(tail):
    """Return copular complement tokens with local polarity preserved."""
    if not isinstance(tail,str):
        return []
    # Preserve subordinate-clause boundaries before semantic-span masking can
    # erase causal markers such as "because".
    tail=re.split(
        r"\b(?:because|since|although|though|if|unless|when|where|which|who)\b"
        r"|\bdue\s+to\b",
        tail,maxsplit=1,flags=re.IGNORECASE,
    )[0]
    residual=list(tail)
    spans=[]
    for observation in _semantic_atoms.quantitative_observations(tail, include_temporal=True):
        spans.append((observation.start,observation.end))
    for dimension in (
        "prior_state","changed_state","boundary_or_uncertainty",
        "transmission_path","next_watchpoint",
    ):
        for pattern in DIMENSION_CANONICAL_SIGNAL_RES.get(dimension,{}).values():
            for match in pattern.finditer(tail):
                spans.append((match.start(),match.end()))
    for match in LOCATION_PHRASE_RE.finditer(tail):
        spans.append((match.start(),match.end()))
    for start,end in spans:
        for index in range(start,end):
            residual[index]=" "
    residual="".join(residual)
    # Temporal syntax is governed by period bindings, not by copular content.
    residual=_mask_temporal_period_spans(residual)

    polarized=[]
    for segment in re.split(r"\b(?:and|but|while|whereas)\b|,",residual,flags=re.IGNORECASE):
        local=segment.strip()
        if not local:
            continue
        # Do not let negation inside a subordinate reason/condition become a
        # complement of the main copular subject.
        local=re.split(
            r"\b(?:because|since|although|though|if|unless|when|where|which|who)\b"
            r"|\bdue\s+to\b",
            local,maxsplit=1,flags=re.IGNORECASE,
        )[0].strip()
        if not local:
            continue
        # "neither X nor Y" negates every coordinated complement in
        # that construction, even when discourse/aspect modifiers precede
        # "neither" (for example, "currently neither X nor Y").
        neither_match=re.search(r"\bneither\b",local,re.IGNORECASE)
        if neither_match:
            before=local[:neither_match.start()].strip()
            negated_tail=local[neither_match.end():].strip()
            pieces=[]
            if before:
                pieces.append(("pos",before))
            pieces.extend(
                ("neg",piece.strip())
                for piece in re.split(r"\bnor\b",negated_tail,flags=re.IGNORECASE)
                if piece.strip()
            )
        else:
            if re.match(r"^not\s+only\b",local,re.IGNORECASE):
                local=re.sub(r"^not\s+only\b\s*","",local,count=1,flags=re.IGNORECASE)
                negation=None
            else:
                negation=re.search(r"\b(?:not|never|no)\b",local,re.IGNORECASE)
            pieces=[("pos",local)]
            if negation:
                pieces=[]
                before=local[:negation.start()].strip()
                after=local[negation.end():].strip()
                if before:
                    pieces.append(("pos",before))
                if after:
                    pieces.append(("neg",after))
        for polarity,piece in pieces:
            for word in FACTUAL_CONTENT_WORD_RE.findall(piece):
                token=word.casefold()
                if token not in FACTUAL_CONTENT_STOPWORDS:
                    polarized.append((polarity,token))
    return polarized


def _copular_factual_tokens(tail):
    return [token for _,token in _copular_factual_polarized_tokens(tail)]
def _korean_factual_tokens(text):
    if not isinstance(text,str) or not re.search(r"[가-힣]",text):
        return []
    tokens=_claim_relations.korean_description_tokens(text)
    for clause_observation in _claim_relations.clauses(text):
        clause=clause_observation.text
        residual=list(clause)
        spans=[]
        for observation in _semantic_atoms.quantitative_observations(clause, include_temporal=True):
            spans.append((observation.start,observation.end))
        for dimension in DENSITY_DIMENSIONS:
            if dimension=="quantitative_anchor":
                continue
            for pattern in DIMENSION_CANONICAL_SIGNAL_RES.get(dimension,{}).values():
                for match in pattern.finditer(clause):
                    start,end=match.start(),match.end()
                    while start>0 and re.match(r"[가-힣]",clause[start-1]):
                        start-=1
                    while end<len(clause) and re.match(r"[가-힣]",clause[end]):
                        end+=1
                    spans.append((start,end))
        for start,end in spans:
            for index in range(start,end):
                residual[index]=" "
        residual="".join(residual)
        if not (
            re.search(r"[가-힣]{2,}(?:했다|하였다|한다|된다|됐다|되었다)\b",residual)
            or re.search(r"[가-힣]{2,}?하지\s+(?:않았다|않는다)\b",residual)
        ):
            continue
        for word in re.findall(r"[가-힣]{2,}",residual):
            if word not in {"그리고","그러나","하지만","때문에","따라서"}:
                tokens.append(word)
    return tokens


def _korean_factual_relation_counter(text):
    return _claim_relations.korean_relations(text)


def _factual_predicate_content_counter(text):
    counts=Counter()
    if not isinstance(text,str):
        return counts
    text=_mask_temporal_period_structure(text)
    for match in CONTRACTED_AUX_FACTUAL_RE.finditer(text):
        aux=match.group("contracted_aux").casefold()
        tail=match.group("contracted_tail") or ""
        if aux in {"is","are","was","were"}:
            for token in _copular_factual_tokens(tail):
                counts[token]+=1
        else:
            lexical_verb,lexical_tail,_=_lexical_predicate_after_auxiliary(tail)
            if lexical_verb:
                for word in [lexical_verb]+FACTUAL_CONTENT_WORD_RE.findall(lexical_tail or ""):
                    token=word.casefold()
                    if token not in FACTUAL_CONTENT_STOPWORDS:
                        counts[token]+=1
    for match in FACTUAL_PREDICATE_RE.finditer(text):
        tail=match.group("tail")
        for word in FACTUAL_CONTENT_WORD_RE.findall(tail):
            token=word.casefold()
            if token not in FACTUAL_CONTENT_STOPWORDS:
                counts[token]+=1
    for match in GENERIC_FACTUAL_PREDICATE_RE.finditer(text):
        verb=match.group("verb_after_connector") or match.group("verb_after_subject")
        tail=match.group("tail_after_connector") or match.group("tail_after_subject") or ""
        if verb:
            token=verb.casefold()
            if token not in FACTUAL_CONTENT_STOPWORDS:
                counts[token]+=1
        for word in FACTUAL_CONTENT_WORD_RE.findall(tail):
            token=word.casefold()
            if token not in FACTUAL_CONTENT_STOPWORDS:
                counts[token]+=1
    for pattern,verb_group,tail_group in (
        (SENTENCE_PRONOUN_FACTUAL_RE,"sentence_pronoun_verb","sentence_pronoun_tail"),
        (SENTENCE_PROPER_FACTUAL_RE,"sentence_proper_verb","sentence_proper_tail"),
    ):
        for match in pattern.finditer(text):
            verb=match.group(verb_group)
            tail=match.group(tail_group)
            if verb.casefold() in {"am","is","are","was","were","be","been","being"}:
                for token in _copular_factual_tokens(tail):
                    counts[token]+=1
                continue
            if verb.casefold() in {"has","have","had","do","does","did"}:
                lexical_verb,lexical_tail,_=_lexical_predicate_after_auxiliary(tail)
                if not lexical_verb:
                    continue
                verb=lexical_verb
                tail=lexical_tail or ""
            tail_words=FACTUAL_CONTENT_WORD_RE.findall(tail or "")
            words=list(tail_words)
            if tail_words or _looks_like_zero_argument_factual_verb(verb):
                words.insert(0,verb)
            for word in words:
                token=word.casefold()
                if token not in FACTUAL_CONTENT_STOPWORDS:
                    counts[token]+=1
    for match in EXPLICIT_SUBJECT_FACTUAL_PREDICATE_RE.finditer(text):
        verb=match.group("explicit_verb")
        if verb.casefold() in {"am","is","are","was","were","be","been","being"}:
            for token in _copular_factual_tokens(match.group("explicit_tail")):
                counts[token]+=1
            continue
        tail=match.group("explicit_tail")
        if verb.casefold() in {"has","have","had","do","does","did"}:
            lexical_verb,lexical_tail,_=_lexical_predicate_after_auxiliary(tail)
            if not lexical_verb:
                continue
            verb=lexical_verb
            tail=lexical_tail or ""
        for word in [verb]+FACTUAL_CONTENT_WORD_RE.findall(tail):
            token=word.casefold()
            if token not in FACTUAL_CONTENT_STOPWORDS:
                counts[token]+=1
    for match in MODAL_FACTUAL_PREDICATE_RE.finditer(text):
        # Copular auxiliaries are handled by the state/modality validators.
        if match.group("verb").casefold() in {"be","have"}:
            continue
        for word in [match.group("verb")]+FACTUAL_CONTENT_WORD_RE.findall(match.group("tail")):
            token=word.casefold()
            if token not in FACTUAL_CONTENT_STOPWORDS:
                counts[token]+=1
    for match in COMMA_PARTICIPIAL_FACTUAL_RE.finditer(text):
        for word in [match.group("verb")]+FACTUAL_CONTENT_WORD_RE.findall(match.group("tail")):
            token=word.casefold()
            if token not in FACTUAL_CONTENT_STOPWORDS:
                counts[token]+=1
    for word in _korean_factual_tokens(text):
        counts[word]+=1
    for match in DETERMINER_SENTENCE_FACTUAL_RE.finditer(text):
        verb=match.group("sentence_verb")
        tail=match.group("sentence_tail") or ""
        if verb.casefold() in {"am","is","are","was","were","be","been","being"}:
            for token in _copular_factual_tokens(tail):
                counts[token]+=1
            continue
        if verb.casefold() in {"has","have","had","do","does","did"}:
            continue
        for word in [verb]+FACTUAL_CONTENT_WORD_RE.findall(tail):
            token=word.casefold()
            if token not in FACTUAL_CONTENT_STOPWORDS:
                counts[token]+=1
    return counts


ZERO_ARGUMENT_SUBJECT_BOUND_STATE_VERBS = {
    "started","completed","delayed","approved","launched","shipped",
    "resumed","restarted","suspended","cancelled","canceled","signed",
}


ZERO_ARGUMENT_IRREGULAR_FACTUAL_VERBS = {
    "sold","fell","rose","grew","ran","went","came","sank","broke","burst",
    "shut","left","won","lost","drove","flew","stood","sat","lay","led","paid",
}


def _looks_like_zero_argument_factual_verb(verb):
    token=str(verb or "").strip().casefold()
    if not token or token in FACTUAL_CONTENT_STOPWORDS:
        return False
    return (
        re.fullmatch(r"[a-z][a-z-]*(?:s|ed|ing)",token) is not None
        or token in ZERO_ARGUMENT_IRREGULAR_FACTUAL_VERBS
    )


FACTUAL_AUXILIARY_VERBS = {
    "am","is","are","was","were","be","been","being",
    "has","have","had","do","does","did",
    "can","could","may","might","will","would","must","should","shall",
}
FACTUAL_SUBJECT_FALSE_HEADS = FACTUAL_AUXILIARY_VERBS | {
    "started","starting","approved","delayed","completed","resumed","restarted",
    "suspended","cancelled","canceled","signed","launched","shipped","shipping",
    "commenced","began","begun",
}


def _is_finite_factual_verb_token(token):
    value=str(token or "").strip().casefold()
    return value in FACTUAL_AUXILIARY_VERBS or _looks_like_zero_argument_factual_verb(value)


def _repair_captured_subject_predicate(subject,verb,tail):
    normalized_subject=re.sub(r"\s+"," ",str(subject or "").strip())
    current=str(verb or "").strip()
    remainder=str(tail or "").strip()
    if _is_finite_factual_verb_token(current):
        return normalized_subject,current,remainder
    words=[current]+re.findall(r"[A-Za-z][A-Za-z-]*",remainder)
    for index,candidate in enumerate(words[1:],start=1):
        if _is_finite_factual_verb_token(candidate):
            repaired_subject=" ".join(
                [normalized_subject]+[part for part in words[:index] if part]
            ).strip()
            repaired_tail=" ".join(words[index+1:])
            return repaired_subject,candidate,repaired_tail
    return normalized_subject,current,remainder


def _factual_predicate_subject_counter(text):
    """Keep predicate content attached to its local subject, not a global bag."""
    counts=Counter()
    if not isinstance(text,str):
        return counts
    original_text=text
    counts.update(_claim_relations.english_factual_period_relations(original_text))
    counts.update(_claim_relations.english_copular_period_relations(original_text))
    counts.update(_claim_relations.copular_subordinate_relations(original_text))
    counts.update(_claim_relations.korean_period_relations(original_text))
    text=_mask_temporal_period_structure(text)
    counts.update(_korean_factual_relation_counter(text))
    counts.update(_claim_relations.english_relations(text))
    for pattern in (
        FACTUAL_PREDICATE_RE,GENERIC_FACTUAL_PREDICATE_RE,
        EXPLICIT_SUBJECT_FACTUAL_PREDICATE_RE,
        SENTENCE_PRONOUN_FACTUAL_RE,
        SENTENCE_PROPER_FACTUAL_RE,
        DETERMINER_SENTENCE_FACTUAL_RE,
        COMMA_INDEPENDENT_FACTUAL_RE,
        CONTRACTED_AUX_FACTUAL_RE,
        MODAL_FACTUAL_PREDICATE_RE,COMMA_PARTICIPIAL_FACTUAL_RE,
    ):
        for match in pattern.finditer(text):
            groups=match.groupdict()
            tail_name=next((name for name in (
                                "tail","tail_after_connector","tail_after_subject","explicit_tail",
                                "sentence_pronoun_tail","sentence_proper_tail","sentence_tail",
                                "comma_tail","contracted_tail"
                            ) if name in groups),None)
            verb_name=next((name for name in (
                                "verb","verb_after_connector","verb_after_subject","explicit_verb",
                                "sentence_pronoun_verb","sentence_proper_verb","sentence_verb",
                                "comma_verb","contracted_aux"
                            ) if groups.get(name)),None)
            if not verb_name:
                continue
            start=match.start(verb_name)
            tail_value=(groups.get(tail_name) or "") if tail_name else ""
            tail_start=match.start(tail_name) if tail_name and groups.get(tail_name) else match.end(verb_name)
            verb=groups[verb_name].strip().casefold()
            proper_subject=groups.get("sentence_proper_subject")
            determiner_subject=groups.get("sentence_subject")
            comma_subject=groups.get("comma_subject")
            contracted_subject=groups.get("contracted_subject")
            captured_subject=proper_subject or determiner_subject or comma_subject or contracted_subject
            if (determiner_subject or comma_subject) and captured_subject:
                captured_subject,verb,tail_value=_repair_captured_subject_predicate(
                    captured_subject,verb,tail_value
                )
            if captured_subject:
                normalized_subject=re.sub(r"\s+"," ",captured_subject.strip()).casefold()
                if determiner_subject or comma_subject or (
                    contracted_subject and re.match(
                        r"^(?:the|a|an|this|that|these|those)\b",
                        contracted_subject,re.IGNORECASE,
                    )
                ):
                    normalized_subject=re.sub(
                        r"^(?:the|a|an|this|that|these|those)\s+","",
                        normalized_subject,count=1,flags=re.IGNORECASE,
                    )
                subject=normalized_subject
            else:
                subject=_claim_subject_for_span(text,start,tail_start)
            polarity="pos"
            contracted_aux=groups.get("contracted_aux")
            if contracted_aux:
                aux=contracted_aux.casefold()
                polarity="neg"
                if aux in {"is","are","was","were"}:
                    for token in _copular_factual_tokens(tail_value):
                        counts[(subject,"neg:be",token)]+=1
                    continue
                lexical_verb,lexical_tail,_=_lexical_predicate_after_auxiliary(tail_value)
                if not lexical_verb:
                    continue
                verb=lexical_verb.casefold()
                tail_value=lexical_tail or ""
            if verb in {"am","is","are","was","were","be","been","being"}:
                for local_polarity,token in _copular_factual_polarized_tokens(tail_value):
                    relation="neg:be" if local_polarity=="neg" else "be"
                    counts[(subject,relation,token)]+=1
                continue
            if verb in {"has","have","had","do","does","did"}:
                lexical_verb,lexical_tail,negated=_lexical_predicate_after_auxiliary(tail_value)
                if not lexical_verb:
                    continue
                verb=lexical_verb.casefold()
                polarity="neg" if negated else "pos"
                tail_value=lexical_tail or ""
            elif re.match(r"^\s*not\b",tail_value,re.IGNORECASE):
                polarity="neg"
                tail_value=re.sub(r"^\s*not\b\s*","",tail_value,count=1,flags=re.IGNORECASE)
            # Stop at a new coordinated clause instead of attaching its object
            # to the preceding predicate.
            tail=re.split(
                r"\b(?:and|but|while|whereas)\b"
                r"|,\s*(?=(?:the|a|an|this|that|these|those)\s+"
                r"(?:[A-Za-z][A-Za-z0-9&._-]*\s+){0,2}"
                r"[A-Za-z][A-Za-z0-9&._-]*\s+[A-Za-z][A-Za-z-]{1,}\b)",
                tail_value,maxsplit=1,flags=re.IGNORECASE,
            )[0]
            content_tokens=[
                word.casefold()
                for word in FACTUAL_CONTENT_WORD_RE.findall(tail)
                if word.casefold() not in FACTUAL_CONTENT_STOPWORDS
            ]
            if not content_tokens:
                if (
                    _looks_like_zero_argument_factual_verb(verb)
                    or verb in ZERO_ARGUMENT_SUBJECT_BOUND_STATE_VERBS
                ):
                    counts[(subject,f"{polarity}:{verb}","__predicate__")]+=1
            else:
                for token in content_tokens:
                    counts[(subject,f"{polarity}:{verb}",token)]+=1
    return counts


LOWERCASE_FACTUAL_FRAGMENT_STOPWORDS = {
    "changed","unchanged","same","sub","gate","fact","implication",
    "overview","placeholder","summary","draft","copy","text","field",
}


LOWERCASE_FACTUAL_FRAGMENT_RE = re.compile(
    r"(?:^|[.;:!?]\s+)"
    r"(?P<fragment>[a-z][a-z0-9_-]{2,}"
    r"(?:\s+[a-z][a-z0-9_-]{2,}){1,3})"
    r"(?=[.;:!?]|$)"
)


def _lowercase_factual_fragment_counter(text):
    counts=Counter()
    if not isinstance(text,str):
        return counts
    for match in LOWERCASE_FACTUAL_FRAGMENT_RE.finditer(text):
        words=[word.casefold() for word in match.group("fragment").split()]
        if any(
            word in FACTUAL_CONTENT_STOPWORDS
            or word in LOWERCASE_FACTUAL_FRAGMENT_STOPWORDS
            for word in words
        ):
            continue
        phrase=" ".join(words)
        counts[f"fragment:{phrase}"]+=1
    return counts


def _literal_factual_token_occurrence_count(text, token):
    """Bound parser-overlap counts by literal occurrences in the governed text.

    Several factual recognizers intentionally overlap so they can catch different
    sentence shapes.  A single lexical occurrence must not consume two or three
    units of evidence merely because multiple recognizers matched the same span.
    Real repeated wording still keeps its occurrence budget because the literal
    token itself appears repeatedly.
    """
    if not isinstance(text,str) or not isinstance(token,str) or not token:
        return 0
    literal=token[len("fragment:"):] if token.startswith("fragment:") else token
    if not literal:
        return 0
    pattern=re.compile(
        r"(?<![A-Za-z0-9가-힣])" + re.escape(literal) + r"(?![A-Za-z0-9가-힣])",
        re.IGNORECASE,
    )
    return sum(1 for _ in pattern.finditer(text))


def _factual_claim_counter(text):
    counts=_factual_identity_counter(text)
    counts.update(_factual_predicate_content_counter(text))
    counts.update(_lowercase_factual_fragment_counter(text))
    for token,count in list(counts.items()):
        literal_count=_literal_factual_token_occurrence_count(text,token)
        if literal_count:
            counts[token]=min(count,literal_count)
    return counts


def _factual_identity_spans(text):
    if not isinstance(text,str):
        return []
    text=_mask_temporal_period_spans(text)
    spans=set()
    proper_spans=[]
    for match in MULTIWORD_PROPER_IDENTITY_RE.finditer(text):
        token=re.sub(r"\s+"," ",match.group("proper").strip()).casefold()
        proper_spans.append((match.start("proper"),match.end("proper"),token))
        spans.add((match.start("proper"),match.end("proper"),token))
    for match in FACTUAL_IDENTITY_TOKEN_RE.finditer(text):
        if any(start<=match.start() and match.end()<=end for start,end,_ in proper_spans):
            continue
        token=match.group(0).strip(".,;:()[]{}").casefold()
        if token and token not in FACTUAL_IDENTITY_STOPWORDS:
            spans.add((match.start(),match.end(),token))
    for match in LOCATION_PHRASE_RE.finditer(text):
        token=match.group(1).strip(".,;:()[]{}").casefold()
        if token and token not in FACTUAL_IDENTITY_STOPWORDS:
            spans.add((match.start(1),match.end(1),token))
    for match in KOREAN_IDENTITY_RE.finditer(text):
        token=match.group(1)
        if token:
            spans.add((match.start(1),match.end(1),token))
    for match in DIGIT_LEADING_NAMED_SUBJECT_RE.finditer(text):
        token=match.group("subject").casefold()
        if token:
            spans.add((match.start("subject"),match.end("subject"),token))
    coordinated_subject_ranges=[]
    for match in COMMON_NOUN_COORDINATED_SUBJECT_RE.finditer(text):
        group=match.group("group")
        group_start=match.start("group")
        coordinated_subject_ranges.append((match.start("group"),match.end("group")))
        for segment in re.split(r"\s*(?:,|\band\b|\bor\b|&)\s*",group,flags=re.IGNORECASE):
            segment=segment.strip()
            if not segment:
                continue
            parts=segment.split()
            head=parts[-1]
            if head.casefold() in FACTUAL_SUBJECT_FALSE_HEADS and len(parts)>1:
                head=parts[-2]
            token=head.casefold()
            if token in FACTUAL_IDENTITY_STOPWORDS or token in FACTUAL_SUBJECT_FALSE_HEADS:
                continue
            local_start=group.find(head)
            if local_start>=0:
                spans.add((group_start+local_start,group_start+local_start+len(head),token))
    for match in COMMON_NOUN_SUBJECT_RE.finditer(text):
        if any(start<=match.start("subject") and match.end("subject")<=end
               for start,end in coordinated_subject_ranges):
            continue
        head=match.group("head")
        head_token=head.casefold()
        if head_token in FACTUAL_SUBJECT_FALSE_HEADS:
            continue
        if head_token in FACTUAL_IDENTITY_STOPWORDS:
            continue
        subject=match.group("subject")
        # Coordinated groups are handled by COMMON_NOUN_COORDINATED_SUBJECT_RE;
        # do not collapse them back into one synthetic modified subject.
        if re.search(r"\b(?:and|or)\b|&", subject, re.IGNORECASE):
            continue
        token=re.sub(
            r"^(?:the|a|an|this|that|these|those)\s+","",
            re.sub(r"\s+"," ",subject.strip()).casefold(),
            count=1,flags=re.IGNORECASE,
        )
        if token:
            spans.add((match.start("subject"),match.end("subject"),token))
    return sorted(spans)


def _claim_segment_bounds(text,start,end):
    boundaries=".;:!?|\n"
    left=max([text.rfind(mark,0,start) for mark in boundaries]+[-1])+1
    right_candidates=[text.find(mark,end) for mark in boundaries]
    right_candidates=[pos for pos in right_candidates if pos>=0]
    right=min(right_candidates) if right_candidates else len(text)
    return left,right


def _claim_subjects_for_span(text,start,end):
    identities=_factual_identity_spans(text)
    left,right=_claim_segment_bounds(text,start,end)
    local=[span for span in identities if span[0]>=left and span[1]<=right]
    if not local:
        return ["__generic__"]
    preceding=sorted(
        (span for span in local if span[1]<=start),
        key=lambda span:span[0],
    )
    if preceding:
        group=[preceding[-1]]
        for candidate in reversed(preceding[:-1]):
            bridge=text[candidate[1]:group[0][0]]
            if re.fullmatch(
                r"\s*(?:(?:,\s*)?(?:and|or|&)\s*|,\s*)"
                r"(?:(?:the|a|an|this|that|these|those)\s+)?"
                r"(?:[A-Za-z][A-Za-z0-9&._-]*\s+){0,2}",
                bridge,re.IGNORECASE,
            ):
                group.insert(0,candidate)
                continue
            break
        return [span[2] for span in group]
    following=sorted(
        (span for span in local if span[0]>=end),
        key=lambda span:span[0],
    )
    if following:
        group=[following[0]]
        for candidate in following[1:]:
            bridge=text[group[-1][1]:candidate[0]]
            if re.fullmatch(
                r"\s*(?:(?:,\s*)?(?:and|or|&)\s*|,\s*)"
                r"(?:(?:the|a|an|this|that|these|those)\s+)?"
                r"(?:[A-Za-z][A-Za-z0-9&._-]*\s+){0,2}",
                bridge,re.IGNORECASE,
            ):
                group.append(candidate)
                continue
            break
        return [span[2] for span in group]
    return ["__generic__"]


def _claim_subject_for_span(text,start,end):
    return _claim_subjects_for_span(text,start,end)[-1]


_STATE_TEMPORAL_PERIOD_RE = _semantic_atoms.TEMPORAL_PERIOD_SPAN_RE


def _canonical_state_period(raw):
    return _semantic_atoms.canonical_temporal_period(raw)

def _state_local_period_identity(text,start,end,previous_end=None,next_start=None):
    left,right=_claim_segment_bounds(text,start,end)
    if previous_end is not None and left<=previous_end<=start:
        left=max(left,previous_end)
    if next_start is not None and end<=next_start<=right:
        right=min(right,next_start)
    after=text[end:min(right,end+72)]
    match=_STATE_TEMPORAL_PERIOD_RE.search(after)
    if match:
        # A period preposed before the next explicit subject belongs to that
        # following state, not retroactively to the current one.
        remainder=after[match.end():]
        if next_start is not None:
            bridge=remainder[:max(0,next_start-end-match.end())]
            explicit_subject=re.fullmatch(
                r"\s*(?:,\s*)?(?!(?:and|or|but|yet)\b)"
                r"(?:(?:the|a|an|this|that|these|those)\s+)?"
                r"(?:[A-Za-z][A-Za-z0-9&._-]*"
                r"(?:\s+[A-Za-z][A-Za-z0-9&._-]*){0,2})"
                r"(?:\s+(?:is|are|was|were|has|have|had|will|shall|may|might|could))?\s*",
                bridge,re.IGNORECASE,
            )
            if explicit_subject:
                match=None
        if match:
            return _semantic_atoms._canonical_temporal_observation(match)
    before=text[max(left,start-96):start]
    matches=list(_STATE_TEMPORAL_PERIOD_RE.finditer(before))
    if matches:
        return _semantic_atoms._canonical_temporal_observation(matches[-1])
    return ""

def _state_subject_strength_occurrences(text):
    occurrences={}
    if not isinstance(text,str):
        return occurrences
    state_occurrences=list(_canonical_changed_state_occurrences(text))
    for index,occurrence in enumerate(state_occurrences):
        subjects=_claim_subjects_for_span(
            text,occurrence["start"],occurrence["end"]
        )
        if subjects == ["__generic__"]:
            topic = _claim_relations.immediate_pronoun_topic(text, occurrence["start"])
            if topic:
                subjects = [topic]
        previous_end=state_occurrences[index-1]["end"] if index else None
        next_start=state_occurrences[index+1]["start"] if index+1<len(state_occurrences) else None
        period=_state_local_period_identity(
            text,occurrence["start"],occurrence["end"],previous_end,next_start
        )
        for subject in subjects:
            key=f"{subject}=>{occurrence['marker']}"
            # Keep the broad state identity so period-bearing evidence can
            # ground the same unperioded visible claim. When visible copy does
            # assert a period, add a second role-bound identity that must also
            # be covered by evidence; this blocks chronology permutations.
            occurrences.setdefault(key,[]).append(occurrence["strength"])
            if period:
                period_key=f"{key}=>period:{period}"
                occurrences.setdefault(period_key,[]).append(occurrence["strength"])
    return {key:sorted(values) for key,values in occurrences.items()}


def _state_subject_advancements(upstream_text,current_text):
    upstream=_state_subject_strength_occurrences(upstream_text)
    current=_state_subject_strength_occurrences(current_text)
    advanced={}
    for key,current_strengths in current.items():
        if not _strength_multiset_covers(
            current_strengths,upstream.get(key,[])
        ):
            advanced[key]=current_strengths
    return advanced


def _factual_location_pair_counter(text):
    counts=Counter()
    if not isinstance(text,str):
        return counts
    text=_mask_temporal_period_spans(text)
    identities=_factual_identity_spans(text)
    for match in LOCATION_PHRASE_RE.finditer(text):
        location=match.group(1).strip(".,;:()[]{}").casefold()
        if not location or location in FACTUAL_IDENTITY_STOPWORDS:
            continue
        left,right=_claim_segment_bounds(text,match.start(),match.end())
        preceding=[
            span for span in identities
            if span[0]>=left and span[1]<=match.start()
            and span[2]!=location
        ]
        if not preceding:
            continue
        subjects=_claim_subjects_for_span(text,match.start(),match.end())
        if subjects==["__generic__"]:
            subjects=[max(preceding,key=lambda span:span[1])[2]]
        relation=match.group(0).strip().split()[0].casefold()
        for subject in subjects:
            if subject!=location:
                # Preserve the legacy subject=>location observation for existing
                # callers, and add the relation-specific key used to detect
                # in/from/to/etc. semantic changes.
                counts[f"{subject}=>{location}"]+=1
                counts[f"{subject}=>{relation}=>{location}"]+=1
    return counts


def _factual_quantitative_pair_counter(text):
    counts=Counter()
    if not isinstance(text,str):
        return counts
    text=_mask_temporal_period_spans(text)
    identities=_factual_identity_spans(text)
    for observation in _semantic_atoms.quantitative_observations(text, include_temporal=True):
        signal=observation.signal
        left,right=_claim_segment_bounds(text,observation.start,observation.end)
        local=[span for span in identities if span[0]>=left and span[1]<=right]
        if not local:
            continue
        following=sorted(
            (span for span in local if span[0]>=observation.end),
            key=lambda span:span[0],
        )
        postpositive=None
        for span in following:
            bridge=text[observation.end:span[0]]
            if re.fullmatch(
                r"\s*(?:for|of|at|in|by|from|to|with)\s+(?:the\s+)?",
                bridge,re.IGNORECASE,
            ):
                postpositive=span
                break
            if re.search(r"[.;:!?]|\b(?:and|or|but|while|whereas)\b",bridge,re.IGNORECASE):
                break
        if postpositive is not None:
            subjects=[postpositive[2]]
        else:
            subjects=_claim_subjects_for_span(text,observation.start,observation.end)
            if subjects==["__generic__"] and local:
                subjects=[min(local,key=lambda span:span[0])[2]]
        for subject in subjects:
            counts[f"{subject}=>{signal}"]+=1
    return counts


def _governed_quantitative_pair_counts(normalized_by_field):
    counts=Counter()
    for field in VISIBLE_COPY_FIELDS:
        counts.update(
            _factual_quantitative_pair_counter(
                _visible_value_text(normalized_by_field.get(field))
            )
        )
    return counts


def _boundary_subject_counter(text):
    counts=Counter()
    if not isinstance(text,str):
        return counts
    for marker,pattern in DIMENSION_CANONICAL_SIGNAL_RES["boundary_or_uncertainty"].items():
        for match in pattern.finditer(text):
            if not _dimension_match_is_valid(
                "boundary_or_uncertainty",marker,text,match
            ):
                continue
            for subject in _claim_subjects_for_span(text,match.start(),match.end()):
                counts[f"{subject}=>{marker}"]+=1
    return counts


def _governed_boundary_subject_counts(normalized_by_field):
    counts=Counter()
    for field in VISIBLE_COPY_FIELDS:
        counts.update(
            _boundary_subject_counter(
                _visible_value_text(normalized_by_field.get(field))
            )
        )
    return counts


def _governed_factual_claim_counts(normalized_by_field):
    counts=Counter()
    for field in VISIBLE_COPY_FIELDS:
        counts.update(
            _factual_claim_counter(_visible_value_text(normalized_by_field.get(field)))
        )
    return counts


def _validate_changed_factual_grounding(
    density,current_normalized,upstream_normalized,actual_changed,
    allowed_evidence_texts,allowed_evidence_packages,label
):
    mapping=density.get("dimension_evidence") if isinstance(density,dict) else {}
    upstream_all=_governed_factual_claim_counts(upstream_normalized)
    current_all=_governed_factual_claim_counts(current_normalized)
    removed=upstream_all-current_all
    if removed:
        raise Blocked(
            f"{label} changed 0.6 copy deletes verified upstream factual identity/location/"
            f"predicate tokens {dict(removed)}"
        )

    for field in actual_changed:
        target = _visible_value_text(current_normalized.get(field))
        current_counts=_factual_claim_counter(
            _visible_value_text(current_normalized.get(field))
        )
        upstream_field_counts=_factual_claim_counter(
            _visible_value_text(upstream_normalized.get(field))
        )
        introduced=current_counts-upstream_field_counts
        refs=[]
        if isinstance(mapping,dict):
            for entry in mapping.values():
                if not isinstance(entry,dict):
                    continue
                fields=entry.get("fields")
                if not isinstance(fields,list) or field not in fields:
                    continue
                for ref in _content_core.dimension_field_refs(entry).get(field, []):
                    if _nonempty_text(ref) and ref.strip() not in refs:
                        refs.append(ref.strip())
        refs=_unique_evidence_refs_by_identity(refs,allowed_evidence_packages)
        evidence_counts=Counter()
        for ref in refs:
            for evidence_text in _content_core.comparison_values(target, allowed_evidence_texts.get(ref, [])):
                evidence_counts.update(_factual_claim_counter(evidence_text))
        missing={
            token:count
            for token,count in introduced.items()
            if evidence_counts.get(token,0)<count
        }
        if missing:
            raise Blocked(
                f"{label} changed 0.6 field {field} introduces factual identity/location/"
                f"predicate tokens not grounded in referenced nearest-stage evidence: {missing}"
            )

        predicate_pairs=_factual_predicate_subject_counter(_visible_value_text(current_normalized.get(field)))
        upstream_predicate_pairs=_factual_predicate_subject_counter(_visible_value_text(upstream_normalized.get(field)))
        introduced_predicate_pairs=predicate_pairs-upstream_predicate_pairs
        evidence_predicate_pairs=Counter()
        for ref in refs:
            for evidence_text in _content_core.comparison_values(target, allowed_evidence_texts.get(ref, [])):
                evidence_predicate_pairs.update(_factual_predicate_subject_counter(evidence_text))
        unresolved = {str(pair): count for pair, count in introduced_predicate_pairs.items()
                      if isinstance(pair, tuple) and pair and pair[0] == "relation:unresolved"}
        if unresolved:
            raise Blocked(f"{label} C06.RELATION.UNRESOLVED: changed field {field} introduces "
                          f"subject/predicate claims are not grounded: pronoun relations require an "
                          f"unambiguous supported antecedent; {unresolved}")
        missing_predicate_pairs=introduced_predicate_pairs-evidence_predicate_pairs
        if missing_predicate_pairs:
            raise Blocked(
                f"{label} changed 0.6 field {field} subject/predicate claims are not grounded "
                f"in referenced nearest-stage evidence: {dict(missing_predicate_pairs)}"
            )

        current_location_pairs=_factual_location_pair_counter(
            _visible_value_text(current_normalized.get(field))
        )
        upstream_location_pairs=_factual_location_pair_counter(
            _visible_value_text(upstream_normalized.get(field))
        )
        introduced_location_pairs=current_location_pairs-upstream_location_pairs
        if introduced_location_pairs:
            evidence_location_pairs=Counter()
            for ref in refs:
                for evidence_text in _content_core.comparison_values(target, allowed_evidence_texts.get(ref, [])):
                    evidence_location_pairs.update(_factual_location_pair_counter(evidence_text))
            missing_location_pairs=introduced_location_pairs-evidence_location_pairs
            if missing_location_pairs:
                raise Blocked(
                    f"{label} changed 0.6 field {field} rebinds/adds entity-location claims "
                    f"without matching referenced nearest-stage evidence: "
                    f"{dict(missing_location_pairs)}"
                )

        current_pairs=_factual_quantitative_pair_counter(
            _visible_value_text(current_normalized.get(field))
        )
        upstream_pairs=_factual_quantitative_pair_counter(
            _visible_value_text(upstream_normalized.get(field))
        )
        introduced_pairs=current_pairs-upstream_pairs
        if introduced_pairs:
            evidence_pairs=Counter()
            for ref in refs:
                for evidence_text in _content_core.comparison_values(target, allowed_evidence_texts.get(ref, [])):
                    evidence_pairs.update(_factual_quantitative_pair_counter(evidence_text))
            missing_pairs={
                pair:count
                for pair,count in introduced_pairs.items()
                if evidence_pairs.get(pair,0)<count
            }
            if missing_pairs:
                raise Blocked(
                    f"{label} changed 0.6 field {field} rebinds/adds quantitative claims to "
                    f"factual entities without matching referenced nearest-stage evidence: {missing_pairs}"
                )


        # An entity's same two numbers may have swapped *metrics* without any
        # global numeric multiset change. Preserve metric and period as roles.
        metric_counter = lambda text: _claim_relations.metric_quantity_relations(text, _claim_subjects_for_span)
        metric_added = (metric_counter(_visible_value_text(current_normalized.get(field)))
                        - metric_counter(_visible_value_text(upstream_normalized.get(field))))
        if metric_added:
            metric_entry = mapping.get("quantitative_anchor") if isinstance(mapping, dict) else None
            if (not density.get("dimensions", {}).get("quantitative_anchor")
                    or not isinstance(metric_entry, dict) or field not in metric_entry.get("fields", [])):
                raise Blocked(f"{label} C06.RELATION.METRIC: field {field} introduces undeclared "
                              "quantitative_anchor entity/metric/period claims")
            metric_refs = _content_core.dimension_field_refs(metric_entry).get(field, [])
            evidence_metric = Counter()
            for ref in _unique_evidence_refs_by_identity(metric_refs, allowed_evidence_packages):
                for text in _content_core.comparison_values(target, allowed_evidence_texts.get(ref, [])):
                    evidence_metric.update(metric_counter(text))
            missing_metric = metric_added - evidence_metric
            if missing_metric:
                raise Blocked(f"{label} C06.RELATION.METRIC: field {field} entity/metric/period/quantity "
                              f"claims are not grounded in referenced nearest-stage evidence: {dict(missing_metric)}")


def _validate_claimed_dimension_text(density, row_06, label, true_dimensions):
    mapping=density.get("dimension_evidence")
    for dimension in true_dimensions:
        entry=mapping.get(dimension) if isinstance(mapping,dict) else None
        fields=entry.get("fields") if isinstance(entry,dict) else None
        if not isinstance(fields,list):
            continue
        expressed=set()
        for field in fields:
            expressed.update(
                _signal_values(
                    dimension,
                    _visible_value_text(_normalized_visible_value(field,row_06.get(field,_MISSING))),
                )
            )
        if not expressed:
            raise Blocked(
                f"{label} 0.6 density dimension {dimension} is claimed but not expressed "
                f"by any mapped governed field {fields}"
            )


def _dimension_evidence_grounding_issues(
    dimension, entry, row_06, allowed_evidence_texts, allowed_evidence_packages, *, no_change, retained_identity=True
):
    """One shared decision path for bound and standalone scoped grounding.

    Every observed signal remains grounded, including unchanged facts. Field maps
    select authorized quotes for each field; the aggregate budget also prevents
    one quote occurrence from supporting two distinct complete-field claims.
    """
    shape_issues = _content_core.field_evidence_ref_issues(entry)
    if shape_issues:
        return shape_issues
    field_refs = _content_core.dimension_field_refs(entry)
    fields = list(field_refs)
    scoped = "field_evidence_refs" in entry
    normalized = {f: _normalized_visible_value(f, row_06.get(f, _MISSING)) for f in fields}

    def observed(field_names, refs, require_realized):
        refs = _unique_evidence_refs_by_identity(refs, allowed_evidence_packages)
        visible_counts, evidence_counts = Counter(), Counter()
        visible_strengths, evidence_strengths = {}, {}
        for field in field_names:
            text = _visible_value_text(normalized[field])
            visible_counts.update(_signal_counter(dimension, text))
            if dimension == "changed_state":
                for key, values in _state_subject_strength_occurrences(text).items():
                    visible_strengths.setdefault(key, []).extend(values)
        for ref in refs:
            # Aggregate occurrence budgets count each quote once, even when
            # different fields consume different language renderings.
            targets = {_visible_value_text(normalized[f]) for f in field_names if ref in field_refs[f]}
            for raw in allowed_evidence_texts.get(ref, []):
                projected = _content_core.comparison_quote(raw)
                # Select one rendering even when multiple paraphrases cite the same quote.
                text = projected if projected in targets else next(
                    (t for t in sorted(targets) if _content_core.translated_target(t, projected)), raw
                )
                evidence_counts.update(_signal_counter(dimension, text))
                if dimension == "changed_state":
                    for key, values in _state_subject_strength_occurrences(text).items():
                        evidence_strengths.setdefault(key, []).extend(values)
        return _content_core.grounding_issues(
            dimension, visible_counts, evidence_counts, visible_strengths, evidence_strengths,
            require_realized=require_realized,
        )

    for field in fields:
        target = _visible_value_text(normalized[field])

        def field_quotes(ref):
            return _content_core.comparison_values(target, allowed_evidence_texts.get(ref, []))

        if scoped:
            issues = observed([field], field_refs[field], False)
            if issues:
                return issues
        if dimension in ("quantitative_anchor", "changed_state"):
            quotes = [text for ref in _unique_evidence_refs_by_identity(
                field_refs[field], allowed_evidence_packages)
                for text in field_quotes(ref)]
            issues = _content_core.korean_claim_issues(
                field, _content_core.visible_claim_text(row_06.get(field), target), quotes, dimension)
            if issues:
                return issues
        counters = []
        if dimension == "quantitative_anchor":
            # Preserve the existing opt-in local entity heuristic. Applying it
            # indiscriminately to legacy multilingual copy mistakes technology
            # labels for actors. Explicit metric roles below need no opt-in.
            counters = ([(_factual_quantitative_pair_counter, "subject/signal")]
                        if scoped else [])
            if scoped or retained_identity:
                counters.append((lambda text: _claim_relations.metric_quantity_relations(text, _claim_subjects_for_span),
                                 "entity/metric/period/quantity"))
        elif dimension == "boundary_or_uncertainty" and (scoped or retained_identity):
            counters = [(_boundary_subject_counter, "subject/boundary")]
        for pair_counter, relation_label in counters:
            required = pair_counter(_visible_value_text(normalized[field]))
            evidence_pairs = Counter()
            for ref in _unique_evidence_refs_by_identity(field_refs[field], allowed_evidence_packages):
                for text in field_quotes(ref):
                    evidence_pairs.update(pair_counter(text))
            missing = required - evidence_pairs
            if missing:
                diagnostic = {str(key): value for key, value in missing.items()}
                return [_content_core.ContractIssue(
                    "C06.GROUNDING.FIELD_IDENTITY", field,
                    f"same {relation_label} in this field's verified quotes", diagnostic,
                    f"0.6 field {field} {dimension} {relation_label} claims are not grounded "
                    f"in its assigned referenced evidence: {diagnostic}",
                )]
    if scoped:
        fields = _content_core.distinct_visible_fields(normalized, fields)
    refs = [ref.strip() for ref in entry.get("evidence_refs", [])]
    if dimension == "quantitative_anchor" and len(fields) > 1:
        requests = []
        for field in fields:
            target = _visible_value_text(normalized[field])
            evidence = []
            for ref in _unique_evidence_refs_by_identity(field_refs[field], allowed_evidence_packages):
                identity = _evidence_ref_identity(ref, allowed_evidence_packages)
                key = ("package", identity) if identity is not None else ("ref", ref)
                for i, quote in enumerate(_content_core.comparison_values(
                        target, allowed_evidence_texts.get(ref, []))):
                    evidence.append(((key, i), quote))
            requests.append((field, _content_core.visible_claim_text(row_06.get(field), target), evidence))
        issues = _content_core.shared_occurrence_issues(requests)
        if issues:
            return issues
    return observed(fields, refs, no_change)


def _validate_claimed_dimension_evidence_grounding(
    density,row_06,label,true_dimensions,
    allowed_evidence_texts,allowed_evidence_packages,*,no_change,retained_identity=True
):
    mapping = density.get("dimension_evidence") if isinstance(density, dict) else None
    for dimension in true_dimensions:
        entry = mapping.get(dimension) if isinstance(mapping, dict) else None
        if not isinstance(entry, dict):
            continue
        issues = _dimension_evidence_grounding_issues(
            dimension, entry, row_06, allowed_evidence_texts, allowed_evidence_packages,
            no_change=no_change, retained_identity=retained_identity,
        )
        if issues:
            raise Blocked(f"{label} {issues[0].message}")


def _validate_substantive_dimension_delta(
    density,row_06,label,actual_changed,upstream_normalized,
    allowed_evidence_texts,allowed_evidence_packages
):
    mapping=density.get("dimension_evidence")
    changed=set(actual_changed)
    current_normalized={
        field:_normalized_visible_value(field,row_06.get(field,_MISSING))
        for field in VISIBLE_COPY_FIELDS
    }
    previous_units = _claim_relations.exact_clause_set(
        _visible_value_text(value) for value in upstream_normalized.values())
    current_units = _claim_relations.exact_clause_set(
        _visible_value_text(value) for value in current_normalized.values())
    if current_units <= previous_units:
        raise Blocked(f"{label} C06.NOVELTY.REPETITION: changed copy has no newly added/deepened "
                      "claim relative to the whole upstream governed copy beyond exact repetition, relocation or removal")
    true_dimensions={
        name for name,value in density.get("dimensions",{}).items()
        if value is True
    }

    def scoped_copy(dimension, values):
        entry = mapping.get(dimension) if isinstance(mapping, dict) else None
        if isinstance(entry, dict) and "field_evidence_refs" in entry:
            # Only explicitly mapped fields can share one literal-copy budget.
            # An unmapped destination must still declare its introduced signals.
            mapped = entry["fields"]
            distinct = set(_content_core.distinct_visible_fields(values, mapped))
            return {field: value for field, value in values.items()
                    if field not in mapped or field in distinct}
        return values

    upstream_counts={
        dimension:_governed_copy_dimension_signal_counts(dimension,scoped_copy(dimension, upstream_normalized))
        for dimension in DENSITY_DIMENSIONS
    }
    current_counts={
        dimension:_governed_copy_dimension_signal_counts(dimension,scoped_copy(dimension, current_normalized))
        for dimension in DENSITY_DIMENSIONS
    }
    added_counts={
        dimension:current_counts[dimension]-upstream_counts[dimension]
        for dimension in DENSITY_DIMENSIONS
    }
    lost_counts={
        dimension:upstream_counts[dimension]-current_counts[dimension]
        for dimension in DENSITY_DIMENSIONS
    }

    upstream_strength_occurrences=_governed_copy_dimension_strength_occurrences(
        "changed_state",scoped_copy("changed_state", upstream_normalized)
    )
    current_strength_occurrences=_governed_copy_dimension_strength_occurrences(
        "changed_state",scoped_copy("changed_state", current_normalized)
    )
    deepened_changed_state=Counter({
        signal:_strength_deepening_count(
            upstream_strength_occurrences.get(signal,[]),
            current_strength_occurrences.get(signal,[]),
        )
        for signal in set(upstream_strength_occurrences)|set(current_strength_occurrences)
        if _strength_deepening_count(
            upstream_strength_occurrences.get(signal,[]),
            current_strength_occurrences.get(signal,[]),
        )>0
    })
    remaining_deepened=Counter(deepened_changed_state)
    global_subject_advancements=_state_subject_advancements(
        "; ".join(_visible_value_text(value) for value in scoped_copy("changed_state", upstream_normalized).values()),
        "; ".join(_visible_value_text(value) for value in scoped_copy("changed_state", current_normalized).values()),
    )

    qualifying=[]
    grounded_state_advancement=False
    grounded_state_advancement_subjects=set()
    grounded_introduced_counts={
        dimension:Counter() for dimension in DENSITY_DIMENSIONS
    }
    diagnostics={}

    for field in changed:
        current_field_text=_visible_value_text(current_normalized.get(field))
        upstream_field_text=_visible_value_text(upstream_normalized.get(field))
        for dimension in DENSITY_DIMENSIONS:
            current_field_counts=_signal_counter(dimension,current_field_text)
            upstream_field_counts=_signal_counter(dimension,upstream_field_text)
            field_added=current_field_counts-upstream_field_counts
            added=Counter({
                signal:min(count,added_counts[dimension].get(signal,0))
                for signal,count in field_added.items()
                if added_counts[dimension].get(signal,0)>0
            })
            deepened=Counter()
            current_field_strength_occurrences={}
            if dimension=="changed_state":
                current_field_strength_occurrences=_signal_strength_occurrences(
                    dimension,current_field_text
                )
                upstream_field_strength_occurrences=_signal_strength_occurrences(
                    dimension,upstream_field_text
                )
                for signal,budget in list(remaining_deepened.items()):
                    if budget<=0:
                        continue
                    field_count=_strength_deepening_count(
                        upstream_field_strength_occurrences.get(signal,[]),
                        current_field_strength_occurrences.get(signal,[]),
                    )
                    if field_count>0:
                        deepened[signal]=min(field_count,budget)
            advancements=(
                _state_subject_advancements(upstream_field_text,current_field_text)
                if dimension=="changed_state" else {}
            )
            introduced=set(added)|set(deepened)|set(advancements)
            if not introduced:
                continue

            entry=mapping.get(dimension) if isinstance(mapping,dict) else None
            if dimension not in true_dimensions or not isinstance(entry,dict):
                raise Blocked(
                    f"{label} changed 0.6 field {field} introduces undeclared governed "
                    f"{dimension} signals {sorted(introduced)}"
                )
            mapped_fields=entry.get("fields") if isinstance(entry.get("fields"),list) else []
            if field not in mapped_fields:
                raise Blocked(
                    f"{label} changed 0.6 field {field} introduces {dimension} signals "
                    f"{sorted(introduced)} but dimension_evidence does not map that field"
                )

            refs = _content_core.dimension_field_refs(entry).get(field, [])
            refs=_unique_evidence_refs_by_identity(refs,allowed_evidence_packages)
            evidence_counts=Counter()
            evidence_strength_occurrences={}
            for ref in refs:
                for evidence_text in _content_core.comparison_values(current_field_text, allowed_evidence_texts.get(ref, [])):
                    evidence_counts.update(_signal_counter(dimension,evidence_text))
                    if dimension=="changed_state":
                        for signal,strengths in _signal_strength_occurrences(
                            dimension,evidence_text
                        ).items():
                            evidence_strength_occurrences.setdefault(signal,[]).extend(strengths)
            evidence_strength_occurrences={
                signal:sorted(values)
                for signal,values in evidence_strength_occurrences.items()
            }

            subject_state_gaps={}
            if dimension=="boundary_or_uncertainty":
                current_boundary_pairs=_boundary_subject_counter(current_field_text)
                upstream_boundary_pairs=_boundary_subject_counter(upstream_field_text)
                introduced_boundary_pairs=Counter({
                    pair:count
                    for pair,count in (current_boundary_pairs-upstream_boundary_pairs).items()
                    if pair.split("=>",1)[-1] in set(added)
                })
                evidence_boundary_pairs=Counter()
                for ref in refs:
                    for evidence_text in _content_core.comparison_values(current_field_text, allowed_evidence_texts.get(ref, [])):
                        evidence_boundary_pairs.update(
                            _boundary_subject_counter(evidence_text)
                        )
                boundary_pair_gaps={
                    pair:count
                    for pair,count in introduced_boundary_pairs.items()
                    if evidence_boundary_pairs.get(pair,0)<count
                }
                if boundary_pair_gaps:
                    raise Blocked(
                        f"{label} changed 0.6 boundary/uncertainty subject claims are not "
                        f"grounded in referenced nearest-stage evidence: {boundary_pair_gaps}"
                    )
            if dimension=="changed_state":
                advancements=_state_subject_advancements(
                    upstream_field_text,current_field_text
                )
                evidence_subject_occurrences={}
                for ref in refs:
                    for evidence_text in _content_core.comparison_values(current_field_text, allowed_evidence_texts.get(ref, [])):
                        for key,strengths in _state_subject_strength_occurrences(
                            evidence_text
                        ).items():
                            evidence_subject_occurrences.setdefault(key,[]).extend(strengths)
                evidence_subject_occurrences={
                    key:sorted(values)
                    for key,values in evidence_subject_occurrences.items()
                }
                for key,required_strengths in advancements.items():
                    if not _strength_multiset_covers(
                        required_strengths,evidence_subject_occurrences.get(key,[])
                    ):
                        subject_state_gaps[key]={
                            "required_current_strengths":required_strengths,
                            "evidence_strengths":evidence_subject_occurrences.get(key,[]),
                        }
                if subject_state_gaps:
                    raise Blocked(
                        f"{label} changed 0.6 changed_state subject/modality claims are not "
                        f"grounded in referenced nearest-stage evidence: {subject_state_gaps}"
                    )

            ungrounded_added={}
            for signal,count in added.items():
                # If the same marker already existed in this field, the evidence
                # package must distinguish the repeated claim by carrying at least
                # the full current occurrence count for that marker.
                required=(
                    current_field_counts[signal]
                    if upstream_field_counts.get(signal,0)>0
                    else count
                )
                details={
                    "required_occurrences":required,
                    "evidence_occurrences":evidence_counts.get(signal,0),
                }
                occurrence_gap=evidence_counts.get(signal,0)<required
                strength_gap=False
                if dimension=="changed_state":
                    required_strengths=current_field_strength_occurrences.get(signal,[])
                    evidence_strengths=evidence_strength_occurrences.get(signal,[])
                    strength_gap=not _strength_multiset_covers(
                        required_strengths,evidence_strengths
                    )
                    if strength_gap:
                        details.update({
                            "required_current_strengths":required_strengths,
                            "evidence_strengths":evidence_strengths,
                        })
                if occurrence_gap or strength_gap:
                    ungrounded_added[signal]=details

            ungrounded_deepened={}
            for signal,count in deepened.items():
                required_strengths=current_field_strength_occurrences.get(signal,[])
                evidence_strengths=evidence_strength_occurrences.get(signal,[])
                if not _strength_multiset_covers(required_strengths,evidence_strengths):
                    ungrounded_deepened[signal]={
                        "deepened_occurrences":count,
                        "required_current_strengths":required_strengths,
                        "evidence_strengths":evidence_strengths,
                    }
            diagnostics[(field,dimension)]={
                "added":dict(added),
                "deepened":dict(deepened),
                "evidence_counts":dict(evidence_counts),
                "evidence_strength_occurrences":evidence_strength_occurrences,
                "ungrounded_added":ungrounded_added,
                "ungrounded_deepened":ungrounded_deepened,
            }
            if ungrounded_added or ungrounded_deepened:
                raise Blocked(
                    f"{label} changed 0.6 dimension {dimension} introduces/deepens signals "
                    f"not grounded in referenced nearest-stage source quote/claim evidence: "
                    f"added={ungrounded_added} deepened={ungrounded_deepened}"
                )

            substantive_state_advancement=bool(set(advancements)&set(global_subject_advancements))
            if added or deepened or substantive_state_advancement:
                qualifying.append((dimension,field,sorted(introduced)))
            grounded_introduced_counts[dimension].update(added)
            if dimension=="changed_state":
                for signal,count in deepened.items():
                    remaining_deepened[signal]-=count
                if added or deepened or substantive_state_advancement:
                    grounded_state_advancement=True
                if substantive_state_advancement:
                    for key in set(advancements)&set(global_subject_advancements):
                        grounded_state_advancement_subjects.add(key.split("=>",1)[0])

    _validate_changed_factual_grounding(
        density,current_normalized,upstream_normalized,actual_changed,
        allowed_evidence_texts,allowed_evidence_packages,label,
    )

    # Verified upstream substantive signals may not silently disappear. The one
    # allowed semantic contraction is removal of uncertainty/plan markers when
    # the same edit carries a grounded realized-state advancement.
    for dimension in DENSITY_DIMENSIONS:
        lost=lost_counts[dimension]
        if not lost:
            continue
        if (
            dimension=="boundary_or_uncertainty"
            and grounded_state_advancement
            and set(lost) <= {"plan_target","expectation_estimate","uncertain_conditional"}
        ):
            upstream_boundary_pairs=_governed_boundary_subject_counts(upstream_normalized)
            current_boundary_pairs=_governed_boundary_subject_counts(current_normalized)
            removed_boundary_pairs=upstream_boundary_pairs-current_boundary_pairs
            relevant_removed={
                pair:count
                for pair,count in removed_boundary_pairs.items()
                if pair.split("=>",1)[-1] in set(lost)
            }
            if relevant_removed and all(
                pair.split("=>",1)[0] in grounded_state_advancement_subjects
                for pair in relevant_removed
            ):
                continue
        if dimension=="quantitative_anchor" and grounded_introduced_counts[dimension]:
            upstream_pairs=_governed_quantitative_pair_counts(upstream_normalized)
            current_pairs=_governed_quantitative_pair_counts(current_normalized)
            removed_pairs=upstream_pairs-current_pairs
            added_pairs=current_pairs-upstream_pairs
            pair_budget=Counter()
            for pair,count in added_pairs.items():
                subject,signal=pair.split("=>",1)
                kind=_quantitative_signal_kind(signal)
                if kind is not None:
                    pair_budget[(subject,kind)]+=count
            unreplaced_pairs={}
            for pair,count in removed_pairs.items():
                subject,signal=pair.split("=>",1)
                kind=_quantitative_signal_kind(signal)
                if kind is None:
                    continue
                replace=min(count,pair_budget.get((subject,kind),0))
                if replace:
                    pair_budget[(subject,kind)]-=replace
                if count>replace:
                    unreplaced_pairs[pair]=count-replace
            if unreplaced_pairs:
                raise Blocked(
                    f"{label} changed 0.6 copy rebinds/deletes verified upstream "
                    f"quantitative claims across factual entities {unreplaced_pairs}"
                )
            replacement_budget=Counter()
            for signal,count in grounded_introduced_counts[dimension].items():
                kind=_quantitative_signal_kind(signal)
                if kind is not None:
                    replacement_budget[kind]+=count
            unreplaced=Counter()
            for signal,count in lost.items():
                kind=_quantitative_signal_kind(signal)
                replace=min(count,replacement_budget.get(kind,0))
                if replace:
                    replacement_budget[kind]-=replace
                if count>replace:
                    unreplaced[signal]=count-replace
            if not unreplaced:
                continue
            lost=unreplaced
        raise Blocked(
            f"{label} changed 0.6 copy deletes verified upstream {dimension} signals "
            f"{dict(lost)}"
        )

    if not qualifying:
        raise Blocked(
            f"{label} changed 0.6 copy lacks a machine-detectable newly added/deepened Deep Summary signal "
            f"relative to the whole upstream governed copy; terminology/formatting/relocation-only rewrites "
            f"do not qualify; signals={diagnostics}"
        )







def _validate_density_audit(
    audit,row_06,label,*,no_change,allowed_evidence_support,
    allowed_evidence_packages,actual_changed=()
):
    density=audit.get("density_audit") if isinstance(audit,dict) else None
    issues=_content_core.density_policy_issues(density,no_change=no_change)
    if issues:
        raise Blocked(f"{label} {issues[0].message}")
    true_dimensions=[name for name in DENSITY_DIMENSIONS if density["dimensions"][name]]

    _validate_dimension_evidence(
        density,row_06,label,true_dimensions,
        allowed_evidence_support=allowed_evidence_support,
        allowed_evidence_packages=allowed_evidence_packages,
    )
    _validate_claimed_dimension_text(density,row_06,label,true_dimensions)
    if not no_change:
        mapping=density.get("dimension_evidence")
        changed=set(actual_changed)
        bound_changed={
            field
            for entry in mapping.values()
            if isinstance(entry,dict)
            for field in entry.get("fields",[])
            if field in changed
        }
        if not bound_changed:
            raise Blocked(
                f"{label} changed 0.6 copy must bind at least one supported Deep Summary dimension "
                f"to an actually changed governed field; changed={sorted(changed)}"
            )


def _validate_operation_visible_copy(row_06, operation_card, label):
    if not isinstance(operation_card,dict):
        raise Blocked(f"{label} cannot bind 0.6 visible copy to a materialized operation card")
    mismatches=[]
    for field in VISIBLE_COPY_FIELDS:
        stage_value=_normalized_visible_value(field,row_06.get(field,_MISSING))
        operation_value=_normalized_visible_value(field,operation_card.get(field,_MISSING))
        if stage_value!=operation_value:
            mismatches.append(field)
    if mismatches:
        raise Blocked(f"{label} applied operation visible copy does not match audited 0.6 fields {mismatches}")


def _materialized_card_evidence_support(card):
    support, _ = _row_evidence_token_state(card, include_claim_coverage=False)
    return support


def _materialized_card_evidence_packages(card):
    return _row_evidence_token_packages(card)


def _package_preserves(required,actual):
    return required==actual


def _validate_materialized_operation_evidence(
    density, operation_card, label, required_evidence_packages, *, required_source_records
):
    mapping=density.get("dimension_evidence") if isinstance(density,dict) else None
    if not isinstance(mapping,dict):
        return
    support=_materialized_card_evidence_support(operation_card)
    packages=_materialized_card_evidence_packages(operation_card)
    if not isinstance(required_source_records, list):
        raise Blocked(f"{label} source preservation requires an explicit upstream source inventory")
    actual_source_records = _row_source_records(operation_card)
    def record_tokens(records):
        return {token for record in records for token in _evidence_tokens(record["source"])}
    authorized_tokens = record_tokens(required_source_records)
    actual_tokens = record_tokens(actual_source_records)
    unexpected_tokens = sorted(actual_tokens - authorized_tokens)
    if unexpected_tokens:
        raise Blocked(
            f"{label} materialized operation card introduces evidence source tokens "
            f"not present in the authoritative upstream evidence chain: {unexpected_tokens}"
        )
    missing_tokens = sorted(authorized_tokens - actual_tokens)
    if missing_tokens:
        raise Blocked(
            f"{label} materialized operation card drops authoritative upstream evidence "
            f"source tokens: {missing_tokens}"
        )
    required_record_ids = {_source_record_identity(record) for record in required_source_records}
    actual_record_ids = {_source_record_identity(record) for record in actual_source_records}
    if required_record_ids != actual_record_ids:
        raise Blocked(
            f"{label} materialized operation source record inventory does not preserve "
            f"authoritative source-token bindings, upstream quote/claim and verification-status "
            f"metadata, or container roles: "
            f"missing_records={len(required_record_ids - actual_record_ids)} "
            f"unexpected_records={len(actual_record_ids - required_record_ids)}"
        )
    # Grounding packages are a strict subset of preserved records. Metadata-only
    # sources are neither 'new' nor usable merely because they were retained.
    package_mismatches={}
    for token in sorted(required_evidence_packages):
        required_ids={
            _evidence_package_identity(package)
            for package in required_evidence_packages.get(token,[])
            if _evidence_package_identity(package) is not None
        }
        actual_ids={
            _evidence_package_identity(package)
            for package in packages.get(token,[])
            if _evidence_package_identity(package) is not None
        }
        if actual_ids!=required_ids:
            package_mismatches[token]={
                "required_package_count":len(required_ids),
                "actual_package_count":len(actual_ids),
            }
    if package_mismatches:
        raise Blocked(
            f"{label} materialized operation evidence package does not preserve "
            f"authoritative source-token bindings or its upstream quote/claim "
            f"verification-status package: {package_mismatches}"
        )
    for dimension,entry in mapping.items():
        if not isinstance(entry,dict):
            continue
        fields=set(entry.get("fields",[])) if isinstance(entry.get("fields"),list) else set()
        shape_issues = _content_core.field_evidence_ref_issues(entry)
        if shape_issues:
            raise Blocked(f"{label} {shape_issues[0].message}")
        field_refs = _content_core.dimension_field_refs(entry)
        refs=[
            ref.strip() for ref in entry.get("evidence_refs",[])
            if _nonempty_text(ref)
        ] if isinstance(entry.get("evidence_refs"),list) else []
        for ref in refs:
            if ref not in support:
                raise Blocked(
                    f"{label} materialized operation card does not preserve bound evidence ref {ref} "
                    f"for dimension {dimension}"
                )
            required_fields = {field for field in fields if ref in field_refs.get(field, [])}
            missing=required_fields-support.get(ref,set())
            if missing:
                raise Blocked(
                    f"{label} materialized operation evidence ref {ref} no longer supports "
                    f"mapped fields {sorted(missing)} for dimension {dimension}"
                )
            required_packages=required_evidence_packages.get(ref,[])
            actual_packages=packages.get(ref,[])
            if len(actual_packages)>1:
                raise Blocked(
                    f"{label} materialized operation evidence ref {ref} is ambiguous: "
                    f"multiple distinct quote/claim packages"
                )
            if not required_packages:
                raise Blocked(
                    f"{label} bound evidence ref {ref} has no preserved upstream quote/claim "
                    f"verification package"
                )
            if not any(
                _package_preserves(required,actual)
                for required in required_packages
                for actual in actual_packages
            ):
                raise Blocked(
                    f"{label} materialized operation evidence ref {ref} does not preserve "
                    f"its upstream quote/claim and verification-status package"
                )



def _json_pointer_parts(path, label):
    if not isinstance(path,str) or not path.startswith("/") or path=="/":
        raise Blocked(f"{label} invalid JSON pointer path {path!r}")
    return [part.replace("~1","/").replace("~0","~") for part in path[1:].split("/")]


def _apply_json_change(document, change, label):
    if not isinstance(change,dict):
        raise Blocked(f"{label} change must be object")
    op=change.get("op")
    if op not in {"add","replace","remove"}:
        raise Blocked(f"{label} unsupported change op {op!r}")
    if op in {"add","replace"} and "value" not in change:
        raise Blocked(f"{label} {op} requires value at {change.get('path')}")
    if op=="remove" and "value" in change:
        raise Blocked(f"{label} remove must not include value at {change.get('path')}")
    parts=_json_pointer_parts(change.get("path"),label)
    root=parts[0]
    if root=="id":
        raise Blocked(f"{label} id is immutable")
    if root=="source_spec_id":
        raise Blocked(f"{label} source_spec_id is immutable formal binding metadata")
    if root in {"related","related_ids","related_lineage"}:
        raise Blocked(f"{label} relation root {root} may only be changed through related_add")
    parent=document
    create_missing=(op=="add")
    for part in parts[:-1]:
        if isinstance(parent,dict):
            if part in parent:
                parent=parent[part]
            elif create_missing:
                parent[part]={}
                parent=parent[part]
            else:
                raise Blocked(f"{label} JSON pointer cannot resolve token {part!r}")
        elif isinstance(parent,list):
            if not isinstance(part,str) or not ARRAY_INDEX_RE.fullmatch(part):
                raise Blocked(f"{label} JSON pointer list token must use canonical array index syntax: {part!r}")
            index=int(part)
            if index<0 or index>=len(parent):
                raise Blocked(f"{label} JSON pointer list index out of range: {part!r}")
            parent=parent[index]
        else:
            raise Blocked(f"{label} JSON pointer cannot resolve token {part!r}")

    key=parts[-1]
    if isinstance(parent,dict):
        exists=key in parent
        if op=="add":
            if exists:
                raise Blocked(f"{label} add target already exists at {change.get('path')}")
            parent[key]=copy.deepcopy(change.get("value"))
        elif op=="replace":
            if not exists:
                raise Blocked(f"{label} replace target missing at {change.get('path')}")
            parent[key]=copy.deepcopy(change.get("value"))
        else:
            if not exists:
                raise Blocked(f"{label} remove target missing at {change.get('path')}")
            del parent[key]
        return

    if isinstance(parent,list):
        if key=="-":
            if op!="add":
                raise Blocked(f"{label} '-' list token only valid for add")
            parent.append(copy.deepcopy(change.get("value")))
            return
        if not isinstance(key,str) or not ARRAY_INDEX_RE.fullmatch(key):
            raise Blocked(f"{label} list token must use canonical array index syntax or '-'")
        index=int(key)
        if op=="remove":
            if index<0 or index>=len(parent):
                raise Blocked(f"{label} remove list index out of range")
            parent.pop(index)
        elif op=="replace":
            if index<0 or index>=len(parent):
                raise Blocked(f"{label} replace list index out of range")
            parent[index]=copy.deepcopy(change.get("value"))
        else:
            if index<0 or index>len(parent):
                raise Blocked(f"{label} add list index out of range")
            parent.insert(index,copy.deepcopy(change.get("value")))
        return

    raise Blocked(f"{label} JSON pointer parent is not object/array")


def _materialized_operation_card(kind, op, expected, known, inserted, baseline_cards, insert_cards, updated_cards, label):
    if kind=="insert":
        card=op.get("card")
        return copy.deepcopy(card) if isinstance(card,dict) else None
    if kind=="update":
        cid=op.get("id")
        base=baseline_cards.get(cid)
        if not isinstance(base,dict):
            raise Blocked(f"{label} update target {cid} missing from declared baseline")
        card=copy.deepcopy(base)
        changes=op.get("changes")
        if not isinstance(changes,list) or not changes:
            raise Blocked(f"{label}.changes must be non-empty array")
        paths=[change.get("path") if isinstance(change,dict) else None for change in changes]
        if any(not isinstance(path,str) for path in paths):
            raise Blocked(f"{label}.changes paths must all be strings")
        if len(paths)!=len(set(paths)):
            raise Blocked(f"{label}.changes contains duplicate paths")
        for index,change in enumerate(changes):
            _apply_json_change(card,change,f"{label}.changes[{index}]")
        if _updates.json_equal(card,base):
            raise Blocked(f"{label} update must produce a real change to its locked canonical target")
        return card
    if kind=="related_add":
        governed,_=endpoint_context(op,known,inserted,expected,label)
        card=insert_cards.get(governed) or updated_cards.get(governed) or baseline_cards.get(governed)
        if not isinstance(card,dict):
            raise Blocked(f"{label} cannot materialize governed Related endpoint {governed}")
        return copy.deepcopy(card)
    raise Blocked(f"{label} unsupported operation kind {kind}")


def _resolve_content_evidence_context(rows_by_stage, label):
    """Resolve authoritative packages once; all downstream views share them."""
    support = _upstream_evidence_token_support(rows_by_stage, label)
    packages = _nearest_upstream_evidence_packages(rows_by_stage, label, support)
    texts = {
        token: _package_texts(items[0])
        for token, items in packages.items() if items and _package_texts(items[0])
    }
    return _content_core.ResolvedEvidenceContext.from_maps(
        scope="bound_upstream", support=support, texts=texts, packages=packages,
        source_records=_upstream_source_records(rows_by_stage, label),
    )


def validate_content_enrichment_delta(rows_by_stage,label,operation_card=None,locked_prompt_version=None):
    row_06=_single_bound_row(rows_by_stage,"0.6",label)
    if row_06.get("content_enriched") is not True:
        raise Blocked(f"{label} stage 0.6 passing row requires content_enriched=true")

    # Explicit V4 artifacts remain valid historical records. V5+ (and
    # unversioned new artifacts) must satisfy the new structured contract.
    if not _requires_v5_content_audit(row_06, locked_prompt_version=locked_prompt_version):
        return

    coverage_issues=_content_core.quantity_coverage_issues(row_06)
    if coverage_issues:
        raise Blocked(f"{label} {coverage_issues[0].rule_id}: {coverage_issues[0].message}")

    audit=row_06.get("content_enrichment_audit")
    if not isinstance(audit,dict):
        raise Blocked(f"{label} stage 0.6 requires content_enrichment_audit")
    if audit.get("baseline_strategy")!=CONTENT_BASELINE_STRATEGY:
        raise Blocked(f"{label} 0.6 baseline_strategy must be {CONTENT_BASELINE_STRATEGY}")

    actual_changed=[]
    baseline_sources={}
    upstream_normalized={}
    for field in VISIBLE_COPY_FIELDS:
        baseline,source_stage=_effective_upstream_visible_value(rows_by_stage,field,label)
        baseline_sources[field]=source_stage
        baseline_normalized=_normalized_visible_value(field,baseline)
        upstream_normalized[field]=baseline_normalized
        current_normalized=_normalized_visible_value(field,row_06.get(field,_MISSING))
        if baseline_normalized is not None and current_normalized is None:
            raise Blocked(f"{label} 0.6 removal/empty value for {field} cannot satisfy substantive content enrichment")
        if baseline_normalized is None and current_normalized is not None:
            actual_changed.append(field)
        elif baseline_normalized is not None and current_normalized!=baseline_normalized:
            actual_changed.append(field)

    declared=audit.get("changed_fields")
    if (
        not isinstance(declared,list)
        or any(not isinstance(x,str) for x in declared)
        or len(declared)!=len(set(declared))
        or any(x not in VISIBLE_COPY_FIELDS for x in declared)
    ):
        raise Blocked(f"{label} 0.6 changed_fields must be a unique subset of {list(VISIBLE_COPY_FIELDS)}")
    expected={field for field in VISIBLE_COPY_FIELDS if field in actual_changed}
    if set(declared)!=expected:
        raise Blocked(
            f"{label} 0.6 declared changed_fields={declared} does not equal actual visible-copy delta={sorted(expected)}; "
            f"baseline_sources={baseline_sources}"
        )

    no_change=audit.get("no_change_required")
    if not isinstance(no_change,bool):
        raise Blocked(f"{label} 0.6 no_change_required must be boolean")

    if actual_changed:
        if no_change:
            raise Blocked(f"{label} 0.6 has actual visible-copy changes but declares no_change_required=true")
    else:
        if not no_change:
            raise Blocked(f"{label} 0.6 content_enriched=true with zero visible-copy delta requires no_change_required=true")
        if not _nonempty_text(audit.get("no_change_reason")):
            raise Blocked(f"{label} zero-delta 0.6 requires explicit no_change_reason")

    evidence_context=_resolve_content_evidence_context(rows_by_stage,label)
    allowed_evidence_support,allowed_evidence_texts,allowed_evidence_packages=evidence_context.legacy_maps()
    _validate_density_audit(
        audit,row_06,label,no_change=not actual_changed,actual_changed=actual_changed,
        allowed_evidence_support=allowed_evidence_support,
        allowed_evidence_packages=allowed_evidence_packages,
    )
    true_dimensions=[
        name for name,value in audit["density_audit"]["dimensions"].items()
        if value is True
    ]
    _validate_claimed_dimension_evidence_grounding(
        audit["density_audit"],row_06,label,true_dimensions,
        allowed_evidence_texts,allowed_evidence_packages,no_change=not actual_changed,
        retained_identity=not actual_changed,
    )
    if actual_changed:
        _validate_substantive_dimension_delta(
            audit["density_audit"],row_06,label,actual_changed,upstream_normalized,
            allowed_evidence_texts,allowed_evidence_packages,
        )
        # Preserve the established changed-fact diagnostics first; then apply
        # identical retained subject constraints to legacy unscoped mappings.
        _validate_claimed_dimension_evidence_grounding(
            audit["density_audit"], row_06, label, true_dimensions,
            allowed_evidence_texts, allowed_evidence_packages, no_change=False,
        )
    if operation_card is not None:
        _validate_operation_visible_copy(row_06,operation_card,label)
        _validate_materialized_operation_evidence(
            audit["density_audit"],operation_card,label,allowed_evidence_packages,
            required_source_records=evidence_context.source_records(),
        )


def validate_source_diversity_chain(rows_by_stage,label):
    observed={}
    for s in ("B","C","0.5","0.6","0.7"):
        rows=rows_by_stage.get(s,[])
        if not rows: raise Blocked(f"{label} stage {s} requires a bound row with source_diversity_status")
        values=set()
        for index,row in enumerate(rows):
            value=row.get("source_diversity_status") if isinstance(row,dict) else None
            if not _nonempty_text(value): raise Blocked(f"{label} stage {s} row {index} requires non-empty source_diversity_status")
            values.add(value.strip())
        if len(values)!=1: raise Blocked(f"{label} stage {s} has contradictory source_diversity_status values {sorted(values)}")
        observed[s]=next(iter(values))
    statuses=set(observed.values())
    if len(statuses)>1:
        detail=", ".join(f"{stage}={status}" for stage,status in observed.items())
        raise Blocked(f"{label} source_diversity_status drifts across the bound stage chain: {detail}")

def _requires_native_updates(run):
    """Historical manifests keep their locked policy; new baselines use the native route."""
    return _updates.CONTRACT in _git(["show", f"{run.get('base_main_commit_sha')}:{_updates.POLICY_PATH}"])


def _native_update_authority(run, governed, baseline_cards):
    completeness=load(repo_json(run.get("independent_completeness_ref")))
    if completeness.get("six_round_contract")!="SIX_ROUND_OPERATION_BINDING_V1":
        raise Blocked("native published updates require exact six-round completeness review")
    ledger=load(repo_json(completeness.get("terminal_identity_ledger_ref")))
    source_ref=ledger.get("governed_stage_a_ledger_ref") or ledger.get("prior_partial_ledger_ref")
    source=load(repo_json(source_ref))
    if checker_validated_stage_a_decisions(source)!=governed:
        raise Blocked("native update Stage A source differs from validated terminal authority")
    specs=source.get("update_specs")
    if not isinstance(specs,list) or not specs:
        raise Blocked("native update requires governed Stage A update_specs")
    findings=_updates.validate_update_specs(source)
    if findings:
        raise Blocked("; ".join(findings))
    validate_reinforcement_dispositions(
        source,completeness.get("reinforcement_dispositions"),run["operations"],
        list(baseline_cards.values()),
    )
    return {row["update_spec_id"]:row for row in specs}


def _update_handoff_directory(ref, label):
    if not isinstance(ref,str) or not ref or Path(ref).is_absolute() or ".." in Path(ref).parts:
        raise Blocked(f"{label}: exact repository-relative directory required")
    path=(ROOT/ref).resolve()
    if ROOT not in path.parents or not path.is_dir():
        raise Blocked(f"{label}: handoff directory must exist inside repository")
    return path


def _validate_update_handoff(op, rows_by_stage, stage_payloads, baseline_card, authoritative_spec, label, run):
    from validation_scripts.editorial_handoff_check import audit

    descriptor=load(repo_json(op.get("editorial_handoff_ref")))
    if descriptor.get("schema")!="published_update_handoff_v1":
        raise Blocked(f"{label}: editorial handoff descriptor schema required")
    author=_update_handoff_directory(descriptor.get("author_dir"),label+" author")
    review=_update_handoff_directory(descriptor.get("review_dir"),label+" review")
    required=[(author,("selection_spec.json","research.json","writing.json","stage_b.partition.json","checks.json","comparison_card.json")),
              (review,("stage_c.partition.json","decision.json","native_receipt.json"))]
    review_refs={repo_json(ref).relative_to(ROOT).as_posix()
                 for ref in [*op.get("stage_artifacts",[]),op["editorial_handoff_ref"]]}
    for folder,names in required:
        for name in names:
            path=(folder/name).resolve()
            if ROOT not in path.parents or not path.is_file():
                raise Blocked(f"{label}: missing or external handoff artifact {name}")
            review_refs.add(path.relative_to(ROOT).as_posix())
    if not _updates.json_equal(load(author/"comparison_card.json"),baseline_card):
        raise Blocked(f"{label}: handoff comparison_card differs from exact locked baseline")
    if not _updates.json_equal(load(author/"selection_spec.json"),authoritative_spec):
        raise Blocked(f"{label}: handoff selection differs from governed update proposal")
    for stage_name,path in (("B",author/"stage_b.partition.json"),("C",review/"stage_c.partition.json")):
        observed=stage_payloads.get(stage_name,[])
        if len(observed)!=1 or observed[0][0].resolve()!=path.resolve():
            raise Blocked(f"{label}: stage {stage_name} must reference the exact audited handoff artifact")
    try:
        result=audit(author,review)
    except (ValueError,KeyError,TypeError,IndexError,OSError,AttributeError) as exc:
        raise Blocked(f"{label}: editorial handoff blocked: {exc}") from exc
    if result.get("recorded_C_outcome")!="accepted_fact_safe":
        raise Blocked(f"{label}: update requires independently accepted current B/C handoff")
    # The operation digest binds paths, not their bytes. Every author/review
    # artifact and stage exit must also be in the six-round review's hash scope.
    # This prevents replacing a same-path stage package after completeness review.
    completeness=load(repo_json(run["independent_completeness_ref"]))
    reviewed_hashes={}
    rounds=completeness.get("six_round_review")
    if not isinstance(rounds,list) or len(rounds)!=6:
        raise Blocked(f"{label}: six exact completeness rounds required")
    for item in rounds:
        hashes=item.get("checked_artifact_sha256") if isinstance(item,dict) else None
        refs=item.get("checked_artifact_refs") if isinstance(item,dict) else None
        if not isinstance(hashes,dict) or not isinstance(refs,list) or set(hashes)!=set(refs):
            raise Blocked(f"{label}: completeness review artifact hashes must cover exact declared refs")
        for ref,digest in hashes.items():
            absolute=repo_json(ref)
            if hashlib.sha256(absolute.read_bytes()).hexdigest()!=digest:
                raise Blocked(f"{label}: completeness reviewed artifact bytes changed: {ref}")
            reviewed_hashes[absolute.relative_to(ROOT).as_posix()]=digest
    if not review_refs.issubset(reviewed_hashes):
        raise Blocked(f"{label}: completeness update review omitted exact artifacts: {sorted(review_refs-set(reviewed_hashes))}")
    author_ids=set()
    for name in ("research.json","writing.json"):
        document=load(author/name)
        for key in ("researcher_id","writer_id","author_execution_id"):
            if _nonempty_text(document.get(key)):
                author_ids.add(document[key])
    recorded_authors=completeness.get("authoring_actor_ids")
    if not isinstance(recorded_authors,list) or not author_ids.issubset(set(recorded_authors)) or completeness.get("reviewer_id") in author_ids:
        raise Blocked(f"{label}: completeness reviewer/author identities do not cover the actual B authors")
    # Receipt binding is not proof that a validator ran. Replay the ordinary
    # native B/C checks on these exact bytes as part of the formal operation.
    checks=[
        ("stage_artifact_contract_check.py",["B",str(author/"stage_b.partition.json")]),
        ("stage_lineage_contract_check.py",["stage_b",str(author/"stage_b.partition.json")]),
        ("stage_b_evidence_gate.py",[str(author/"stage_b.partition.json")]),
        ("stage_artifact_contract_check.py",["C",str(review/"stage_c.partition.json")]),
        ("stage_lineage_contract_check.py",["stage_c",str(review/"stage_c.partition.json")]),
    ]
    for script,args in checks:
        proc=subprocess.run([sys.executable,str(ROOT/"validation_scripts"/script),*args],text=True,capture_output=True)
        if proc.returncode:
            detail=(proc.stderr or proc.stdout).strip().replace("\n"," ")
            raise Blocked(f"{label}: current native {script} failed: {detail[:1200]}")


def _validate_native_update_chain(op, rows_by_stage, stage_payloads, baseline_card,
                                  operation_card, authority, governed, label, run):
    expected=_updates.identity_from_operation(op,baseline_card)
    findings=_updates.update_identity_findings(expected,label)
    if findings:
        raise Blocked("; ".join(findings))
    if op.get("baseline_card_sha256")!=_updates.canonical_card_sha256(baseline_card):
        raise Blocked(f"{label}: baseline_card_sha256 does not match exact locked target")
    spec=authority.get(op["update_spec_id"])
    if not isinstance(spec,dict) or not _updates.identity_matches(spec,expected):
        raise Blocked(f"{label}: update proposal differs from governed Stage A target/contributors/baseline")
    for identity in op["contributor_story_ids"]:
        if governed.get(identity,(None,None))[0]!="existing_reinforcement":
            raise Blocked(f"{label}: contributor {identity} is not a checker-validated reinforcement")
    for s in STAGES:
        rows=rows_by_stage.get(s,[])
        if len(rows)!=1:
            raise Blocked(f"{label}: native update stage {s} requires exactly one bound row")
        row=rows[0]
        findings=_updates.update_identity_findings(row,f"{label} stage {s}")
        if findings:
            raise Blocked("; ".join(findings))
        if not _updates.identity_matches(row,expected):
            raise Blocked(f"{label}: stage {s} update target/contributor/baseline binding drift")
        if s=="A":
            if not _updates.json_equal(row,spec):
                raise Blocked(f"{label}: Stage A operation proposal differs from terminal authority")
        elif not isinstance(row.get("card_after"),dict):
            raise Blocked(f"{label}: stage {s} complete card_after required")
    if rows_by_stage["0.4"][0].get("addability_outcome")!="update_merge_safe":
        raise Blocked(f"{label}: Stage 0.4 update_merge_safe outcome required")
    if not _updates.json_equal(rows_by_stage["0.4"][0]["card_after"],rows_by_stage["C"][0]["card_after"]):
        raise Blocked(f"{label}: Stage 0.4 changed the independently reviewed card")
    for s in ("0.6","0.7"):
        if not _updates.json_equal(rows_by_stage[s][0]["card_after"],operation_card):
            raise Blocked(f"{label}: stage {s} card_after differs from the complete materialized update")
    _validate_update_handoff(op,rows_by_stage,stage_payloads,baseline_card,spec,label,run)


def _validate_unique_update_targets(update_ops):
    if not isinstance(update_ops,list):
        raise Blocked("operations.update must be array")
    seen=set()
    for index,op in enumerate(update_ops):
        if not isinstance(op,dict):
            raise Blocked(f"update[{index}] must be object")
        cid=op.get("id")
        if _nonempty_text(cid):
            key=cid.strip()
            if key in seen:
                raise Blocked(f"operations.update has duplicate target id {key}")
            seen.add(key)


def validate_operations(run,governed):
    strict_specs=governed_strict_spec_identities(governed)
    base=baseline_canonical(run); known=canonical_map_from_data(base)
    locked_prompt_version=_locked_prompt_06_version(run.get("base_main_commit_sha"))
    baseline_cards={c.get("id"):c for c in base.get("cards",[]) if isinstance(c,dict) and _nonempty_text(c.get("id"))}
    insert_ops=run.get("operations",{}).get("insert",[])
    if not isinstance(insert_ops,list): raise Blocked("operations.insert must be array")
    validate_insert_identities(insert_ops,known)
    inserted={op.get("card",{}).get("id"):op.get("card",{}).get("source_spec_id") for op in insert_ops if isinstance(op,dict) and isinstance(op.get("card"),dict)}
    insert_cards={op.get("card",{}).get("id"):op.get("card") for op in insert_ops if isinstance(op,dict) and isinstance(op.get("card"),dict)}
    updated_cards={}
    update_ops=run.get("operations",{}).get("update",[])
    _validate_unique_update_targets(update_ops)
    native_ops=[op for op in update_ops if _updates.is_update_operation(op)]
    if update_ops and _requires_native_updates(run) and len(native_ops)!=len(update_ops):
        raise Blocked("locked published-update policy requires native update proposal binding; strict selection cannot substitute")
    native_ids=[op.get("update_spec_id") for op in native_ops]
    if any(not _nonempty_text(sid) for sid in native_ids) or len(native_ids)!=len(set(native_ids)):
        raise Blocked("native update proposal IDs must be nonempty and unique")
    if set(native_ids)&(set(known.values())|set(inserted.values())):
        raise Blocked("native update proposal identity must not reuse original or inserted source_spec_id")
    update_authority=_native_update_authority(run,governed,baseline_cards) if native_ops else {}
    for i,update_op in enumerate(update_ops):
        if not isinstance(update_op,dict): raise Blocked(f"update[{i}] must be object")
        cid=update_op.get("id")
        if _nonempty_text(cid):
            updated_cards[cid]=_materialized_operation_card(
                "update",update_op,op_spec("update",update_op,known,inserted,f"update[{i}]"),
                known,inserted,baseline_cards,insert_cards,{},f"update[{i}]"
            )
    for kind in ("insert","update","related_add"):
        ops=run.get("operations",{}).get(kind)
        if not isinstance(ops,list): raise Blocked(f"operations.{kind} must be array")
        for i,op in enumerate(ops):
            if not isinstance(op,dict): raise Blocked(f"{kind}[{i}] must be object")
            label=f"{kind}[{i}]"; expected=op_spec(kind,op,known,inserted,label); matched=set(); rows_by_stage={}; stage_payloads={}
            native_update=kind=="update" and _updates.is_update_operation(op)
            refs=op.get("stage_artifacts")
            if not isinstance(refs,list) or not refs: raise Blocked(f"{label}.stage_artifacts required")
            for j,ref in enumerate(refs):
                artifact_path=repo_json(ref); p=load(artifact_path); artifact_label=f"{label}.stage_artifacts[{j}]"; s=stage(p,artifact_label)
                validate_stage_binding(p,run,artifact_label)
                rows=[row for row in matching_rows(p,s,expected) if _updates.is_published_update(row)==native_update]
                if rows:
                    matched.add(s); rows_by_stage.setdefault(s,[]).extend(rows)
                    stage_payloads.setdefault(s,[]).append((artifact_path,p))
            missing=[s for s in STAGES if s not in matched]
            if missing: raise Blocked(f"{label} missing current-run candidate binding at stages {missing}")
            operation_card=_materialized_operation_card(kind,op,expected,known,inserted,baseline_cards,insert_cards,updated_cards,label)
            if native_update:
                _validate_native_update_chain(op,rows_by_stage,stage_payloads,baseline_cards[op["id"]],
                                              operation_card,update_authority,governed,label,run)
            else:
                validate_governed_stage_a_operation(rows_by_stage,expected,strict_specs,label)
            validate_source_diversity_chain(rows_by_stage,label)
            if not locked_prompt_version.startswith("PROMPT_0_6_V4_"):
                for row_index,row_05 in enumerate(rows_by_stage.get("0.5",[])):
                    validate_v5_stage_05_handoff_row(row_05,f"{label} stage 0.5 row {row_index}")
            validate_content_enrichment_delta(
                rows_by_stage,label,operation_card=operation_card,
                locked_prompt_version=locked_prompt_version,
            )
            if kind=="related_add": validate_related_semantics(op,expected,rows_by_stage,known,inserted,label)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--run"); ap.add_argument("--self-test",action="store_true"); args=ap.parse_args()
    if args.self_test:
        regions,_=coverage_axes()
        axis_matrix({k:{"status":"searched"} for k in regions},regions,"regions")
        source={"review_pool":[],"legacy_keep":[{"story_id":"C1","grouped_story_ids":["C1"]}],"strict_passed_spec":[],"candidate_review_pool":[],"watchlist_context_pool":[],"reject_or_support_only_pool":[],"rejected":[],"existing_reinforcement":[],"support_source_only":[]}
        if checker_validated_stage_a_decisions(source)!={"C1":("legacy_keep","stage_a_checker:legacy_keep:C1")}: raise RuntimeError("legacy_keep/dedup contract failed")
        strict={"CAND_1":("strict_passed_spec","stage_a_checker:strict_passed_spec:SPEC_NEW")}
        validate_governed_stage_a_operation({"A":[{"spec_id":"SPEC_NEW","source_story_ids":["CAND_1"]}]},"SPEC_NEW",governed_strict_spec_identities(strict),"insert[0]")
        density={"status":"PASS","dimensions":{"prior_state":True,"changed_state":True,"quantitative_anchor":True,"boundary_or_uncertainty":True,"transmission_path":False,"next_watchpoint":False},"supported_dimension_count":4,"evidence_notes":"self-test","dimension_evidence":{"prior_state":{"fields":["fact"],"evidence_refs":["S1"]},"changed_state":{"fields":["sub"],"evidence_refs":["S1"]},"quantitative_anchor":{"fields":["fact"],"evidence_refs":["S1"]},"boundary_or_uncertainty":{"fields":["fact"],"evidence_refs":["S1"]}}}
        changed_rows={
            "B":[{"fact_sources":[{"source_id":"S1","source_url":"https://example.test/source","source_quote":"Previously planned at 1 GWh; commercial production started in 2026 at 2 GWh; target remains subject to certification.","source_quote_status":"body_quote_verified","fetched":True}]}],
            "C":[{"sub":"pilot project","gate":"g","fact":"Previously planned at 1 GWh; target remains subject to certification.","implication":["i"]}],
            "0.4":[{"fact":"Previously planned at 1 GWh; target remains subject to certification."}],
            "0.5":[{"fact":"Previously planned at 1 GWh; target remains subject to certification."}],
            "0.6":[{"sub":"commercial production started","gate":"g","fact":"Previously planned at 1 GWh; target remains subject to certification.","implication":["i"],"fact_sources":[{"source_id":"S1","source_url":"https://example.test/source","source_quote":"Previously planned at 1 GWh; commercial production started in 2026 at 2 GWh; target remains subject to certification.","source_quote_status":"body_quote_verified","fetched":True}],"content_enriched":True,"content_enrichment_audit":{"baseline_strategy":CONTENT_BASELINE_STRATEGY,"changed_fields":["sub"],"no_change_required":False,"no_change_reason":"","density_audit":density}}],
        }
        validate_content_enrichment_delta(changed_rows,"self-test changed")
        zero_density=copy.deepcopy(density)
        zero_density["dimension_evidence"]["changed_state"]["fields"]=["fact"]
        zero_rows={
            "B":[{"fact_sources":[{"source_id":"S1","source_url":"https://example.test/source","source_quote":"Previously planned at 1 GWh; commercial production started in 2026 at 2 GWh; target remains subject to certification.","source_quote_status":"body_quote_verified","fetched":True}]}],
            "C":[{"sub":"s","gate":"g","fact":"Previously planned at 1 GWh; commercial production started in 2026 at 2 GWh; target remains subject to certification.","implication":["i"]}],
            "0.4":[{"fact":"Previously planned at 1 GWh; commercial production started in 2026 at 2 GWh; target remains subject to certification."}],
            "0.5":[{"fact":"Previously planned at 1 GWh; commercial production started in 2026 at 2 GWh; target remains subject to certification."}],
            "0.6":[{"sub":"s","gate":"g","fact":"Previously planned at 1 GWh; commercial production started in 2026 at 2 GWh; target remains subject to certification.","implication":["i"],"fact_sources":[{"source_id":"S1","source_url":"https://example.test/source","source_quote":"Previously planned at 1 GWh; commercial production started in 2026 at 2 GWh; target remains subject to certification.","source_quote_status":"body_quote_verified","fetched":True}],"content_enriched":True,"content_enrichment_audit":{"baseline_strategy":CONTENT_BASELINE_STRATEGY,"changed_fields":[],"no_change_required":True,"no_change_reason":"already sufficiently deep","density_audit":zero_density}}],
        }
        validate_content_enrichment_delta(zero_rows,"self-test zero")
        blocked=dict(zero_rows)
        blocked["0.6"]=[dict(zero_rows["0.6"][0])]
        blocked["0.6"][0]["content_enrichment_audit"]=dict(zero_rows["0.6"][0]["content_enrichment_audit"])
        blocked["0.6"][0]["content_enrichment_audit"]["no_change_required"]=False
        try:
            validate_content_enrichment_delta(blocked,"self-test boolean-only")
        except Blocked:
            pass
        else:
            raise RuntimeError("zero-delta boolean-only content enrichment was not blocked")
        print("PASS: V4 binding hardening self-test; stage binding, source diversity, Related semantics, and 0.6 effective-upstream visible-copy delta/no-change gates remain fail-closed"); return 0
    if not args.run: raise Blocked("--run PATH required")
    run=load(repo_json(args.run)); validate_preflight(run); validate_coverage(run); governed=validate_completeness(run); validate_operations(run,governed); print(json.dumps({"status":"PASS","registry_binding":"PASS","coverage_axes":"PASS","completeness_residual_risk":"PASS","stage_baseline_binding":"PASS","identity_binding":"PASS","terminal_decision_binding":"PASS","operation_stage_a_binding":"PASS","source_diversity_chain":"PASS","content_enrichment_delta":"PASS","related_semantics":"PASS"})); return 0

if __name__=="__main__":
    try: raise SystemExit(main())
    except Blocked as e: print(f"FAIL [BLOCKED_V4_BINDING]: {e}",file=sys.stderr); raise SystemExit(1)
    except Exception as e: print(f"FAIL [BLOCKED_V4_BINDING_INTERNAL]: {e}",file=sys.stderr); raise SystemExit(1)
