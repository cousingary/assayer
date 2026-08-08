import json
import unittest

from assayer import checks
from tests.fake_store import FakeStore


class SchemaCheckTests(unittest.TestCase):
    def test_pass_when_all_fields_present_and_typed(self):
        check = checks.schema({"title": str, "count": int})
        ok, detail = check({"title": "hello", "count": 3})
        self.assertTrue(ok)

    def test_fail_when_field_missing(self):
        check = checks.schema({"title": str, "count": int})
        ok, detail = check({"title": "hello"})
        self.assertFalse(ok)
        self.assertIn("count", detail)

    def test_fail_when_field_mistyped(self):
        check = checks.schema({"title": str, "count": int})
        ok, detail = check({"title": "hello", "count": "three"})
        self.assertFalse(ok)
        self.assertIn("count", detail)

    def test_name(self):
        check = checks.schema({"title": str})
        self.assertEqual(check.name, "schema")


class NonemptyCheckTests(unittest.TestCase):
    def test_pass(self):
        check = checks.nonempty("body", min_chars=5)
        ok, _ = check({"body": "hello world"})
        self.assertTrue(ok)

    def test_fail_too_short(self):
        check = checks.nonempty("body", min_chars=20)
        ok, _ = check({"body": "short"})
        self.assertFalse(ok)

    def test_fail_not_a_string(self):
        check = checks.nonempty("body")
        ok, _ = check({"body": 123})
        self.assertFalse(ok)

    def test_name(self):
        check = checks.nonempty("body")
        self.assertEqual(check.name, "nonempty:body")


class MaxLenCheckTests(unittest.TestCase):
    def test_pass(self):
        check = checks.max_len("body", max_chars=10)
        ok, _ = check({"body": "short"})
        self.assertTrue(ok)

    def test_fail_too_long(self):
        check = checks.max_len("body", max_chars=5)
        ok, _ = check({"body": "way too long"})
        self.assertFalse(ok)

    def test_name(self):
        check = checks.max_len("body")
        self.assertEqual(check.name, "max_len:body")


class NoBoilerplateCheckTests(unittest.TestCase):
    def test_pass_on_normal_text(self):
        check = checks.no_boilerplate("body")
        ok, _ = check({"body": "The market moved sideways today on low volume."})
        self.assertTrue(ok)

    def test_fail_on_prefix_as_an_ai(self):
        check = checks.no_boilerplate("body")
        ok, _ = check({"body": "As an AI, I don't have opinions."})
        self.assertFalse(ok)

    def test_fail_on_prefix_case_insensitive(self):
        check = checks.no_boilerplate("body")
        ok, _ = check({"body": "SURE, here's your answer."})
        self.assertFalse(ok)

    def test_fail_on_i_cannot(self):
        check = checks.no_boilerplate("body")
        ok, _ = check({"body": "I cannot help with that request."})
        self.assertFalse(ok)

    def test_fail_on_here_is(self):
        check = checks.no_boilerplate("body")
        ok, _ = check({"body": "Here is the summary you asked for."})
        self.assertFalse(ok)

    def test_fail_on_substring_as_an_ai_language_model(self):
        check = checks.no_boilerplate("body")
        ok, _ = check({"body": "Well, as an ai language model I must clarify."})
        self.assertFalse(ok)

    def test_fail_on_fenced_json(self):
        check = checks.no_boilerplate("body")
        ok, _ = check({"body": "```json\n{\"a\": 1}\n```"})
        self.assertFalse(ok)

    def test_fail_on_prompt_echo_atomic_insight(self):
        check = checks.no_boilerplate("body")
        ok, _ = check({"body": "Return one atomic insight per line."})
        self.assertFalse(ok)

    def test_fail_on_prompt_echo_return_json(self):
        check = checks.no_boilerplate("body")
        ok, _ = check({"body": "Please return json with the fields."})
        self.assertFalse(ok)

    def test_name(self):
        check = checks.no_boilerplate("body")
        self.assertEqual(check.name, "no_boilerplate:body")


