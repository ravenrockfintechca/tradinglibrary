import hashlib,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import data_sync_v311 as d
class PrivateDataSync(unittest.TestCase):
    def test_validate_rejects_secret_and_non_github(self):
        c=dict(remote='git@github.com:owner/research.git',branch='data/event-lab-v31-2026-12-31',commit='a'*40)
        self.assertEqual(d.validate(c),c)
        for r in ('https://token@github.com/owner/research.git','file:///tmp/repo','https://example.com/owner/research.git'):
            with self.assertRaises(ValueError):d.validate({**c,'remote':r})
    def test_assemble_pin_and_tampering(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);blob=b'abcde';pins={'macro':(5,hashlib.sha256(blob).hexdigest())}
            with patch.object(d,'BUNDLES',pins),patch.object(d,'PART',3),patch.object(d,'git',side_effect=[b'abc',b'de']):
                self.assertEqual(d.assemble(p,'a'*40,p)['macro'].read_bytes(),blob)
            (p/'macro.zip').unlink()
            with patch.object(d,'BUNDLES',pins),patch.object(d,'PART',3),patch.object(d,'git',side_effect=[b'abc',b'xx']):
                with self.assertRaisesRegex(ValueError,'SHA'):d.assemble(p,'a'*40,p)
    def test_cached_state_does_not_fetch(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);c=dict(remote='git@github.com:owner/research.git',branch='data/event-lab-v31-2026-12-31',commit='a'*40)
            (p/d.VAULT).mkdir()
            d.atomic(p/d.STATUS,dict(macro_vault=d.VAULT,status='VERIFIED',data_commit=c['commit'],code_release='test',fingerprint='same'))
            with patch.object(d,'fingerprint',return_value='same'):
                self.assertEqual(d.run(p,c,'test',fetch=lambda *a:self.fail('unexpected fetch'))['mode'],'UNCHANGED')
