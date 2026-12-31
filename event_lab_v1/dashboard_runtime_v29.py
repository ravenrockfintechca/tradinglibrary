"""Own only the Dashboard child; follow verified current release and report actual port."""
import argparse,json,os,signal,subprocess,sys,time,fcntl
from pathlib import Path
from sync_notebooks import verify_release
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args();base=a.state/"notebook-sync";base.mkdir(parents=True,exist_ok=True)
    stop=False;child=None;running=None
    def sig(*_):
        nonlocal stop;stop=True
    signal.signal(signal.SIGTERM,sig);signal.signal(signal.SIGINT,sig)
    def terminate():
        nonlocal child
        if child and child.poll() is None:
            child.terminate()
            try:child.wait(10)
            except subprocess.TimeoutExpired:child.kill();child.wait()
        child=None
    with (base/"dashboard-supervisor.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit("supervisor already running")
        try:
            while not stop:
                try:
                    curr=(base/"current").resolve(strict=True);release=json.loads((curr/"release.json").read_text())["commit"]
                    if release!=running or child is None or child.poll() is not None:
                        if verify_release(curr,release):
                            terminate()
                            env={**os.environ,"EVENTLAB_RELEASE_SHA":release}
                            child=subprocess.Popen([sys.executable,str(curr/"event_lab_v1/dashboard_server.py"),"--state",str(a.state),"--sync-base",str(base),"--port","0","--no-browser"],env=env)
                            running=release
                except (OSError,ValueError,KeyError):pass
                for _ in range(10):
                    if stop:break
                    time.sleep(1)
        finally:terminate()
if __name__=="__main__":main()