class NoPlaceholderCheckTests(unittest.TestCase):
    def test_pass_on_normal_text(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "This is a complete sentence with no gaps."})
        self.assertTrue(ok)

    def test_fail_on_todo_bracket(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "Summary: [TODO fill this in]"})
        self.assertFalse(ok)

    def test_fail_on_todo_colon(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "TODO: write the rest"})
        self.assertFalse(ok)

    def test_fail_on_double_curly(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "Hello {{name}}, welcome"})
        self.assertFalse(ok)

    def test_fail_on_lorem_ipsum(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "Lorem ipsum dolor sit amet"})
        self.assertFalse(ok)

    def test_fail_on_insert(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "[insert client name here]"})
        self.assertFalse(ok)

    def test_fail_on_placeholder_bracket(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "[placeholder text]"})
        self.assertFalse(ok)

    def test_fail_on_xxx_standalone_word(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "Call me at 555-xxx-1234"})
        self.assertFalse(ok)

    def test_pass_when_xxx_only_embedded_in_larger_word(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "The word affixxxes is unusual but is not a placeholder."})
        self.assertTrue(ok)

    def test_fail_on_empty_brackets(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "Result: []"})
        self.assertFalse(ok)

    def test_fail_on_ellipsis_brackets(self):
        check = checks.no_placeholder("body")
        ok, _ = check({"body": "Result: [...]"})
        self.assertFalse(ok)

    def test_name(self):
        check = checks.no_placeholder("body")
        self.assertEqual(check.name, "no_placeholder:body")


class LanguageSaneCheckTests(unittest.TestCase):
    def test_pass_on_normal_prose(self):
        check = checks.language_sane("body")
        ok, _ = check(
            {"body": "The quick brown fox jumps over the lazy dog near the river bank."}
        )
        self.assertTrue(ok)

    def test_fail_on_low_printable_ratio(self):
        check = checks.language_sane("body")
        garbage = "\x01\x02\x03\x04\x05" * 10 + "ok"
        ok, _ = check({"body": garbage})
        self.assertFalse(ok)

    def test_fail_on_degenerate_repetition(self):
        check = checks.language_sane("body")
        text = " ".join(["blah"] * 10)
        ok, detail = check({"body": text})
        self.assertFalse(ok)
        self.assertIn("repetition", detail)

    def test_pass_on_short_text_below_ngram_threshold(self):
        check = checks.language_sane("body")
        ok, _ = check({"body": "hi there"})
        self.assertTrue(ok)

    def test_fail_on_empty_string(self):
        check = checks.language_sane("body")
        ok, _ = check({"body": ""})
        self.assertFalse(ok)

    def test_name(self):
        check = checks.language_sane("body")
        self.assertEqual(check.name, "language_sane:body")


class FilePathConsistencyCheckTests(unittest.TestCase):
    def test_pass_when_extension_matches_language(self):
        check = checks.file_path_consistency()
        ok, _ = check({"language": "python", "artifact_name": "output.py"})
        self.assertTrue(ok)

    def test_pass_case_insensitive(self):
        check = checks.file_path_consistency()
        ok, _ = check({"language": "Python", "artifact_name": "OUTPUT.PY"})
        self.assertTrue(ok)

    def test_fail_when_extension_mismatches_language(self):
        check = checks.file_path_consistency()
        ok, detail = check({"language": "python", "artifact_name": "output.js"})
        self.assertFalse(ok)
        self.assertIn("python", detail)

    def test_pass_when_language_unregistered_deterministic(self):
        check = checks.file_path_consistency()
        ok, detail = check({"language": "cobol", "artifact_name": "output.cbl"})
        self.assertTrue(ok)
        self.assertIn("no known extensions", detail)

    def test_fail_when_language_missing(self):
        check = checks.file_path_consistency()
        ok, _ = check({"artifact_name": "output.py"})
        self.assertFalse(ok)

    def test_fail_when_artifact_name_missing(self):
        check = checks.file_path_consistency()
        ok, _ = check({"language": "python"})
        self.assertFalse(ok)

    def test_name(self):
        check = checks.file_path_consistency()
        self.assertEqual(check.name, "file_path_consistency")


