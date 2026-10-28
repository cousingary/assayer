"""Profile registry for assayer.evaluate() (Governator<->Assayer bridge,
Phase 3A — see /mnt/e/downloads/agents/governator_hardening_plan.md).

A profile is metadata + a list of check specs, not live Check objects: some
checks need runtime context (e.g. `dedup` needs a Store), so profiles stay
declarative and `build_checks()` resolves them into callables for a given
evaluation.
"""

import hashlib
import json

from assayer import checks as checks_mod

# TUNABLE: minimal required shape of a coding artifact's payload. `content`
# (the rendered/generated text) is the only field every coding artifact is
# guaranteed to carry; anything more specific (language, file path, ...)
# would over-constrain payload shapes assayer hasn't seen yet.
CODING_OUTPUT_REQUIRED_FIELDS = {"content": str}

# The request envelope's own identifying fields (set by the Governator
# caller, not the agent) — validated separately from the payload so a
# malformed/missing artifact_name or artifact_sha256 is distinguishable
# from bad artifact *content*.
CODING_OUTPUT_ENVELOPE_FIELDS = {"artifact_name": str, "artifact_sha256": str}

# v2's payload schema: adds `language` on top of v1's bare `content`. Sol
# audit weakness 1 ("coding-output-v1 is too weak") reproduced
# `{"content": "x"}` passing v1 outright; v2 requires an artifact-specific
# schema (a coding artifact must at minimum declare what language it is)
# so that declaration can also drive file_path_consistency/domain_validator
# below instead of leaving them unable to check anything.
CODING_OUTPUT_V2_REQUIRED_FIELDS = {"content": str, "language": str}

# ironclad-forge Phase 0 (P0-T08): the minimal shape of an
# ironclad-run-summary-1 *document* (CONTRACTS_AND_SCHEMAS.md §11) this
# schema-only v1 profile can check without any of the six ironclad_* check
# kinds that arrive in Phases 1-3 (ASSAYER_GAME_PLAN.md §9). run_id/contract_id
# identify the run; coverage/invariants only need to be present as blocks
# here — the Phase 0 smoke test ships them empty (no game content exists yet
# to fill them). Checked against the *parsed* `content` field via
# json_field_required, not against the request item directly — see that
# check's doc comment for why: Governator's bridge only ever forwards a
# produced artifact as {"content": "<raw text>"}, never its own parsed
# fields at the top level.
IRONCLAD_RUN_REQUIRED_FIELDS = {
    "run_id": str,
    "contract_id": str,
    "coverage": dict,
    "invariants": dict,
}

