"""Check factories for assayer.verify().

Each factory returns a Check object: a callable with a `.name` attribute.
All checks are pure (no I/O) except `dedup`, which talks to a store.
"""

import ast
import json
import re

# TUNABLE
NONEMPTY_MIN_CHARS = 20
# TUNABLE
MAX_LEN_MAX_CHARS = 2000
# TUNABLE
PRINTABLE_RATIO = 0.90
# TUNABLE
REPEAT_NGRAM_RATIO = 0.50
# TUNABLE
REPEAT_NGRAM_MIN_WORDS = 6

# TUNABLE
BOILERPLATE_PREFIXES = [
    "as an ai",
    "i cannot",
    "i can't",
    "i'm sorry",
    "i am sorry",
    "here is",
    "here are",
    "sure,",
    "certainly",
]

# TUNABLE
BOILERPLATE_SUBSTRINGS = [
    "as an ai language model",
]

# TUNABLE
PROMPT_ECHO_SUBSTRINGS = [
    "atomic insight",
    "declarative statement",
    "return json",
]

# TUNABLE
PLACEHOLDER_SUBSTRINGS = [
    "[todo",
    "todo:",
    "{{",
    "}}",
    "lorem ipsum",
    "[insert",
    "[placeholder",
    "[]",
    "[...]",
]

_XXX_WORD_RE = re.compile(r"\bxxx\b", re.IGNORECASE)


class Check:
    """A named, callable check. `fn(item) -> (ok, detail)`."""

    def __init__(self, name, fn):
        self.name = name
        self._fn = fn

    def __call__(self, item):
        return self._fn(item)


def schema(required_fields: dict):
    """Every key in required_fields must be present in item and isinstance
    of the mapped type. Detail names the first missing/mistyped field."""

    def fn(item):
        for field_name, expected_type in required_fields.items():
            if field_name not in item:
                return False, f"missing field: {field_name}"
            if not isinstance(item[field_name], expected_type):
                return False, (
                    f"wrong type for field: {field_name} "
                    f"(expected {expected_type.__name__}, "
                    f"got {type(item[field_name]).__name__})"
                )
        return True, "ok"

    return Check("schema", fn)


def json_field_required(field: str, required_fields: dict):
    """`item[field]` is a JSON-encoded string (the shape every produced
    artifact actually arrives in — Governator's assay bridge always wraps a
    produced artifact's bytes as {"content": "<raw text>"}, never forwards
    the artifact's own parsed fields at the top level; see
    internal/runtime/assay.go). Parse it and apply schema()'s same
    presence/type rules to its top-level keys, distinguishing "not valid
    JSON at all" (real corruption) from "valid JSON missing a required key"
    in the failure detail."""

    def fn(item):
        raw = item.get(field)
        if not isinstance(raw, str):
            return False, f"{field} is not a string"
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return False, f"{field} is not valid JSON: {exc}"
        if not isinstance(parsed, dict):
            return False, f"{field} does not decode to a JSON object"
        for key, expected_type in required_fields.items():
            if key not in parsed:
                return False, f"missing field: {key}"
            if not isinstance(parsed[key], expected_type):
                return False, (
                    f"wrong type for field: {key} "
                    f"(expected {expected_type.__name__}, "
                    f"got {type(parsed[key]).__name__})"
                )
        return True, "ok"

    return Check(f"json_field_required:{field}", fn)


def nonempty(field, min_chars=NONEMPTY_MIN_CHARS):
    def fn(item):
        value = item.get(field)
        if not isinstance(value, str):
            return False, f"{field} is not a string"
        if len(value.strip()) < min_chars:
            return False, f"{field} shorter than {min_chars} chars"
        return True, "ok"

    return Check(f"nonempty:{field}", fn)


def max_len(field, max_chars=MAX_LEN_MAX_CHARS):
    def fn(item):
        value = item.get(field)
        if not isinstance(value, str):
            return False, f"{field} is not a string"
        if len(value) > max_chars:
            return False, f"{field} longer than {max_chars} chars"
        return True, "ok"

    return Check(f"max_len:{field}", fn)