class DomainValidatorCheckTests(unittest.TestCase):
    def test_pass_on_valid_python(self):
        check = checks.domain_validator()
        ok, _ = check({"language": "python", "content": "def f():\n    return 1\n"})
        self.assertTrue(ok)

    def test_fail_on_invalid_python_syntax(self):
        check = checks.domain_validator()
        ok, detail = check({"language": "python", "content": "def f(:\n    return 1\n"})
        self.assertFalse(ok)
        self.assertIn("syntactically valid python", detail)

    def test_pass_when_language_unregistered_deterministic(self):
        check = checks.domain_validator()
        ok, detail = check({"language": "cobol", "content": "anything"})
        self.assertTrue(ok)
        self.assertIn("no domain validator registered", detail)

    def test_pass_when_language_missing(self):
        check = checks.domain_validator()
        ok, detail = check({"content": "anything"})
        self.assertTrue(ok)
        self.assertIn("no language declared", detail)

    def test_pass_on_valid_json(self):
        check = checks.domain_validator()
        ok, _ = check({"language": "json", "content": '{"a": 1}'})
        self.assertTrue(ok)

    def test_fail_on_invalid_json(self):
        check = checks.domain_validator()
        ok, detail = check({"language": "json", "content": "{not json"})
        self.assertFalse(ok)
        self.assertIn("valid json", detail)

    def test_name(self):
        check = checks.domain_validator()
        self.assertEqual(check.name, "domain_validator")


class DomainValidatorRequireValidatorTests(unittest.TestCase):
    """Sol redteam v4, P1-12: the strict/blocking coding profile must fail
    a recognized language with no installed validator, not pass it."""

    def test_fail_when_language_unregistered_and_required(self):
        check = checks.domain_validator(require_validator=True)
        ok, detail = check({"language": "markdown", "content": "anything"})
        self.assertFalse(ok)
        self.assertIn("no domain validator installed", detail)

    def test_still_dispatches_to_registered_validator(self):
        check = checks.domain_validator(require_validator=True)
        ok, _ = check({"language": "python", "content": "def f():\n    return 1\n"})
        self.assertTrue(ok)

    def test_still_passes_when_language_missing(self):
        # require_validator only applies once a language IS declared --
        # a missing declaration is required_fields'/language_allowlist's
        # concern, not this check's.
        check = checks.domain_validator(require_validator=True)
        ok, _ = check({"content": "anything"})
        self.assertTrue(ok)


class LanguageAllowlistCheckTests(unittest.TestCase):
    def test_pass_for_allowed_language(self):
        check = checks.language_allowlist(allowed_languages=["python", "markdown"])
        ok, _ = check({"language": "python"})
        self.assertTrue(ok)

    def test_pass_case_insensitive(self):
        check = checks.language_allowlist(allowed_languages=["python"])
        ok, _ = check({"language": "Python"})
        self.assertTrue(ok)

    def test_fail_for_fabricated_language_sol_attack_16(self):
        check = checks.language_allowlist(allowed_languages=["python", "markdown"])
        ok, detail = check({"language": "madeup"})
        self.assertFalse(ok)
        self.assertIn("madeup", detail)

    def test_on_unknown_pass_mode(self):
        check = checks.language_allowlist(allowed_languages=["python"], on_unknown="pass")
        ok, detail = check({"language": "madeup"})
        self.assertTrue(ok)
        self.assertIn("not in allowlist", detail)

    def test_fail_when_language_missing(self):
        check = checks.language_allowlist(allowed_languages=["python"])
        ok, _ = check({})
        self.assertFalse(ok)

    def test_name(self):
        check = checks.language_allowlist()
        self.assertEqual(check.name, "language_allowlist:language")


