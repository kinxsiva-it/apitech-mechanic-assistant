"""Data-free checks for model routing and CLI argument handling."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'work'))

from manual_rag import expand, route


class RoutingTests(unittest.TestCase):
    def test_exact_model_overrides_context(self):
        self.assertEqual(route('MSX125 chain slack?', 'CB500F'), ('MSX125', None))
        self.assertEqual(route('fork oil capacity?', 'CB500X'), ('CB500X', None))

    def test_abs_variants_and_conflicts(self):
        self.assertEqual(route('CBR500R ABS fork oil capacity?'), ('CBR500RA', None))
        self.assertEqual(route('CB500FA ไม่มี ABS'), (None, 'clarification_abs_conflict'))
        self.assertEqual(route('MSX125 ABS chain slack?'), (None, 'out_of_scope_variant'))

    def test_refuses_ambiguous_or_unavailable_models(self):
        cases = [
            ('fork oil capacity?', 'clarification_model'),
            ('CB500 fork oil?', 'clarification_model'),
            ('CBR500 fork oil?', 'clarification_model'),
            ('MSX125 and CB500F fork oil?', 'clarification_multiple_models'),
            ('CBR650R chain slack?', 'out_of_scope'),
            ('MSX125 K26B chain slack?', 'out_of_scope_variant'),
        ]
        for question, reason in cases:
            with self.subTest(question=question):
                self.assertEqual(route(question), (None, reason))

    def test_condition_and_quantity_vocabulary(self):
        self.assertIn('fork fluid capacity', expand('how much fork oil is needed?'))
        empty = expand('MSX125 fuel sender resistance when empty?')
        full = expand('MSX125 ลูกลอยน้ำมันตอนเต็มกี่โอห์ม')
        self.assertIn('ว่าง', empty)
        self.assertNotIn('เต็ม', empty)
        self.assertIn('full', full)
        self.assertNotIn('empty', full)
        self.assertNotIn('fork fluid capacity', expand('ระดับน้ำมันโช้คหน้าเท่าไร'))


class CLITests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / 'app.py'), *args],
                              capture_output=True, text=True, encoding='utf-8', cwd=ROOT)

    def test_help_without_data(self):
        for args in [(), ('--help',)]:
            with self.subTest(args=args):
                result = self.run_cli(*args)
                self.assertEqual(result.returncode, 0)
                self.assertIn('--model', result.stdout)

    def test_invalid_top_is_rejected(self):
        result = self.run_cli('CB500F fork oil?', '--top', '0')
        self.assertEqual(result.returncode, 2)
        self.assertIn('--top must be at least 1', result.stderr)


if __name__ == '__main__':
    unittest.main()