def no_boilerplate(field):
    def fn(item):
        value = item.get(field)
        if not isinstance(value, str):
            return False, f"{field} is not a string"

        stripped = value.strip()
        lowered = stripped.lower()

        for prefix in BOILERPLATE_PREFIXES:
            if lowered.startswith(prefix):
                return False, f"{field} starts with boilerplate prefix: {prefix!r}"

        for substring in BOILERPLATE_SUBSTRINGS:
            if substring in lowered:
                return False, f"{field} contains boilerplate: {substring!r}"

        if stripped.startswith("```"):
            return False, f"{field} is fenced code/JSON"

        for substring in PROMPT_ECHO_SUBSTRINGS:
            if substring in lowered:
                return False, f"{field} echoes prompt instructions: {substring!r}"

        return True, "ok"

    return Check(f"no_boilerplate:{field}", fn)


def no_placeholder(field):
    def fn(item):
        value = item.get(field)
        if not isinstance(value, str):
            return False, f"{field} is not a string"

        lowered = value.lower()

        for substring in PLACEHOLDER_SUBSTRINGS:
            if substring in lowered:
                return False, f"{field} contains placeholder artifact: {substring!r}"

        if _XXX_WORD_RE.search(value):
            return False, f"{field} contains placeholder word: 'xxx'"

        return True, "ok"

    return Check(f"no_placeholder:{field}", fn)


def language_sane(field):
    def fn(item):
        value = item.get(field)
        if not isinstance(value, str):
            return False, f"{field} is not a string"

        if len(value) == 0:
            return False, f"{field} is empty"

        printable_count = sum(1 for c in value if c.isprintable() or c in "\n\t")
        ratio = printable_count / len(value)
        if ratio < PRINTABLE_RATIO:
            return False, f"{field} printable ratio {ratio:.2f} below {PRINTABLE_RATIO}"

        words = value.split()
        if len(words) >= REPEAT_NGRAM_MIN_WORDS:
            trigrams = [
                tuple(words[i : i + 3]) for i in range(len(words) - 2)
            ]
            if trigrams:
                counts = {}
                for tg in trigrams:
                    counts[tg] = counts.get(tg, 0) + 1
                top_count = max(counts.values())
                top_ratio = top_count / len(trigrams)
                if top_ratio > REPEAT_NGRAM_RATIO:
                    return False, (
                        f"{field} looks like degenerate repetition "
                        f"(top 3-gram ratio {top_ratio:.2f})"
                    )

        return True, "ok"

    return Check(f"language_sane:{field}", fn)


# TUNABLE: file extensions each declared `language` value is expected to
# produce. A language not listed here is not a gap in *this* check — it
# just means file_path_consistency has nothing to verify the extension
# against, so it passes deterministically rather than guessing.
LANGUAGE_EXTENSIONS = {
    "python": (".py",),
    "javascript": (".js", ".mjs", ".cjs"),
    "typescript": (".ts", ".tsx"),
    "go": (".go",),
    "markdown": (".md",),
    "json": (".json",),
    "yaml": (".yml", ".yaml"),
    "shell": (".sh", ".bash"),
}


def language_allowlist(field="language", allowed_languages=(), on_unknown="fail"):
    """Sol audit finding #16 ("fabricated languages"): file_path_consistency
    and domain_validator both pass deterministically for a language they
    have nothing registered for, which lets a made-up value like "madeup"
    sail through untouched. This check is the one that actually says a
    declared language must be a real, recognized value -- `on_unknown`
    controls whether an unrecognized value fails (a strict/blocking
    profile) or merely passes with a note (a permissive profile that
    hasn't enumerated every real language yet)."""
    allowed = {lang.lower() for lang in allowed_languages}

    def fn(item):
        value = item.get(field)
        if not isinstance(value, str) or not value:
            return False, f"{field} missing or not a string"
        if value.lower() not in allowed:
            if on_unknown == "fail":
                return False, f"{field} {value!r} is not a recognized/allowed language"
            return True, f"{field} {value!r} not in allowlist (on_unknown={on_unknown!r})"
        return True, "ok"

    return Check(f"language_allowlist:{field}", fn)


# TUNABLE: media types each declared `language` value is expected to carry
# on the artifact envelope. Same deterministic-pass-when-unregistered shape
# as LANGUAGE_EXTENSIONS -- a language with nothing registered here is not
# this check's gap, language_allowlist's job is to reject it outright.
LANGUAGE_MEDIA_TYPES = {
    "python": ("text/x-python", "application/x-python"),
    "javascript": ("text/javascript", "application/javascript"),
    "typescript": ("text/typescript", "application/typescript"),
    "go": ("text/x-go",),
    "markdown": ("text/markdown",),
    "json": ("application/json",),
    "yaml": ("text/yaml", "application/x-yaml", "application/yaml"),
    "shell": ("text/x-sh", "application/x-sh"),
}


