const groups=[['platform','Platform'],['media_type','Media type'],['environment','Environment'],['geography','Geography'],['categories','Content category'],['languages','Language'],['affinity','Affinity'],['gender','Gender'],['age','Age band'],['income','Household income'],['video_quality_tier','Inventory quality'],['cpm_quality_status','Pricing quality'],['advertising_eligibility','Advertising eligibility'],['data_confidence','Data confidence']];
let options={},draft={},active={},items=[],verifiedInventoryData=null,candidateMode=false;
let inventoryMode='real',shortlistMode=false,shortlistEntries=[],shortlistError='';
let inventoryRequest=0,modeRequest=0;
const modeFilters={real:{draft:{},active:{}},demo:{draft:{},active:{}}};
const $=s=>document.querySelector(s);
const fmt=n=>n==null||!Number.isFinite(Number(n))?'—':Number(n)>=1e6?(Number(n)/1e6).toFixed(2).replace(/0+$/,'').replace(/\.$/,'')+'M':Number(n)>=1e3?(Number(n)/1e3).toFixed(0)+'K':String(n);
const rupee=n=>n==null?'—':'₹'+Number(n).toLocaleString('en-IN',{maximumFractionDigits:0});
async function apiJSON(url,options){
    const response=await fetch(url,options);
    let data;
    try{data=await response.json()}catch(error){throw new Error(`The server returned an unreadable response (${response.status}).`)}
    if(!response.ok)throw new Error(data.detail||data.error||`Request failed (${response.status}).`);
    return data;
}
async function init(){
    try{
        options=await apiJSON('/api/options');
        try{shortlistEntries=window.SpendOptixShortlist.load(window.localStorage)}
        catch(error){shortlistError=error.message}
        renderFilters();
        syncShortlistCount();
        if(shortlistError)showShortlistNotice(`Shortlist storage issue: ${shortlistError}`);
        updateModeButtons();
        await load();
    }catch(error){
        $('#summary').textContent=`Unable to load inventory: ${error.message}`;
        $('#empty').hidden=false;
        $('#empty p').textContent=`The inventory could not be loaded: ${error.message}`;
    }
}
function renderFilters(){const root=$('#filter-groups');root.innerHTML='';groups.forEach(([key,label])=>{const vals=options[key==='affinity'?'affinities':key]||[];const wrap=document.createElement('details');wrap.className='filter-group';wrap.open=['platform','media_type','environment','geography','languages','gender','age'].includes(key);const selected=draft[key]||[];wrap.innerHTML=`<summary>${label}<span>${selected.length?selected.length+' selected':'All'} </span></summary><div class="options">${vals.map(v=>`<label><input type="checkbox" data-key="${key}" value="${v}" ${selected.includes(v)?'checked':''}><span>${v}</span></label>`).join('')}</div>`;root.append(wrap)});const price=document.createElement('div');price.className='price-filter';price.innerHTML=`<b>Rate-card CPM (₹)</b><div><label>Minimum<input id="cpm-min" type="number" min="0" placeholder="0" value="${draft.cpm_min??''}"></label><label>Maximum<input id="cpm-max" type="number" min="0" placeholder="Any" value="${draft.cpm_max??''}"></label></div><b class="price-subhead">Floor CPM (₹)</b><div><label>Minimum<input id="floor-min" type="number" min="0" placeholder="0" value="${draft.floor_min??''}"></label><label>Maximum<input id="floor-max" type="number" min="0" placeholder="Any" value="${draft.floor_max??''}"></label></div>`;root.append(price);root.querySelectorAll('input[type=checkbox]').forEach(el=>el.addEventListener('change',()=>{const k=el.dataset.key;draft[k]??=[];draft[k]=el.checked?[...draft[k],el.value]:draft[k].filter(x=>x!==el.value);const s=el.closest('details').querySelector('summary span');s.textContent=draft[k].length?draft[k].length+' selected':'All'}));}
function filterParams(filters=active){const p=new URLSearchParams();Object.entries(filters).forEach(([key,value])=>{if(Array.isArray(value))value.forEach(item=>p.append(key==='affinities'?'affinity':key,item));else if(value!==''&&value!=null)p.set(key,value)});return p;}
function params(){const p=filterParams();p.set('sort',$('#sort').value);p.set('direction',$('#sort').value==='cpm'||$('#sort').value==='floor'?'asc':'desc');return p;}
function demoParams(){const p=filterParams();p.set('sort_by',$('#demo-sort').value);p.set('sort_direction',$('#demo-sort-direction').value);return p;}
function updateModeButtons(){
    $('#mode-real').classList.toggle('active',inventoryMode==='real');
    $('#mode-demo').classList.toggle('active',inventoryMode==='demo');
    $('#mode-real').setAttribute('aria-pressed',String(inventoryMode==='real'));
    $('#mode-demo').setAttribute('aria-pressed',String(inventoryMode==='demo'));
    $('#nav-discover').classList.toggle('active',!shortlistMode);
    $('#nav-shortlist').classList.toggle('active',shortlistMode);
    if(shortlistMode){
        $('#nav-discover').removeAttribute('aria-current');
        $('#nav-shortlist').setAttribute('aria-current','page');
    }else{
        $('#nav-discover').setAttribute('aria-current','page');
        $('#nav-shortlist').removeAttribute('aria-current');
    }
    document.body.classList.toggle('shortlist-open',shortlistMode);
    document.body.classList.toggle('demo-mode',inventoryMode==='demo');
}
function renderZeroResults(data){
    const show=data.count===0||data.planning_eligible_count===0;
    $('#zero-eligible').hidden=!show;
    $('#zero-result-details').hidden=false;
    $('#zero-explore').hidden=false;
    $('#zero-open-demo').hidden=false;
    $('#explore-candidates').hidden=false;
    $('#loosen').hidden=false;
    if(!show)return;
    const empty=data.count===0;
    $('#zero-eligible-title').textContent=empty
        ?'No exact matches; your campaign filters remain applied'
        :'Matching records are not planning-eligible';
    $('#zero-eligible-message').textContent=empty
        ?'No source records satisfy every selected constraint. Filters have not been relaxed.'
        :`${data.count} source records match, but none has verified/conditional advertising eligibility and a supported CPM.`;
    const summary=data.zero_results||{};
    $('#zero-result-summary').textContent=
        `${Number(summary.source_records_evaluated||0)} source records evaluated · `+
        `${Number(summary.matching_source_records||0)} exact matches · `+
        `${Number(summary.records_not_planning_eligible_in_source||0)} source records not planning-eligible · `+
        `${Number(summary.records_with_known_filter_mismatch||0)} with known source-value mismatches · `+
        `${Number(summary.records_with_missing_filter_evidence||0)} with missing filter evidence`;
    const gaps=(summary.evidence_gaps||[]).map(gap=>
        `<li><b>${esc(gap.label)}</b> · ${Number(gap.missing_evidence_record_count||0)} records (${esc(gap.scope||'source inventory')}): ${esc(gap.explanation)} Evidence needed: ${esc(gap.evidence_needed)}</li>`
    ).join('');
    $('#zero-result-gaps').innerHTML=gaps||'<li>No specific evidence gap was identified for the current filter set.</li>';
    $('#zero-counts-note').textContent=summary.counts_note||'Evidence counts can overlap; no filters were changed.';
    const diagnostics=(summary.exclusion_diagnostics||[]).map(item=>
        `<li><b>${esc(item.property_name)}</b> · ${esc(item.video_quality_tier)} · ${esc(item.advertising_eligibility)}<br>${(item.reasons||[]).map(esc).join(' ')}</li>`
    ).join('');
    $('#zero-result-diagnostics').innerHTML=diagnostics||'<li>No record-level exclusion explanations are available.</li>';
}
function showInventoryLoadError(message){
    candidateMode=false;
    items=[];
    $('#rows').innerHTML='';
    $('#summary').textContent=`Inventory could not be loaded: ${message}`;
    $('#count').textContent='—';
    $('#avg').textContent='—';
    $('#reach').textContent='—';
    document.querySelector('.stats .stat:nth-child(4) strong').textContent='—';
    $('#candidate-banner').hidden=true;
    $('#demo-banner').hidden=true;
    $('#zero-eligible').hidden=true;
    $('#empty').hidden=false;
    $('#empty b').textContent='Inventory unavailable';
    $('#empty p').textContent=`Request failed: ${message}`;
    $('#foot-count').textContent='';
}
async function load(){
    if(shortlistMode)return renderShortlist();
    if(inventoryMode==='demo')return loadDemo();
    const requestId=++inventoryRequest;
    let data;
    try{data=await apiJSON('/api/inventory?'+params())}
    catch(error){if(requestId!==inventoryRequest||inventoryMode!=='real'||shortlistMode)return;showInventoryLoadError(error.message);return}
    if(requestId!==inventoryRequest||inventoryMode!=='real'||shortlistMode)return;
    candidateMode=false;
    verifiedInventoryData=data;
    items=data.items;
    $('#candidate-banner').hidden=true;
    $('#demo-banner').hidden=true;
    $('#demo-sort-wrap').hidden=true;
    $('#real-sort-control').hidden=false;
    $('#shortlist-controls').hidden=true;
    $('#shortlist-notice').hidden=!shortlistError;
    if(shortlistError)$('#shortlist-notice').textContent=`Shortlist storage issue: ${shortlistError}`;
    $('#inventory-table').classList.remove('exploratory');
    $('#inventory-table').classList.remove('demo-inventory');
    renderZeroResults(data);
    $('.sort').hidden=false;
    document.querySelector('.result-head h2').textContent='Source inventory records';
    document.querySelector('h1').textContent='Discover inventory';
    renderInventoryHead(false);
    const statLabels=document.querySelectorAll('.stats .stat>span');
    statLabels[0].textContent='Matching source records';
    statLabels[1].textContent='Average CPM (eligible only)';
    statLabels[2].textContent='Verified combined reach';
    statLabels[3].textContent='Canonical properties';
    $('#count').textContent=data.count;
    $('#avg').textContent=rupee(data.average_cpm);
    $('#reach').textContent=data.combined_reach==null?'Unavailable':fmt(data.combined_reach);
    document.querySelector('.stats .stat:nth-child(1) small').textContent=`${data.planning_eligible_count} planning-eligible`;
    document.querySelector('.stats .stat:nth-child(2) small').textContent='No supported price unless eligibility and CPM are evidenced';
    document.querySelector('.stats .stat:nth-child(3) small').textContent='No audience totals without verified metrics and overlap evidence';
    document.querySelector('.stats .stat:nth-child(4) strong').textContent=data.canonical_property_count;
    document.querySelector('.stats .stat:nth-child(4) small').textContent=`${data.source_record_count} source rows preserved`;
    document.querySelector('.table-foot span:last-child').textContent='Reach estimates require verified audience and overlap evidence.';
    document.querySelector('.side-bottom').innerHTML=`<div class="live-dot"></div> Supplied inventory rows<br><small>${data.source_record_count} rows · ${data.canonical_property_count} candidate entities</small>`;
    document.querySelector('.status').textContent='DATA EVIDENCE: INSUFFICIENT';
    document.querySelector('footer span').textContent='Audience metrics, taxonomy, pricing provenance, and advertising eligibility require source verification.';
    document.querySelector('header p').textContent='Review supplied inventory records with explicit evidence and quality limitations.';
    document.querySelector('.result-head h2').textContent='Source inventory records';
    document.querySelector('#sort option[value="reach"]').textContent='Verified reach';
    document.querySelector('#sort option[value="users"]').textContent='Supplied count (not MAU) ↓';
    $('#campaign-budget').max='1000000000';
    document.querySelector('thead th:nth-child(7)').textContent='SUPPLIED COUNT · UNKNOWN METRIC';
    $('#summary').textContent=`${data.count} source records match · ${data.planning_eligible_count} planning-eligible · verified reach unavailable`;
    $('#foot-count').textContent=`${data.count} matching source records`;
    $('#filter-state').textContent=Object.values(active).filter(v=>Array.isArray(v)?v.length:v!==''&&v!=null).length+' active filter groups';
    $('#empty').hidden=!!data.count;
    $('#empty b').textContent='No matching properties';
    $('#empty p').textContent=data.count?'':(data.no_match_explanation||['No source records satisfy every selected constraint. Filters have not been relaxed.']).join(' ');
    $('#export-inventory').href='/api/export';
    renderInventoryRows(items,false);
    renderChips();
    updateModeButtons();
}
async function loadDemo(){
    const requestId=++inventoryRequest;
    let data;
    try{data=await apiJSON('/api/demo/inventory?'+demoParams())}
    catch(error){if(requestId!==inventoryRequest||inventoryMode!=='demo'||shortlistMode)return;showInventoryLoadError(error.message);return}
    if(requestId!==inventoryRequest||inventoryMode!=='demo'||shortlistMode)return;
    candidateMode=false;
    items=data.items;
    $('#candidate-banner').hidden=true;
    $('#zero-eligible').hidden=!(data.count===0||data.planning_eligible_count===0);
    $('#zero-eligible-title').textContent=data.count===0
        ?'No synthetic demo records match these exact filters'
        :'No demo records match under the synthetic planning assumptions';
    $('#zero-eligible-message').textContent=
        `${data.count} fictional records match; no constraints were relaxed. The demo is isolated from real inventory.`;
    $('#zero-result-summary').textContent='';
    $('#zero-result-details').hidden=true;
    $('#zero-explore').hidden=true;
    $('#zero-open-demo').hidden=true;
    $('#explore-candidates').hidden=true;
    $('#loosen').hidden=true;
    $('#demo-banner').hidden=false;
    $('#demo-label').textContent=data.demo_label;
    $('#demo-warning').textContent=data.warning;
    $('#real-sort-control').hidden=true;
    $('#demo-sort-wrap').hidden=false;
    $('#shortlist-controls').hidden=true;
    $('.sort').hidden=true;
    $('#inventory-table').classList.remove('exploratory');
    $('#inventory-table').classList.add('demo-inventory');
    document.querySelector('.result-head h2').textContent='Synthetic demo inventory';
    document.querySelector('h1').textContent='Discover inventory';
    renderInventoryHead(false);
    const statLabels=document.querySelectorAll('.stats .stat>span');
    statLabels[0].textContent='Matching demo records';
    statLabels[1].textContent='Average assumed CPM';
    statLabels[2].textContent='Unique reach unavailable';
    statLabels[3].textContent='Synthetic entities';
    $('#count').textContent=data.count;
    $('#avg').textContent=rupee(data.average_cpm);
    $('#reach').textContent='Unavailable';
    document.querySelector('.stats .stat:nth-child(1) small').textContent=`${data.planning_eligible_count} demo-eligible under synthetic assumptions`;
    document.querySelector('.stats .stat:nth-child(2) small').textContent='Assumptions only · not quotes';
    document.querySelector('.stats .stat:nth-child(3) small').textContent='Audience overlap is unmeasured';
    document.querySelector('.stats .stat:nth-child(4) strong').textContent=data.canonical_property_count;
    document.querySelector('.stats .stat:nth-child(4) small').textContent=`${data.demo_record_count} fictional demo records`;
    document.querySelector('.side-bottom').innerHTML=`<div class="live-dot demo-dot"></div> Synthetic demo data<br><small>${data.demo_record_count} fictional records · isolated from real inventory</small>`;
    document.querySelector('.status').textContent='SYNTHETIC DEMO ONLY';
    document.querySelector('header p').textContent='Illustrative workflow only; fictional values are not real audience or publisher metrics.';
    document.querySelector('footer span').textContent='Synthetic assumptions only. No actual publisher eligibility, audience, pricing, or unique reach is claimed.';
    document.querySelector('.table-foot span:last-child').textContent='Synthetic audience assumptions are not unique reach or audited delivery.';
    $('#campaign-budget').max='1000000000';
    $('#summary').textContent=`${data.count} of ${data.demo_record_count} synthetic records match · ${data.planning_eligible_count} demo-eligible assumptions`;
    $('#foot-count').textContent=`${data.count} matching synthetic demo records`;
    $('#filter-state').textContent=Object.values(active).filter(v=>Array.isArray(v)?v.length:v!==''&&v!=null).length+' active filter groups';
    $('#empty').hidden=!!data.count;
    $('#empty b').textContent='No matching demo records';
    $('#empty p').textContent=data.count?'':data.no_match_explanation.join(' ');
    $('#export-inventory').href='/api/demo/export?'+filterParams().toString();
    renderInventoryRows(items,false);
    renderChips();
    updateModeButtons();
}
function renderInventoryHead(exploratory){
    const audienceHeading=shortlistMode?'AUDIENCE / SOURCE COUNT':inventoryMode==='demo'?'SYNTHETIC AUDIENCE ESTIMATE':'SUPPLIED COUNT';
    const columns=['PROPERTY','TYPE','MEDIA','LANGUAGES','CPM','FLOOR',audienceHeading];
    if(exploratory)columns.push('EXPLORATORY RELEVANCE');
    columns.push('SHORTLIST','');
    $('#inventory-head').innerHTML=columns.map(label=>`<th>${label}</th>`).join('');
}
function renderInventoryRows(rows,exploratory){
    items=rows;
    renderInventoryHead(exploratory);
    $('#rows').innerHTML='';
    rows.forEach(r=>{
        const tr=document.createElement('tr');
        const demo=!!r.demo_mode;
        const scope=r.shortlist_scope||(demo?'demo':'real');
        const identifier=r.source_record_id||r.id;
        const taxonomy=(r.media_type||[]).filter(Boolean).join(', ')||'Unknown';
        const languages=(r.languages||[]).filter(Boolean).join(', ')||'Unknown';
        const audienceValue=demo?r.demo_estimated_audience:r.reported_monthly_users;
        const audienceLabel=demo?'Synthetic assumption · not unique reach':'Unknown metric · not reach';
        const cpmStatus=demo?'Synthetic assumption':r.cpm_quality_status;
        const floorStatus=demo?'Synthetic assumption':r.floor_cpm_quality_status||'Unknown';
        const relevance=(r.exploratory_relevance||[]).map(label=>`<span class="relevance-tag">${esc(label)}</span>`).join('');
        const evidenceBadges=(r.exploratory_evidence||[]).map(entry=>`<span class="evidence-tag evidence-${evidenceKind(entry.status)}" title="${esc(entry.explanation)}">${esc(entry.status)}</span>`).join('');
        const evidenceDetails=(r.exploratory_evidence||[]).map(entry=>`<li><b>${esc(entry.status)}:</b> ${esc((entry.fields||[]).join(', '))}. ${esc(entry.explanation)}</li>`).join('');
        const limitations=(r.exploratory_limitations||[]).map(reason=>`<li>${esc(reason)}</li>`).join('');
        const relevanceCell=exploratory?`<td class="relevance-cell"><div class="relevance-labels">${relevance}</div><div class="evidence-badges">${evidenceBadges}</div><details class="candidate-limitations"><summary>Evidence details and limitations</summary><ul>${evidenceDetails}${limitations}</ul></details></td>`:'';
        const badge=demo
            ?'<span class="demo-badge">Synthetic only</span>'
            :exploratory?`<span class="candidate-badge">${esc(r.candidate_status)}</span>`:'';
        const propertySub=demo
            ?`${esc(r.id)} · fictional`
            :exploratory?`${esc(r.source_record_id)} · ${esc(r.relationship_status)}`:`${esc(r.canonical_property_name)} · ${esc(r.relationship_status)} · ${esc(r.data_quality_label)}`;
        const isSaved=shortlistEntries.some(entry=>entry.key===window.SpendOptixShortlist.recordKey(r,scope));
        const shortlistText=shortlistMode||isSaved?'Remove from shortlist':'Add to shortlist';
        tr.innerHTML=`<td><b>${esc(r.property_name)}</b>${badge}<small class="sub">${propertySub}</small></td><td><span class="tag">${esc(r.type)}</span></td><td><span class="tiny-tag">${esc(taxonomy)}</span></td><td>${esc(languages)}<small class="sub">${demo?'Synthetic assumption':exploratory?'Unverified':'Evidence unverified'}</small></td><td>${rupee(r.cpm_inr)}<small class="sub">${esc(cpmStatus)}</small></td><td>${rupee(r.floor_cpm_inr)}<small class="sub">${esc(floorStatus)}</small></td><td><b>${fmt(audienceValue)}</b><small class="sub">${audienceLabel}</small></td>${relevanceCell}<td><button class="view shortlist-toggle" type="button" data-record-id="${esc(identifier)}" data-scope="${scope}" aria-label="${shortlistText} ${esc(r.property_name)}">${shortlistText}</button></td><td><button class="view detail-view" type="button" data-id="${esc(r.id)}">View ↗</button></td>`;
        $('#rows').append(tr);
    });
    $('#rows').querySelectorAll('.detail-view').forEach(button=>button.onclick=()=>openDetail(button.dataset.id));
    $('#rows').querySelectorAll('.shortlist-toggle').forEach(button=>button.onclick=()=>{
        const record=items.find(item=>
            (item.source_record_id||item.id)===button.dataset.recordId&&
            (item.demo_mode?'demo':'real')===button.dataset.scope
        );
        if(record)toggleShortlist(record,button.dataset.scope);
    });
}
function syncShortlistCount(){
    $('#shortlist-count').textContent=shortlistEntries.length;
    $('#nav-shortlist').setAttribute('aria-label',`Shortlist, ${shortlistEntries.length} saved records`);
}
function showShortlistNotice(message){
    const notice=$('#shortlist-notice');
    notice.textContent=message;
    notice.hidden=!message;
}
function saveShortlist(next){
    try{
        window.SpendOptixShortlist.save(window.localStorage,next);
        shortlistEntries=next;
        shortlistError='';
        showShortlistNotice('');
        syncShortlistCount();
        return true;
    }catch(error){
        shortlistError=error.message;
        showShortlistNotice(`Shortlist could not be saved: ${error.message}`);
        $('#shortlist-status').textContent=`Shortlist could not be saved: ${error.message}`;
        return false;
    }
}
function toggleShortlist(record,scope){
    try{
        const next=window.SpendOptixShortlist.toggle(shortlistEntries,record,scope);
        if(!saveShortlist(next))return;
        if(shortlistMode)renderShortlist();
        else renderInventoryRows(items,candidateMode);
    }catch(error){
        shortlistError=error.message;
        showShortlistNotice(`Shortlist could not be updated: ${error.message}`);
        $('#shortlist-status').textContent=`Shortlist could not be updated: ${error.message}`;
    }
}
function renderShortlist(){
    inventoryRequest++;
    shortlistMode=true;
    candidateMode=false;
    updateModeButtons();
    $('#filter-panel').hidden=true;
    $('#shortlist-controls').hidden=false;
    $('#shortlist-status').textContent=shortlistError
        ?`Shortlist storage issue: ${shortlistError}`
        :'Saved only in this browser. Real and synthetic demo records remain clearly labeled.';
    $('#candidate-banner').hidden=true;
    $('#demo-banner').hidden=true;
    $('#zero-eligible').hidden=true;
    $('#shortlist-controls').hidden=false;
    $('#real-sort-control').hidden=true;
    $('#demo-sort-wrap').hidden=true;
    $('#chips').hidden=true;
    $('.sort').hidden=true;
    $('#empty').hidden=shortlistEntries.length>0;
    $('#empty b').textContent='Your shortlist is empty';
    $('#empty p').textContent='Return to inventory and save records you want to compare later.';
    $('#explore-candidates').hidden=true;
    $('#loosen').hidden=true;
    $('#summary').textContent=`${shortlistEntries.length} saved record${shortlistEntries.length===1?'':'s'} · browser-local only`;
    $('#foot-count').textContent=`${shortlistEntries.length} locally saved records`;
    document.querySelector('.result-head h2').textContent='Shortlist';
    document.querySelector('h1').textContent='Shortlist';
    document.querySelector('header p').textContent='Saved records are kept in this browser and never added to campaign planning.';
    document.querySelector('.status').textContent='BROWSER-LOCAL SHORTLIST';
    document.querySelector('footer span').textContent='Shortlisted rows are snapshots for review; they do not change source data, filters, or planning eligibility.';
    const saved=shortlistEntries.map(entry=>({
        ...entry.record,
        shortlist_scope:entry.scope,
    }));
    renderInventoryRows(saved,false);
}
function openShortlist(){
    shortlistMode=true;
    $('#filter-panel').hidden=true;
    $('#chips').hidden=true;
    $('#empty').hidden=true;
    $('#explore-candidates').hidden=true;
    $('#loosen').hidden=true;
    renderShortlist();
}
function returnToInventory(){
    if(shortlistMode){
        shortlistMode=false;
        $('#filter-panel').hidden=false;
        $('#chips').hidden=false;
        $('#explore-candidates').hidden=false;
        $('#loosen').hidden=false;
        $('#shortlist-controls').hidden=true;
        updateModeButtons();
    }
    load();
}
function clearShortlist(){
    if(saveShortlist([]))renderShortlist();
}
async function switchMode(nextMode){
    if(!['real','demo'].includes(nextMode)||nextMode===inventoryMode)return;
    const requestId=++modeRequest;
    const previousMode=inventoryMode;
    modeFilters[inventoryMode]={draft:structuredClone(draft),active:structuredClone(active)};
    inventoryMode=nextMode;
    draft=structuredClone(modeFilters[inventoryMode].draft);
    active=structuredClone(modeFilters[inventoryMode].active);
    shortlistMode=false;
    candidateMode=false;
    aiProposal=null;
    aiProposalReviewed=false;
    aiProposalApplied=false;
    $('#ai-output').hidden=true;
    $('#ai-status').textContent='Suggestions require your approval.';
    $('#filter-panel').hidden=false;
    $('#shortlist-controls').hidden=true;
    $('#chips').hidden=false;
    updateModeButtons();
    invalidateCampaignPlan();
    try{
        options=await apiJSON(inventoryMode==='demo'?'/api/demo/options':'/api/options');
    }catch(error){
        if(requestId!==modeRequest)return;
        inventoryMode=previousMode;
        draft=structuredClone(modeFilters[inventoryMode].draft);
        active=structuredClone(modeFilters[inventoryMode].active);
        updateModeButtons();
        $('#summary').textContent=`Could not switch inventory mode: ${error.message}`;
        return;
    }
    if(requestId!==modeRequest||inventoryMode!==nextMode)return;
    renderFilters();
    load();
}
function evidenceKind(status){return({'Known from source':'known','Estimated':'estimated','Unverified':'unverified','Unknown':'unknown','Potential overlap':'overlap'})[status]||'unknown';}
function candidateParams(){
    const p=filterParams();
    p.set('sort_by',$('#candidate-sort').value);
    p.set('sort_direction',$('#candidate-sort-direction').value);
    return p;
}
async function fetchCandidates(){
    const data=await apiJSON('/api/candidates?'+candidateParams());
    if(data.exploratory!==true||!Array.isArray(data.items))throw new Error('The server returned an invalid exploratory inventory response.');
    return data;
}
function renderCandidateView(data){
    candidateMode=true;
    $('#demo-banner').hidden=true;
    $('#demo-sort-wrap').hidden=true;
    $('#real-sort-control').hidden=true;
    $('#shortlist-controls').hidden=true;
    $('#chips').hidden=false;
    document.querySelector('.result-head h2').textContent='Exploratory candidate inventory';
    $('#summary').textContent=`${data.source_record_count} exploratory source records · not confirmed campaign matches`;
    $('#candidate-warning').textContent=`${data.warning} Active campaign filters still return ${verifiedInventoryData?.count??0} source matches and ${verifiedInventoryData?.planning_eligible_count??0} planning-eligible records.`;
    $('#candidate-count-explanation').textContent=data.entity_note;
    $('#candidate-banner').hidden=false;
    $('#zero-eligible').hidden=true;
    $('#empty').hidden=true;
    $('.sort').hidden=true;
    $('#inventory-table').classList.add('exploratory');
    $('#foot-count').textContent=`${data.source_record_count} exploratory source records · campaign filters unchanged`;
    renderInventoryRows(data.items,true);
}
async function showCandidates(){
    const requestId=++inventoryRequest;
    const buttons=document.querySelectorAll('.explore-action');
    buttons.forEach(button=>button.disabled=true);
    try{
        const data=await fetchCandidates();
        if(requestId!==inventoryRequest||inventoryMode!=='real'||shortlistMode)return;
        renderCandidateView(data);
    }catch(error){
        if(requestId!==inventoryRequest||shortlistMode)return;
        $('#summary').textContent=`Exploratory inventory could not be loaded: ${error.message}`;
    }finally{
        buttons.forEach(button=>button.disabled=false);
    }
}
async function refreshCandidateSort(){
    if(!candidateMode)return;
    const requestId=++inventoryRequest;
    const selects=document.querySelectorAll('#candidate-sort,#candidate-sort-direction');
    selects.forEach(select=>select.disabled=true);
    try{
        const data=await fetchCandidates();
        if(requestId!==inventoryRequest||!candidateMode||shortlistMode)return;
        renderCandidateView(data);
    }catch(error){
        if(requestId!==inventoryRequest||shortlistMode)return;
        $('#summary').textContent=`Exploratory sorting failed: ${error.message}`;
    }finally{
        selects.forEach(select=>select.disabled=false);
    }
}
function renderChips(){const c=$('#chips');c.innerHTML='';Object.entries(active).forEach(([k,v])=>{(Array.isArray(v)?v:[v]).filter(Boolean).forEach(x=>{const b=document.createElement('button');b.className='chip';b.textContent=(groups.find(g=>g[0]===k)?.[1]||k)+': '+x+' ×';b.onclick=()=>{if(Array.isArray(active[k]))active[k]=active[k].filter(z=>z!==x);else delete active[k];draft=structuredClone(active);renderFilters();invalidateCampaignPlan();load()};c.append(b)})})}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function openDetail(id){
    const r=items.find(x=>x.id===id);
    if(!r)return;
    const isDemo=!!r.demo_mode;

    const bars=(obj)=>obj&&typeof obj==='object'?Object.entries(obj).map(([k,v])=>`
        <div class="split">
            <div><span>${esc(k)}</span><b>${v}%</b></div>
            <div class="track"><i style="width:${v}%"></i></div>
            <small>${isDemo?fmt(Math.round(r.demo_estimated_audience*v/100))+' synthetic estimate':fmt(r.monthly_users==null?null:Math.round(r.monthly_users*v/100))+' supplied count'}</small>
        </div>`).join(''):'<p class="muted">Unavailable: no measured audience segment data was supplied.</p>';

    const provenanceFields=[
        ['property_name','Property name'],
        ['source_record_id','Source record ID'],
        ['canonical_property_id','Canonical property ID'],
        ['relationship_status','Entity relationship'],
        ['type','Inventory type'],
        ['cpm_inr','Rate-card CPM'],
        ['cpm_quality_status','CPM quality'],
        ['monthly_users','Supplied monthly_users count'],
        ['audience_metric_type','Audience metric type'],
        ['audience_geography','Audience geography'],
        ['audience_source','Audience source'],
        ['audience_as_of_date','Audience as-of date'],
        ['platform','Platform'],
        ['media_type','Media type'],
        ['environment','Environment'],
        ['geography','Geography'],
        ['categories','Content category'],
        ['languages','Languages'],
        ['floor_cpm_inr','Floor CPM'],
        ['advertising_eligibility','Advertising eligibility'],
        ['gender','Gender distribution'],
        ['age','Age distribution'],
        ['income','Household income'],
        ['metro_share','Top 8 metro share'],
        ['affinities','Audience affinities'],
        ['video_quality_tier','Video quality'],
        ['data_quality_score','Data quality score']
    ];

    const fieldMeta=r.field_provenance||{};

    const provenanceHtml=provenanceFields.map(([key,label])=>{
        const p=fieldMeta[key];
        if(!p)return '';
        return `
        <div class="provenance-row">
            <div class="provenance-heading">
                <b>${esc(label)}</b>
                <span class="tag">${esc(p.status||'Unspecified')}</span>
                <span class="tiny-tag">${esc(p.confidence||'Not stated')} confidence</span>
            </div>
            <p>${esc(p.method||'Method not documented.')}</p>
            <small><b>Source:</b> ${esc(p.source||'Not specified')}</small>
            <small><b>Limitation:</b> ${esc(p.limitations||'Not specified')}</small>
        </div>`;
    }).join('');

    $('#detail').innerHTML=`
        <div class="eyebrow">PROPERTY INTELLIGENCE / ${esc(r.type)}</div>
        <h2>${esc(r.property_name)}</h2>
        <p class="muted">Canonical entity: ${esc(r.canonical_property_name)} · ${esc(r.relationship_status)}</p>

        <div class="detail-kpis">
            <div><small>Unique audience reach</small><b>Unavailable</b></div>
            <div><small>${isDemo?'Synthetic audience estimate':'Supplied count · metric unknown'}</small><b>${fmt(isDemo?r.demo_estimated_audience:r.reported_monthly_users)}</b></div>
            <div><small>${isDemo?'Synthetic CPM assumption':'Supplied CPM · '+esc(r.cpm_quality_status)}</small><b>${rupee(r.cpm_inr)}</b></div>
            <div><small>${isDemo?'Synthetic floor assumption':'Modeled floor CPM'}</small><b>${rupee(r.floor_cpm_inr)}</b></div>
        </div>

        <h3>Inventory profile</h3>
        <div class="meta-grid">
            <div><small>Platforms</small><b>${esc((r.platform||[]).join(', '))}</b></div>
            <div><small>Environment</small><b>${esc((r.environment||[]).join(', '))}</b></div>
            <div><small>Media type</small><b>${esc((r.media_type||[]).join(', '))}</b></div>
            <div><small>Geography</small><b>${esc((r.geography||[]).join(', '))}</b></div>
            <div><small>Categories</small><b>${esc((r.categories||[]).join(', '))}</b></div>
            <div><small>Languages</small><b>${esc((r.languages||[]).join(', '))}</b></div>
        </div>

        <h3>Planning suitability</h3>
        <div class="method">
            <b>${isDemo?'Demo-only eligibility assumption':`${esc(r.advertising_eligibility)} · not planning-eligible`}</b>
            <p>${esc(r.advertising_eligibility_reason)}</p>
            <b>Audience</b>
            <p>${esc(r.audience_metric_type)} · ${esc(r.audience_geography)} · ${esc(r.audience_limitation)}</p>
            <b>Relationship / overlap</b>
            <p>${esc(r.relationship_reason)}</p>
        </div>

        <h3>Video inventory quality</h3>
        <div class="method">
            <b>${esc(r.video_quality_tier)}</b>
            <p>${esc(r.video_quality.method)}</p>
            <p>Status: ${esc(r.video_quality.status)} · Confidence: ${esc(r.video_quality.confidence)}</p>
            ${r.video_quality.evidence.map(e=>`
                <p><a href="${esc(e.url)}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a> · ${esc(e.supports)}</p>
            `).join('')}
        </div>

        <h3>Audience segments <em>${isDemo?'Synthetic assumptions only':'Unavailable'}</em></h3>
        ${bars(r.gender)}
        <h3>Audience affinities</h3>
        <div class="affinities">${(r.affinities||[]).length?r.affinities.map(x=>`<span>${esc(x)}</span>`).join(''):'<span>Unavailable</span>'}</div>

        <h3>Data quality · ${esc(r.data_quality_label)}${isDemo?'':' ('+r.data_quality_score+'/100)'}</h3>
        <div class="method">
            ${Object.entries(r.data_quality_score_components||{}).map(([name,value])=>`<p><b>${esc(name.replaceAll('_',' '))}</b>: ${value.score}/${value.max} · ${esc(value.reason)}</p>`).join('')}
            <p>${(r.data_limitations||[]).map(esc).join(' ')}</p>
        </div>

        <h3>Data provenance</h3>
        <p class="muted">${isDemo?'Every field is a synthetic assumption, not an actual publisher source.':'Unknown values are left unavailable; existing source values are preserved without treating them as verified.'}</p>
        <details class="provenance-details">
            <summary>Inspect field-level sources and limitations (${provenanceFields.length} fields)</summary>
            <div class="provenance-list">${provenanceHtml}</div>
        </details>

        ${r.exploratory_candidate?`
            <div class="candidate-detail-warning">
                <b>${esc(r.candidate_status)}</b>
                <p>Not a confirmed campaign match or buying recommendation.</p>
                <ul>${(r.exploratory_limitations||[]).map(reason=>`<li>${esc(reason)}</li>`).join('')}</ul>
            </div>`:''}

        <div class="warning">
            ${isDemo
                ?'Fictional demo record only. Values do not describe an actual publisher, audience, quote, or advertising approval.'
                :'No verified audience or advertising eligibility data is supplied. Do not use the reported count as MAU or reach. Related records are not added as unique audience without overlap evidence.'}
        </div>`;
    $('#overlay').classList.add('show');
}
$('#apply').onclick=()=>{
    active=structuredClone(draft);
    aiProposalApplied=aiProposalReviewed;
    [['cpm_min','cpm-min'],['cpm_max','cpm-max'],['floor_min','floor-min'],['floor_max','floor-max']].forEach(([key,id])=>{
        const value=$('#'+id).value;
        if(value!=='')active[key]=value;else delete active[key];
    });
    invalidateCampaignPlan();
    load();
};
$('#clear').onclick=()=>{
    draft={};active={};aiProposalApplied=false;aiProposalReviewed=false;
    renderFilters();invalidateCampaignPlan();load();
};
$('#sort').onchange=load;
$('#demo-sort').onchange=load;
$('#demo-sort-direction').onchange=load;
$('#close').onclick=()=>$('#overlay').classList.remove('show');
$('#overlay').onclick=e=>{if(e.target.id==='overlay')$('#overlay').classList.remove('show')};
$('#loosen').onclick=()=>{
    ['gender','age','income','affinity'].forEach(key=>{delete draft[key];delete active[key]});
    renderFilters();invalidateCampaignPlan();load();
};
$('#nav-discover').addEventListener('click',returnToInventory);
$('#nav-shortlist').addEventListener('click',openShortlist);
$('#shortlist-return').addEventListener('click',returnToInventory);
$('#shortlist-clear').addEventListener('click',clearShortlist);
$('#mode-real').addEventListener('click',()=>switchMode('real'));
$('#mode-demo').addEventListener('click',()=>switchMode('demo'));
$('#demo-sample-brief').addEventListener('click',async()=>{
    const brief='Reach women aged 25–34 in metro cities across India, using Hindi and English premium video inventory, with a maximum CPM of ₹250. Prioritize OTT and CTV environments.';
    $('#ai-brief').value=brief;
    await switchMode('demo');
    await parseAIBrief();
});
$('#explore-candidates').addEventListener('click',showCandidates);
$('#zero-explore').addEventListener('click',showCandidates);
$('#zero-open-demo').addEventListener('click',()=>switchMode('demo'));
$('#candidate-sort').addEventListener('change',refreshCandidateSort);
$('#candidate-sort-direction').addEventListener('change',refreshCandidateSort);
$('#return-verified').addEventListener('click',load);
document.addEventListener('keydown',event=>{
    if(event.key==='Escape')$('#overlay').classList.remove('show');
});