class MediaTypeConsistencyCheckTests(unittest.TestCase):
    def test_pass_when_media_type_matches_language(self):
        check = checks.media_type_consistency()
        ok, _ = check({"language": "python", "artifact_media_type": "text/x-python"})
        self.assertTrue(ok)

    def test_pass_when_media_type_absent(self):
        check = checks.media_type_consistency()
        ok, detail = check({"language": "python"})
        self.assertTrue(ok)
        self.assertIn("nothing to check", detail)

    def test_pass_when_media_type_blank(self):
        check = checks.media_type_consistency()
        ok, _ = check({"language": "python", "artifact_media_type": ""})
        self.assertTrue(ok)

    def test_fail_when_media_type_mismatches_language(self):
        check = checks.media_type_consistency()
        ok, detail = check({"language": "python", "artifact_media_type": "application/json"})
        self.assertFalse(ok)
        self.assertIn("python", detail)

    def test_pass_when_language_unregistered_deterministic(self):
        check = checks.media_type_consistency()
        ok, detail = check({"language": "cobol", "artifact_media_type": "text/x-cobol"})
        self.assertTrue(ok)
        self.assertIn("no known media types", detail)

    def test_fail_when_language_missing(self):
        check = checks.media_type_consistency()
        ok, _ = check({"artifact_media_type": "text/x-python"})
        self.assertFalse(ok)

    def test_name(self):
        check = checks.media_type_consistency()
        self.assertEqual(check.name, "media_type_consistency")


class IroncladEvidenceCompletenessCheckTests(unittest.TestCase):
    def _item(self, summary):
        return {"content": json.dumps(summary)}

    def test_pass_when_no_evidence_completeness_block(self):
        # Phase 0 shape: no scenarios ran, no block at all -- must not
        # retroactively fail the already-closed G0 summaries.
        check = checks.ironclad_evidence_completeness()
        ok, detail = check(self._item({"run_id": "R1", "contract_id": "phase0-smoke"}))
        self.assertTrue(ok)
        self.assertIn("nothing to check", detail)

    def test_pass_when_all_classes_complete(self):
        check = checks.ironclad_evidence_completeness()
        ok, _ = check(self._item({"evidence_completeness": {"telemetry": True, "screenshots": True}}))
        self.assertTrue(ok)

    def test_fail_names_missing_class(self):
        check = checks.ironclad_evidence_completeness()
        ok, detail = check(
            self._item({"evidence_completeness": {"telemetry": False, "screenshots": True}})
        )
        self.assertFalse(ok)
        self.assertIn("telemetry", detail)
        self.assertNotIn("screenshots", detail)

    def test_non_bool_true_like_value_passes(self):
        # e.g. video: "deterministic_only" -- only a literal False fails.
        check = checks.ironclad_evidence_completeness()
        ok, _ = check(self._item({"evidence_completeness": {"video": "deterministic_only"}}))
        self.assertTrue(ok)

    def test_fail_when_block_not_an_object(self):
        check = checks.ironclad_evidence_completeness()
        ok, detail = check(self._item({"evidence_completeness": "nope"}))
        self.assertFalse(ok)
        self.assertIn("not an object", detail)

    def test_fail_when_content_not_valid_json(self):
        check = checks.ironclad_evidence_completeness()
        ok, detail = check({"content": "{not valid"})
        self.assertFalse(ok)
        self.assertIn("not valid JSON", detail)

    def test_name(self):
        check = checks.ironclad_evidence_completeness()
        self.assertEqual(check.name, "ironclad_evidence_completeness")