def media_type_consistency(field="language", media_field="artifact_media_type"):
    """The envelope's declared `media_field` (e.g. "artifact_media_type")
    must be consistent with `field` (e.g. "language"), for any language this
    module has a known media-type set for. A missing/blank media type is
    not a gap this check reports on -- it just means there is nothing to
    verify consistency against."""

    def fn(item):
        language = item.get(field)
        if not isinstance(language, str) or not language:
            return False, f"{field} missing or not a string"

        media_type = item.get(media_field)
        if not isinstance(media_type, str) or not media_type:
            return True, f"no {media_field} declared, nothing to check consistency against"

        allowed = LANGUAGE_MEDIA_TYPES.get(language.lower())
        if allowed is None:
            return True, f"no known media types registered for language {language!r}"

        if media_type.lower() not in allowed:
            return False, (
                f"{media_field} {media_type!r} does not match declared "
                f"{field} {language!r} (expected one of {allowed})"
            )
        return True, "ok"

    return Check("media_type_consistency", fn)


def file_path_consistency(field="language", name_field="artifact_name"):
    """The artifact's declared `field` (e.g. "language") must be consistent
    with the file extension on `name_field` (e.g. "artifact_name"), for any
    language this module has a known extension set for. Deterministic:
    same (language, artifact_name) pair always produces the same verdict,
    with no dependency on a store or any other runtime state."""

    def fn(item):
        language = item.get(field)
        if not isinstance(language, str) or not language:
            return False, f"{field} missing or not a string"

        artifact_name = item.get(name_field)
        if not isinstance(artifact_name, str) or not artifact_name:
            return False, f"{name_field} missing or not a string"

        exts = LANGUAGE_EXTENSIONS.get(language.lower())
        if exts is None:
            return True, f"no known extensions registered for language {language!r}"

        if not artifact_name.lower().endswith(exts):
            return False, (
                f"{name_field} {artifact_name!r} does not match declared "
                f"{field} {language!r} (expected one of {exts})"
            )
        return True, "ok"

    return Check("file_path_consistency", fn)


def _validate_python_source(item):
    source = item.get("content", "")
    if not isinstance(source, str):
        return False, "content is not a string"
    try:
        ast.parse(source)
    except SyntaxError as exc:
        return False, f"content is not syntactically valid python: {exc}"
    return True, "ok"


def _validate_json_source(item):
    source = item.get("content", "")
    if not isinstance(source, str):
        return False, "content is not a string"
    try:
        json.loads(source)
    except ValueError as exc:
        return False, f"content is not syntactically valid json: {exc}"
    return True, "ok"


# Registry of per-language domain validators: language (lowercased) ->
# fn(item) -> (ok, detail). Open for extension by callers/future profiles.
# Whether an unregistered language deterministically passes or fails is
# `domain_validator`'s `require_validator` flag's call, not this registry's --
# see Sol audit finding #12/#16: a permissive profile can still treat "no
# validator installed yet" as a pass, but the strict/blocking coding profile
# must not.
DOMAIN_VALIDATORS = {
    "python": _validate_python_source,
    "json": _validate_json_source,
}


def domain_validator(field="language", require_validator=False):
    """Dispatches to DOMAIN_VALIDATORS[item[field]] when a validator is
    registered for the declared language. When no validator is registered:
    `require_validator=False` (default) passes deterministically (nothing
    registered to check against yet is not the same as failing -- the
    permissive/telemetry case). `require_validator=True` fails instead --
    the strict/blocking case, where "no domain-specific validation exists
    for this declared language" must not be indistinguishable from "this
    content is fine"."""

    def fn(item):
        language = item.get(field)
        if not isinstance(language, str) or not language:
            return True, f"no {field} declared, no domain validator to run"

        validator = DOMAIN_VALIDATORS.get(language.lower())
        if validator is None:
            if require_validator:
                return False, (
                    f"no domain validator installed for {field} {language!r} "
                    f"(required by this profile)"
                )
            return True, f"no domain validator registered for {field} {language!r}"
        return validator(item)

    return Check("domain_validator", fn)


