"use strict";
const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>\"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function api(path,opts={}){const r=await fetch(path,{headers:{"Content-Type":"application/json"},...opts});
  const d=await r.json().catch(()=>({}));return{r,d};}
const path=location.pathname;
if(["/signup","/signin","/forgot"].includes(path)){
  $("auth").hidden=false;
  $("authtitle").textContent=path==="/signup"?"Create account":path==="/forgot"?"Forgot password":"Sign in";
  $("authbtn").textContent=$("authtitle").textContent;
  $("namelabel").hidden=path!=="/signup";
  $("codelabel").hidden=path!=="/forgot";
  $("pwlabel").firstChild.textContent=path==="/forgot"?"New password (after code arrives) ":"Password ";
}
$("authform").addEventListener("submit",async e=>{e.preventDefault();
  const email=$("email").value.trim(),password=$("password").value;
  if(path==="/forgot"&&!$("code").value.trim()){
    if(!email){$("authmsg").textContent="Please enter your registered email.";$("email").focus();return;}
    const{d}=await api("/api/forgot",{method:"POST",body:JSON.stringify({email})});
    $("authmsg").textContent=d.message||d.error||"";$("code").focus();return;}
  if(!email||!password){$("authmsg").textContent="Email and password are required.";return;}
  const endpoint=path==="/signup"?"/api/signup":path==="/forgot"?"/api/reset":"/api/signin";
  const{d}=await api(endpoint,{method:"POST",body:JSON.stringify(
    {name:$("name").value,email,password,code:$("code").value.trim()})});
  $("authmsg").textContent=d.message||d.error||"";
  if(d.message&&path!=="/forgot")setTimeout(()=>location.href="/",600);
  if(d.message&&path==="/forgot")setTimeout(()=>location.href="/signin",800);
});
async function loadStats(){const{d}=await api("/api/stats");
  $("stats").innerHTML=[["Assets",d.assets],["At risk",d.at_risk],["Retired",d.retired],["Registered users",d.users]]
    .map(([k,v])=>`<div class="stat"><b>${esc(v??0)}</b>${esc(k)}</div>`).join("");}
async function loadMe(){const{d}=await api("/api/me");
  if(d.user){$("authbox").innerHTML=`<span>${esc(d.user.name)} (${esc(d.user.role)})</span>
    <button class="btn" id="signout" type="button">Sign out</button>`;
    $("signout").onclick=async()=>{await api("/api/signout",{method:"POST",body:"{}"});location.href="/";};}
}
async function loadAssets(){const{r,d}=await api("/api/assets");
  if(r.status===401){$("assets").innerHTML="<p>Sign in to add and view assets.</p>";return;}
  $("assets").innerHTML=(d.assets||[]).map(a=>`<article class="plan">
    <h3>${esc(a.tag)} — ${esc(a.model)}</h3>
    <p>${esc(a.asset_type)} · ${esc(a.assignee||"Unassigned")} · ${esc(a.location||"No location")} ·
    <b>${esc(a.status)}</b> · Risk ${a.risk_score}/100 (${esc(a.risk_level)}) · ${esc(a.action)}</p>
    <p>Age ${esc(a.detail.age_years)} years · Lifecycle ${esc(a.detail.lifecycle_pct)}% ·
    Warranty ends ${esc(a.detail.warranty_end)} (${esc(a.detail.warranty_days)} days)</p>
    ${(a.risks||[]).map(x=>`<p class="risk">⚠ ${esc(x)}</p>`).join("")}
    ${(a.recommendations||[]).map(x=>`<p class="ok">✓ ${esc(x)}</p>`).join("")}
    ${a.status!=="Retired"?`<button class="btn" data-status="In repair" data-id="${a.id}" type="button">In repair</button>
    <button class="btn" data-status="In service" data-id="${a.id}" type="button">In service</button>
    <button class="btn" data-status="Retired" data-id="${a.id}" type="button">Retire</button>`:""}
    </article>`).join("")||"<p>No assets yet — add your first asset above.</p>";
  document.querySelectorAll("[data-status]").forEach(b=>b.onclick=async()=>{
    await api("/api/assets/status",{method:"POST",body:JSON.stringify(
      {asset_id:Number(b.dataset.id),status:b.dataset.status})});
    loadAssets();loadStats();loadNotes();loadAudit();});}
async function loadNotes(){const{r,d}=await api("/api/notes");
  if(r.status===401){$("notes").innerHTML="<p>Sign in for notifications.</p>";return;}
  $("notes").innerHTML=(d.notes||[]).map(n=>`<p><b>${esc(n.title)}</b><br>${esc(n.body)}</p>`).join("")
    ||"<p>No notifications yet.</p>";}
async function loadAudit(){const{r,d}=await api("/api/audit");
  $("auditlist").innerHTML=r.ok?(d.audit||[]).map(a=>
    `<p>${esc(new Date(a.created*1000).toLocaleString("en-GB"))} — ${esc(a.action)} — ${esc(a.detail)}</p>`).join("")
    ||"<p>No audit entries yet.</p>":`<p>${esc(d.error||"Please sign in to view the audit trail.")}</p>`;}
$("assetform").addEventListener("submit",async e=>{e.preventDefault();
  const{d}=await api("/api/assets",{method:"POST",body:JSON.stringify({
    tag:$("tag").value,asset_type:$("asset_type").value,model:$("model").value,
    assignee:$("assignee").value,location:$("location").value,purchase_date:$("purchase_date").value,
    warranty_months:Number($("warranty_months").value),condition:$("condition").value,
    encrypted:$("encrypted").checked,patched:$("patched").checked})});
  $("assetmsg").textContent=d.message||d.error||"";
  loadAssets();loadStats();loadNotes();loadAudit();});
$("chatform").addEventListener("submit",async e=>{e.preventDefault();
  const q=$("chatinput").value.trim();if(!q)return;
  $("chatlog").innerHTML+=`<div><b>You:</b> ${esc(q)}</div>`;$("chatinput").value="";
  const{d}=await api("/api/chat",{method:"POST",body:JSON.stringify({message:q})});
  $("chatlog").innerHTML+=`<div><b>AssetIQ:</b> ${esc(d.answer||d.error||"")}</div>`;});
$("refresh").onclick=()=>{loadAssets();loadStats();loadNotes();loadAudit();};
loadStats();loadMe();loadAssets();loadNotes();loadAudit();
setInterval(()=>{if(!document.hidden){loadStats();}},15000);
