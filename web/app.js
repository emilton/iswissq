'use strict';
(() => {
  if(location.protocol==='file:'){location.replace('http://iswissq/');return;}
  const $=(s,within=document)=>within.querySelector(s);
  const app=$('#app');
  const surfaceViewIntent=window.iSwissQSurface?.createViewIntent?.();
  const state={meta:null,projects:[],project:null,screen:0,previewView:'original',promptBusy:null,promptError:null,job:null,busy:false,saveVersion:0,draftError:null,draftPending:false,surfaceBusy:false,surfaceError:null,share:null,deleteId:null};
  let saveChain=Promise.resolve(),pollTimer,toastTimer,inputSaveTimer,previewTimer,previewRequest=false,surfaceRequest=false,uploadTask=null,pickerTimer,pickerId=null,uploadControls=[];
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt=n=>new Intl.NumberFormat().format(Math.round(n));
  const option=(v,label,current,disabled=false)=>`<option value="${esc(v)}"${String(v)===String(current)?' selected':''}${disabled?' disabled':''}>${esc(label)}</option>`;
  const fileUrl=(job,name)=>`/api/jobs/${job.id}/files/${encodeURIComponent(name)}`;
  const sourceUrl=p=>`/api/projects/${p.id}/image`;
  const promptMatches=j=>(j.settings.artwork_prompt||'')===(state.project.settings.artwork_prompt||'');
  const matches=(j,art=false)=>(art?['style','strength','engine']:['style','strength','engine','width','height','unit','ppi','fit','relief','brush']).every(k=>j.settings[k]===state.project.settings[k])&&(['prepare','render','export'].includes(j.kind)||j.result?.source_has_edits?promptMatches(j):true);
  const promptReview=()=>{const review=state.project?.prompt_review;return review?.prompt===(state.project.settings.artwork_prompt||'')?review:null;};
  const interpretingPrompt=()=>state.promptBusy===JSON.stringify([state.project?.id,state.project?.settings.artwork_prompt]);
  const promptNeedsAI=()=>Boolean(state.project?.settings.artwork_prompt)&&state.project.settings.engine==='offline';
  const needsPromptReview=()=>Boolean(state.project?.settings.artwork_prompt)&&!promptReview();
  const prepareBlocked=()=>!surfaceJob()||state.busy||needsPromptReview()||interpretingPrompt()||promptNeedsAI();
  const renderJob=()=>state.project?.jobs.find(j=>['prepare','render'].includes(j.kind)&&j.status==='completed'&&j.result?.relief_method===state.meta.relief_method&&matches(j));
  const surfaceJob=()=>renderJob()||state.project?.jobs.find(j=>j.kind==='surface'&&j.status==='completed'&&j.result?.relief_method===state.meta.relief_method&&matches(j));
  const exportJob=()=>state.project?.jobs.find(j=>j.status==='completed'&&(j.kind==='export'||j.result?.export)&&j.render_fingerprint===renderJob()?.render_fingerprint&&matches(j));
  const working=()=>state.project?.jobs.find(j=>['prepare','render','export'].includes(j.kind)&&['queued','running'].includes(j.status));
  const artworkJob=()=>{const jobs=state.project?.jobs.filter(j=>['preview','prepare','render'].includes(j.kind)&&j.status==='completed'&&j.result?.files?.includes('preview.jpg')&&matches(j,true))||[];return jobs.find(j=>j.result?.artwork_quality==='high')||jobs[0];};
  const draftJob=()=>state.project?.jobs.find(j=>j.kind==='preview'&&['queued','running'].includes(j.status)&&matches(j,true));
  const styleKey=()=>JSON.stringify([state.project?.id,...['style','strength','engine'].map(k=>state.project?.settings[k])]);
  const surfaceKey=()=>JSON.stringify([styleKey(),...['width','height','unit','ppi','fit','relief','brush'].map(k=>state.project?.settings[k])]);
  const requestId=()=>globalThis.crypto?.randomUUID?crypto.randomUUID():Date.now().toString(36)+Math.random().toString(36).slice(2);
  const date=t=>new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric'}).format(t*1000);
  const timeText=s=>s<60?`${Math.max(0,s)}s`:`${Math.floor(s/60)}m ${s%60}s`;
  const labelForStyle=()=>state.meta.styles.find(s=>s.id===state.project.settings.style)?.name||'Original';
  const rendererLabel=()=>state.project.settings.style==='original'&&!state.project.settings.artwork_prompt?'Original artwork':state.meta.engines.find(e=>e.id===state.project.settings.engine)?.name||'Offline studio';
  const printSize=()=>{const s=state.project.settings;return `${s.width} × ${s.height} ${s.unit} · ${s.ppi} PPI`;};
  async function api(path,options={}){
    const headers={...options.headers};if(options.body&&!(options.body instanceof FormData))headers['Content-Type']='application/json';
    const response=await fetch(path,{...options,headers});
    if(response.status===401){location.assign('/login?next='+encodeURIComponent(location.pathname+location.search));throw new Error('Sign in to continue.');}
    if(!response.ok){let message='The server could not complete that request.';try{const data=await response.json();message=Array.isArray(data.detail)?data.detail.map(e=>e.msg.replace(/^Value error, /,'')).join(' '):data.detail||message;}catch{}const error=new Error(message);error.status=response.status;throw error;}
    return response.json();
  }
  function toast(message){$('#toast').textContent=message;$('#toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').hidden=true,6500);}
  window.addEventListener('pagehide',()=>window.iSwissQSurface?.clear());
  const costQueue=[];
  let currentCost=null;
  function showRenderCost(job){
    if(job.status!=='completed'||!['prepare','render'].includes(job.kind)||sessionStorage.getItem('iswissq-cost-seen-'+job.id)||currentCost?.id===job.id||costQueue.some(j=>j.id===job.id))return;
    costQueue.push(job);nextRenderCost();
  }
  function nextRenderCost(){
    if(currentCost||!costQueue.length)return;
    currentCost=costQueue.shift();
    const amount=currentCost.api_cost?.usd,known=typeof amount==='number'&&Number.isFinite(amount)&&amount>=0;
    $('#cost-headline').textContent=known?'Estimated render cost: $'+amount.toFixed(amount>0&&amount<.0001?6:4)+'!':'Render cost unavailable';
    $('#cost-note').textContent=known?(amount===0?'No new API call for this render.':'Estimated API cost in USD for this render.'):'Usage was not recorded for this render.';
    $('#cost-popup').showModal();
  }
  function dismissRenderCost(){
    if(!currentCost)return;
    sessionStorage.setItem('iswissq-cost-seen-'+currentCost.id,'1');sessionStorage.removeItem('iswissq-cost-watch-'+currentCost.id);
    $('#cost-popup').close();currentCost=null;nextRenderCost();
  }
  $('#cost-popup').addEventListener('cancel',event=>event.preventDefault());
  const topOfStep=()=>window.scrollTo({top:0,behavior:'instant'});
  function setUrl(id=null){const u=new URL(location.href);id?u.searchParams.set('project',id):u.searchParams.delete('project');u.searchParams.delete('step');history.replaceState(null,'',u);}
  function rememberScreen(){if(state.project)sessionStorage.setItem('iswissq-step-v2-'+state.project.id,String(state.screen));}
  function title(){return `<div class="project-topline"><div class="project-title"><label class="sr-only" for="project-name">Project name</label><input id="project-name" maxlength="120" value="${esc(state.project.name)}"></div><span class="saved-note">✓ Saved</span><button class="quiet" data-action="projects">Projects</button></div>`;}
  function steps(){return `<nav class="steps" aria-label="Preparation steps">${[[0,'1 Artwork'],[1,'2 Surface'],[2,'3 Review'],[4,'Output']].map(([i,label])=>`<button data-action="screen" data-screen="${i}"${(state.screen===3?2:state.screen)===i?' aria-current="step"':''}${i===2&&!surfaceJob()||i===4&&!renderJob()?' disabled':''}>${label}</button>`).join('')}</nav>`;}
  function quality(){const q=state.project.quality;return `<div class="quality ${esc(q.level)}"><div class="quality-title"><span class="quality-mark">${q.level==='good'?'✓':'i'}</span>${esc(q.title)}</div><p>${fmt(q.effective_ppi)} source PPI · target ${q.target_ppi} PPI</p><details><summary>Image-quality details</summary><p>${esc(q.fit_note)}</p><p>${esc(q.color_note)}</p><p>${esc(q.detail_note)}</p><p>Output: ${fmt(q.target_pixels[0])} × ${fmt(q.target_pixels[1])} pixels</p></details></div>`;}
  function dimensions(){const s=state.project.settings,scale={in:1,cm:2.54,mm:25.4}[s.unit];return `<div class="control-section"><p class="helper">Proportions are locked to your image. Changing either dimension updates the other.</p><div class="two-fields"><label>Width<input type="number" inputmode="decimal" min="${.25*scale}" max="${300*scale}" step="any" data-setting="width" value="${s.width}"></label><label>Height<input type="number" inputmode="decimal" min="${.25*scale}" max="${300*scale}" step="any" data-setting="height" value="${s.height}"></label></div><div class="two-fields"><label>Units<select data-setting="unit">${['in','cm','mm'].map(u=>option(u,{in:'Inches',cm:'Centimeters',mm:'Millimeters'}[u],s.unit)).join('')}</select></label><label>Resolution<select data-setting="ppi">${[100,150,200,300,400,600].map(p=>option(p,p+' PPI',s.ppi)).join('')}</select></label></div></div>`;}
  function lockDimensions(anchor='width'){
    if(!state.project)return;const s=state.project.settings,ratio=state.project.source.width/state.project.source.height;
    let width=anchor==='height'?s.height*ratio:s.width;
    const scale={in:1,cm:2.54,mm:25.4}[s.unit],minimum=.25*scale,maximum=300*scale;
    width=Math.min(Math.min(maximum,maximum*ratio),Math.max(Math.max(minimum,minimum*ratio),width));
    s.width=Math.round(width*1000)/1000;s.height=Math.round(width/ratio*1000)/1000;s.aspect_locked=true;
    for(const key of ['width','height']){const field=$(`#setup-fields [data-setting="${key}"]`);if(field&&key!==anchor)field.value=s[key];}
  }
  function setupButton(){return `<button class="secondary full setup-button" data-action="print-setup"><span>Artwork size</span><small data-print-summary>${esc(printSize())}</small></button>`;}
  function promptControl(){return `<section class="control-section prompt-control"><label for="artwork-prompt">Add prompt <span class="optional-label">Optional</span></label><textarea id="artwork-prompt" data-setting="artwork_prompt" rows="3" maxlength="2000" placeholder="For example, remove the cars and change the sky to a warm sunset" aria-describedby="prompt-help">${esc(state.project.settings.artwork_prompt||'')}</textarea><p id="prompt-help" class="helper">Remove objects, change the background, or adjust the scene. You’ll review the agent’s interpretation next; edits are applied with the full artwork render.</p></section>`;}
  function promptSummary(){const review=promptReview(),prompt=state.project.settings.artwork_prompt;return `<section id="prompt-review" class="control-section prompt-review" aria-live="polite"><div class="inline-label"><h3>Agent’s interpretation</h3><button class="quiet" data-action="screen" data-screen="1">${prompt?'Edit prompt':'Add prompt'}</button></div>${promptNeedsAI()?'<p class="helper">To apply this edit, choose Cloud AI under Render with on Artwork.</p>':''}${!prompt?'<p class="helper">No additional edits.</p>':interpretingPrompt()?'<p class="helper"><span class="spinner" aria-hidden="true"></span> Interpreting your prompt…</p>':review?`<p class="prompt-interpretation">${esc(review.interpretation)}</p><p class="helper">Applied together with your artwork style in the full render. The preview shows the artwork before these edits.</p>`:`<p class="form-error">${esc(state.promptError||'Review your prompt before rendering.')}</p><button class="secondary" data-action="interpret-prompt">Retry interpretation</button>`}</section>`;}
  function updatePromptReview(){const summary=$('#prompt-review');if(summary)summary.outerHTML=promptSummary();updateVisuals();}
  async function reviewPrompt(){
    if(!state.project||!needsPromptReview()||interpretingPrompt())return;
    const id=state.project.id,prompt=state.project.settings.artwork_prompt,key=JSON.stringify([id,prompt]);state.promptBusy=key;state.promptError=null;updatePromptReview();
    try{await saveChain;if(state.project?.id!==id||state.project.settings.artwork_prompt!==prompt)return;const updated=await api('/api/projects/'+id,{method:'PUT',body:JSON.stringify({name:state.project.name,settings:state.project.settings,interpret_prompt:true})});if(state.project?.id===id&&state.project.settings.artwork_prompt===prompt)state.project.prompt_review=updated.prompt_review;}
    catch(error){if(state.project?.id===id&&state.project.settings.artwork_prompt===prompt)state.promptError=error.message;}
    finally{if(state.promptBusy===key)state.promptBusy=null;if(state.project?.id===id)updatePromptReview();}
  }
  const previewViews=[['original','Original'],['art','Art'],['surface','Surface'],['relief','Relief']];
  function presentation(view=state.previewView){
    const surface=surfaceJob(),art=artworkJob(),original=state.project.settings.style==='original';
    if(view==='original')return {image:sourceUrl(state.project),caption:'Original artwork',note:'Original retained'};
    if(view==='art'){
      if(surface)return {image:fileUrl(surface,'color-preview.jpg'),caption:renderJob()?'Prepared artwork':'Art preview',note:'Screen preview'};
      if(original)return {image:sourceUrl(state.project),caption:'Artwork · original preserved',note:'Screen preview'};
      if(art)return {image:fileUrl(art,'preview.jpg'),caption:labelForStyle()+' · art preview',note:'Screen preview'};
      return {image:null,caption:'Art preview',note:'Not generated'};
    }
    if(surface)return {image:fileUrl(surface,view==='relief'?'height.png':'surface.jpg'),caption:view==='relief'?'Relief map · normalized view':'Surface · 3D close-up',note:view==='relief'?'Screen preview':'Simulation',surface:view==='surface'?{color:fileUrl(surface,'color-preview.jpg'),height:fileUrl(surface,'height.png')}:null};
    return {image:null,caption:view==='relief'?'Relief preview':'Surface preview',note:'Not generated'};
  }
  function statusMarkup(){
    const view=state.previewView,next=presentation();let message='',pending=false,retry='';
    if(!next.image){
      if(view==='art'){
        const draft=draftJob();pending=Boolean(draft||state.draftPending);
        message=state.draftError||(pending?(draft?.status==='queued'?'Art preview queued…':'Creating your art preview…'):'Art preview hasn’t been generated yet.');
        if(state.draftError)retry='retry-preview';
      }else{
        pending=Boolean(state.surfaceBusy||draftJob()||state.draftPending);
        message=state.surfaceError||state.draftError||(pending?(state.surfaceBusy?'Generating the surface preview…':'Waiting for the art preview…'):'Surface preview hasn’t been generated yet.');
        if(state.surfaceError&&[1,2].includes(state.screen))retry='retry-surface';else if(state.draftError)retry='retry-preview';
      }
    }
    return `<div id="preview-status" class="preview-overlay preview-placeholder${pending?' pending':''}" role="status" aria-live="polite"${message?'':' hidden'}>${pending?'<span class="spinner" aria-hidden="true"></span>':''}<span>${esc(message)}</span>${retry?`<button class="quiet" data-action="${retry}">Retry</button>`:''}</div>`;
  }
  function workflowBar(){
    const selected=state.previewView;
    return `<div class="preview-switch" role="tablist" aria-label="Image view" data-selected="${selected}"><span class="preview-switch-thumb" aria-hidden="true"></span>${previewViews.map(([view,label])=>`<button id="main-view-${view}" type="button" role="tab" aria-selected="${selected===view}" aria-controls="preview-image-panel" tabindex="${selected===view?0:-1}" data-action="preview-view" data-view="${view}">${label}</button>`).join('')}</div>`;
  }
  function surfaceMarkup(){return `<canvas class="surface-3d" role="img" aria-label="Angled 3D close-up of the estimated surface relief" hidden></canvas><p class="surface-3d-note" role="status" hidden></p><button type="button" class="surface-rotation" hidden>Pause rotation</button><div class="surface-context" aria-hidden="true" hidden><img alt=""><span></span></div>`;}
  function syncSurface(){
    const panel=$('#preview-image-panel');if(!panel)return;
    const canvas=$('.surface-3d',panel),fallback=$('img',panel),note=$('.surface-3d-note',panel),context=$('.surface-context',panel),motionButton=$('.surface-rotation',panel);
    const next=presentation();
    if(next.surface&&window.iSwissQSurface){window.iSwissQSurface.mount(canvas,{...next.surface,fallback,note,context,motionButton,cropKey:state.project.id});}
    else{window.iSwissQSurface?.dispose(canvas);canvas.hidden=true;note.hidden=true;context.hidden=true;motionButton.hidden=true;}
  }
  function artPanel(){const p=state.project,next=presentation(),active=state.screen===3&&state.job&&['queued','running'].includes(state.job.status);return `<div class="art-column"><div class="art-panel"><div id="preview-image-panel" class="art-image-frame" role="tabpanel" aria-labelledby="main-view-${state.previewView}"><img${next.image?` src="${next.image}"`:' hidden'} alt="${esc(next.caption+' for '+p.name)}">${surfaceMarkup()}${statusMarkup()}${active&&next.image?'<div class="render-image-loading"><span class="render-spinner" aria-label="Rendering artwork"></span></div>':''}</div>${workflowBar()}<div class="art-caption"><span class="art-image-caption" title="${esc(next.caption)}">${esc(next.caption)}</span><span class="art-image-note">${esc(next.note)}</span></div></div></div>`;}
  function nextButton(step,label){return `<button class="primary next-button" data-action="screen" data-screen="${step}"${step===2&&!surfaceJob()?' disabled':''}>${label}</button>`;}
  function stepNavigation(backLabel,backAction,nextStep,nextLabel){return `<div class="step-navigation"><button class="secondary" data-action="${backAction}"${backAction==='screen'?' data-screen="0"':''}>${backLabel}</button>${nextButton(nextStep,nextLabel)}</div>`;}
  function artStyles(){const s=state.project.settings;return `<section class="style-section"><h2>Artwork style</h2><div class="style-grid" role="group" aria-label="Art style">${state.meta.styles.map(st=>`<button class="style-choice" data-action="style" data-style="${st.id}" aria-pressed="${s.style===st.id}" title="${esc(st.description)}"><span class="style-swatch swatch-${st.id}" aria-hidden="true"></span><span>${esc(st.name)}</span></button>`).join('')}</div></section>`;}
  function artOptions(){const s=state.project.settings;return `<div class="two-fields"><label title="Cloud style previews send your image to OpenAI and use API credits.">Render with<select data-setting="engine">${state.meta.engines.map(e=>option(e.id,e.name+(e.available?'':' · not connected'),s.engine,!e.available)).join('')}</select></label><label>Interpretation<select data-setting="strength">${option(.35,'Subtle',s.strength)}${option(.65,'Balanced',s.strength)}${option(.9,'Expressive',s.strength)}</select></label></div>`;}
  function secondarySettings(content){return `<section class="secondary-settings" aria-label="Additional settings and details">${content}</section>`;}
  function artworkScreen(){return `<div class="workspace wizard-workspace">${artPanel()}<div class="controls">${artStyles()}${stepNavigation('Upload artwork','home',1,'Next: Surface')}${secondarySettings(setupButton()+artOptions()+quality())}</div></div>`;}
  function surfaceScreen(){
    const s=state.project.settings;
    const brush=`<label>Brush texture<select data-setting="brush">${option('follow','Follow the artwork',s.brush)}${option('fine','Fine brushwork',s.brush)}${option('knife','Palette knife',s.brush)}</select></label>`;
    return `<div class="workspace wizard-workspace">${artPanel()}<div class="controls"><h2>Choose the surface.</h2><section class="control-section"><h3>Texture build</h3><div class="texture-options">${[[0,'Flat'],[.2,'Subtle'],[.4,'Balanced'],[.65,'Expressive']].map(([v,l])=>`<button data-action="texture" data-relief="${v}" aria-pressed="${Math.abs(s.relief-v)<.01}">${l}</button>`).join('')}</div></section>${stepNavigation('Back to artwork','screen',2,'Next: Review')}${secondarySettings(promptControl()+setupButton()+brush+'<p class="helper">Relief is estimated from visible paint marks.</p>')}</div></div>`;
  }
  function renderExpectation(cloud){
    return `<div class="render-expectation"><strong>${cloud?'Usually 1–3 minutes':'Usually 5–30 seconds'}</strong><p>${cloud?'Full-quality AI artwork, then color and relief files. Cloud rendering sends your image to OpenAI and uses API credits.':'The server prepares color and relief files using your saved artwork.'}</p></div>`;
  }
  function reviewScreen(){
    const s=state.project.settings,cloud=(s.style!=='original'||Boolean(s.artwork_prompt))&&s.engine==='cloud'&&!state.project.jobs.some(j=>['prepare','render'].includes(j.kind)&&j.status==='completed'&&j.result?.artwork_quality==='high'&&matches(j,true));
    const summary=`<dl class="review-list"><div><dt>Artwork</dt><dd>${esc(labelForStyle())} · ${esc(rendererLabel())}</dd></div><div><dt>Print</dt><dd>${esc(printSize())}</dd></div><div><dt>Surface</dt><dd>${s.relief===0?'Flat':s.relief<=.2?'Subtle':s.relief<=.4?'Balanced':'Expressive'} · ${esc(s.brush==='follow'?'Follow artwork':s.brush==='fine'?'Fine brushwork':'Palette knife')}</dd></div></dl>`;
    return `<div class="workspace wizard-workspace">${artPanel()}<div class="controls"><h2>Ready to render.</h2>${cloud?'<p class="helper">Cloud rendering sends your image to OpenAI and uses API credits.</p>':''}<div class="step-navigation"><button class="secondary" data-action="screen" data-screen="1">Back to surface</button><button class="primary" data-action="prepare"${prepareBlocked()?' disabled':''}>Render for print</button></div>${renderExpectation(cloud)}${secondarySettings(summary+promptSummary()+quality())}</div></div>`;
  }
  function jobSteps(j){
    const done=j.status==='completed',stage=j.kind==='export'||j.stage==='package'?2:j.stage==='masters'?1:0;
    return ['Full-quality artwork','Color & automatic relief','Preflight & files'].map((t,i)=>`<li class="${done||i<stage?'done':i===stage?'active':''}"><span class="stage-mark">${done||i<stage?'✓':i+1}</span>${t}</li>`).join('');
  }
  function renderScreen(){
    const j=state.job||working();if(!j)return `<div class="screen-heading"><h2>Review your setup first.</h2></div><button class="primary" data-action="screen" data-screen="2">Review setup</button>`;
    const active=['queued','running'].includes(j.status),done=j.status==='completed';
    const details=`<p class="helper" id="job-elapsed">${timeText(j.elapsed_seconds||0)} elapsed</p><ul class="job-steps">${jobSteps(j)}</ul>`;
    return `<div class="workspace wizard-workspace render-workspace">${artPanel()}<div class="controls"><div class="render-card"><h2>${esc(state.project.name)}</h2><div class="render-status-row"><div><h3 id="job-status">${active?(j.status==='queued'?'Queued':j.kind==='export'?'Saving files':'Rendering'):done?'Your files are ready':'Preparation stopped'}</h3><p id="job-message" class="job-message" role="status">${esc(j.message)}</p></div></div>${active?'<p class="render-minute">This might take a minute.</p>':''}${!active&&!done?`<p class="job-error">${esc(j.error||j.message)}</p>`:''}</div><div class="step-navigation"><button class="secondary" data-action="screen" data-screen="2">Back to review</button>${active?'<button class="secondary" data-action="cancel-job">Cancel preparation</button>':done?'<button class="primary" data-action="screen" data-screen="4">View output</button>':'<button class="primary" data-action="screen" data-screen="2">Review & retry</button>'}</div>${secondarySettings(details)}</div></div>`;
  }
  function outputJobStatus(){
    const active=working();
    if(active?.kind==='export')return `<div class="output-progress" role="status"><span class="spinner" aria-hidden="true"></span><div><strong>Saving print files…</strong><p class="helper">${esc(active.message)}</p></div></div>`;
    const failed=state.job?.kind==='export'&&['failed','interrupted','canceled'].includes(state.job.status)?state.job:null;
    return failed?`<p class="job-error" role="alert">${esc(failed.error||failed.message)} Try again when ready.</p>`:'';
  }
  function shareMarkup(){const share=state.share;if(!share||share.jobId!==exportJob()?.id)return '';return `<label for="download-link">Open on your computer</label><div class="share-link-row"><input id="download-link" type="url" readonly value="${esc(share.url)}"><button class="secondary" data-action="copy-download-link">Copy link</button></div><a class="share-preview-link" href="${esc(share.url)}" target="_blank" rel="noopener noreferrer">Open download page</a><p class="helper">Anyone with this link can preview and download the files. Available until ${date(share.expires)}, unless the project is deleted first.</p>`;}
  function outputScreen(){
    const j=renderJob(),ex=exportJob(),pkg=ex?.result?.export||ex?.result;
    if(!j)return `<div class="screen-heading"><h2>The setup has changed.</h2><p>Review the updated artwork and surface, then render again.</p></div><button class="primary" data-action="screen" data-screen="2">Review setup</button>`;
    const details=`<p class="helper">${fmt(j.result.pixels[0])} × ${fmt(j.result.pixels[1])} px · ${j.result.ppi} PPI</p><div class="file-summary"><div class="file-item">Color artwork<small>TIFF · embedded source profile</small></div><div class="file-item">Brush relief<small>16-bit TIFF · matching print geometry</small></div></div><p class="helper">On your computer, download and extract the ZIP, then copy the files to your USB drive.</p>${pkg?`<a class="ticket-link" href="${fileUrl(ex,'job-ticket.json')}?download=true">Job ticket</a>`:''}<p class="helper">Files prepared. RIP review and a physical color/texture test are still needed.</p>${j.settings.style!=='original'||j.settings.artwork_prompt?`<p class="helper">Converted artwork: ${j.result.artwork_pixels.map(fmt).join(' × ')} native pixels. Larger print files use interpolation.</p>`:''}<div id="output-job" aria-live="polite">${outputJobStatus()}</div>`;
    return `<div class="workspace wizard-workspace output-workspace">${artPanel()}<div class="controls"><h2>Your print files are ready.</h2>${pkg?`<section class="output-ready"><p class="saved-output-status">✓ Saved to print folder</p><button class="primary full" data-action="create-download-link">Generate download link</button><a class="secondary full" href="${fileUrl(ex,'print-package.zip')}?download=true">Download a copy</a><div id="share-details">${shareMarkup()}</div></section>`:`<button class="primary full" data-action="export">Save to print folder</button>`}${secondarySettings(details)}</div></div>`;
  }
  function home(){window.iSwissQSurface?.clear(app);clearTimeout(previewTimer);clearTimeout(pickerTimer);state.project=null;state.promptBusy=null;state.promptError=null;state.job=null;state.screen=0;state.draftError=null;state.draftPending=false;document.body.dataset.screen='upload';setUrl();topOfStep();app.innerHTML=`<section class="upload-start"><h1>Upload artwork</h1><p>Start with your image, or try the sample.</p><div class="upload-start-actions"><label class="primary upload-control"><span>Upload artwork</span><input id="upload" type="file" accept="image/*" aria-label="Upload artwork"></label><button class="secondary" data-action="load-example" data-name="styled">Try the sample image</button></div><div class="upload-feedback"><p id="upload-status" role="status" aria-live="polite"></p><button class="quiet" data-action="cancel-upload" hidden>Cancel upload</button></div>${state.projects.length?'<button class="quiet" data-action="projects">Projects</button>':''}</section>`;}
  function projectsScreen(){window.iSwissQSurface?.clear(app);clearTimeout(previewTimer);clearTimeout(pickerTimer);state.project=null;state.job=null;document.body.dataset.screen='projects';setUrl();topOfStep();app.innerHTML=`<div class="recent-header"><h2>Projects</h2><button class="primary" data-action="home">Upload artwork</button></div><p class="retention-note">Projects are deleted after 30 days.</p><div class="project-grid">${state.projects.map(p=>{const j=p.jobs.find(j=>['preview','prepare'].includes(j.kind)&&j.status==='completed');return `<article class="project-card"><button class="project-open" data-action="open-project" data-id="${p.id}"><img src="${j?fileUrl(j,'preview.jpg'):sourceUrl(p)}" alt=""><span class="project-info"><strong>${esc(p.name)}</strong><small>Deletes ${date(p.expires)}</small></span></button><button class="project-delete" data-action="delete-project" data-id="${p.id}" aria-label="Delete ${esc(p.name)}">×</button></article>`;}).join('')||'<p class="empty-note">No projects yet. Upload artwork to get started.</p>'}</div>`;}
  function previewFilter(image,view){const build=state.project?.settings.relief;image.style.filter=view==='relief'&&surfaceJob()&&build>0?'brightness('+(1/build).toFixed(3)+')':'';}
  function updatePreviewSwitches(){
    const control=$('.preview-switch');if(!control)return;
    control.dataset.selected=state.previewView;
    control.querySelectorAll('[role="tab"]').forEach(button=>{const active=button.dataset.view===state.previewView;button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;});
  }
  function selectPreview(view){
    if(!previewViews.some(([value])=>value===view))return;
    surfaceViewIntent?.cancel();rememberPreviewView(view);updateVisuals();
  }
  function rememberPreviewView(view){state.previewView=view;sessionStorage.setItem('iswissq-view-v1-'+state.project.id,view);}
  function applySurfaceViewIntent(){
    if(!state.project||state.screen!==1){surfaceViewIntent?.cancel();return;}
    if(surfaceViewIntent?.resolve(surfaceKey(),Boolean(surfaceJob())))rememberPreviewView('surface');
  }
  function render(){window.iSwissQSurface?.clear(app);if(!state.project)return home();applySurfaceViewIntent();document.body.dataset.screen=['artwork','surface','review','render','output'][state.screen];rememberScreen();app.innerHTML=title()+steps()+[artworkScreen,surfaceScreen,reviewScreen,renderScreen,outputScreen][state.screen]();const image=$('.art-image-frame img');if(image)previewFilter(image,state.previewView);syncSurface();}
  function watchRenderCost(j){if(['prepare','render'].includes(j.kind)&&['queued','running'].includes(j.status))sessionStorage.setItem('iswissq-cost-watch-'+j.id,'1');}
  function mergeJob(j){watchRenderCost(j);if(state.project?.id===j.project_id)state.project.jobs=[j,...state.project.jobs.filter(old=>old.id!==j.id)];}
  function updateVisuals(){
    if(!state.project)return;
    applySurfaceViewIntent();
    const next=presentation(),image=$('.art-image-frame img'),caption=$('.art-image-caption'),note=$('.art-image-note');
    if(image){image.hidden=!next.image;if(next.image){if(image.getAttribute('src')!==next.image)image.src=next.image;}else image.removeAttribute('src');image.alt=next.caption+' for '+state.project.name;previewFilter(image,state.previewView);}
    const panel=$('#preview-image-panel');if(panel)panel.setAttribute('aria-labelledby','main-view-'+state.previewView);
    if(caption){caption.textContent=next.caption;caption.title=next.caption;}if(note)note.textContent=next.note;
    const status=$('#preview-status');if(status)status.outerHTML=statusMarkup();
    syncSurface();updatePreviewSwitches();
    document.querySelectorAll('[data-action="texture"]').forEach(b=>b.setAttribute('aria-pressed',String(Math.abs(Number(b.dataset.relief)-state.project.settings.relief)<.01)));
    document.querySelectorAll('[data-action="screen"][data-screen="2"]').forEach(b=>b.disabled=!surfaceJob());
    document.querySelectorAll('[data-action="screen"][data-screen="4"]').forEach(b=>b.disabled=!renderJob());
    document.querySelectorAll('[data-action="prepare"]').forEach(b=>b.disabled=prepareBlocked());
    const outputStatus=$('#output-job');if(outputStatus)outputStatus.innerHTML=outputJobStatus();
    document.querySelectorAll('[data-action="export"],[data-action="create-download-link"]').forEach(b=>b.disabled=Boolean(working()||state.busy));
    document.querySelectorAll('[data-print-summary]').forEach(b=>b.textContent=printSize());
  }
  async function refreshProject(renderView=true){if(!state.project)return;const id=state.project.id,updated=await api('/api/projects/'+id);if(state.project?.id!==id)return;state.project=updated;if(state.job)state.job=updated.jobs.find(j=>j.id===state.job.id)||state.job;if(renderView)render();}
  function save(renderView=false){if(!state.project)return Promise.resolve();const project=structuredClone(state.project),version=++state.saveVersion;saveChain=saveChain.catch(()=>{}).then(async()=>{const updated=await api('/api/projects/'+project.id,{method:'PUT',body:JSON.stringify({name:project.name,settings:project.settings})});if(state.project?.id===project.id&&version===state.saveVersion){state.project=updated;if(renderView)render();else{const q=$('.quality');if(q)q.outerHTML=quality();updateVisuals();}}return updated;});saveChain.catch(error=>toast(error.message));return saveChain;}
  function commitFields(){const name=$('#project-name');if(name)state.project.name=name.value.trim()||'Untitled artwork';for(const field of document.querySelectorAll('[data-setting]')){if(field.closest('dialog')&&!field.closest('dialog').open)continue;const key=field.dataset.setting;if(['width','height','ppi','strength'].includes(key)){if(!field.checkValidity()){field.reportValidity();throw new Error('Check the artwork size.');}if(field.value!=='')state.project.settings[key]=Number(field.value);}else if(key==='artwork_prompt')state.project.settings.artwork_prompt=field.value.trim();}lockDimensions(state.lastDimension||'width');}
  function showStep(step){
    surfaceViewIntent?.cancel();
    if([1,2].includes(step))rememberPreviewView('art');
    state.screen=step;render();topOfStep();
  }
  async function go(step){
    if(!state.project)return;
    commitFields();clearTimeout(inputSaveTimer);await save();
    if(step===2&&!surfaceJob()){step=1;toast('Check the surface preview before review.');}
    if(step===4&&!renderJob())step=surfaceJob()?2:1;
    showStep(step);
    if(step===1)await ensureSurface();
    if(step===2)await reviewPrompt();
  }
  function startProject(project){
    surfaceViewIntent?.cancel();clearTimeout(previewTimer);
    Object.assign(state,{project,share:null,screen:0,previewView:'original',job:null,lastDimension:'width',promptBusy:null,promptError:null,draftError:null,draftPending:false,surfaceError:null});
    setUrl(project.id);render();topOfStep();schedulePoll();
  }
  async function openProject(id,{startAtArtwork=false}={}){
    surfaceViewIntent?.cancel();state.share=null;
    state.project=await api('/api/projects/'+id);
    for(const job of [...state.project.jobs].reverse()){
      watchRenderCost(job);
      if(job.status==='completed'&&sessionStorage.getItem('iswissq-cost-watch-'+job.id))showRenderCost(job);
    }
    state.lastDimension='width';
    if(!working()){lockDimensions('width');await save();}
    const savedView=sessionStorage.getItem('iswissq-view-v1-'+id);
    state.previewView=previewViews.some(([view])=>view===savedView)?savedView:(renderJob()||state.project.settings.style!=='original'?'art':'original');
    const active=working();
    state.job=active||state.project.jobs.find(job=>['prepare','render','export'].includes(job.kind))||null;
    const savedStep=Number(sessionStorage.getItem('iswissq-step-v2-'+id)??(renderJob()?4:0));
    let step=startAtArtwork?0:active?(active.kind==='export'?4:3):(Number.isInteger(savedStep)?Math.max(0,Math.min(4,savedStep)):0);
    if(step===3&&completedRenderReady())step=4;
    if(step===2&&!surfaceJob()||step===3&&state.job?.status==='completed'&&!renderJob())step=1;
    Object.assign(state,{draftPending:false,draftError:null,surfaceError:null,promptError:null});
    if(startAtArtwork)rememberPreviewView('art');
    setUrl(id);showStep(step);schedulePoll();
    if(step===1)ensureSurface();
    if(step===2)reviewPrompt();
  }
  function uploadStatus(message,error=false){
    const status=$('#upload-status');if(status){status.textContent=message;status.classList.toggle('form-error',error);}
    if(error){const dialog=$('#upload-error-dialog'),detail=$('#upload-error-message');if(dialog&&detail&&typeof dialog.showModal==='function'){detail.textContent=message;if(!dialog.open)dialog.showModal();}else window.alert(message);}
  }
  function uploadEvent(stage,file=null,code='none'){
    const known=['image/heic','image/heif','image/jpeg','image/png','image/tiff','image/webp','video/quicktime'];
    const mime=!file?.type?'unknown':known.includes(file.type)?file.type:'other';
    fetch('/api/upload-events',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({request_id:pickerId||requestId(),stage,mime,code,...(file?{size:file.size}: {})}),keepalive:true}).catch(()=>{});
  }
  function uploadBusy(busy){
    document.body.classList.toggle('uploading',busy);
    if(busy){uploadControls=[...document.querySelectorAll('#app button:not([data-action="cancel-upload"]),#upload')].map(el=>({el,disabled:el.disabled}));uploadControls.forEach(({el})=>el.disabled=true);}
    else{uploadControls.forEach(({el,disabled})=>{if(el.isConnected)el.disabled=disabled;});uploadControls=[];}
    const cancel=$('[data-action="cancel-upload"]');if(cancel)cancel.hidden=!busy;
    const control=$('.upload-control');if(control)control.setAttribute('aria-busy',String(busy));
  }
  async function uploadFile(file){
    if(!file||uploadTask)return;
    clearTimeout(pickerTimer);pickerId=pickerId||requestId();uploadEvent('selected',file);
    const task=new AbortController();uploadTask=task;uploadBusy(true);uploadStatus('Reading your photo…');
    try{
      if(file.size>state.meta.max_upload_mb*1024*1024){const error=new Error(`Choose an image smaller than ${state.meta.max_upload_mb} MB.`);error.code='too_large';throw error;}
      if(file.type?.startsWith('video/')||/\.(mov|mp4)$/i.test(file.name)){const error=new Error('Choose the still photo from the Live Photo, rather than its video.');error.code='video_selected';throw error;}
      const blob=await ISwissQUpload.readPhoto(file,{signal:task.signal,onProgress:(loaded,total)=>uploadStatus(`Reading your photo… ${Math.round(loaded/total*100)}%`)});
      uploadEvent('read_complete',file);uploadStatus('Uploading and checking your artwork…');
      const data=new FormData();data.append('file',blob,file.name||'Artwork');uploadEvent('upload_started',file);
      const project=await api('/api/projects',{method:'POST',body:data,signal:task.signal});
      uploadEvent('completed',file);startProject(project);
    }catch(error){
      if(error.name==='AbortError'){uploadEvent('canceled',file);uploadStatus('Upload canceled.');}
      else{uploadEvent('failed',file,error.code||'network_or_server');uploadStatus(error.message||'The upload could not finish. Choose the photo again.',true);}
    }finally{
      if(uploadTask===task){uploadTask=null;uploadBusy(false);const input=$('#upload');if(input)input.value='';pickerId=null;}
    }
  }
  function photoSelection(input){if(input!==$('#upload')||uploadTask)return;const file=input.files?.[0];if(file)uploadFile(file);}
  document.addEventListener('click',event=>{
    if(event.target.id!=='upload'||uploadTask)return;
    event.target.value='';pickerId=requestId();clearTimeout(pickerTimer);uploadStatus('Choose a photo. Your phone may need a moment to prepare it.');uploadEvent('picker_open');
    pickerTimer=setTimeout(()=>{if(uploadTask)return;uploadStatus('Still waiting for the photo from your phone. If it did not arrive, try again and choose Browse.');uploadEvent('picker_waiting');},30000);
  });
  document.addEventListener('input',event=>{if(event.target.id==='upload')photoSelection(event.target);});
  document.addEventListener('cancel',event=>{if(event.target.id!=='upload'||uploadTask)return;clearTimeout(pickerTimer);uploadEvent('picker_cancel');uploadStatus('No photo was received. Try again, or choose Browse if you selected a photo.');pickerId=null;},true);
  function updateArtStyleControls(){if(state.screen!==0)return;const section=$('.style-section');if(section)section.outerHTML=artStyles();updateVisuals();}
  function schedulePreview(){clearTimeout(previewTimer);state.draftError=null;state.draftPending=state.project?.settings.style!=='original'&&!artworkJob()&&!draftJob();updateVisuals();if(state.draftPending)previewTimer=setTimeout(queuePreview,700);}
  async function queuePreview(){if(!state.project||state.project.settings.style==='original'||artworkJob())return;if(previewRequest){previewTimer=setTimeout(queuePreview,400);return;}const id=state.project.id,key=styleKey();previewRequest=true;try{await saveChain;if(id!==state.project?.id||key!==styleKey())return;const j=await api(`/api/projects/${id}/jobs`,{method:'POST',body:JSON.stringify({kind:'preview',cloud_consent:state.project.settings.engine==='cloud',request_id:requestId()})});if(state.project?.id!==id)return;mergeJob(j);if(key===styleKey())state.draftPending=false;updateVisuals();schedulePoll();if(j.status==='completed'&&state.screen===1)ensureSurface();}catch(error){if(id===state.project?.id&&key===styleKey()){state.draftPending=false;state.draftError=error.message;updateVisuals();}}finally{previewRequest=false;}}
  async function ensureSurface(){
    if(!state.project||![1,2].includes(state.screen)||surfaceJob())return;
    if(state.project.settings.style!=='original'&&!artworkJob()){if(!draftJob()&&!state.draftPending&&!state.draftError)schedulePreview();updateVisuals();return;}
    if(surfaceRequest)return;
    const id=state.project.id,key=surfaceKey();surfaceRequest=true;state.surfaceBusy=true;state.surfaceError=null;updateVisuals();
    try{await saveChain;if(id!==state.project?.id||key!==surfaceKey())return;const j=await api(`/api/projects/${id}/jobs`,{method:'POST',body:JSON.stringify({kind:'surface',request_id:requestId()})});if(state.project?.id!==id)return;mergeJob(j);for(const name of ['surface.jpg','height.png','color-preview.jpg']){const image=new Image();image.src=fileUrl(j,name);}updateVisuals();}
    catch(error){if(state.project?.id===id&&key===surfaceKey()){state.surfaceError=error.message;updateVisuals();}}
    finally{surfaceRequest=false;state.surfaceBusy=false;if(state.project?.id===id&&key!==surfaceKey()&&[1,2].includes(state.screen))ensureSurface();}
  }
  async function startJob(kind){
    if(state.busy)return;if(kind==='prepare'&&(state.screen!==2||!surfaceJob())){await go(2);return;}
    if(kind!=='prepare'&&!renderJob()){await go(2);return;}commitFields();await save();if(kind==='prepare'&&needsPromptReview()){await reviewPrompt();if(needsPromptReview())return;}const id=state.project.id;
    state.busy=true;updateVisuals();
    try{const j=await api(`/api/projects/${id}/jobs`,{method:'POST',body:JSON.stringify({kind,setup_confirmed:kind==='prepare',cloud_consent:state.project.settings.engine==='cloud',request_id:requestId()})});if(state.project?.id!==id)return;mergeJob(j);state.job=j;state.screen=kind==='prepare'&&j.status!=='completed'?3:4;render();if(kind==='prepare')topOfStep();schedulePoll();}
    finally{state.busy=false;updateVisuals();}
  }
  function schedulePoll(){clearTimeout(pollTimer);if(state.project)pollTimer=setTimeout(poll,1200);}
  function completedRenderReady(){
    return state.job?.status==='completed'&&['prepare','render'].includes(state.job.kind)&&renderJob()?.id===state.job.id;
  }
  async function poll(){
    if(!state.project)return;
    if(document.hidden){schedulePoll();return;}
    try{
      const id=state.project.id,active=state.project.jobs.filter(job=>['queued','running'].includes(job.status));
      const jobs=await Promise.all(active.map(job=>api('/api/jobs/'+job.id)));
      if(state.project?.id!==id)return;
      $('#connection').hidden=true;
      let finishedFull=false;
      for(const job of jobs){
        mergeJob(job);
        if(job.status==='completed')showRenderCost(job);
        if(job.kind==='preview'&&matches(job,true)&&['failed','interrupted'].includes(job.status))state.draftError=job.error||job.message;
        if(job.id===state.job?.id){state.job=job;finishedFull=!['queued','running'].includes(job.status);}
      }
      if(finishedFull&&[2,3].includes(state.screen)&&completedRenderReady()){
        rememberPreviewView('art');showStep(4);
      }else if(state.screen===3&&state.job){
        if(finishedFull)render();
        else if(['queued','running'].includes(state.job.status)){
          $('#job-status').textContent=state.job.status==='queued'?'Queued':state.job.kind==='export'?'Saving files':'Rendering';
          $('#job-message').textContent=state.job.message;
          $('#job-elapsed').textContent=timeText(state.job.elapsed_seconds||0)+' elapsed';
          const checklist=$('.job-steps');if(checklist)checklist.innerHTML=jobSteps(state.job);
        }
      }else updateVisuals();
      if(state.screen===3)updateVisuals();
      if(state.screen===1)ensureSurface();
    }catch(error){
      if(error.status===404){state.projects=await api('/api/projects');projectsScreen();toast('This project was deleted or expired.');return;}
      $('#connection').hidden=false;
    }
    schedulePoll();
  }
  function openPrintSetup(){lockDimensions('width');$('#setup-fields').innerHTML=dimensions();$('#setup-dialog').showModal();}
  async function loadExample(name){startProject(await api('/api/examples/'+name,{method:'POST'}));}
  document.addEventListener('click',async event=>{
    const button=event.target.closest('[data-action]');if(!button||button.disabled)return;const action=button.dataset.action;
    try{
      if(action==='cancel-upload')uploadTask?.abort();
      if(action==='dismiss-cost')dismissRenderCost();
      if(action==='home'){state.projects=await api('/api/projects');home();}
      if(action==='projects'){state.projects=await api('/api/projects');projectsScreen();}
      if(action==='load-example'){button.disabled=true;try{await loadExample(button.dataset.name);}finally{button.disabled=false;}}
      if(action==='open-project')await openProject(button.dataset.id);
      if(action==='screen')await go(Number(button.dataset.screen));
      if(action==='preview-view')selectPreview(button.dataset.view);
      if(action==='style'){state.project.settings.style=button.dataset.style;state.previewView='art';sessionStorage.setItem('iswissq-view-v1-'+state.project.id,'art');state.draftError=null;state.surfaceError=null;updateArtStyleControls();await save();schedulePreview();}
      if(action==='retry-preview'){state.draftError=null;state.draftPending=true;updateVisuals();await queuePreview();}
      if(action==='retry-surface'){state.surfaceError=null;await ensureSurface();}
      if(action==='prepare')await startJob('prepare');
      if(action==='export')await startJob('export');

      if(action==='create-download-link'){button.disabled=true;try{const ex=exportJob(),share=await api(`/api/jobs/${ex.id}/download-link`,{method:'POST'});state.share={...share,jobId:ex.id,url:share.url||new URL(share.path,location.origin).href};$('#share-details').innerHTML=shareMarkup();$('#download-link').focus();$('#download-link').select();}finally{button.disabled=false;}}
      if(action==='copy-download-link'){const field=$('#download-link');field.focus();field.select();try{if(navigator.clipboard&&window.isSecureContext)await navigator.clipboard.writeText(field.value);else if(!document.execCommand('copy'))throw new Error();toast('Download link copied. Open it on your computer.');}catch{toast('The link is selected. Choose Copy to copy it.');}}
      if(action==='delete-project'){state.deleteId=button.dataset.id;$('#delete-name').textContent=state.projects.find(p=>p.id===state.deleteId)?.name||'';$('#delete-dialog').showModal();}
      if(action==='confirm-delete'){button.disabled=true;try{await api('/api/projects/'+state.deleteId,{method:'DELETE'});$('#delete-dialog').close();state.projects=await api('/api/projects');projectsScreen();toast('Project deleted.');}finally{button.disabled=false;}}
      if(action==='texture'){state.project.settings.relief=Number(button.dataset.relief);state.surfaceError=null;surfaceViewIntent?.request(surfaceKey());updateVisuals();await save();await ensureSurface();}
      if(action==='print-setup')openPrintSetup();
      if(action==='finish-setup'){commitFields();await save();$('#setup-dialog').close();if(state.screen===2)render();else updateVisuals();if([1,2].includes(state.screen))ensureSurface();}
      if(action==='interpret-prompt')await reviewPrompt();
      if(action==='close-dialog')button.closest('dialog').close();
      if(action==='cancel-job'&&state.job){state.job=await api(`/api/jobs/${state.job.id}/cancel`,{method:'POST'});await refreshProject();}
    }catch(error){toast(error.message);if(button.isConnected)button.disabled=false;}
  });
  document.addEventListener('keydown',event=>{
    const tab=event.target.closest('.preview-switch [role="tab"]');if(!tab||!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
    event.preventDefault();const tabs=[...tab.parentElement.querySelectorAll('[role="tab"]')],index=tabs.indexOf(tab),next=event.key==='Home'?0:event.key==='End'?tabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;
    selectPreview(tabs[next].dataset.view);tabs[next].focus();
  });
  document.addEventListener('change',async event=>{
    const input=event.target;
    try{
      if(input.id==='upload'){photoSelection(input);return;}
      if(input.id==='artwork-prompt'){clearTimeout(inputSaveTimer);state.project.settings.artwork_prompt=input.value.trim();state.promptError=null;await save();return;}
      if(input.id==='project-name'){clearTimeout(inputSaveTimer);state.project.name=input.value.trim()||'Untitled artwork';await save();return;}
      const key=input.dataset.setting;if(!key||!state.project)return;const s=state.project.settings;
      if(input.type==='number'&&!input.checkValidity()){input.reportValidity();return;}
      if(key==='unit'){const units={in:1,cm:2.54,mm:25.4};s.width=Math.round(s.width/units[s.unit]*units[input.value]*1000)/1000;s.height=Math.round(s.height/units[s.unit]*units[input.value]*1000)/1000;}
      s[key]=['width','height','ppi','strength'].includes(key)?Number(input.value):key==='artwork_prompt'?input.value.trim():input.value||null;
      if(['width','height'].includes(key)){state.lastDimension=key;lockDimensions(key);}else if(key==='unit')lockDimensions('width');
      if(key==='unit'&&$('#setup-dialog').open)$('#setup-fields').innerHTML=dimensions();
      if(key==='brush'&&state.screen===1)surfaceViewIntent?.request(surfaceKey());
      state.surfaceError=null;await save();
      if(['style','strength','engine'].includes(key)){state.previewView='art';sessionStorage.setItem('iswissq-view-v1-'+state.project.id,'art');updateArtStyleControls();schedulePreview();}
      else if([1,2].includes(state.screen)){ensureSurface();}
    }catch(error){toast(error.message);}
  });
  document.addEventListener('input',event=>{const input=event.target,key=input.dataset.setting;if(state.project&&input.id==='project-name'){state.saveVersion++;state.project.name=input.value.trim()||'Untitled artwork';clearTimeout(inputSaveTimer);inputSaveTimer=setTimeout(()=>save(),500);return;}if(state.project&&key==='artwork_prompt'){state.saveVersion++;state.project.settings.artwork_prompt=input.value.trim();state.promptError=null;updateVisuals();clearTimeout(inputSaveTimer);inputSaveTimer=setTimeout(()=>save(),500);return;}if(!state.project||!['width','height'].includes(key)||!input.checkValidity()||input.value==='')return;state.saveVersion++;state.project.settings[key]=Number(input.value);state.lastDimension=key;lockDimensions(key);updateVisuals();clearTimeout(inputSaveTimer);inputSaveTimer=setTimeout(()=>save(),500);});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden){clearTimeout(pollTimer);poll();}});
  window.addEventListener('online',()=>{if(state.project)poll();});
  async function boot(){try{[state.meta,state.projects]=await Promise.all([api('/api/meta'),api('/api/projects')]);const params=new URL(location.href).searchParams,id=params.get('project');if(id)await openProject(id,{startAtArtwork:params.get('step')==='artwork'});else home();}catch(error){if(error.status===404){home();toast('This project was deleted or expired.');return;}app.innerHTML=`<div class="boot"><h2>Studio unavailable.</h2><p>${esc(error.message)}</p><button class="primary" data-action="reload">Try again</button></div>`;app.addEventListener('click',()=>location.reload(),{once:true});}}
  boot();
})();