def jsonl_test_results(field="content"):
    """Zone31 test pass: `item[field]` is JSONL, one object per check with
    suite/check/status, status in PASS/WARN/FAIL. Fails on an empty file, an
    unparseable or malformed line, or any FAIL row; WARN rows pass (they are
    reported, not gating).
    shortcut: the "counts match" check is not done (the runner prints its
    totals to stderr, not into the file), add a trailer row if that is wanted."""

    def fn(item):
        raw = item.get(field)
        if not isinstance(raw, str):
            return False, f"{field} is not a string"
        rows = [l for l in raw.splitlines() if l.strip()]
        if not rows:
            return False, "no result rows"
        for n, line in enumerate(rows, 1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                return False, f"line {n} is not valid JSON: {exc}"
            if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ("suite", "check", "status")):
                return False, f"line {n} lacks suite/check/status strings"
            if row["status"] not in ("PASS", "WARN", "FAIL"):
                return False, f"line {n} has unknown status: {row['status']}"
            if row["status"] == "FAIL":
                return False, f"FAIL at line {n}: {row['suite']}/{row['check']}"
        return True, f"{len(rows)} rows, no FAIL"

    return Check("jsonl_test_results", fn)


def ironclad_evidence_completeness(field="content"):
    """ironclad-forge P1-T09: `item[field]` is the same JSON-encoded
    ironclad-run-summary-1 document `json_field_required` parses (Governator's
    bridge always wraps a produced artifact as {"content": "<raw text>"}).
    Its `evidence_completeness` block (CONTRACTS_AND_SCHEMAS.md §11) carries
    one entry per evidence class forge.assay.completeness checked; a class
    is incomplete only when its value is literally `False` — any other
    value (`True`, or a string like "deterministic_only" for rationed video)
    counts as satisfied. Failure detail names every incomplete class, not
    just "incomplete", so "telemetry removed" and "empty telemetry file"
    both read the same way a human debugging a quarantine needs them to.

    A summary with no `evidence_completeness` block at all passes
    deterministically -- Phase 0's summaries never had one (no scenarios ran
    yet to have evidence about), and this check must stay additive over that
    existing, already-closed G0 contract rather than retroactively failing
    it. `required_fields` is where a profile that wants the block mandatory
    says so; this check only ever judges a block that's actually present."""

    def fn(item):
        raw = item.get(field)
        if not isinstance(raw, str):
            return False, f"{field} is not a string"
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return False, f"{field} is not valid JSON: {exc}"
        if "evidence_completeness" not in parsed:
            return True, "no evidence_completeness declared, nothing to check"
        completeness = parsed["evidence_completeness"]
        if not isinstance(completeness, dict):
            return False, "evidence_completeness is not an object"
        missing = sorted(k for k, v in completeness.items() if v is False)
        if missing:
            return False, f"evidence incomplete: {missing}"
        return True, "ok"

    return Check("ironclad_evidence_completeness", fn)


def ironclad_replay_determinism(field="content"):
    """ironclad-forge P2-T09 negative case 1: `item[field]` is the same
    JSON-encoded ironclad-run-summary-1 document `json_field_required`/
    `ironclad_evidence_completeness` parse. Its optional `replay_determinism`
    block (forge.assay.replay.check_replay's own return dict, written by
    forge.evidence.summarize whenever any replay.icreplay exists under the
    run) must carry `verdict: "pass"` — any other verdict (currently only
    "fail") is a real, live-caught divergence between recorded runs of the
    same scenario/seed, and the detail names the diverging tick/actor/
    difference kind so a quarantine reads the same way check_replay's own
    stdout does.

    A summary with no `replay_determinism` block at all passes
    deterministically — every ironclad-run-v1 summary before P2-T07 (Phase 0,
    Phase 1) never had one, and this check must stay additive over those
    already-closed contracts rather than retroactively failing them."""

    def fn(item):
        raw = item.get(field)
        if not isinstance(raw, str):
            return False, f"{field} is not a string"
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return False, f"{field} is not valid JSON: {exc}"
        if "replay_determinism" not in parsed:
            return True, "no replay_determinism declared, nothing to check"
        result = parsed["replay_determinism"]
        if not isinstance(result, dict):
            return False, "replay_determinism is not an object"
        verdict = result.get("verdict")
        if verdict == "pass":
            return True, "ok"
        return False, (
            f"replay_determinism verdict={verdict!r} scenario={result.get('scenario')!r} "
            f"difference={result.get('difference')!r} tick={result.get('tick')!r} "
            f"actor={result.get('actor')!r}"
        )

    return Check("ironclad_replay_determinism", fn)