# Profile registry: name -> {version, checks, enforcement, on_fail,
# on_error}. `version` is the profile's own semver (Sol audit Assayer
# weakness 6 — bumped independently of the assayer package version: a
# profile's check list can change shape without the package's public API
# changing at all, and vice versa). `checks` is a list of {"kind": ...,
# "args": {...}} specs resolved by build_checks(). `enforcement` feeds
# assayer.verify_scored()'s 4-way verdict; `on_fail`/`on_error` are metadata
# for the caller (Governator) to act on — assayer itself does not
# quarantine anything in 3A (no store on this synchronous, offline path).
PROFILES = {
    "coding-output-v1": {
        "version": "1.0.0",
        # Sol redteam v4, P1-12: v1 predates any language declaration at
        # all, so it has no way to reject a fabricated/unvalidated language
        # the way v2 now does (language_allowlist / domain_validator with
        # require_validator=True below). Deprecated for blocking production
        # use: downgraded from "blocking" to "advisory" so it can no longer
        # gate a real release, only record telemetry. Callers that need a
        # blocking gate must move to coding-output-v2.
        "enforcement": "advisory",
        "deprecated": True,
        "deprecated_reason": "no language declaration/validation; use coding-output-v2 for blocking gates",
        "on_fail": "quarantine",
        "on_error": "quarantine",
        "checks": [
            # required_fields: the payload itself must look like a coding
            # artifact (minimally, non-missing/non-mistyped `content`).
            {"kind": "schema", "name": "required_fields", "args": {"required_fields": CODING_OUTPUT_REQUIRED_FIELDS}},
            {"kind": "no_placeholder", "args": {"field": "content"}},
            {"kind": "no_boilerplate", "args": {"field": "content"}},
            # artifact_schema: the request *envelope* is well-formed (the
            # artifact was correctly named/hashed before its content is
            # even evaluated). Reuses the same schema() factory as
            # required_fields, per the plan, with a distinct check name so
            # both results are visible in the verdict independently.
            {"kind": "schema", "name": "artifact_schema", "args": {"required_fields": CODING_OUTPUT_ENVELOPE_FIELDS}},
            # no_unexpected_duplication (checks.dedup) is intentionally left
            # out of the 3A check list: dedup() needs a live Store, and this
            # synchronous subprocess path is explicitly offline / no-network
            # (plan Phase 3A: "no network calls, no Supabase writes on this
            # synchronous merge-gating path"). Wiring a store into this path
            # is 3B/3C work, not 3A's.
        ],
    },
    "coding-output-v2": {
        # 2.2.0 (Sol redteam v4, P1-12 / report §9 attack 16): a fabricated
        # language (e.g. "madeup") used to pass outright -- file_path_consistency
        # and domain_validator both treat "nothing registered for this
        # language" as a deterministic pass. This is the strict/blocking
        # coding profile now: language_allowlist rejects any language this
        # module doesn't actually recognize, domain_validator's
        # require_validator=True rejects a *recognized* language that still
        # has no installed validator (currently: python, json), and
        # media_type_consistency cross-checks the envelope's declared media
        # type against the payload's declared language.
        "version": "2.2.0",
        "enforcement": "blocking",
        "on_fail": "quarantine",
        "on_error": "quarantine",
        # Duplicate-detection policy (Sol audit Assayer Phase J: "deterministic
        # duplicate policy"): dedup is intentionally excluded from this
        # profile's checks for the same offline-bridge reason as v1 (see
        # above) — the point being made explicit here is that a fixed,
        # declared check list that never includes dedup on this path is
        # itself the deterministic policy: every evaluation on this profile
        # runs the exact same checks every time, with no check whose
        # pass/fail meaning silently depends on whether a caller happened to
        # wire a store in. Real duplicate detection stays 3B/3C (async) work.
        "checks": [
            {"kind": "schema", "name": "required_fields", "args": {"required_fields": CODING_OUTPUT_V2_REQUIRED_FIELDS}},
            {"kind": "nonempty", "args": {"field": "content"}},
            {"kind": "language_sane", "args": {"field": "content"}},
            {"kind": "no_placeholder", "args": {"field": "content"}},
            {"kind": "no_boilerplate", "args": {"field": "content"}},
            {"kind": "schema", "name": "artifact_schema", "args": {"required_fields": CODING_OUTPUT_ENVELOPE_FIELDS}},
            # v2.1.0 (Sol audit finding #17): file_path_consistency now keys
            # off artifact_declared_path (the artifact's real workspace
            # path) instead of the default artifact_name, which is only ever
            # a logical handle (e.g. "code") and was never guaranteed to
            # carry a real file extension.
            {"kind": "file_path_consistency", "args": {"name_field": "artifact_declared_path"}},
            {
                "kind": "language_allowlist",
                "args": {
                    "allowed_languages": sorted(checks_mod.LANGUAGE_EXTENSIONS),
                    "on_unknown": "fail",
                },
            },
            {"kind": "media_type_consistency", "args": {}},
            {"kind": "domain_validator", "args": {"require_validator": True}},
        ],
    },
    "ironclad-run-v1": {
        # 1.4.0 (PHASE_3_IMPLEMENTATION_PLAN.md P3-T14): adds
        # ironclad_performance_budget — the sixth and last designed check
        # kind (ASSAYER_GAME_PLAN.md §5/§9), on top of 1.3.0's
        # invariants/coverage/requirements (P3-T12), 1.2.0's
        # replay_determinism (P2-T09 negative case 1), 1.1.0's
        # evidence_completeness (P1-T09), and 1.0.0's schema-only checks
        # (P0-T08). Q7 (target platform + budgets) is still unanswered, so
        # the check runs advisory: budget breaches are escalated, never
        # blocking — toolchain_match blocks regardless of mode. When Q7 is
        # answered the check's blocking half activates per its own docstring;
        # the profile shape does not change. Additive as every prior bump:
        # summaries with no performance block (every Phase 0/1/2 summary, and
        # any run without ScenarioCompleted performance metrics) pass
        # deterministically, so every already-closed contract's summaries
        # (G0, G1, G2) still evaluate exactly as before.
        "version": "1.4.0",
        "enforcement": "blocking",
        "on_fail": "quarantine",
        "on_error": "quarantine",
        "checks": [
            # content_present: item itself carries a "content" string at all
            # (catches Governator's os.ReadFile failing server-side, which
            # sends an empty payload with no "content" key whatsoever).
            # Reuses CODING_OUTPUT_REQUIRED_FIELDS as-is -- the shape is
            # identical, "content: str", regardless of what's inside it.
            {"kind": "schema", "name": "content_present", "args": {"required_fields": CODING_OUTPUT_REQUIRED_FIELDS}},
            # required_fields: content is the run summary's raw JSON text
            # (assay.go always wraps a produced artifact's bytes this way,
            # never forwards its own parsed fields) -- parse it and check
            # ironclad-run-summary-1's own required top-level fields.
            {
                "kind": "json_field_required",
                "name": "required_fields",
                "args": {"field": "content", "required_fields": IRONCLAD_RUN_REQUIRED_FIELDS},
            },
            # Envelope shape is identical to every other profile's — cli.py
            # stamps artifact_name/artifact_sha256 onto the item
            # unconditionally, so the coding-output constant applies as-is.
            {"kind": "schema", "name": "artifact_schema", "args": {"required_fields": CODING_OUTPUT_ENVELOPE_FIELDS}},
            # evidence_completeness: Phase 1's first real functional check —
            # every evidence class forge.assay.completeness/forge.evidence.summarize
            # populated must be non-empty. No-op (passes) when the block is
            # absent, so Phase 0 summaries are unaffected.
            {"kind": "ironclad_evidence_completeness", "args": {}},
            # replay_determinism: Phase 2's first real functional check —
            # forge.assay.replay.check_replay's own verdict on the recorded
            # runs must be "pass". No-op (passes) when the block is absent,
            # so Phase 0/Phase 1 summaries are unaffected.
            {"kind": "ironclad_replay_determinism", "args": {}},
            # invariants: every count in the summary's invariants block is 0
            # and failed_invariant_names is empty. No-op (passes) on the
            # empty {} block Phase 0/1/2 summaries shipped.
            {"kind": "ironclad_invariants", "args": {}},
            # scenario_coverage: executed >= required for scenarios and both
            # run classes — the check that fails a clean-looking summary from
            # an incomplete run (R-10). No-op (passes) on the empty {} block.
            {"kind": "ironclad_scenario_coverage", "args": {}},
            # requirements_met: every requirement entry carries result
            # "pass". No-op (passes) on the empty [] list Phase 0/1/2
            # summaries shipped.
            {"kind": "ironclad_requirements_met", "args": {}},
            # performance_budget: measured p95 frame time / peak memory /
            # telemetry overhead vs declared budgets, plus toolchain_match.
            # Advisory while Q7 is open (budget breaches escalate, never
            # block); toolchain_match blocks in every mode. No-op (passes)
            # when the block is absent, so every pre-P3-T14 summary is
            # unaffected.
            {"kind": "ironclad_performance_budget", "args": {}},
        ],
    },
    # Zone31 test pass (Option A, owner 2026-10-28): the red-team suite's JSONL
    # output must parse, be well-formed and carry no FAIL row.
    "test-results-v1": {
        "version": "1.0.0",
        "enforcement": "blocking",
        "on_fail": "quarantine",
        "on_error": "quarantine",
        "checks": [
            {"kind": "schema", "name": "required_fields", "args": {"required_fields": {"content": str}}},
            {"kind": "jsonl_test_results", "args": {}},
        ],
    },
}