class IroncladReplayDeterminismCheckTests(unittest.TestCase):
    def _item(self, summary):
        return {"content": json.dumps(summary)}

    def test_pass_when_no_replay_determinism_block(self):
        # Phase 0/Phase 1 shape: no replay files existed yet -- must not
        # retroactively fail already-closed G0/G1 summaries.
        check = checks.ironclad_replay_determinism()
        ok, detail = check(self._item({"run_id": "R1", "contract_id": "phase1-demo"}))
        self.assertTrue(ok)
        self.assertIn("nothing to check", detail)

    def test_pass_when_verdict_is_pass(self):
        check = checks.ironclad_replay_determinism()
        ok, _ = check(self._item({"replay_determinism": {"verdict": "pass", "runs": 20}}))
        self.assertTrue(ok)

    def test_fail_names_diverging_tick_and_actor(self):
        check = checks.ironclad_replay_determinism()
        ok, detail = check(self._item({
            "replay_determinism": {
                "verdict": "fail", "scenario": "phase2_walk_straight",
                "difference": "command_sequence", "tick": 6, "actor": "A",
            },
        }))
        self.assertFalse(ok)
        self.assertIn("tick=6", detail)
        self.assertIn("actor='A'", detail)
        self.assertIn("command_sequence", detail)

    def test_fail_when_block_not_an_object(self):
        check = checks.ironclad_replay_determinism()
        ok, detail = check(self._item({"replay_determinism": "nope"}))
        self.assertFalse(ok)
        self.assertIn("not an object", detail)

    def test_fail_when_content_not_valid_json(self):
        check = checks.ironclad_replay_determinism()
        ok, detail = check({"content": "{not valid"})
        self.assertFalse(ok)
        self.assertIn("not valid JSON", detail)

    def test_name(self):
        check = checks.ironclad_replay_determinism()
        self.assertEqual(check.name, "ironclad_replay_determinism")


class IroncladInvariantsCheckTests(unittest.TestCase):
    def _item(self, summary):
        return {"content": json.dumps(summary)}

    def test_pass_when_no_invariants_block(self):
        # Phase 0 shape: no game content, no block at all -- must not
        # retroactively fail the already-closed G0 summaries.
        check = checks.ironclad_invariants()
        ok, detail = check(self._item({"run_id": "R1", "contract_id": "phase0-smoke"}))
        self.assertTrue(ok)
        self.assertIn("nothing to check", detail)

    def test_pass_when_block_is_the_phase0_empty_dict(self):
        # Every Phase 0/1/2 summary shipped "invariants": {} -- the additive
        # shape must treat that exactly like an absent block.
        check = checks.ironclad_invariants()
        ok, _ = check(self._item({"invariants": {}}))
        self.assertTrue(ok)

    def test_pass_when_all_counts_zero_and_no_failed_names(self):
        check = checks.ironclad_invariants()
        ok, _ = check(self._item({"invariants": {
            "forbidden_state_transitions": 0, "duplicate_impacts": 0,
            "out_of_bounds": 0, "deadlocks": 0, "failed_invariant_names": [],
        }}))
        self.assertTrue(ok)

    def test_fail_names_nonzero_count(self):
        check = checks.ironclad_invariants()
        ok, detail = check(self._item({"invariants": {"duplicate_impacts": 2, "deadlocks": 0}}))
        self.assertFalse(ok)
        self.assertIn("duplicate_impacts=2", detail)
        self.assertNotIn("deadlocks", detail)

    def test_fail_names_failed_invariant_names(self):
        check = checks.ironclad_invariants()
        ok, detail = check(self._item({"invariants": {"failed_invariant_names": ["impact_cardinality", "grounded_cardinality"]}}))
        self.assertFalse(ok)
        self.assertIn("impact_cardinality", detail)
        self.assertIn("grounded_cardinality", detail)

    def test_fail_when_count_is_not_an_integer(self):
        # A corrupted summary cannot read as "zero".
        check = checks.ironclad_invariants()
        ok, detail = check(self._item({"invariants": {"duplicate_impacts": "0"}}))
        self.assertFalse(ok)
        self.assertIn("duplicate_impacts", detail)

    def test_fail_when_block_not_an_object(self):
        check = checks.ironclad_invariants()
        ok, detail = check(self._item({"invariants": "nope"}))
        self.assertFalse(ok)
        self.assertIn("not an object", detail)

    def test_fail_when_content_not_valid_json(self):
        check = checks.ironclad_invariants()
        ok, detail = check({"content": "{not valid"})
        self.assertFalse(ok)
        self.assertIn("not valid JSON", detail)

    def test_name(self):
        check = checks.ironclad_invariants()
        self.assertEqual(check.name, "ironclad_invariants")


