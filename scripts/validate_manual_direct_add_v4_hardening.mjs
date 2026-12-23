#!/usr/bin/env node
import { readFileSync } from "node:fs";
import { isDeepStrictEqual } from "node:util";

class ValidationError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}
const fail = (code, message) => { throw new ValidationError(code, message); };
const readJson = (path, label) => {
  try { return JSON.parse(readFileSync(path, "utf8").replace(/^\uFEFF/, "")); }
  catch (error) { fail("BLOCKED_MANUAL_DIRECT_ADD_V4_HARDENING", `${label}: ${error.message}`); }
};
const same = (a, b) => isDeepStrictEqual(a, b);
const isObject = (value) => Boolean(value) && typeof value === "object" && !Array.isArray(value);

// This layer is deliberately complementary to validate_manual_direct_add.mjs.
// The base validator is the single owner of V4 editorial scoring/route caps;
// this hardener owns mutation scope, publication-state, Related, migration, and
// strict timestamp protections. Keeping one score engine removes contradictory
// double-validation of floating totals / empty values / object key ordering.
const MIGRATION_MUTABLE_FIELDS = new Set(["id", "date", "region"]);
const MIGRATION_SYNCHRONIZED_FIELDS = new Set(["date_role", "event_fingerprint"]);
const DATE_ROLE_SYNC_KEYS = new Set(["representative_event_date", "representative_date", "event_date"]);
const RELATED_CONTAINERS = ["related", "related_ids", "related_lineage"];
const AUDITED_RELATED_POLICY = "DIRECT_ADD_AUDITED_RELATED_V1";
const AUDITED_RELATION_TYPES = new Set(["distinct_follow_up", "program_lineage"]);
// docs/RELATED_LIFECYCLE_CONTRACT.md section 5: every distinct follow-up proves these against its predecessor.
const FOLLOW_UP_EDGE_ASSERTIONS = ["fresh_follow_up_anchor","incremental_fact_vs_predecessor","changed_judgment_vs_predecessor","why_reinforcement_insufficient"];
const FOLLOW_UP_LINEAGE_ASSERTIONS = ["fresh_follow_up_anchor", "incremental_fact_vs_predecessor", "changed_judgment_vs_predecessor"];
const specificAssertion = (value) => typeof value === "string" && value.trim().length >= 20;
const FORMAL_RUN_FIELDS = new Set([
  "stage_a_validity_status",
  "stage_b_validity_status",
  "stage_c_validity_status",
  "final_qc_status",
  "merge_status",
  "pipeline_lineage",
  "publish_ready",
  "github_merge_ready",
  "production_verified",
]);
const GOVERNED_PUBLISH_STATES = new Set(["publish_ready", "github_merge_ready", "production_verified"]);
const RFC3339 = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(?:Z|[+-](\d{2}):(\d{2}))$/;

function changedTopLevelFields(before, after) {
  const keys = new Set([...Object.keys(before || {}), ...Object.keys(after || {})]);
  return [...keys].filter((key) => !same(before?.[key], after?.[key])).sort();
}

function cardMap(doc, label) {
  if (!Array.isArray(doc?.cards)) fail("BLOCKED_MANUAL_DIRECT_ADD_V4_HARDENING", `${label}.cards must be an array`);
  const map = new Map();
  for (const [index, card] of doc.cards.entries()) {
    if (!isObject(card) || typeof card.id !== "string" || !card.id.trim()) {
      fail("BLOCKED_MANUAL_DIRECT_ADD_V4_HARDENING", `${label}.cards[${index}].id must be a non-empty string`);
    }
    const id = card.id.trim();
    if (map.has(id)) fail("BLOCKED_MANUAL_DIRECT_ADD_DUPLICATE_ID", `${label} duplicate id ${id}`);
    map.set(id, card);
  }
  return map;
}