def get_profile(name):
    """Return the profile dict for `name`, or None if unknown/blank."""
    if not name:
        return None
    return PROFILES.get(name)


def _json_safe(value):
    """Recursively convert `type` objects (e.g. required_fields' `str`,
    `int`) to their `.__name__` so a profile/config dict can go through
    json.dumps for hashing without a custom encoder."""
    if isinstance(value, type):
        return value.__name__
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def _build_check(spec):
    """Resolve one check spec into (live Check, resolved_config). The two
    are built together, from the same branch, so they can never drift apart
    — resolved_config always describes exactly the check that was built."""
    kind = spec["kind"]
    args = dict(spec.get("args", {}))
    name = spec.get("name")

    if kind == "schema":
        base = checks_mod.schema(args["required_fields"])
        resolved_args = {"required_fields": _json_safe(args["required_fields"])}
    elif kind == "json_field_required":
        base = checks_mod.json_field_required(args["field"], args["required_fields"])
        resolved_args = {"field": args["field"], "required_fields": _json_safe(args["required_fields"])}
    elif kind == "no_placeholder":
        base = checks_mod.no_placeholder(args["field"])
        resolved_args = {"field": args["field"]}
    elif kind == "no_boilerplate":
        base = checks_mod.no_boilerplate(args["field"])
        resolved_args = {"field": args["field"]}
    elif kind == "nonempty":
        min_chars = args.get("min_chars", checks_mod.NONEMPTY_MIN_CHARS)
        base = checks_mod.nonempty(args["field"], min_chars)
        resolved_args = {"field": args["field"], "min_chars": min_chars}
    elif kind == "max_len":
        max_chars = args.get("max_chars", checks_mod.MAX_LEN_MAX_CHARS)
        base = checks_mod.max_len(args["field"], max_chars)
        resolved_args = {"field": args["field"], "max_chars": max_chars}
    elif kind == "language_sane":
        base = checks_mod.language_sane(args["field"])
        resolved_args = {"field": args["field"]}
    elif kind == "file_path_consistency":
        field = args.get("field", "language")
        name_field = args.get("name_field", "artifact_name")
        base = checks_mod.file_path_consistency(field, name_field)
        resolved_args = {"field": field, "name_field": name_field}
    elif kind == "domain_validator":
        field = args.get("field", "language")
        require_validator = args.get("require_validator", False)
        base = checks_mod.domain_validator(field, require_validator=require_validator)
        resolved_args = {
            "field": field,
            "require_validator": require_validator,
            "registered_domains": sorted(checks_mod.DOMAIN_VALIDATORS),
        }
    elif kind == "language_allowlist":
        field = args.get("field", "language")
        on_unknown = args.get("on_unknown", "fail")
        allowed_languages = tuple(args["allowed_languages"])
        base = checks_mod.language_allowlist(field, allowed_languages, on_unknown=on_unknown)
        resolved_args = {
            "field": field,
            "on_unknown": on_unknown,
            "allowed_languages": sorted(allowed_languages),
        }
    elif kind == "media_type_consistency":
        field = args.get("field", "language")
        media_field = args.get("media_field", "artifact_media_type")
        base = checks_mod.media_type_consistency(field, media_field)
        resolved_args = {"field": field, "media_field": media_field}
    elif kind == "jsonl_test_results":
        field = args.get("field", "content")
        base = checks_mod.jsonl_test_results(field)
        resolved_args = {"field": field}
    elif kind == "ironclad_evidence_completeness":
        field = args.get("field", "content")
        base = checks_mod.ironclad_evidence_completeness(field)
        resolved_args = {"field": field}
    elif kind == "ironclad_replay_determinism":
        field = args.get("field", "content")
        base = checks_mod.ironclad_replay_determinism(field)
        resolved_args = {"field": field}
    elif kind == "ironclad_invariants":
        field = args.get("field", "content")
        base = checks_mod.ironclad_invariants(field)
        resolved_args = {"field": field}
    elif kind == "ironclad_scenario_coverage":
        field = args.get("field", "content")
        base = checks_mod.ironclad_scenario_coverage(field)
        resolved_args = {"field": field}
    elif kind == "ironclad_requirements_met":
        field = args.get("field", "content")
        base = checks_mod.ironclad_requirements_met(field)
        resolved_args = {"field": field}
    elif kind == "ironclad_performance_budget":
        field = args.get("field", "content")
        base = checks_mod.ironclad_performance_budget(field)
        resolved_args = {"field": field}
    else:
        raise ValueError(f"unknown check kind: {kind}")

    check_name = name or base.name
    # Rename: two schema() checks in the same profile would otherwise both
    # be named "schema" and collide in verify()'s results dict.
    check = checks_mod.Check(check_name, base) if name else base
    return check, {"name": check_name, "kind": kind, "args": resolved_args}


