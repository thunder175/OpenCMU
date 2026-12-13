import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from opencmu.services.integration import OPENCMU, PLANES, STOCK, mappings, repair, rollback


class IntegrationRepairTests(unittest.TestCase):
    def test_repair_only_known_rows_and_rollback_exact_bytes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'ScriptMappings.json'
            unrelated = dict(AircraftMatchPattern='other', ScriptName='keep.py', custom=True)
            data = dict(VendorIds=['0x4098'], Mappings=[unrelated, *[
                dict(AircraftMatchPattern=plane, ScriptName=STOCK) for plane in PLANES]])
            original = json.dumps(data).encode()
            target.write_bytes(original)
            backup = repair(target, root / 'backups')
            _, result, selected = mappings(target)
            self.assertEqual(result['Mappings'][0], unrelated)
            self.assertEqual(result['VendorIds'], data['VendorIds'])
            self.assertTrue(all(row['ScriptName'] == OPENCMU for row in selected.values()))
            self.assertIsNone(repair(target, root / 'backups'))
            rollback(target, backup)
            self.assertEqual(target.read_bytes(), original)

    def test_unsupported_mapping_is_not_written(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'ScriptMappings.json'
            target.write_text('{"Mappings":[]}')
            with self.assertRaises(ValueError):
                repair(target, root / 'backups')
            self.assertFalse((root / 'backups').exists())

    def test_repair_wrapper_checks_stopped_before_mutating(self):
        from unittest.mock import patch
        from opencmu.services.integration import repair_installation, rollback_installation

        with TemporaryDirectory() as directory:
            root = Path(directory)
            with patch('opencmu.services.integration.require_stopped', side_effect=ValueError('running')), \
                    patch('opencmu.services.integration.repair') as repair_mock, \
                    patch('opencmu.services.integration.rollback') as rollback_mock:
                with self.assertRaisesRegex(ValueError, 'running'):
                    repair_installation(root, root, root)
                with self.assertRaisesRegex(ValueError, 'running'):
                    rollback_installation(root, root, root, root / 'backup.json')
                repair_mock.assert_not_called()
                rollback_mock.assert_not_called()