function validateStrictRfc3339(value) {
  if (typeof value !== "string") fail("BLOCKED_MANUAL_DIRECT_ADD_TIMESTAMP", "output_updated must be an RFC3339 string");
  const match = value.match(RFC3339);
  if (!match) fail("BLOCKED_MANUAL_DIRECT_ADD_TIMESTAMP", `output_updated must be RFC3339 — ${value}`);
  const [, ys, ms, ds, hs, mins, ss, offsetHs, offsetMins] = match;
  const year = Number(ys), month = Number(ms), day = Number(ds);
  const hour = Number(hs), minute = Number(mins), second = Number(ss);
  if (hour > 23 || minute > 59 || second > 59 || Number(offsetHs || 0) > 23 || Number(offsetMins || 0) > 59) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_TIMESTAMP", `output_updated has an invalid time/offset — ${value}`);
  }
  const probe = new Date(Date.UTC(year, month - 1, day));
  if (probe.getUTCFullYear() !== year || probe.getUTCMonth() !== month - 1 || probe.getUTCDate() !== day) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_TIMESTAMP", `output_updated contains a nonexistent calendar date — ${value}`);
  }
  if (Number.isNaN(Date.parse(value))) fail("BLOCKED_MANUAL_DIRECT_ADD_TIMESTAMP", `output_updated is not parseable — ${value}`);
}

function validateDeclaredOperationPresence(manifest) {
  const operations = manifest?.operations;
  if (!isObject(operations)) fail("BLOCKED_MANUAL_DIRECT_ADD_EMPTY_OPERATION", "operations object is required");
  const add = Array.isArray(operations.add) ? operations.add.length : 0;
  const update = Array.isArray(operations.update) ? operations.update.length : 0;
  const migration = Array.isArray(operations.id_migration) ? operations.id_migration.length : 0;
  if (add + update + migration === 0) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_EMPTY_OPERATION", "manual direct-add must declare at least one add, update, or id_migration operation");
  }
}

function changedObjectFields(before, after) {
  const left = isObject(before) ? before : {};
  const right = isObject(after) ? after : {};
  const keys = new Set([...Object.keys(left), ...Object.keys(right)]);
  return [...keys].filter((key) => !same(left[key], right[key])).sort();
}

function validateDateRoleSynchronization(before, after, migration) {
  if (!isObject(before?.date_role) || !isObject(after?.date_role)) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: date_role synchronization requires before/after objects`);
  }
  const changed = changedObjectFields(before.date_role, after.date_role);
  const forbidden = changed.filter((field) => !DATE_ROLE_SYNC_KEYS.has(field));
  if (forbidden.length) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: date_role synchronization may change only representative date keys; forbidden=[${forbidden.join(",")}]`);
  }
  for (const key of DATE_ROLE_SYNC_KEYS) {
    if (Object.prototype.hasOwnProperty.call(before.date_role, key) || Object.prototype.hasOwnProperty.call(after.date_role, key)) {
      if (after.date_role?.[key] !== after.date) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: date_role.${key} must equal migrated date ${after.date}`);
      }
    }
  }
}

function validateFingerprintSynchronization(before, after, migration) {
  if (!isObject(before?.event_fingerprint) || !isObject(after?.event_fingerprint)) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: event_fingerprint synchronization requires before/after objects`);
  }
  const changed = changedObjectFields(before.event_fingerprint, after.event_fingerprint);
  const forbidden = changed.filter((field) => field !== "event_date");
  if (forbidden.length) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: event_fingerprint synchronization may change only event_date; forbidden=[${forbidden.join(",")}]`);
  }
  if (after.event_fingerprint.event_date !== after.date) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: event_fingerprint.event_date must equal migrated date ${after.date}`);
  }
}

function validateMigrationContent(manifest, baseMap, fullMap) {
  for (const migration of manifest.operations?.id_migration || []) {
    const before = baseMap.get(migration.old_id);
    const after = fullMap.get(migration.new_id);
    if (!before || !after) fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `migration card missing ${migration.old_id} → ${migration.new_id}`);
    const synchronized = Array.isArray(migration.synchronized_fields) ? migration.synchronized_fields : [];
    const unknown = synchronized.filter((field) => !MIGRATION_SYNCHRONIZED_FIELDS.has(field));
    if (unknown.length) fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: unsupported synchronized_fields=[${unknown.join(",")}]`);
    const allowed = new Set([...MIGRATION_MUTABLE_FIELDS, ...synchronized]);
    const changed = changedTopLevelFields(before, after);
    const forbidden = changed.filter((field) => !allowed.has(field));
    if (forbidden.length) {
      fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: undeclared migration fields changed; forbidden=[${forbidden.join(",")}]`);
    }
    const dateChanged = before.date !== after.date;
    if (!dateChanged && synchronized.length) {
      fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: synchronized_fields are only allowed when representative date changes`);
    }
    if (dateChanged) {
      if ((isObject(before.date_role) || isObject(after.date_role)) && !synchronized.includes("date_role")) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: date change requires atomic date_role synchronization`);
      }
      if ((isObject(before.event_fingerprint) || isObject(after.event_fingerprint)) && !synchronized.includes("event_fingerprint")) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE", `${migration.old_id} → ${migration.new_id}: date change requires atomic event_fingerprint synchronization`);
      }
    }
    if (synchronized.includes("date_role")) validateDateRoleSynchronization(before, after, migration);
    if (synchronized.includes("event_fingerprint")) validateFingerprintSynchronization(before, after, migration);
  }
}

