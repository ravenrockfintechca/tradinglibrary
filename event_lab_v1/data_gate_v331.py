"""Reject stale acceptance evidence; frozen data identity is separate from live feeds."""
def complete(ds,code):
    return (ds.get("status")=="VERIFIED" and ds.get("code_release")==code
        and bool(ds.get("data_commit")) and bool(ds.get("fingerprint"))
        and (ds.get("macro_verified"),ds.get("macro_required"))==(245,245)
        and (ds.get("archive_verified"),ds.get("archive_required"))==(33,33)
        and (ds.get("rows_reconciled"),ds.get("rows_required"))==(32,32))
def current_data(state,ds,code):
    if not complete(ds,code):
        return ds if ds.get("status")!="VERIFIED" else {**ds,"status":"BLOCKED","error":"data identity or coverage incomplete"}
    try:
        from data_sync_v311 import fingerprint,VAULT
        if ds.get("macro_vault")!=VAULT or not (state/VAULT).is_dir() or ds["fingerprint"]!=fingerprint(state):
            return {**ds,"status":"BLOCKED","error":"current frozen inputs differ from audited fingerprint"}
    except Exception:
        return {**ds,"status":"BLOCKED","error":"cannot verify current input fingerprint"}
    return ds
def accepted(ds,gate,code):
    return (complete(ds,code) and gate.get("status")=="PASS" and gate.get("code_release")==code
        and gate.get("data_commit")==ds["data_commit"] and gate.get("fingerprint")==ds["fingerprint"]
        and gate.get("checked_rows")==64 and gate.get("summary")==gate.get("failed")==0)
def effective_gate(ds,gate,code):
    if accepted(ds,gate,code):return gate
    return {**gate,"status":"BLOCKED","previous_status":gate.get("status"),"error":"current frozen data gate or acceptance identity not verified"}