class IroncladScenarioCoverageCheckTests(unittest.TestCase):
    def _item(self, summary):
        return {"content": json.dumps(summary)}

    def _full(self, **overrides):
        coverage = {
            "scenarios_required": 11, "scenarios_executed": 11,
            "deterministic_runs_required": 220, "deterministic_runs_executed": 220,
            "randomized_runs_required": 200, "randomized_runs_executed": 200,
        }
        coverage.update(overrides)
        return {"coverage": coverage}

    def test_pass_when_no_coverage_block(self):
        # Phase 0 shape -- must not retroactively fail closed G0 summaries.
        check = checks.ironclad_scenario_coverage()
        ok, detail = check(self._item({"run_id": "R1", "contract_id": "phase0-smoke"}))
        self.assertTrue(ok)
        self.assertIn("nothing to check", detail)

    def test_pass_when_block_is_the_phase0_empty_dict(self):
        check = checks.ironclad_scenario_coverage()
        ok, _ = check(self._item({"coverage": {}}))
        self.assertTrue(ok)

    def test_pass_when_executed_equals_required(self):
        check = checks.ironclad_scenario_coverage()
        ok, _ = check(self._item(self._full()))
        self.assertTrue(ok)

    def test_pass_when_executed_exceeds_required(self):
        # Playback runs push deterministic executed past required (G2's
        # 126-vs-120 shape); coverage is a floor, not an equality.
        check = checks.ironclad_scenario_coverage()
        ok, _ = check(self._item(self._full(deterministic_runs_executed=231)))
        self.assertTrue(ok)

    def test_fail_names_scenario_shortfall(self):
        # G3 negative case 4: the contract requires eleven scenarios, five ran.
        check = checks.ironclad_scenario_coverage()
        ok, detail = check(self._item(self._full(scenarios_executed=5)))
        self.assertFalse(ok)
        self.assertIn("scenarios executed 5 < required 11", detail)

    def test_fail_names_randomized_shortfall(self):
        check = checks.ironclad_scenario_coverage()
        ok, detail = check(self._item(self._full(randomized_runs_executed=0)))
        self.assertFalse(ok)
        self.assertIn("randomized runs executed 0 < required 200", detail)

    def test_fail_when_executed_field_absent(self):
        # A required count with no executed count reads as nothing ran.
        check = checks.ironclad_scenario_coverage()
        summary = self._full()
        del summary["coverage"]["deterministic_runs_executed"]
        ok, detail = check(self._item(summary))
        self.assertFalse(ok)
        self.assertIn("deterministic runs executed 0 < required 220", detail)

    def test_fail_when_required_not_an_integer(self):
        check = checks.ironclad_scenario_coverage()
        ok, detail = check(self._item(self._full(scenarios_required="11")))
        self.assertFalse(ok)
        self.assertIn("not an integer", detail)

    def test_fail_when_block_not_an_object(self):
        check = checks.ironclad_scenario_coverage()
        ok, detail = check(self._item({"coverage": "nope"}))
        self.assertFalse(ok)
        self.assertIn("not an object", detail)

    def test_fail_when_content_not_valid_json(self):
        check = checks.ironclad_scenario_coverage()
        ok, detail = check({"content": "{not valid"})
        self.assertFalse(ok)
        self.assertIn("not valid JSON", detail)

    def test_name(self):
        check = checks.ironclad_scenario_coverage()
        self.assertEqual(check.name, "ironclad_scenario_coverage")


