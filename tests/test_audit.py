import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from fo_vn_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        subjects = ('Faroe Islands V-number', 'Faroese V-number', 'Faroe V-number', 'FO V-number', 'Faroe Islands Vinnutal', 'Faroese Vinnutal', 'fo.vn', 'Faroe Islands vn', 'Faroese vn')
        for subject in subjects:
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for subject in ('V-number', 'Vinnutal', 'vn'):
            self.assertEqual(claims('We validate ' + subject), (False, False))
        self.assertEqual(claims(prose('```\nvalidate Faroe Islands V-number\n```\n~~~\ncheck fo.vn\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.fo.vn\nstdnum.fo.vn.validate(x)', 'import stdnum.fo.vn as c\nc.is_valid(x)', 'from stdnum.fo import vn as c\nc.validate(x)', 'from stdnum.fo.vn import validate as v\nv(x)', 'validate_fo_vn(x)', 'is_valid_faroe_vn(x)', 'check_faroese_v_number(x)', 'validate_faroe_islands_vinnutal(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('validate_vn(x)', 'validate_v_number(x)', 'validate_vinnutal(x)', 'from stdnum.fo.vn import validate\nvalidate = other\nvalidate(x)', 'from stdnum.fo import vn as c\nc = other\nc.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.vn.mst', 'stdnum.fi.ytunnus', 'stdnum.dk.cvr', 'stdnum.dk.cpr'):
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_fo_vn\nvalidate_fo_vn(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Faroe Islands V-number.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.fo.vn import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'fo_vn_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-fo-vn-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Faroe Islands V-number.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.fo.vn import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-fo-vn-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check Faroe Islands V-number.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'fo_vn_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'fo_vn_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        import pkgutil
        import stdnum.fo
        from stdnum.fo import vn
        self.assertEqual({m.name for m in pkgutil.iter_modules(stdnum.fo.__path__)}, {'vn'})
        for name in ('compact', 'validate', 'is_valid', 'format'):
            self.assertTrue(callable(getattr(vn, name)))
        for name in ('checksum', 'calc_check_digit', 'calc_check_digits', 'info', 'split', 'mask', 'get_type'):
            self.assertFalse(hasattr(vn, name), name)

    def test_values(self):
        from stdnum.fo import vn
        for value, expected in (('623857', '623857'), ('602590', '602590'), ('602 590', '602590'), ('602-590', '602590'), ('602.590', '602590'), (' 623857 ', '623857'), ('FO623857', '623857'), ('fo623857', '623857'), ('FO 623857', '623857'), ('FO-623857', '623857'), ('000000', '000000'), ('６２３８５７', '623857')):
            with self.subTest(value=value):
                self.assertEqual(vn.compact(value), expected)
                self.assertEqual(vn.validate(value), expected)
                self.assertTrue(vn.is_valid(value))
        for value in ('602+590', '602\t590', '602\n590'):
            self.assertEqual(vn.compact(value), value)
        for value, expected in (('12345X', '12345X'), ('', ''), ('602 590', '602590')):
            self.assertEqual(vn.format(value), expected)

    def test_errors(self):
        from stdnum.fo import vn
        from stdnum.exceptions import InvalidFormat, InvalidLength
        cases = ((InvalidLength, ('', '12345', '1234567', '1234X', '123456X', '602\t590', '602\n590', '602+590')), (InvalidFormat, ('12345X', '12345A')))
        for error, values in cases:
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        vn.validate(value)
                    self.assertFalse(vn.is_valid(value))