function fabricatedFormalFields(card) {
  const fields = [...FORMAL_RUN_FIELDS].filter((field) => Object.prototype.hasOwnProperty.call(card, field));
  if (GOVERNED_PUBLISH_STATES.has(card?.state)) fields.push(`state=${card.state}`);
  return fields;
}

function validateUnrelatedLineage(lineage, id) {
  if (lineage === null) return;
  if (!isObject(lineage)) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: related_lineage must be null or a non-targeting object`);
  }
  if (Object.prototype.hasOwnProperty.call(lineage, "related_ids")) {
    if (!Array.isArray(lineage.related_ids) || lineage.related_ids.length !== 0) {
      fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: related_lineage.related_ids must be an empty array`);
    }
  }
  if (Object.prototype.hasOwnProperty.call(lineage, "relation_type") && lineage.relation_type !== "new_unrelated_event") {
    fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: direct-add may only describe new_unrelated_event lineage`);
  }
  for (const targetField of ["target_id", "target_ids", "predecessor_id", "successor_id", "related_candidate_spec_ids"]) {
    if (Object.prototype.hasOwnProperty.call(lineage, targetField)) {
      const value = lineage[targetField];
      if (value !== null && value !== "" && !(Array.isArray(value) && value.length === 0)) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: related_lineage.${targetField} may not establish a target`);
      }
    }
  }
}