class IroncladRequirementsMetCheckTests(unittest.TestCase):
    def _item(self, summary):
        return {"content": json.dumps(summary)}

    def _all_pass(self):
        return {"requirements": [
            {"id": "R1", "verified_by": "functional", "result": "pass"},
            {"id": "R2", "verified_by": "temporal", "result": "pass"},
            {"id": "R6", "verified_by": "replay", "result": "pass"},
        ]}

    def test_pass_when_no_requirements_block(self):
        # Phase 0 shape -- must not retroactively fail closed G0 summaries.
        check = checks.ironclad_requirements_met()
        ok, detail = check(self._item({"run_id": "R1", "contract_id": "phase0-smoke"}))
        self.assertTrue(ok)
        self.assertIn("nothing to check", detail)

    def test_pass_when_block_is_the_phase0_empty_list(self):
        check = checks.ironclad_requirements_met()
        ok, _ = check(self._item({"requirements": []}))
        self.assertTrue(ok)

    def test_pass_when_every_result_is_pass(self):
        check = checks.ironclad_requirements_met()
        ok, _ = check(self._item(self._all_pass()))
        self.assertTrue(ok)

    def test_fail_names_unmet_requirement_id(self):
        summary = self._all_pass()
        summary["requirements"][1]["result"] = "fail"
        check = checks.ironclad_requirements_met()
        ok, detail = check(self._item(summary))
        self.assertFalse(ok)
        self.assertIn("R2", detail)
        self.assertNotIn("R1", detail)

    def test_fail_on_not_applicable_result_too(self):
        # "pass" is the only result that satisfies a requirement — a verifier
        # that found nothing to verify did not verify the requirement.
        summary = self._all_pass()
        summary["requirements"][2]["result"] = "not_applicable"
        check = checks.ironclad_requirements_met()
        ok, detail = check(self._item(summary))
        self.assertFalse(ok)
        self.assertIn("R6", detail)

    def test_fail_when_entry_not_a_dict(self):
        check = checks.ironclad_requirements_met()
        ok, detail = check(self._item({"requirements": ["not-a-dict"]}))
        self.assertFalse(ok)
        self.assertIn("not-a-dict", detail)

    def test_fail_when_block_not_a_list(self):
        check = checks.ironclad_requirements_met()
        ok, detail = check(self._item({"requirements": "nope"}))
        self.assertFalse(ok)
        self.assertIn("not a list", detail)

    def test_fail_when_content_not_valid_json(self):
        check = checks.ironclad_requirements_met()
        ok, detail = check({"content": "{not valid"})
        self.assertFalse(ok)
        self.assertIn("not valid JSON", detail)

    def test_name(self):
        check = checks.ironclad_requirements_met()
        self.assertEqual(check.name, "ironclad_requirements_met")


