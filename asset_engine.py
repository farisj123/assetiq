"""AssetIQ AI warranty/lifecycle engine. Copyright (c) 2026 Faris Ali Javed."""
from datetime import date, timedelta

LIFE_YEARS={"Laptop":4,"Desktop":5,"Monitor":6,"Phone":3,"Tablet":4,"Server":6,"Printer":6,"Network":7,"Other":5}

def assess(asset_type,purchase,warranty_months,condition,assigned,encrypted,patched,today=None):
    today=today or date.today()
    age_days=max(0,(today-purchase).days); age=round(age_days/365.25,1)
    warranty_end=purchase+timedelta(days=int(warranty_months*30.44))
    warranty_days=(warranty_end-today).days
    life=LIFE_YEARS.get(asset_type,5); life_pct=min(100,round(100*age/life))
    score=life_pct
    risks=[]; recs=[]
    if warranty_days<0: score+=25; risks.append("Warranty expired"); recs.append("Renew warranty or plan replacement")
    elif warranty_days<=90: score+=15; risks.append("Warranty ends within 90 days"); recs.append("Decide warranty renewal now")
    if condition=="Poor": score+=25; risks.append("Poor condition"); recs.append("Inspect and budget replacement")
    elif condition=="Fair": score+=10; risks.append("Fair condition")
    if not assigned: score+=8; risks.append("Unassigned asset"); recs.append("Assign owner or return to stock")
    if not encrypted: score+=15; risks.append("Disk encryption not confirmed"); recs.append("Enable BitLocker/FileVault")
    if not patched: score+=15; risks.append("Patching not confirmed"); recs.append("Bring patches up to date")
    if life_pct>=100: risks.append("Past planned lifecycle"); recs.append("Replace in next refresh cycle")
    elif life_pct>=75: recs.append("Include in next budget refresh")
    score=max(0,min(100,score))
    level="critical" if score>=75 else "high" if score>=55 else "medium" if score>=35 else "low"
    action="Replace / renew urgently" if level in("critical","high") else "Plan refresh" if level=="medium" else "Keep in service"
    if not recs: recs.append("Keep in service and review quarterly")
    return {"age_years":age,"warranty_end":warranty_end.isoformat(),"warranty_days":warranty_days,
      "lifecycle_pct":life_pct,"risk_score":score,"risk_level":level,"action":action,
      "risks":risks,"recommendations":recs}

def chat_answer(msg):
    m=msg.lower()
    if any(x in m for x in("password","otp","code","pin")):
        return "Never share passwords, OTPs or PINs with anyone, including IT. AssetIQ never asks for them."
    if "warranty" in m: return "Add purchase date and warranty months; AssetIQ calculates expiry and flags assets ending within 90 days."
    if "replace" in m or "refresh" in m: return "Replace first when risk is high: past lifecycle, warranty expired, poor condition, or unencrypted/unpatched."
    if "encrypt" in m: return "Enable BitLocker on Windows or FileVault on Mac, store recovery keys securely, then mark encryption confirmed."
    if "lost" in m or "stolen" in m: return "Report loss to IT immediately, lock/wipe remotely if managed, change passwords, and record it in the audit trail."
    if "assign" in m: return "Every asset should have one named owner and location so audits and returns are simple."
    return "Ask about warranty, replacement, encryption, assignment, or lost devices."
