import tempfile,unittest,subprocess,json
from pathlib import Path
from sync_notebooks import publish,verify_release,sync,BRANCH
class SyncTests(unittest.TestCase):
    def test_dirty_user_checkout_and_drift(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);remote=root/"r";remote.mkdir();repo=root/"l";base=root/"out"
            def git(p,*a):return subprocess.check_output(["git","-C",str(p),*a],stderr=subprocess.STDOUT).decode().strip()
            git(remote,"init","-b",BRANCH);git(remote,"config","user.email","test@example.com");git(remote,"config","user.name","test")
            app=remote/"event_lab_v1";(app/"notebooks").mkdir(parents=True)
            for n in ("cockpit_ui.py","accept_terminal_v24.py","notebooks/19_optimal_stopping_v24.ipynb"):(app/n).write_text("initial")
            git(remote,"add",".");git(remote,"commit","-m","init");subprocess.check_call(["git","clone",str(remote),str(repo)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            dirty=repo/"event_lab_v1/cockpit_ui.py";dirty.write_text("my change")
            a=sync(repo,base,False,None);self.assertEqual(a["status"],"SYNCED");self.assertEqual(dirty.read_text(),"my change")
            b=sync(repo,base,False,None);self.assertEqual(a["release"],b["release"])
            (Path(a["release"])/"event_lab_v1/cockpit_ui.py").write_text("edited")
            c=sync(repo,base,False,None);self.assertNotEqual(a["release"],c["release"])
            self.assertEqual((Path(a["release"])/"event_lab_v1/cockpit_ui.py").read_text(),"edited")
            (app/"notebooks/20_new.ipynb").write_text("new");git(remote,"add",".");git(remote,"commit","-m","next")
            d=sync(repo,base,False,None);self.assertEqual(d["notebooks"],2);self.assertEqual(dirty.read_text(),"my change")