// SpendOptix AI Planner
let aiProposal = null;
let aiProposalReviewed = false;
let aiProposalApplied = false;

async function parseAIBrief() {
    const brief = document.querySelector('#ai-brief').value.trim();
    const status = document.querySelector('#ai-status');
    const output = document.querySelector('#ai-output');
    const button = document.querySelector('#ai-parse');

    if (!brief) {
        status.textContent = 'Enter a campaign brief first.';
        return;
    }

    button.disabled = true;
    status.textContent = 'Interpreting brief...';
    output.hidden = false;
    output.innerHTML = '';

    try {
        const result = await apiJSON('/api/ai/parse', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({brief,scope:inventoryMode})
        });
        if (result.error) throw new Error(result.error);

        aiProposal = result.filters;
        aiProposalReviewed = false;
        aiProposalApplied = false;

        const mode = document.querySelector('#ai-mode');
        if (mode) {
            const providerLabel = result.provider === 'gemini'
                ? 'GEMINI · LIVE'
                : result.provider === 'mock-fallback'
                    ? 'GEMINI UNAVAILABLE · FALLBACK'
                    : 'MOCK PROVIDER';
            mode.textContent = inventoryMode==='demo'
                ?`SYNTHETIC DEMO · ${providerLabel}`
                :providerLabel;
        }
        const labels = {
            platform:'Platform', media_type:'Media type',
            environment:'Environment', geography:'Geography',
            categories:'Category', languages:'Language',
            affinities:'Affinity', gender:'Gender', age:'Age',
            income:'Household income',
            video_quality_tier:'Video quality', cpm_max:'Maximum CPM'
        };

        const rows = Object.entries(aiProposal).map(([key,value]) =>
            `<div class="ai-filter"><b>${esc(labels[key] || key)}</b><span>${esc(Array.isArray(value) ? value.join(', ') : '₹'+value)}</span></div>`
        ).join('');

        const assumptions = result.assumptions.map(x =>
            `<li>${esc(x)}</li>`
        ).join('');

        const warnings = result.warnings.map(x =>
            `<li>${esc(x)}</li>`
        ).join('');

        output.innerHTML = `
            <h3>Suggested campaign filters</h3>
            <div class="ai-filter-list">${rows || '<p>No supported filters identified.</p>'}</div>
            <h4>Assumptions</h4><ul>${assumptions}</ul>
            ${warnings ? `<h4>Validation warnings</h4><ul>${warnings}</ul>` : ''}
            <div class="ai-actions">
                <button id="ai-apply" class="apply">Review and apply filters</button>
                <button id="ai-analyze" class="view">Analyze matches</button>
            </div>
            <div id="ai-analysis"></div>
            <small class="ai-disclaimer">${result.provider === "gemini" ? "Interpreted by Gemini. Always review suggestions before applying." : result.provider === "mock-fallback" ? "Gemini was unavailable; deterministic fallback was used. Always review suggestions before applying." : "Deterministic mock interpretation. Always review suggestions before applying."}</small>
        `;

        document.querySelector('#ai-apply').onclick = () => {
            aiProposalReviewed = true;
            draft = {};
            Object.entries(aiProposal).forEach(([key,value]) => {
                if (key === 'cpm_max') return;
                draft[key === 'affinities' ? 'affinity' : key] =
                    Array.isArray(value) ? [...value] : [value];
            });
            renderFilters();
            if (aiProposal.cpm_max != null) {
                draft.cpm_max = aiProposal.cpm_max;
                document.querySelector('#cpm-max').value = aiProposal.cpm_max;
            }
            status.textContent = 'Review the selected filters, then click Apply filters.';
        };

        document.querySelector('#ai-analyze').onclick = analyzeAIProposal;
        status.textContent = 'Review the proposed filters before applying.';
    } catch (error) {
        status.textContent = error.message;
    } finally {
        button.disabled = false;
    }
}