class IroncladPerformanceBudgetCheckTests(unittest.TestCase):
    def _item(self, summary):
        return {"content": json.dumps(summary)}

    def _full(self, **overrides):
        performance = {
            "mode": "advisory",
            "within_budget": True,
            "toolchain_match": True,
            "toolchain_mismatches": [],
            "frame_time_p95_ms": 0,
            "budget_p95_ms": 16.6,
            "peak_memory_mb": 1594,
            "budget_memory_mb": 6144,
        }
        performance.update(overrides)
        return {"performance": performance}

    def test_pass_when_no_performance_block(self):
        # Phase 0 shape -- must not retroactively fail closed G0 summaries.
        check = checks.ironclad_performance_budget()
        ok, detail = check(self._item({"run_id": "R1", "contract_id": "phase0-smoke"}))
        self.assertTrue(ok)
        self.assertIn("nothing to check", detail)

    def test_pass_when_block_is_the_empty_dict(self):
        check = checks.ironclad_performance_budget()
        ok, _ = check(self._item({"performance": {}}))
        self.assertTrue(ok)

    def test_pass_when_within_budget_advisory(self):
        check = checks.ironclad_performance_budget()
        ok, _ = check(self._item(self._full()))
        self.assertTrue(ok)

    def test_advisory_breach_passes_with_escalation(self):
        # Q7 open: provisional budgets escalate to human review, never block.
        check = checks.ironclad_performance_budget()
        ok, detail = check(self._item(self._full(within_budget=False, frame_time_p95_ms=25)))
        self.assertTrue(ok)
        self.assertIn("advisory escalation", detail)
        self.assertIn("within_budget is not true", detail)

    def test_blocking_breach_fails(self):
        check = checks.ironclad_performance_budget()
        ok, detail = check(self._item(self._full(mode="blocking", within_budget=False)))
        self.assertFalse(ok)
        self.assertIn("within_budget is not true", detail)

    def test_toolchain_mismatch_fails_in_advisory_mode(self):
        # The one layer that blocks regardless of Q7's mode.
        check = checks.ironclad_performance_budget()
        ok, detail = check(self._item(self._full(
            toolchain_match=False,
            toolchain_mismatches=["unreal.version: pinned '5.8.1', got '5.9.0'"],
        )))
        self.assertFalse(ok)
        self.assertIn("toolchain mismatch", detail)
        self.assertIn("unreal.version", detail)

    def test_toolchain_mismatch_fails_in_blocking_mode(self):
        check = checks.ironclad_performance_budget()
        ok, _ = check(self._item(self._full(mode="blocking", toolchain_match=False)))
        self.assertFalse(ok)

    def test_missing_toolchain_match_fails(self):
        # A block that declares a mode but no toolchain identity is refused.
        summary = self._full()
        del summary["performance"]["toolchain_match"]
        check = checks.ironclad_performance_budget()
        ok, detail = check(self._item(summary))
        self.assertFalse(ok)
        self.assertIn("toolchain mismatch", detail)

    def test_fail_when_mode_missing(self):
        summary = self._full()
        del summary["performance"]["mode"]
        check = checks.ironclad_performance_budget()
        ok, detail = check(self._item(summary))
        self.assertFalse(ok)
        self.assertIn("mode", detail)

    def test_fail_when_mode_unrecognized(self):
        check = checks.ironclad_performance_budget()
        ok, detail = check(self._item(self._full(mode="vibes")))
        self.assertFalse(ok)
        self.assertIn("'vibes'", detail)

    def test_fail_when_block_not_an_object(self):
        check = checks.ironclad_performance_budget()
        ok, detail = check(self._item({"performance": "nope"}))
        self.assertFalse(ok)
        self.assertIn("not an object", detail)

    def test_fail_when_content_not_valid_json(self):
        check = checks.ironclad_performance_budget()
        ok, detail = check({"content": "{not valid"})
        self.assertFalse(ok)
        self.assertIn("not valid JSON", detail)

    def test_name(self):
        check = checks.ironclad_performance_budget()
        self.assertEqual(check.name, "ironclad_performance_budget")


class DedupCheckTests(unittest.TestCase):
    def test_pass_when_not_seen(self):
        store = FakeStore()
        check = checks.dedup(store, "mypipeline", lambda item: item["hash"])
        ok, _ = check({"hash": "abc123"})
        self.assertTrue(ok)

    def test_fail_when_seen(self):
        store = FakeStore()
        store.mark_seen("mypipeline", "abc123")
        check = checks.dedup(store, "mypipeline", lambda item: item["hash"])
        ok, detail = check({"hash": "abc123"})
        self.assertFalse(ok)
        self.assertIn("abc123"[:8], detail)

    def test_advisory_when_store_raises_by_default(self):
        store = FakeStore(raise_on_seen_pass=True)
        check = checks.dedup(store, "mypipeline", lambda item: item["hash"])
        ok, detail = check({"hash": "abc123"})
        self.assertTrue(ok)
        self.assertIn("unavailable", detail)

    def test_blocking_profile_can_fail_closed_when_store_raises(self):
        store = FakeStore(raise_on_seen_pass=True)
        check = checks.dedup(store, "mypipeline", lambda item: item["hash"], failure_policy="fail")
        ok, detail = check({"hash": "abc123"})
        self.assertFalse(ok)
        self.assertIn("dedup store unavailable", detail)

    def test_skip_policy_is_explicit(self):
        store = FakeStore(raise_on_seen_pass=True)
        check = checks.dedup(store, "mypipeline", lambda item: item["hash"], failure_policy="skip")
        ok, detail = check({"hash": "abc123"})
        self.assertTrue(ok)
        self.assertIn("skipped by profile policy", detail)

    def test_name(self):
        store = FakeStore()
        check = checks.dedup(store, "mypipeline", lambda item: item["hash"])
        self.assertEqual(check.name, "dedup")


if __name__ == "__main__":
    unittest.main()
