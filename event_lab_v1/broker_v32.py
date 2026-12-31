"""Optional, one-shot IBKR read-only API handshake. No order API or credentials."""
import asyncio,datetime as dt
PORTS={"tws-paper":7497,"gateway-paper":4002}
async def handshake(port):
    try:from ib_async import IB
    except ImportError:return {"status":"OPTIONAL_ADAPTER_NOT_INSTALLED"}
    ib=IB()
    try:
        await asyncio.wait_for(ib.connectAsync("127.0.0.1",port,clientId=28732,timeout=8,readonly=True,raiseSyncErrors=True),timeout=15)
        n=len(ib.managedAccounts())
        return {"status":"READ_ONLY_HANDSHAKE_PASS" if ib.isConnected() and n else "UNVERIFIED","managed_account_count":n,"environment":"PAPER_PORT_ONLY_NOT_ACCOUNT_TYPE_PROOF"}
    except Exception as e:return {"status":"CONNECTION_BLOCKED","error":type(e).__name__}
    finally:ib.disconnect()
def probe(profile):
    if profile not in PORTS:raise ValueError("Only predefined loopback paper ports are supported")
    return {"broker":"IBKR","profile":profile,"host":"127.0.0.1","port":PORTS[profile],"at":dt.datetime.now(dt.timezone.utc).isoformat(),"orders_enabled":False,**asyncio.run(handshake(PORTS[profile]))}
