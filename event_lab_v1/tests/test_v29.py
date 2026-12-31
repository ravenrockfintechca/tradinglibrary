import datetime as dt,hashlib,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
import macro_bridge_v29 as m
from alpha_v29 import audit
from quotes_v29 import normalize,run
from radar_v29 import top

class V29(unittest.TestCase):
    def test_macro_backup_and_hash(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);state=root/'state';state.mkdir();z=root/'f.zip';p=state/'raw/a'
            h=hashlib.sha256(b'good').hexdigest()
            with zipfile.ZipFile(z,'w') as f:f.writestr('raw/a',b'good')
            with patch.object(m,'macro_plan',return_value={'raw/a':('url',h)}):
                p.parent.mkdir();p.write_bytes(b'bad')
                self.assertEqual(m.import_bundle(state,z)[0]['status'],'MISMATCH_EXISTING')
                self.assertEqual(m.import_bundle(state,z,True)[0]['status'],'RESTORED')
                self.assertEqual(p.read_bytes(),b'good')
                self.assertIn(b'bad',[x.read_bytes() for x in (state/'macro_recovery_v29/quarantine/raw').iterdir()])
                with zipfile.ZipFile(z,'w') as f:f.writestr('raw/a',b'wrong')
                with self.assertRaises(ValueError):m.import_bundle(state,z,True)
                self.assertEqual(p.read_bytes(),b'good')
    def test_no_certification_or_quote(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            self.assertEqual(audit(p)['certified_count'],0)
            self.assertEqual(run(p)['captured'],0)
    def test_stale_quote(self):
        c=['SPY270115C00600000','SPY270115C00605000']
        t=dt.datetime(2026,12,31,21,tzinfo=dt.timezone.utc);ms=int(t.timestamp()*1000)
        rows=[dict(symbol=k,bid_date=ms,ask_date=ms,bid=1,ask=2,bidsize=1,asksize=1) for k in c]
        raw={'quotes':{'quote':rows}}
        self.assertEqual(len(normalize(raw,c,t,t)['legs']),2)
        rows[0]['ask_date']-=1
        with self.assertRaises(ValueError):normalize(raw,c,t,t)
    def test_ranking_missing(self):
        self.assertEqual(top([{'v':None},{'v':1},{'v':2},{'v':float('nan')}],'v',1),[{'v':2}])
