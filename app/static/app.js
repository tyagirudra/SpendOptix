const groups=[['platform','Platform'],['media_type','Media type'],['environment','Environment'],['geography','Geography'],['categories','Content category'],['languages','Language'],['affinity','Affinity'],['gender','Gender'],['age','Age band'],['income','Household income'],['video_quality_tier','Inventory quality'],['cpm_quality_status','Pricing quality'],['advertising_eligibility','Advertising eligibility'],['data_confidence','Data confidence']];
let options={},draft={},active={},items=[],verifiedInventoryData=null,candidateMode=false;const $=s=>document.querySelector(s);const fmt=n=>n==null||!Number.isFinite(Number(n))?'—':Number(n)>=1e6?(Number(n)/1e6).toFixed(2).replace(/0+$/,'').replace(/\.$/,'')+'M':Number(n)>=1e3?(Number(n)/1e3).toFixed(0)+'K':String(n);const rupee=n=>n==null?'—':'₹'+Number(n).toLocaleString('en-IN',{maximumFractionDigits:0});
async function init(){options=await fetch('/api/options').then(r=>r.json());renderFilters();await load();}
function renderFilters(){const root=$('#filter-groups');root.innerHTML='';groups.forEach(([key,label])=>{const vals=options[key==='affinity'?'affinities':key]||[];const wrap=document.createElement('details');wrap.className='filter-group';wrap.open=['platform','media_type','environment','geography','languages','gender','age'].includes(key);const selected=draft[key]||[];wrap.innerHTML=`<summary>${label}<span>${selected.length?selected.length+' selected':'All'} </span></summary><div class="options">${vals.map(v=>`<label><input type="checkbox" data-key="${key}" value="${v}" ${selected.includes(v)?'checked':''}><span>${v}</span></label>`).join('')}</div>`;root.append(wrap)});const price=document.createElement('div');price.className='price-filter';price.innerHTML=`<b>Rate-card CPM (₹)</b><div><label>Minimum<input id="cpm-min" type="number" min="0" placeholder="0" value="${draft.cpm_min??''}"></label><label>Maximum<input id="cpm-max" type="number" min="0" placeholder="Any" value="${draft.cpm_max??''}"></label></div><b class="price-subhead">Floor CPM (₹)</b><div><label>Minimum<input id="floor-min" type="number" min="0" placeholder="0" value="${draft.floor_min??''}"></label><label>Maximum<input id="floor-max" type="number" min="0" placeholder="Any" value="${draft.floor_max??''}"></label></div>`;root.append(price);root.querySelectorAll('input[type=checkbox]').forEach(el=>el.addEventListener('change',()=>{const k=el.dataset.key;draft[k]??=[];draft[k]=el.checked?[...draft[k],el.value]:draft[k].filter(x=>x!==el.value);const s=el.closest('details').querySelector('summary span');s.textContent=draft[k].length?draft[k].length+' selected':'All'}));}
function params(){const p=new URLSearchParams();Object.entries(active).forEach(([k,v])=>{if(Array.isArray(v))v.forEach(x=>p.append(k==='affinity'?'affinity':k,x));else if(v!==''&&v!=null)p.set(k,v)});p.set('sort',$('#sort').value);p.set('direction',$('#sort').value==='cpm'||$('#sort').value==='floor'?'asc':'desc');return p;}
async function load(){
    const data=await fetch('/api/inventory?'+params()).then(r=>r.json());
    candidateMode=false;
    verifiedInventoryData=data;
    items=data.items;
    $('#candidate-banner').hidden=true;
    $('#inventory-table').classList.remove('exploratory');
    $('#zero-eligible').hidden=!(data.count>0&&data.planning_eligible_count===0);
    $('#zero-eligible-message').textContent=`${data.count} source records match the selected filters, but none has verified/conditional advertising eligibility and a supported CPM. These source records are not buying recommendations.`;
    $('.sort').hidden=false;
    document.querySelector('.result-head h2').textContent='Source inventory records';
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
    $('#empty p').textContent=data.count?'':(data.no_match_explanation||['No source records satisfy every selected constraint. Filters have not been relaxed.']).join(' ');
    renderInventoryRows(items,false);
    renderChips();
}
function renderInventoryHead(exploratory){
    const columns=['PROPERTY','TYPE','MEDIA','LANGUAGES','CPM','FLOOR','SUPPLIED COUNT'];
    if(exploratory)columns.push('EXPLORATORY RELEVANCE');
    columns.push('');
    $('#inventory-head').innerHTML=columns.map(label=>`<th>${label}</th>`).join('');
}
function renderInventoryRows(rows,exploratory){
    items=rows;
    renderInventoryHead(exploratory);
    $('#rows').innerHTML='';
    rows.forEach(r=>{
        const tr=document.createElement('tr');
        const taxonomy=(r.media_type||[]).filter(Boolean).join(', ')||'Unknown';
        const languages=(r.languages||[]).filter(Boolean).join(', ')||'Unknown';
        const relevance=(r.exploratory_relevance||[]).map(label=>`<span class="relevance-tag">${esc(label)}</span>`).join('');
        const evidenceBadges=(r.exploratory_evidence||[]).map(entry=>`<span class="evidence-tag evidence-${evidenceKind(entry.status)}" title="${esc(entry.explanation)}">${esc(entry.status)}</span>`).join('');
        const evidenceDetails=(r.exploratory_evidence||[]).map(entry=>`<li><b>${esc(entry.status)}:</b> ${esc((entry.fields||[]).join(', '))}. ${esc(entry.explanation)}</li>`).join('');
        const limitations=(r.exploratory_limitations||[]).map(reason=>`<li>${esc(reason)}</li>`).join('');
        const relevanceCell=exploratory?`<td class="relevance-cell"><div class="relevance-labels">${relevance}</div><div class="evidence-badges">${evidenceBadges}</div><details class="candidate-limitations"><summary>Evidence details and limitations</summary><ul>${evidenceDetails}${limitations}</ul></details></td>`:'';
        tr.innerHTML=`<td><b>${esc(r.property_name)}</b>${exploratory?`<span class="candidate-badge">${esc(r.candidate_status)}</span>`:''}<small class="sub">${exploratory?`${esc(r.source_record_id)} · ${esc(r.relationship_status)}`:`${esc(r.canonical_property_name)} · ${esc(r.relationship_status)} · ${esc(r.data_quality_label)}`}</small></td><td><span class="tag">${esc(r.type)}</span></td><td><span class="tiny-tag">${esc(taxonomy)}</span></td><td>${esc(languages)}<small class="sub">${exploratory?'Unverified':'Evidence unverified'}</small></td><td>${rupee(r.cpm_inr)}<small class="sub">${esc(r.cpm_quality_status)}</small></td><td>${rupee(r.floor_cpm_inr)}<small class="sub">${esc(r.floor_cpm_quality_status||'Unknown')}</small></td><td><b>${fmt(r.reported_monthly_users)}</b><small class="sub">Unknown metric · not reach</small></td>${relevanceCell}<td><button class="view" data-id="${esc(r.id)}">View ↗</button></td>`;
        $('#rows').append(tr);
    });
    $('#rows').querySelectorAll('.view').forEach(b=>b.onclick=()=>openDetail(b.dataset.id));
}
function evidenceKind(status){return({'Known from source':'known','Estimated':'estimated','Unverified':'unverified','Unknown':'unknown','Potential overlap':'overlap'})[status]||'unknown';}
function candidateParams(){
    const p=new URLSearchParams();
    Object.entries(active).forEach(([key,value])=>{
        if(Array.isArray(value))value.forEach(item=>p.append(key,item));
        else if(value!==''&&value!=null)p.set(key,value);
    });
    p.set('sort_by',$('#candidate-sort').value);
    p.set('sort_direction',$('#candidate-sort-direction').value);
    return p;
}
async function fetchCandidates(){
    const response=await fetch('/api/candidates?'+candidateParams());
    const data=await response.json();
    if(!response.ok||data.exploratory!==true||!Array.isArray(data.items)){
        throw new Error(data.detail||'Unable to load exploratory source records.');
    }
    return data;
}
function renderCandidateView(data){
    candidateMode=true;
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
    const buttons=document.querySelectorAll('.explore-action');
    buttons.forEach(button=>button.disabled=true);
    try{
        renderCandidateView(await fetchCandidates());
    }catch(error){
        $('#summary').textContent=`Exploratory inventory could not be loaded: ${error.message}`;
    }finally{
        buttons.forEach(button=>button.disabled=false);
    }
}
async function refreshCandidateSort(){
    if(!candidateMode)return;
    const selects=document.querySelectorAll('#candidate-sort,#candidate-sort-direction');
    selects.forEach(select=>select.disabled=true);
    try{
        renderCandidateView(await fetchCandidates());
    }catch(error){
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

    const bars=(obj)=>obj&&typeof obj==='object'?Object.entries(obj).map(([k,v])=>`
        <div class="split">
            <div><span>${esc(k)}</span><b>${v}%</b></div>
            <div class="track"><i style="width:${v}%"></i></div>
            <small>${fmt(r.monthly_users==null?null:Math.round(r.monthly_users*v/100))} supplied count</small>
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
            <div><small>Verified audience reach</small><b>Unavailable</b></div>
            <div><small>Supplied count · metric unknown</small><b>${fmt(r.reported_monthly_users)}</b></div>
            <div><small>Supplied CPM · ${esc(r.cpm_quality_status)}</small><b>${rupee(r.cpm_inr)}</b></div>
            <div><small>Modeled floor CPM</small><b>${rupee(r.floor_cpm_inr)}</b></div>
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
            <b>${esc(r.advertising_eligibility)} · not planning-eligible</b>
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

        <h3>Audience segments <em>Unavailable</em></h3>
        ${bars(r.gender)}
        <h3>Audience affinities</h3>
        <div class="affinities">${(r.affinities||[]).length?r.affinities.map(x=>`<span>${esc(x)}</span>`).join(''):'<span>Unavailable</span>'}</div>

        <h3>Data quality · ${esc(r.data_quality_label)} (${r.data_quality_score}/100)</h3>
        <div class="method">
            ${Object.entries(r.data_quality_score_components||{}).map(([name,value])=>`<p><b>${esc(name.replaceAll('_',' '))}</b>: ${value.score}/${value.max} · ${esc(value.reason)}</p>`).join('')}
            <p>${(r.data_limitations||[]).map(esc).join(' ')}</p>
        </div>

        <h3>Data provenance</h3>
        <p class="muted">Unknown values are left unavailable; existing source values are preserved without treating them as verified.</p>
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
            No verified audience or advertising eligibility data is supplied.
            Do not use the reported count as MAU or reach. Related records are
            not added as unique audience without overlap evidence.
        </div>`;
    $('#overlay').classList.add('show');
}
$('#apply').onclick=()=>{active=structuredClone(draft);aiProposalApplied=aiProposalReviewed;[['cpm_min','cpm-min'],['cpm_max','cpm-max'],['floor_min','floor-min'],['floor_max','floor-max']].forEach(([key,id])=>{const value=$('#'+id).value;if(value!=='')active[key]=value;else delete active[key]});invalidateCampaignPlan();load()};$('#clear').onclick=()=>{draft={};active={};aiProposalApplied=false;aiProposalReviewed=false;renderFilters();invalidateCampaignPlan();load()};$('#sort').onchange=load;$('#close').onclick=()=>$('#overlay').classList.remove('show');$('#overlay').onclick=e=>{if(e.target.id==='overlay')$('#overlay').classList.remove('show')};$('#loosen').onclick=()=>{['gender','age','income','affinity'].forEach(k=>{delete draft[k];delete active[k]});renderFilters();invalidateCampaignPlan();load()};init();
$('#explore-candidates').addEventListener('click',showCandidates);
$('#explore-candidates-inline').addEventListener('click',showCandidates);
$('#candidate-sort').addEventListener('change',refreshCandidateSort);
$('#candidate-sort-direction').addEventListener('change',refreshCandidateSort);
$('#return-verified').addEventListener('click',load);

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
        const response = await fetch('/api/ai/parse', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({brief})
        });
        const result = await response.json();

        if (!response.ok || result.error) {
            throw new Error(result.error || 'Unable to interpret brief.');
        }

        aiProposal = result.filters;
        aiProposalReviewed = false;
        aiProposalApplied = false;

        const mode = document.querySelector('#ai-mode');
        if (mode) {
            mode.textContent = result.provider === 'gemini'
                ? 'GEMINI · LIVE'
                : result.provider === 'mock-fallback'
                    ? 'GEMINI UNAVAILABLE · FALLBACK'
                    : 'MOCK PROVIDER';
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

    const response = await fetch('/api/ai/analyze', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({filters: aiProposal || {}})
    });
    const result = await response.json();
    const evidence = result.evidence_summary || {};
    const diagnostics = (result.property_diagnostics || []).map(item =>
        `<li><b>${esc(item.property_name)}</b> · ${esc(item.video_quality_tier)} · ${esc(item.advertising_eligibility)}<br>${item.reasons.map(esc).join(' ')}</li>`
    ).join('');

    target.innerHTML = `
        <h4>Inventory analysis · ${result.match_count} matches</h4>
        <p>${esc(result.insight)}</p>
        ${result.matching_properties ? `<p>${result.matching_properties.map(esc).join(', ')}</p>` : ''}
        <p>Evidence summary: ${Number(evidence.source_records||0)} source records · ${Number(evidence.canonical_properties||0)} candidate entities · ${Number(evidence.planning_eligible||0)} planning-eligible · ${Number(evidence.candidate_inventory||0)} Candidate · ${Number(evidence.unverified_inventory||0)} Unverified · ${Number(evidence.verified_premium_inventory||0)} verified Premium.</p>
        ${result.limitations?.length ? `<ul>${result.limitations.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>` : ''}
        ${result.suggestions?.length ? '<h4>Possible constraints to review</h4>' +
            result.suggestions.map(s =>
                `<div class="ai-suggestion"><b>${esc(s.remove_filter)}</b><p>${esc(s.description)}</p></div>`
            ).join('') : ''}
        ${diagnostics ? `<details class="property-diagnostics"><summary>Why each source record matched or was excluded (${result.property_diagnostics.length})</summary><ul>${diagnostics}</ul></details>` : ''}
        <small>${esc(result.reach_type || '')}. Suggestions do not change your campaign.</small>
    `;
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
        const response = await fetch("/api/ai/plan", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                budget_inr: budget,
                filters: filters || {}
            })
        });

        const result = await response.json();

        if (!response.ok || result.error) {
            throw new Error(result.error || "Unable to generate campaign plan.");
        }

        const allocations = result.allocations || [];

        if (result.match_count === 0) {
            const reasons=(result.property_diagnostics||[]).slice(0,30).map(item=>
                `<li><b>${esc(item.property_name)}</b>: ${item.reasons.map(esc).join(' ')}</li>`
            ).join('');
            output.innerHTML = `
                <div class="budget-empty">
                    <div class="budget-empty-icon">◉</div>
                    <h4>No planning-eligible inventory</h4>
                    <p>${Number(result.matching_source_records||0)} source records match the selected filters, but none has both verified/conditional advertising eligibility and a supported CPM.</p>
                    <p>Your budget has not been allocated. No source filters were changed.</p>
                    ${reasons?`<details class="property-diagnostics"><summary>Why each source record was excluded</summary><ul>${reasons}</ul></details>`:''}
                    <button class="view explore-action" id="explore-candidates-from-plan">Explore unverified source records</button>
                </div>
                <p class="budget-disclaimer">${esc(result.reach_note || "")}</p>
            `;
            $('#explore-candidates-from-plan').addEventListener('click',showCandidates);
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
            <div class="budget-summary">
                <div class="budget-metric">
                    <span>Matching properties</span>
                    <strong>${Number(result.match_count).toLocaleString("en-IN")}</strong>
                </div>
                <div class="budget-metric">
                    <span>Estimated impressions</span>
                    <strong>${Number(result.total_estimated_impressions || 0).toLocaleString("en-IN")}</strong>
                </div>
                <div class="budget-metric">
                    <span>Verified audience reach</span>
                    <strong>${result.gross_eligible_audience==null?'Unavailable':fmt(result.gross_eligible_audience)}</strong>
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
                            <th>CPM</th>
                            <th>ALLOCATION</th>
                            <th>EST. IMPRESSIONS</th>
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

        status.textContent =
            `Scenario generated for ${Number(result.match_count).toLocaleString("en-IN")} matching properties.`;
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

