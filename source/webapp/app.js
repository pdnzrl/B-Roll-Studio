// B-Roll Studio — frontend glassmorphism, opções sempre visíveis (sem colapsável)
const $ = id => document.getElementById(id);
let API = null, META = {};
const sel = { media: 'video', height: '1080', duration: '600', fmedia: 'auto', fheight: '1080', fduration: '600' };

window.onAppLog = (where, msg) => log(where, msg);
function log(where, msg){ const el=$(where); if(!el) return; el.textContent += msg + "\n"; el.scrollTop = el.scrollHeight; }

document.addEventListener("DOMContentLoaded", () => { window.addEventListener("pywebviewready", init); if (window.pywebview && window.pywebview.api) init(); });

async function init(){
  API = window.pywebview.api;
  try {
    META = await API.get_meta();
    $("ver1").textContent = META.version||""; $("ver2").textContent=" "+(META.version||"");
    $("build1").textContent="build "+(META.build||""); $("build3").textContent=(META.version||"")+" · build "+(META.build||"");
    $("version-foot").textContent=(META.version||"")+" · build "+(META.build||"");
    const c=META.credit||"by Perebinha Edits"; $("credit1").textContent=c; $("credit2").textContent=c; $("credit3").textContent=c; $("channel").textContent=META.channel||"";
    if(META.logo){ $("logo").src=META.logo; $("logo2").src=META.logo; }
  } catch(e){}

  document.querySelectorAll(".tab").forEach(t=>t.addEventListener("click",()=>showTab(t.dataset.tab)));
  // segmented choices (sempre visíveis + indicador de seleção)
  document.querySelectorAll(".seg").forEach(seg=>{
    seg.querySelectorAll(".choice").forEach(ch=>ch.addEventListener("click",()=>{
      if(ch.classList.contains("locked")) return;
      seg.querySelectorAll(".choice").forEach(x=>x.classList.remove("active"));
      ch.classList.add("active");
      const grp=seg.dataset.group, val=ch.dataset.value;
      if(grp && val!==undefined){ sel[grp]=val; }
      if(grp==="media") toggleVideoOpts();
    }));
  });

  $("go-search").addEventListener("click", doSearch);
  $("cancel-search").addEventListener("click", ()=>API.cancel());
  $("go-full").addEventListener("click", doFull);
  $("cancel-full").addEventListener("click", ()=>API.cancel());
  $("q").addEventListener("keydown", e=>{ if(e.key==="Enter") doSearch(); });
  $("key").addEventListener("input", debounce(autodetect,700));
  $("detect").addEventListener("click", autodetect);
  $("test").addEventListener("click", testConnection);
  $("saveSettings").addEventListener("click", saveSettings);
  $("pickSetOut").addEventListener("click", ()=>pickFolder("setOut"));
  $("recheck").addEventListener("click", ()=>{ showDeps(); });

  toggleVideoOpts();
  await restoreSettings(); await restoreAI(); refreshAI();
  await runDeps(); // TELA 1
}

function toggleVideoOpts(){ const v=sel.media; const show = v==="video"||v==="ambos"||v==="auto"; const el=$("video-opts"); if(el) el.style.display = show?"block":"none"; }

function showTab(name){ document.querySelectorAll(".tab").forEach(t=>t.classList.toggle("active",t.dataset.tab===name)); document.querySelectorAll(".panel").forEach(p=>p.classList.toggle("active",p.id==="tab-"+name)); if(name==="settings") recheckDeps(); refreshAI(); }

async function pickFolder(id){ const f=await API.pick_folder(); if(f){ const el=$(id); if(el) el.value=f; } }
window.pickFolder=pickFolder;

