import copy
import unittest

from codex_catalog import EDITS, derive


class CatalogTests(unittest.TestCase):
    def catalog(self):
        return {"models": [{"slug": "test", "base_instructions": "preserve exact instructions",
            "model_messages": {"instructions_template": "preserve template"}, "context_window": 272000,
            "max_context_window": 872000, "tool_mode": "code_mode_only", "multi_agent_version": "v2",
            "supports_search_tool": True, "use_responses_lite": True, "additional_speed_tiers": ["fast"],
            "service_tiers": [{"id": "priority"}], "default_service_tier": "priority",
            "default_reasoning_level": "medium"}]}

    def test_only_declared_metadata_is_changed_and_original_catalog_is_untouched(self):
        original = self.catalog()
        snapshot = copy.deepcopy(original)
        derived, changes = derive(original, "test")
        self.assertEqual(original, snapshot)
        entry, source = derived["models"][0], original["models"][0]
        actual = {key for key in source if source[key] != entry[key]}
        self.assertEqual(actual, set(EDITS))
        self.assertEqual(actual, set(changes))
        self.assertEqual(entry["slug"], "test")
        self.assertEqual(entry["base_instructions"], source["base_instructions"])
        self.assertEqual(entry["context_window"], source["context_window"])
        self.assertEqual(entry["model_messages"], source["model_messages"])
        self.assertEqual(entry["default_reasoning_level"], "medium")

    def test_missing_model_duplicate_model_and_unknown_catalog_revision_fail_closed(self):
        catalog = self.catalog()
        with self.assertRaises(ValueError):
            derive(catalog, "other-model")
        with self.assertRaises(ValueError):
            derive({"models": catalog["models"] * 2}, "test")
        del catalog["models"][0]["tool_mode"]
        with self.assertRaises(ValueError):
            derive(catalog, "test")

    def test_absent_default_service_tier_is_left_absent(self):
        catalog = self.catalog()
        del catalog["models"][0]["default_service_tier"]
        derived, changes = derive(catalog, "test")
        self.assertNotIn("default_service_tier", derived["models"][0])
        self.assertNotIn("default_service_tier", changes)
