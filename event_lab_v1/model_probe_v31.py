"""Owner-side loopback discovery only; no model download, startup or inference by default."""
import argparse,json,shutil,socket,urllib.error,urllib.request,subprocess,sys,re
from pathlib import Path
from cockpit_copilot import _base,NoRedirect
def discover(url):
    base=_base(url);op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    try:
        with op.open(base+"/models",timeout=4) as r:
            raw=r.read(1_000_001)
            if len(raw)>1_000_000:raise ValueError("response too large")
            x=json.loads(raw)
        if not isinstance(x.get("data"),list):raise ValueError("not OpenAI model list")
        ids=[r["id"] for r in x["data"] if isinstance(r.get("id"),str) and "cloud" not in r["id"].lower()]
        return dict(url=base,status="DISCOVERY_ONLY" if ids else "NO_LOCAL_MODELS",models=ids)
    except urllib.error.HTTPError as e:return dict(url=base,status="HTTP_ERROR",http=e.code)
    except urllib.error.URLError as e:return dict(url=base,status="UNREACHABLE",reason=type(e.reason).__name__)
    except (ValueError,TimeoutError,OSError) as e:return dict(url=base,status="INVALID_OR_TIMEOUT",reason=type(e).__name__)
def main():
    p=argparse.ArgumentParser();p.add_argument("--url",action="append",default=[]);p.add_argument("--model");p.add_argument("--confirm-local-model",action="store_true");a=p.parse_args()
    urls=a.url or ["http://127.0.0.1:11434/v1","http://127.0.0.1:1234/v1","http://127.0.0.1:8000/v1","http://127.0.0.1:8080/v1"]
    out=[discover(u) for u in urls];print(json.dumps(dict(status="DISCOVERY_ONLY",ollama_cli_present=bool(shutil.which("ollama") or Path("/opt/homebrew/bin/ollama").is_file()),endpoints=out),indent=2),flush=True)
    if a.confirm_local_model:
        if not a.model or len(a.url)!=1 or not any(a.model in x.get("models",[]) for x in out):raise SystemExit("Specify one explicit loopback URL and discovered locally approved model")
        # No service start or downloads; the existing V25 acceptance challenges model & dashboard.
        raise SystemExit(subprocess.run([sys.executable,str(Path(__file__).with_name("accept_v30.py")),"--model-url",a.url[0],"--model",a.model,"--confirm-local-model"]).returncode)
if __name__=="__main__":main()