def ironclad_invariants(field="content"):
    """ironclad-forge P3-T12: `item[field]` is the same JSON-encoded
    ironclad-run-summary-1 document the other ironclad_* checks parse. Its
    optional `invariants` block (CONTRACTS_AND_SCHEMAS.md §11, populated by
    forge.evidence.summarize from the functional/temporal families) carries
    integer counts plus `failed_invariant_names`; the pass condition is every
    count 0 and the name list empty. Failure detail names every non-zero
    count and every failed check so a quarantine reads the way the forge-side
    assay's own stdout does.

    A summary with no `invariants` block — or the empty `{}` every Phase 0/1/2
    summary shipped — passes deterministically: this check must stay additive
    over those already-closed contracts rather than retroactively failing
    them."""

    def fn(item):
        raw = item.get(field)
        if not isinstance(raw, str):
            return False, f"{field} is not a string"
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return False, f"{field} is not valid JSON: {exc}"
        if not parsed.get("invariants"):
            return True, "no invariants declared, nothing to check"
        invariants = parsed["invariants"]
        if not isinstance(invariants, dict):
            return False, "invariants is not an object"
        bad = []
        for key, value in sorted(invariants.items()):
            if key == "failed_invariant_names":
                continue
            if not isinstance(value, int) or isinstance(value, bool) or value != 0:
                bad.append(f"{key}={value!r}")
        failed_names = invariants.get("failed_invariant_names", [])
        if not isinstance(failed_names, list):
            bad.append(f"failed_invariant_names={failed_names!r}")
        elif failed_names:
            bad.append(f"failed_invariant_names={sorted(map(str, failed_names))}")
        if bad:
            return False, f"invariants violated: {'; '.join(bad)}"
        return True, "ok"

    return Check("ironclad_invariants", fn)


def ironclad_scenario_coverage(field="content"):
    """ironclad-forge P3-T12: `item[field]` is the same JSON-encoded
    ironclad-run-summary-1 document the other ironclad_* checks parse. Its
    optional `coverage` block (CONTRACTS_AND_SCHEMAS.md §11) carries required
    vs executed counts for scenarios and for both run classes; the pass
    condition is executed >= required for every declared pair. This is the
    check ASSAYER_GAME_PLAN.md §6 singles out: without it, an agent that runs
    3 of 11 scenarios and passes all 3 produces a clean-looking summary —
    coverage is checked before results are believed.

    A summary with no `coverage` block — or the empty `{}` every Phase 0/1/2
    summary shipped — passes deterministically, same additive shape as the
    other ironclad_* checks. A pair whose required field is present but whose
    executed field is absent reads as executed 0 (nothing ran)."""

    _PAIRS = (
        ("scenarios", "scenarios_required", "scenarios_executed"),
        ("deterministic runs", "deterministic_runs_required", "deterministic_runs_executed"),
        ("randomized runs", "randomized_runs_required", "randomized_runs_executed"),
    )

    def fn(item):
        raw = item.get(field)
        if not isinstance(raw, str):
            return False, f"{field} is not a string"
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return False, f"{field} is not valid JSON: {exc}"
        if not parsed.get("coverage"):
            return True, "no coverage declared, nothing to check"
        coverage = parsed["coverage"]
        if not isinstance(coverage, dict):
            return False, "coverage is not an object"
        shortfalls = []
        for label, required_key, executed_key in _PAIRS:
            required = coverage.get(required_key)
            if required is None:
                continue
            if not isinstance(required, int) or isinstance(required, bool):
                shortfalls.append(f"{label} required={required!r} is not an integer")
                continue
            executed = coverage.get(executed_key, 0)
            if not isinstance(executed, int) or isinstance(executed, bool) or executed < required:
                shortfalls.append(f"{label} executed {executed!r} < required {required!r}")
        if shortfalls:
            return False, f"coverage shortfall: {'; '.join(shortfalls)}"
        return True, "ok"

    return Check("ironclad_scenario_coverage", fn)


def ironclad_requirements_met(field="content"):
    """ironclad-forge P3-T12: `item[field]` is the same JSON-encoded
    ironclad-run-summary-1 document the other ironclad_* checks parse. Its
    optional `requirements` list (one entry per mechanic-contract requirement
    R1-R6, each with id/verified_by/result) passes only when every entry's
    result is exactly "pass"; failure detail names every unmet requirement id.

    A summary with no `requirements` list — or the empty `[]` every Phase
    0/1/2 summary shipped — passes deterministically, same additive shape as
    the other ironclad_* checks."""

    def fn(item):
        raw = item.get(field)
        if not isinstance(raw, str):
            return False, f"{field} is not a string"
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return False, f"{field} is not valid JSON: {exc}"
        if not parsed.get("requirements"):
            return True, "no requirements declared, nothing to check"
        requirements = parsed["requirements"]
        if not isinstance(requirements, list):
            return False, "requirements is not a list"
        unmet = []
        for entry in requirements:
            if not isinstance(entry, dict):
                unmet.append(repr(entry))
            elif entry.get("result") != "pass":
                unmet.append(str(entry.get("id", "<no id>")))
        if unmet:
            return False, f"requirements not met: {sorted(unmet)}"
        return True, "ok"

    return Check("ironclad_requirements_met", fn)