/* ---------- TELA 1 deps ---------- */
async function runDeps(){
  $("dep-status").textContent="Analisando o ambiente…";
  const env=await API.deps_detect(); renderDeps(env);
  const missing=(env.tools||[]).filter(t=>!t.ok && (t.required||t.install_kind==="winget"||t.install_kind==="pip"));
  $("dep-progress").classList.remove("indeterminate");
  if(!missing.length){ $("dep-status").textContent="Tudo pronto. Nenhuma dependência faltando."; $("dep-actions").innerHTML=""; setTimeout(showHome,350); return; }
  $("dep-status").textContent="Faltam "+missing.length+" dependência(s): "+missing.map(t=>t.key).join(", ")+". Instale pelo botão abaixo.";
  const acts=$("dep-actions"); acts.innerHTML="";
  const b1=document.createElement("button"); b1.className="btn primary"; b1.textContent="Instalar tudo"; b1.onclick=installAll; acts.appendChild(b1);
  const b2=document.createElement("button"); b2.className="btn ghost"; b2.textContent="Verificar novamente"; b2.onclick=runDeps; acts.appendChild(b2);
  window.__missing=missing;
}
function renderDeps(env){ const list=$("dep-list"); list.innerHTML=""; (env.tools||[]).forEach(t=>{ const row=document.createElement("div"); row.className="dep-row "+(t.ok?"ok":(t.required?"bad":"opt")); row.innerHTML=`<span class="dot"></span><b>${t.key}</b> <span class="muted">${escapeHtml(String(t.version||(t.ok?"ok":"faltando"))).slice(0,40)}</span>`+(!t.ok?`<span class="faint small">${t.required?"(obrigatória)":"(opcional)"}</span>`:""); list.appendChild(row); }); }
async function installAll(){ const missing=window.__missing||[]; $("dep-actions").innerHTML=""; $("dep-status").textContent="Instalando dependências…"; for(const t of missing){ depLog("→ Instalando "+t.key+"…"); try{ await API.deps_install(t.key); depLog("✓ "+t.key+" instalada."); }catch(e){ depLog("✗ "+t.key+": "+e);} } runDeps(); }
function depLog(m){ const el=$("dep-log"); el.textContent+=m+"\n"; el.scrollTop=el.scrollHeight; }
function showHome(){ $("screen-deps").classList.remove("active"); $("screen-home").classList.add("active"); refreshAI(); }
async function showDeps(){ $("screen-home").classList.remove("active"); $("screen-deps").classList.add("active"); await runDeps(); }
async function recheckDeps(){ try{ const env=await API.deps_detect(); const miss=(env.tools||[]).filter(t=>!t.ok).map(t=>t.key); $("dep-status2").textContent=miss.length?"Faltando: "+miss.join(", "):"✓ Todas as dependências ok"; }catch(e){ $("dep-status2").textContent="Falha: "+e; } }

/* ---------- IA ---------- */
async function autodetect(){ const key=$("key").value.trim(); if(!key) return; setAiStatus("detectando…");
  try{ const r=await API.detect_session(key); if(!r){ setAiStatus("chave não reconhecida"); $("ai-provider").textContent="Provedor: não identificado"; $("ai-model").textContent="Modelo: —"; return; }
    $("ai-provider").textContent="Provedor: "+(r.label||r.provider); $("ai-model").textContent="Modelo: "+(r.model||"—"); if(r.icon) $("ai-icon").src=r.icon; setAiStatus((r.verified?"conectado":"detectado")+(r.models&&r.models.length?" · "+r.models.length+" modelos ao vivo":""));
    await API.save_ai(key, r.provider, r.model); refreshAI(); }catch(e){ setAiStatus("falha: "+e); } }

async function testConnection(){ const key=$("key").value.trim(); if(!key){ alert("Cole uma chave de API."); return; } setAiStatus("testando…"); $("test").textContent="Testando…";
  try{ const r=await API.test_connection(key);
    if(r.ok && r.session){ $("ai-provider").textContent="Provedor: "+(r.label||r.session.provider); $("ai-model").textContent="Modelo: "+(r.session.model||"—"); if(r.icon) $("ai-icon").src=r.icon; setAiStatus("conexão OK"); refreshAI(); alert("Conexão OK\nProvedor: "+(r.label||r.session.provider)+"\nModelo: "+(r.session.model||"")+"\nResposta: "+(r.msg||"").slice(0,120)); }
    else { setAiStatus("falhou"); alert("Falha na conexão\n"+(r.msg||"")); } }
  catch(e){ setAiStatus("falhou"); alert("Falha na conexão\n"+e); } finally{ $("test").textContent="Testar conexão"; } }

function setAiStatus(s){ $("ai-status").textContent=s; }

async function refreshAI(){ try{ const s=await API.ai_session(); const conn=!!s; const txt=conn?("IA conectada · "+(s.label||s.provider)+" · "+s.model):"IA: nenhuma chave conectada";
    $("ai-badge").textContent=txt; setClass($("ai-indicator"),conn); setClass($("ai-indicator2"),conn); $("ai-indicator-text").textContent=txt; $("ai-indicator2-text").textContent=txt; }catch(e){} }