// Audited Related exception. Without related_attestation every rule below falls back to
// the original boundary: direct-add creates and changes no Related edge.
function auditedRelatedEdges(manifest, fullMap) {
  const bySource = new Map();
  if (!Object.prototype.hasOwnProperty.call(manifest, "related_attestation")) return bySource;
  const attestation = manifest.related_attestation;
  if (!isObject(attestation) || attestation.policy_version !== AUDITED_RELATED_POLICY || !Array.isArray(attestation.edges) || attestation.edges.length === 0) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `related_attestation must declare ${AUDITED_RELATED_POLICY} and a non-empty edges array`);
  }
  const declared = new Set([...(manifest.operations?.add || []), ...(manifest.operations?.update || [])]);
  const seen = new Set();
  for (const [index, edge] of attestation.edges.entries()) {
    const label = `related_attestation.edges[${index}]`;
    if (!isObject(edge)) fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label} must be an object`);
    const { source_id: source, target_id: target, relation_type: type } = edge;
    if (typeof source !== "string" || typeof target !== "string" || !source || !target) fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: source_id and target_id are required`);
    if (!declared.has(source)) fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: source ${source} is not added or updated by this manifest`);
    if (source === target) fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: self edge`);
    if (!fullMap.has(source) || !fullMap.has(target)) fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: source and target must both exist in the committed full dataset`);
    if (!AUDITED_RELATION_TYPES.has(type)) fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: relation_type must be distinct_follow_up or program_lineage`);
    const key = `${source}→${target}`;
    if (seen.has(key)) fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: duplicate edge ${key}`);
    seen.add(key);
    if (typeof edge.direct_lineage_reason !== "string" || !edge.direct_lineage_reason.trim()) fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: direct_lineage_reason is required`);
    if (!Array.isArray(edge.evidence) || edge.evidence.length === 0 || edge.evidence.some((item) => !isObject(item) || !/^https?:\/\//.test(String(item.source_url || "")) || typeof item.locator_or_quote !== "string" || !item.locator_or_quote.trim())) {
      fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: evidence must list at least one http(s) source_url with locator_or_quote`);
    }
    const review = edge.independent_review;
    if (!isObject(review) || review.verdict !== "PASS" || typeof review.reviewer !== "string" || !review.reviewer.trim() || typeof review.record !== "string" || !review.record.trim()) {
      fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: independent_review must name a reviewer and record with verdict PASS`);
    }
    validateStrictRfc3339(review.reviewed_at);
    const sourceDate = fullMap.get(source)?.date;
    const targetDate = fullMap.get(target)?.date;
    if (type === "distinct_follow_up" && !(typeof sourceDate === "string" && typeof targetDate === "string" && sourceDate >= targetDate)) {
      fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: distinct_follow_up source ${source} is dated before predecessor ${target}`);
    }
    if (type === "distinct_follow_up") {
      const said = FOLLOW_UP_EDGE_ASSERTIONS.map((field) => edge[field]);
      if (said.some((value) => !specificAssertion(value)) || new Set([...said, edge.direct_lineage_reason].map((value) => value.trim())).size !== said.length + 1) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${label}: distinct_follow_up needs distinct predecessor-specific ${FOLLOW_UP_EDGE_ASSERTIONS.join(", ")}`);
      }
    }
    if (!bySource.has(source)) bySource.set(source, { targets: [], types: new Set() });
    bySource.get(source).targets.push(target);
    bySource.get(source).types.add(type);
  }
  for (const [source, audited] of bySource.entries()) {
    // One published related_lineage object labels every target of a card, so a card cannot mix relation types.
    if (audited.types.size !== 1) fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${source}: audited edges of one card must share a single relation_type`);
  }
  return bySource;
}

function validateAuditedLineage(card, id, audited) {
  const lineage = card.related_lineage;
  const [type] = [...audited.types];
  if (!isObject(lineage) || lineage.relation_type !== type || !same(lineage.related_ids, card.related)) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: related_lineage must carry the attested relation_type and related_ids equal to related`);
  }
  if (type === "distinct_follow_up" && FOLLOW_UP_LINEAGE_ASSERTIONS.some((field) => !specificAssertion(lineage[field]))) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: distinct_follow_up related_lineage must state ${FOLLOW_UP_LINEAGE_ASSERTIONS.join(", ")}`);
  }
}

function validateAddedCards(manifest, baseMap, fullMap, auditedEdges = new Map()) {
  for (const id of manifest.operations?.add || []) {
    if (baseMap.has(id) || !fullMap.has(id)) fail("BLOCKED_MANUAL_DIRECT_ADD_V4_HARDENING", `invalid added card ${id}`);
    const card = fullMap.get(id);
    const audited = auditedEdges.get(id);
    if (audited) {
      if (!Array.isArray(card.related) || new Set(card.related).size !== card.related.length || !same([...card.related].sort(), [...audited.targets].sort())) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: related must equal the audited edges attested for this card`);
      }
      if (Object.prototype.hasOwnProperty.call(card, "related_ids") && !same(card.related_ids, card.related)) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: related_ids must mirror related when present`);
      }
      validateAuditedLineage(card, id, audited);
    } else if (Object.prototype.hasOwnProperty.call(card, "related")) {
      if (!Array.isArray(card.related) || card.related.length !== 0) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: direct-added card must leave related empty; establish lineage through formal Related review`);
      }
    }
    if (!audited && Object.prototype.hasOwnProperty.call(card, "related_ids")) {
      if (!Array.isArray(card.related_ids) || card.related_ids.length !== 0) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: direct-added card must leave related_ids empty`);
      }
    }
    if (!audited && Object.prototype.hasOwnProperty.call(card, "related_lineage")) validateUnrelatedLineage(card.related_lineage, id);
    const fabricated = fabricatedFormalFields(card);
    if (fabricated.length) {
      fail(
        "BLOCKED_MANUAL_DIRECT_ADD_FORMAL_PROVENANCE",
        `${id}: direct-add cannot claim formal-run state/provenance fields [${fabricated.join(",")}]`,
      );
    }
  }
}

function validateUpdatedCards(manifest, baseMap, fullMap, auditedEdges = new Map()) {
  for (const id of manifest.operations?.update || []) {
    const before = baseMap.get(id);
    const after = fullMap.get(id);
    if (!before || !after) fail("BLOCKED_MANUAL_DIRECT_ADD_V4_HARDENING", `update card missing ${id}`);
    const audited = auditedEdges.get(id);
    if (audited) {
      const beforeRelated = Array.isArray(before.related) ? before.related : [];
      if (!Array.isArray(after.related) || new Set(after.related).size !== after.related.length || !same(after.related.slice(0, beforeRelated.length), beforeRelated)) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: audited update is add-only; existing related edges must stay in place`);
      }
      if (!same([...after.related.slice(beforeRelated.length)].sort(), [...audited.targets].sort())) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: new related edges must equal the audited edges attested for this card`);
      }
      if (!same(before?.related_ids, after?.related_ids)) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: direct update cannot change related_ids`);
      }
      if (beforeRelated.length > 0 && before?.related_lineage?.relation_type !== [...audited.types][0]) {
        fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: existing edges carry a different or unstated relation_type; relabelling them needs formal Related review`);
      }
      validateAuditedLineage(after, id, audited);
    } else {
      for (const field of RELATED_CONTAINERS) {
        if (!same(before?.[field], after?.[field])) {
          fail("BLOCKED_MANUAL_DIRECT_ADD_RELATED", `${id}: direct update cannot change ${field}; use formal Related review`);
        }
      }
    }
    const changedFormal = [...FORMAL_RUN_FIELDS].filter((field) => !same(before?.[field], after?.[field]));
    if (!same(before?.state, after?.state) && (GOVERNED_PUBLISH_STATES.has(before?.state) || GOVERNED_PUBLISH_STATES.has(after?.state))) {
      changedFormal.push("state");
    }
    if (changedFormal.length) {
      fail(
        "BLOCKED_MANUAL_DIRECT_ADD_FORMAL_PROVENANCE",
        `${id}: direct update cannot add/change formal publication state [${changedFormal.join(",")}]`,
      );
    }
  }
}

function validate(manifest, base, full) {
  if (manifest?.schema !== "manual_direct_add_v2") {
    fail("BLOCKED_MANUAL_DIRECT_ADD_V4_HARDENING", "active hardening accepts manual_direct_add_v2 only");
  }
  if (manifest.formal_full_run_claimed !== false) {
    fail("BLOCKED_MANUAL_DIRECT_ADD_FORMAL_PROVENANCE", "manual direct-add must declare formal_full_run_claimed=false");
  }
  validateDeclaredOperationPresence(manifest);
  validateStrictRfc3339(manifest.output_updated);
  const baseMap = cardMap(base, "base");
  const fullMap = cardMap(full, "full");
  validateMigrationContent(manifest, baseMap, fullMap);
  const auditedEdges = auditedRelatedEdges(manifest, fullMap);
  validateAddedCards(manifest, baseMap, fullMap, auditedEdges);
  validateUpdatedCards(manifest, baseMap, fullMap, auditedEdges);
  return {
    migrations_checked: (manifest.operations?.id_migration || []).length,
    additions_checked: (manifest.operations?.add || []).length,
    updates_checked: (manifest.operations?.update || []).length,
  };
}

function selfTest() {
  const base = { cards: [
    { id: "2026-01-01_KR_01", date: "2026-01-01", region: "KR", title: "A", urls: ["https://a.example"], related: [], related_ids: [], related_lineage: { relation_type: "new_unrelated_event", related_ids: [] } },
    { id: "2026-01-03_KR_01", date: "2026-01-03", region: "KR", title: "U", urls: ["https://u.example"], related: [], related_ids: [], related_lineage: { relation_type: "new_unrelated_event", related_ids: [] } },
  ] };
  const manifest = {
    schema: "manual_direct_add_v2",
    formal_full_run_claimed: false,
    output_updated: "2026-08-29T22:30:00+09:00",
    operations: {
      add: ["2026-01-02_KR_01"],
      update: ["2026-01-03_KR_01"],
      id_migration: [{ old_id: "2026-01-01_KR_01", new_id: "2025-12-31_KR_01" }],
    },
  };
  const good = { cards: [
    { id: "2025-12-31_KR_01", date: "2025-12-31", region: "KR", title: "A", urls: ["https://a.example"], related: [], related_ids: [], related_lineage: { relation_type: "new_unrelated_event", related_ids: [] } },
    { id: "2026-01-03_KR_01", date: "2026-01-03", region: "KR", title: "U corrected", urls: ["https://u.example"], related: [], related_ids: [], related_lineage: { relation_type: "new_unrelated_event", related_ids: [] } },
    { id: "2026-01-02_KR_01", date: "2026-01-02", region: "KR", title: "B", related: [], related_ids: [], related_lineage: { relation_type: "new_unrelated_event", related_ids: [] } },
  ] };
  validate(manifest, base, good);

  const emptyManifest = structuredClone(manifest);
  emptyManifest.operations = { add: [], update: [], id_migration: [] };
  let emptyBlocked = false;
  try { validate(emptyManifest, base, base); }
  catch (error) { emptyBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_EMPTY_OPERATION"; }
  if (!emptyBlocked) throw new Error("self-test failed to reject empty direct-add operation set");

  const contentSwap = structuredClone(good);
  contentSwap.cards[0].title = "Different event";
  let migrationBlocked = false;
  try { validate(manifest, base, contentSwap); }
  catch (error) { migrationBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE"; }
  if (!migrationBlocked) throw new Error("self-test failed to reject migration content mutation");

  const withRelated = structuredClone(good);
  withRelated.cards[2].related = ["2025-12-31_KR_01"];
  let relatedBlocked = false;
  try { validate(manifest, base, withRelated); }
  catch (error) { relatedBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_RELATED"; }
  if (!relatedBlocked) throw new Error("self-test failed to reject direct-add Related edge");

  const malformedLineage = structuredClone(good);
  malformedLineage.cards[2].related_lineage = { relation_type: "direct_follow_up", related_ids: "2025-12-31_KR_01" };
  let malformedLineageBlocked = false;
  try { validate(manifest, base, malformedLineage); }
  catch (error) { malformedLineageBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_RELATED"; }
  if (!malformedLineageBlocked) throw new Error("self-test failed to reject non-array related_lineage.related_ids bypass");

  const updateLineageMutation = structuredClone(good);
  updateLineageMutation.cards[1].related_lineage = {
    relation_type: "direct_follow_up",
    related_ids: ["2025-12-31_KR_01"],
  };
  let updateLineageBlocked = false;
  try { validate(manifest, base, updateLineageMutation); }
  catch (error) { updateLineageBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_RELATED"; }
  if (!updateLineageBlocked) throw new Error("self-test failed to reject related_lineage mutation on declared direct update");

  const auditedEdge = (source_id, target_id) => ({
    source_id, target_id, relation_type: "distinct_follow_up", direct_lineage_reason: "same project, next stage",
    fresh_follow_up_anchor: "commissioning notice dated after the predecessor",
    incremental_fact_vs_predecessor: "line 1 output figure not in the predecessor card",
    changed_judgment_vs_predecessor: "moves the project from plan to operating asset",
    why_reinforcement_insufficient: "new stage with its own date and evidence",
    evidence: [{ source_url: "https://b.example", locator_or_quote: "paragraph 2" }],
    independent_review: { reviewer: "independent-reviewer", reviewed_at: "2026-08-29T22:00:00+09:00", verdict: "PASS", record: "review-1" },
  });
  const auditedManifest = structuredClone(manifest);
  auditedManifest.related_attestation = { policy_version: "DIRECT_ADD_AUDITED_RELATED_V1", edges: [auditedEdge("2026-01-02_KR_01", "2025-12-31_KR_01"), auditedEdge("2026-01-03_KR_01", "2026-01-02_KR_01")] };
  const auditedFull = structuredClone(good);
  auditedFull.cards[2].related = ["2025-12-31_KR_01"];
  auditedFull.cards[2].related_ids = ["2025-12-31_KR_01"];
  auditedFull.cards[2].related_lineage = { relation_type: "distinct_follow_up", related_ids: ["2025-12-31_KR_01"], fresh_follow_up_anchor: "commissioning notice dated after the predecessor", incremental_fact_vs_predecessor: "line 1 output figure not in the predecessor card", changed_judgment_vs_predecessor: "moves the project from plan to operating asset" };
  auditedFull.cards[1].related = ["2026-01-02_KR_01"];
  auditedFull.cards[1].related_lineage = { relation_type: "distinct_follow_up", related_ids: ["2026-01-02_KR_01"], fresh_follow_up_anchor: "commissioning notice dated after the predecessor", incremental_fact_vs_predecessor: "line 1 output figure not in the predecessor card", changed_judgment_vs_predecessor: "moves the project from plan to operating asset" };
  validate(auditedManifest, base, auditedFull);
  const expectRelatedBlock = (label, m, f) => {
    let blocked = false;
    try { validate(m, base, f); }
    catch (error) { blocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_RELATED"; }
    if (!blocked) throw new Error(`self-test failed to reject ${label}`);
  };
  const extraEdge = structuredClone(auditedFull);
  extraEdge.cards[2].related.push("2026-01-03_KR_01");
  extraEdge.cards[2].related_ids.push("2026-01-03_KR_01");
  extraEdge.cards[2].related_lineage.related_ids.push("2026-01-03_KR_01");
  expectRelatedBlock("unattested extra edge beside an audited edge", auditedManifest, extraEdge);
  const missingEdge = structuredClone(auditedFull);
  missingEdge.cards[2].related = [];
  missingEdge.cards[2].related_lineage = { relation_type: "new_unrelated_event", related_ids: [] };
  expectRelatedBlock("attested edge missing from the card", auditedManifest, missingEdge);
  const backwards = structuredClone(auditedManifest);
  backwards.related_attestation.edges = [auditedEdge("2026-01-02_KR_01", "2026-01-03_KR_01")];
  const backwardsFull = structuredClone(good);
  backwardsFull.cards[2].related = ["2026-01-03_KR_01"];
  backwardsFull.cards[2].related_lineage = { relation_type: "distinct_follow_up", related_ids: ["2026-01-03_KR_01"], fresh_follow_up_anchor: "commissioning notice dated after the predecessor", incremental_fact_vs_predecessor: "line 1 output figure not in the predecessor card", changed_judgment_vs_predecessor: "moves the project from plan to operating asset" };
  expectRelatedBlock("follow-up dated before its predecessor", backwards, backwardsFull);
  const unreviewed = structuredClone(auditedManifest);
  unreviewed.related_attestation.edges[0].independent_review.verdict = "PENDING";
  expectRelatedBlock("audited edge without passing independent review", unreviewed, auditedFull);
  const thinEdge = structuredClone(auditedManifest);
  delete thinEdge.related_attestation.edges[0].changed_judgment_vs_predecessor;
  expectRelatedBlock("follow-up edge without predecessor-specific assertions", thinEdge, auditedFull);
  const thinLineage = structuredClone(auditedFull);
  thinLineage.cards[2].related_lineage = { relation_type: "distinct_follow_up", related_ids: ["2025-12-31_KR_01"] };
  expectRelatedBlock("follow-up lineage without published assertions", auditedManifest, thinLineage);
  const mixed = structuredClone(auditedManifest);
  mixed.related_attestation.edges.push({ ...auditedEdge("2026-01-02_KR_01", "2026-01-03_KR_01"), relation_type: "program_lineage" });
  const mixedFull = structuredClone(auditedFull);
  mixedFull.cards[2].related.push("2026-01-03_KR_01");
  mixedFull.cards[2].related_ids.push("2026-01-03_KR_01");
  mixedFull.cards[2].related_lineage.related_ids.push("2026-01-03_KR_01");
  expectRelatedBlock("mixed relation types on one card", mixed, mixedFull);
  const relabelBase = structuredClone(base);
  relabelBase.cards[1].related = ["2026-01-01_KR_01"];
  relabelBase.cards[1].related_lineage = { related_ids: ["2026-01-01_KR_01"] };
  const relabelFull = structuredClone(auditedFull);
  relabelFull.cards[1].related = ["2026-01-01_KR_01", "2026-01-02_KR_01"];
  relabelFull.cards[1].related_lineage.related_ids = ["2026-01-01_KR_01", "2026-01-02_KR_01"];
  let relabelBlocked = false;
  try { validate(auditedManifest, relabelBase, relabelFull); }
  catch (error) { relabelBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_RELATED"; }
  if (!relabelBlocked) throw new Error("self-test failed to reject relabelling existing edges through an audited update");

  const droppedBase = structuredClone(base);
  droppedBase.cards[1].related = ["2026-01-01_KR_01"];
  droppedBase.cards[1].related_lineage = { related_ids: ["2026-01-01_KR_01"] };
  let droppedBlocked = false;
  try { validate(auditedManifest, droppedBase, auditedFull); }
  catch (error) { droppedBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_RELATED"; }
  if (!droppedBlocked) throw new Error("self-test failed to reject audited update that drops an existing edge");

  const withFormalState = structuredClone(good);
  withFormalState.cards[2].state = "github_merge_ready";
  let provenanceBlocked = false;
  try { validate(manifest, base, withFormalState); }
  catch (error) { provenanceBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_FORMAL_PROVENANCE"; }
  if (!provenanceBlocked) throw new Error("self-test failed to reject governed publication state");

  const duplicate = structuredClone(good);
  duplicate.cards.push(structuredClone(duplicate.cards[2]));
  let duplicateBlocked = false;
  try { validate(manifest, base, duplicate); }
  catch (error) { duplicateBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_DUPLICATE_ID"; }
  if (!duplicateBlocked) throw new Error("self-test failed to reject duplicate card ids");

  const invalidDate = structuredClone(manifest);
  invalidDate.output_updated = "2026-02-30T12:00:00Z";
  let invalidDateBlocked = false;
  try { validate(invalidDate, base, good); }
  catch (error) { invalidDateBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_TIMESTAMP"; }
  if (!invalidDateBlocked) throw new Error("self-test failed to reject nonexistent calendar date");

  const dateBase = { cards: [{ id: "2026-09-07_CN_01", date: "2026-09-07", region: "CN", title: "D", urls: ["https://d.example"], related: [], date_role: { representative_event_date: "2026-09-07", representative_date: "2026-09-07", event_date: "2026-09-07", role: "report date" }, event_fingerprint: { event_date: "2026-09-07", actor: "A", action: "B" } }] };
  const staleDate = structuredClone(dateBase);
  staleDate.cards[0].id = "2026-09-06_CN_02";
  staleDate.cards[0].date = "2026-09-06";
  const dateManifest = { schema: "manual_direct_add_v2", formal_full_run_claimed: false, output_updated: "2026-09-09T03:30:00Z", operations: { add: [], update: [], id_migration: [{ old_id: "2026-09-07_CN_01", new_id: "2026-09-06_CN_02", reason: "representative date correction" }] } };
  let staleDateBlocked = false;
  try { validate(dateManifest, dateBase, staleDate); }
  catch (error) { staleDateBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE"; }
  if (!staleDateBlocked) throw new Error("self-test failed to reject date migration with stale date metadata");

  const syncedDate = structuredClone(staleDate);
  for (const key of DATE_ROLE_SYNC_KEYS) syncedDate.cards[0].date_role[key] = "2026-09-06";
  syncedDate.cards[0].event_fingerprint.event_date = "2026-09-06";
  const syncedManifest = structuredClone(dateManifest);
  syncedManifest.operations.id_migration[0].synchronized_fields = ["date_role", "event_fingerprint"];
  validate(syncedManifest, dateBase, syncedDate);

  const overbroadDate = structuredClone(syncedDate);
  overbroadDate.cards[0].event_fingerprint.actor = "Different actor";
  let overbroadDateBlocked = false;
  try { validate(syncedManifest, dateBase, overbroadDate); }
  catch (error) { overbroadDateBlocked = error instanceof ValidationError && error.code === "BLOCKED_MANUAL_DIRECT_ADD_MIGRATION_SCOPE"; }
  if (!overbroadDateBlocked) throw new Error("self-test failed to reject overbroad synchronized migration metadata");

  console.log("PASS: manual direct-add V4 hardening closes empty-operation, atomic representative-date migration, Related add/update, publication-state, duplicate-id, and timestamp bypasses");
}

const args = process.argv.slice(2);
const arg = (name) => { const index = args.indexOf(name); return index >= 0 ? args[index + 1] : null; };
try {
  if (args.includes("--self-test")) { selfTest(); process.exit(0); }
  const manifestPath = arg("--manifest");
  const basePath = arg("--base");
  const fullPath = arg("--full");
  if (!manifestPath || !basePath || !fullPath) fail("INVALID_ARGUMENT", "--manifest --base --full required");
  const result = validate(readJson(manifestPath, "manifest"), readJson(basePath, "base"), readJson(fullPath, "full"));
  console.log(JSON.stringify({ status: "PASS", ...result }, null, 2));
  console.log(`PASS: manual direct-add V4 hardening; add=${result.additions_checked}; update=${result.updates_checked}; migration=${result.migrations_checked}`);
} catch (error) {
  if (error instanceof ValidationError) { console.error(`FAIL [${error.code}]: ${error.message}`); process.exit(1); }
  throw error;
}