def build_checks(profile):
    """Resolve a profile's check specs into live Check objects."""
    return [check for check, _ in (_build_check(spec) for spec in profile["checks"])]


def resolved_check_configs(profile):
    """Resolve a profile's check specs into their fully-resolved configs
    (spec args merged with whatever module-level default each check
    factory filled in, e.g. checks.NONEMPTY_MIN_CHARS). Used for
    validator_config_hash — kept separate from profile_definition_hash (the
    raw declared spec) so a change to a checks.py TUNABLE default is visible
    in the hash even when profiles.py itself is untouched."""
    return [config for _, config in (_build_check(spec) for spec in profile["checks"])]


def profile_definition_hash(profile_name, profile):
    """sha256 of the canonical JSON of a profile's own declared shape (name,
    enforcement, on_fail/on_error, raw check specs) — proves *which profile
    definition* produced a verdict, independent of the outcome itself and
    independent of the resolved runtime config (see resolved_check_configs)."""
    serializable = {
        "name": profile_name,
        "version": profile.get("version", ""),
        "enforcement": profile["enforcement"],
        "on_fail": profile["on_fail"],
        "on_error": profile["on_error"],
        "checks": [
            {"kind": spec["kind"], "name": spec.get("name"), "args": _json_safe(spec.get("args", {}))}
            for spec in profile["checks"]
        ],
    }
    canonical = json.dumps(serializable, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