function setClass(el,on){ if(!el) return; el.classList.toggle("on",on); el.classList.toggle("off",!on); }

/* ---------- ajustes ---------- */
async function restoreSettings(){ try{ const s=await API.get_settings();
    $("setOut").value=s.output_dir||""; $("out").value=s.output_dir||""; $("fout").value=s.output_dir||"";
    setSeg("height", videoH(s.video_height)); setSeg("fheight", videoH(s.video_height)); $("setHeight").value=videoH(s.video_height);
    setSeg("duration", durVal(s.video_duration)); setSeg("fduration", durVal(s.video_duration)); $("setDuration").value=durVal(s.video_duration);
    $("setAiExpand").checked=s.ai_expand!==false; $("aiExpand").checked=s.ai_expand!==false; $("setOpenDone").checked=!!s.open_when_done; $("setNotify").checked=s.notify_done!==false; $("setLang").value=s.language||"pt"; }catch(e){} }
function videoH(v){ if(v===null||v===""||v==="max"||v==="máxima"||v==="maxima") return "max"; const n=parseInt(v); if(isNaN(n)) return "1080"; if(n<=540) return "540"; if(n<=720) return "720"; return "1080"; }
function durVal(v){ if(v===null||v===""||v==="none"||v==="sem limite"||v==="ilimitado") return "none"; const n=parseInt(v); if(isNaN(n)) return "600"; if(n<=180) return "180"; if(n<=300) return "300"; return "600"; }
function setSeg(grp,val){ const seg=document.querySelector('.seg[data-group="'+grp+'"]'); if(!seg) return; seg.querySelectorAll(".choice").forEach(c=>c.classList.toggle("active",c.dataset.value===val)); sel[grp]=val; }
async function restoreAI(){ try{ const a=await API.get_ai(); if(a.key) $("key").value=a.key; if(a.provider) $("ai-provider").textContent="Provedor: "+(a.label||a.provider); if(a.model) $("ai-model").textContent="Modelo: "+a.model; if(a.icon) $("ai-icon").src=a.icon; }catch(e){} }

async function saveSettings(){ const h=$("setHeight").value, d=$("setDuration").value; const s={ output_dir:$("setOut").value, video_height:h==="max"?null:parseInt(h), video_duration:d==="none"?null:parseInt(d), ai_expand:$("setAiExpand").checked, open_when_done:$("setOpenDone").checked, notify_done:$("setNotify").checked, language:$("setLang").value };
    await API.save_settings(s); $("out").value=s.output_dir; $("fout").value=s.output_dir; alert("Ajustes salvos."); }

/* ---------- ações ---------- */
function mapHeight(v){ return v==="max"?null:(parseInt(v)||1080); }
function mapDuration(v){ return v==="none"?null:(parseInt(v)||600); }

async function doSearch(){ const term=$("q").value.trim(); if(!term){ alert("Digite o que deseja buscar."); return; } $("log-search").textContent="";
    const h=sel.height, d=sel.duration;
    await API.save_settings({ output_dir:$("out").value, video_height:mapHeight(h), video_duration:mapDuration(d), ai_expand:$("aiExpand").checked });
    API.run_search({ term, qty:parseInt($("qty").value||"3"), media:sel.media, folder:$("out").value, lang:$("lang").value, ai_expand:$("aiExpand").checked, video_height:mapHeight(h), video_duration:mapDuration(d), target:"log-search" }); }

async function doFull(){ const text=$("script").value.trim(); if(!text){ alert("Cole um roteiro ou texto."); return; } $("log-full").textContent="";
    const session=await API.ai_session(); if(!session){ alert("Conecte uma chave de API de IA na aba Ajustes."); showTab("settings"); return; }
    const h=sel.fheight, d=sel.fduration;
    await API.save_settings({ video_height:mapHeight(h), video_duration:mapDuration(d) });
    API.run_full({ text, folder:$("fout").value, qty:parseInt($("fqty").value||"2"), media:sel.fmedia, target:"log-full" }); }

function debounce(fn,ms){ let t; return (...a)=>{ clearTimeout(t); t=setTimeout(()=>fn(...a),ms); }; }
function escapeHtml(s){ return s.replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