async function analyzeAIProposal() {
    const target = document.querySelector('#ai-analysis');
    target.textContent = 'Analyzing inventory...';
    try{
        const endpoint=inventoryMode==='demo'?'/api/demo/analyze':'/api/ai/analyze';
        const result=await apiJSON(endpoint,{
            method:'POST',
            headers:{'Content-Type':'application/json'},
            body:JSON.stringify({filters:aiProposal||{}})
        });
        const evidence=result.evidence_summary||{};
        const diagnostics=(result.property_diagnostics||[]).map(item=>
            `<li><b>${esc(item.property_name)}</b> · ${esc(item.video_quality_tier||'Unknown')} · ${esc(item.advertising_eligibility||'Synthetic assumption')}<br>${(item.reasons||[]).map(esc).join(' ')}</li>`
        ).join('');
        target.innerHTML=`
            <h4>${result.demo_mode?'Synthetic demo analysis':'Inventory analysis'} · ${Number(result.match_count||0)} matches</h4>
            ${result.demo_mode?`<p class="demo-inline-warning">${esc(result.demo_label)}. Assumed values are fictional.</p>`:''}
            <p>${esc(result.insight||'Analysis is unavailable.')}</p>
            ${result.matching_properties?`<p>${result.matching_properties.map(esc).join(', ')}</p>`:''}
            ${result.demo_mode
                ?`<p>${Number(result.planning_eligible_count||0)} demo-only planning assumptions; unique reach unavailable.</p>`
                :`<p>Evidence summary: ${Number(evidence.source_records||0)} source records · ${Number(evidence.canonical_properties||0)} candidate entities · ${Number(evidence.planning_eligible||0)} planning-eligible · ${Number(evidence.candidate_inventory||0)} Candidate · ${Number(evidence.unverified_inventory||0)} Unverified · ${Number(evidence.verified_premium_inventory||0)} verified Premium.</p>`}
            ${result.limitations?.length?`<ul>${result.limitations.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}
            ${result.suggestions?.length?'<h4>Possible constraints to review</h4>'+result.suggestions.map(s=>`<div class="ai-suggestion"><b>${esc(s.remove_filter)}</b><p>${esc(s.description)}</p></div>`).join(''):''}
            ${diagnostics?`<details class="property-diagnostics"><summary>Why each record matched or was excluded (${result.property_diagnostics.length})</summary><ul>${diagnostics}</ul></details>`:''}
            <small>${esc(result.reach_type||'Reach unavailable')}. Suggestions do not change your campaign.</small>
        `;
    }catch(error){
        target.textContent=`Analysis failed: ${error.message}`;
    }
}

document.querySelector('#ai-parse')?.addEventListener('click', parseAIBrief);


// Show the provider actually selected by application configuration.
async function updateAIProviderStatus() {
    const badge = document.querySelector('#ai-mode');
    if (!badge) return;

    try {
        const response = await fetch('/api/ai/status');
        if (!response.ok) throw new Error('Status unavailable');

        const status = await response.json();

        if (status.provider === 'gemini' && status.provider_configured) {
            badge.textContent = `GEMINI · ${status.model}`;
        } else if (status.provider === 'gemini') {
            badge.textContent = 'GEMINI · API KEY MISSING';
        } else {
            badge.textContent = 'MOCK PROVIDER · LOCAL';
        }
    } catch {
        badge.textContent = 'AI PROVIDER · STATUS UNAVAILABLE';
    }
}

updateAIProviderStatus();




function invalidateCampaignPlan() {
    const output = document.querySelector("#budget-plan-output");
    const status = document.querySelector("#budget-plan-status");
    if (output) {
        output.innerHTML = "";
        output.hidden = true;
    }
    if (status) {
        status.textContent = "Filters changed. Generate a new campaign plan.";
    }
}

// SpendOptix Campaign Budget Planner
async function generateCampaignPlan() {
    const button = document.querySelector("#budget-plan");
    const status = document.querySelector("#budget-plan-status");
    const output = document.querySelector("#budget-plan-output");
    const budgetInput = document.querySelector("#campaign-budget");

    const budget = Number(budgetInput.value);

    if (!Number.isFinite(budget) || budget <= 0 || budget > 1000000000) {
        status.textContent = "Enter a valid budget greater than ₹0 and no more than ₹100 crore.";
        return;
    }

    if (aiProposal && !aiProposalApplied) {
        status.textContent = "Review the AI suggestions and click Apply filters before generating a campaign plan.";
        output.hidden = false;
        output.textContent = "Campaign plan not generated: the proposed targeting has not been applied to inventory.";
        return;
    }
    // Only applied inventory filters are authoritative for budget planning.
    const filters = structuredClone(active);

    button.disabled = true;
    status.textContent = "Calculating campaign scenario...";
    output.hidden = false;
    output.innerHTML = "";

    try {
        const endpoint=inventoryMode==='demo'?"/api/demo/plan":"/api/ai/plan";
        const result = await apiJSON(endpoint, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                budget_inr: budget,
                filters: filters || {}
            })
        });
        if(result.error)throw new Error(result.error);

        const allocations = result.allocations || [];

        if (result.match_count === 0) {
            const reasons=(result.property_diagnostics||[]).slice(0,30).map(item=>
                `<li><b>${esc(item.property_name)}</b>: ${(item.reasons||[]).map(esc).join(' ')}</li>`
            ).join('');
            output.innerHTML = `
                <div class="budget-empty">
                    <div class="budget-empty-icon">◉</div>
                    <h4>${result.demo_mode?'No synthetic demo records match':'No planning-eligible inventory'}</h4>
                    <p>${result.demo_mode
                        ?`${Number(result.matching_source_records||0)} fictional records match the selected filters; no demo-only plan can be allocated.`
                        :`${Number(result.matching_source_records||0)} source records match the selected filters, but none has both verified/conditional advertising eligibility and a supported CPM.`}</p>
                    <p>Your budget has not been allocated. No source filters were changed.</p>
                    ${reasons?`<details class="property-diagnostics"><summary>Why each source record was excluded</summary><ul>${reasons}</ul></details>`:''}
                    ${result.demo_mode?'':'<button class="view explore-action" id="explore-candidates-from-plan">Explore unverified source records</button>'}
                </div>
                <p class="budget-disclaimer">${esc(result.reach_note || "")}</p>
            `;
            $('#explore-candidates-from-plan')?.addEventListener('click',showCandidates);
            status.textContent = "No allocation proposed.";
            return;
        }

        const rows = allocations.map(item => `
            <tr>
                <td><b>${esc(item.property_name)}</b></td>
                <td>${rupee(item.cpm_inr)}</td>
                <td>${rupee(item.budget_allocation_inr)}</td>
                <td>${Number(item.estimated_impressions || 0).toLocaleString("en-IN")}</td>
            </tr>
        `).join("");

        output.innerHTML = `
            ${result.demo_mode?`<p class="demo-inline-warning"><b>${esc(result.demo_label)}</b>. All plan values are fictional assumptions.</p>`:''}
            <div class="budget-summary">
                <div class="budget-metric">
                    <span>${result.demo_mode?'Matching demo records':'Matching properties'}</span>
                    <strong>${Number(result.match_count).toLocaleString("en-IN")}</strong>
                </div>
                <div class="budget-metric">
                    <span>${result.demo_mode?'Synthetic estimated impressions':'Estimated impressions'}</span>
                    <strong>${Number(result.total_estimated_impressions || 0).toLocaleString("en-IN")}</strong>
                </div>
                <div class="budget-metric">
                    <span>${result.demo_mode?'Unique reach · overlap unmeasured':'Verified audience reach'}</span>
                    <strong>${result.demo_mode||result.gross_eligible_audience==null?'Unavailable':fmt(result.gross_eligible_audience)}</strong>
                </div>
            </div>

            <div class="budget-table-heading">
                <h4>Property-wise allocation</h4>
                <span>Equal allocation baseline</span>
            </div>
            <div class="budget-table-wrap">
                <table class="budget-table">
                    <thead>
                        <tr>
                            <th>PROPERTY</th>
                            <th>${result.demo_mode?'ASSUMED CPM':'CPM'}</th>
                            <th>ALLOCATION</th>
                            <th>${result.demo_mode?'SYNTHETIC EST. IMPRESSIONS':'EST. IMPRESSIONS'}</th>
                        </tr>
                    </thead>
                    <tbody>${rows}</tbody>
                </table>
            </div>
            <div class="budget-notes">
                <p>${esc(result.allocation_method || "")}</p>
                <p>${esc(result.impressions_note || "")}</p>
                <p>${esc(result.reach_note || "")}</p>
            </div>
        `;

        status.textContent=result.demo_mode
            ?`Synthetic demo scenario generated for ${Number(result.match_count).toLocaleString("en-IN")} fictional records.`
            :`Scenario generated for ${Number(result.match_count).toLocaleString("en-IN")} matching properties.`;
    } catch (error) {
        output.innerHTML = "";
        status.textContent = error.message || "Campaign planning failed.";
    } finally {
        button.disabled = false;
    }
}

document.querySelector("#budget-plan")?.addEventListener(
    "click", generateCampaignPlan
);

init();