def ironclad_performance_budget(field="content"):
    """ironclad-forge P3-T14: `item[field]` is the same JSON-encoded
    ironclad-run-summary-1 document the other ironclad_* checks parse. Its
    optional `performance` block (CONTRACTS_AND_SCHEMAS.md §11, populated by
    forge.evidence.summarize from forge.assay.performance) carries the
    measured p95 frame time / peak memory / telemetry overhead against the
    declared budgets, the toolchain-match result, and the mode the comparison
    ran in. ASSAYER_GAME_PLAN.md §6's pass condition — "within_budget true
    and no budget field exceeded" — is the blocking-mode reading; the Q7 fork
    (PHASE_3_IMPLEMENTATION_PLAN.md P3-T14) adds the advisory half, so the
    check enforces in two layers:

    - `toolchain_match` must be true in EVERY mode — "a performance number
      measured on an unpinned toolchain is not comparable to the baseline it
      is being compared against" (ASSAYER_GAME_PLAN.md §3.4). A missing or
      false toolchain_match fails regardless of mode.
    - Budget breaches (within_budget false) fail only when `mode` is
      "blocking" (Q7 answered, real budgets). Under "advisory" (Q7 open,
      MATCHLAB_PLAN.md §11's provisional budgets) the same breach passes with
      the escalation recorded in the detail — measured, reported, escalated
      to human review, never blocking. A budget gate against a guessed number
      is ASSAYER_GAME_PLAN.md §3.5's coin flip wearing a lab coat.

    A block that declares neither recognized mode fails: the report must say
    which mode it ran in. A summary with no `performance` block at all passes
    deterministically — every summary before P3-T14 (Phases 0-2, and any run
    whose telemetry carries no ScenarioCompleted performance metrics) never
    had one, and this check must stay additive over those already-closed
    contracts rather than retroactively failing them."""

    def fn(item):
        raw = item.get(field)
        if not isinstance(raw, str):
            return False, f"{field} is not a string"
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return False, f"{field} is not valid JSON: {exc}"
        if not parsed.get("performance"):
            return True, "no performance declared, nothing to check"
        performance = parsed["performance"]
        if not isinstance(performance, dict):
            return False, "performance is not an object"
        mode = performance.get("mode")
        if mode not in ("advisory", "blocking"):
            return False, f"performance.mode {mode!r} is not 'advisory' or 'blocking'"
        if performance.get("toolchain_match") is not True:
            mismatches = performance.get("toolchain_mismatches") or ["toolchain_match is not true"]
            return False, f"toolchain mismatch: {'; '.join(map(str, mismatches))}"
        if performance.get("within_budget") is True:
            return True, "ok"
        breach = (
            f"within_budget is not true "
            f"(frame_time_p95_ms={performance.get('frame_time_p95_ms')!r} "
            f"budget_p95_ms={performance.get('budget_p95_ms')!r}, "
            f"peak_memory_mb={performance.get('peak_memory_mb')!r} "
            f"budget_memory_mb={performance.get('budget_memory_mb')!r}, "
            f"telemetry_overhead_percent={performance.get('telemetry_overhead_percent')!r} "
            f"budget {performance.get('telemetry_overhead_budget_percent')!r})"
        )
        if mode == "blocking":
            return False, breach
        return True, f"advisory escalation (mode=advisory, not blocking): {breach}"

    return Check("ironclad_performance_budget", fn)


def dedup(store, pipeline, hash_getter, failure_policy="advisory"):
    if failure_policy not in ("fail", "advisory", "skip"):
        raise ValueError("dedup failure_policy must be one of: fail, advisory, skip")

    def fn(item):
        h = hash_getter(item)
        try:
            seen = store.seen_pass(pipeline, h)
        except Exception as exc:
            if failure_policy == "fail":
                return False, f"dedup store unavailable: {exc}"
            if failure_policy == "skip":
                return True, "dedup skipped by profile policy"
            return True, f"dedup advisory: store unavailable: {exc}"

        if seen:
            return False, f"duplicate of previously passed item {h[:8]}"
        return True, "ok"

    return Check("dedup", fn)
