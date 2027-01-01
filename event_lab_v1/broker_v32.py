"""Optional, one-shot IBKR read-only API handshake. No order API or credentials."""
import asyncio,datetime as dt
PORTS={"tws-paper":7497,"gateway-paper":4002}
async def handshake(port,expected=None):
    try:from ib_async import IB
    except ImportError:return {"status":"OPTIONAL_ADAPTER_NOT_INSTALLED"}
    ib=IB()
    try:
        await asyncio.wait_for(ib.connectAsync("127.0.0.1",port,clientId=28732,timeout=8,readonly=True,raiseSyncErrors=True),timeout=15)
        accounts=ib.managedAccounts();n=len(accounts)
        if expected is not None:
            if not ib.isConnected() or expected not in accounts:return {"status":"PAPER_ACCOUNT_MISMATCH","managed_account_count":n}
            # Require actual API position response; never retain account IDs, holdings or balances.
            positions=await asyncio.wait_for(ib.reqPositionsAsync(),timeout=8)
            return {"status":"PAPER_ACCOUNT_MATCH_READ_ONLY","managed_account_count":n,"positions_read":True,"paper_position_count":sum(x.account==expected for x in positions),"environment":"OWNER_SUPPLIED_PAPER_ACCOUNT_ID_MATCH; broker portal mode confirmed by owner"}
        return {"status":"READ_ONLY_HANDSHAKE_PASS" if ib.isConnected() and n else "UNVERIFIED","managed_account_count":n,"environment":"PAPER_PORT_ONLY_NOT_ACCOUNT_TYPE_PROOF"}
    except Exception as e:return {"status":"CONNECTION_BLOCKED","error":type(e).__name__}
    finally:ib.disconnect()
def probe(profile):
    if profile not in PORTS:raise ValueError("Only predefined loopback paper ports are supported")
    return {"broker":"IBKR","profile":profile,"host":"127.0.0.1","port":PORTS[profile],"at":dt.datetime.now(dt.timezone.utc).isoformat(),"orders_enabled":False,**asyncio.run(handshake(PORTS[profile]))}

def paper_probe(profile,expected,confirmed):
    import re
    if confirmed is not True or not isinstance(expected,str) or not re.fullmatch(r"[A-Za-z0-9]{3,24}",expected):raise ValueError("Confirm paper mode and enter the paper account ID from IBKR portal")
    if profile not in PORTS:raise ValueError("Only predefined paper ports")
    return {"broker":"IBKR","profile":profile,"port":PORTS[profile],"at":dt.datetime.now(dt.timezone.utc).isoformat(),"orders_enabled":False,**asyncio.run(handshake(PORTS[profile],expected))}
