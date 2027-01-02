'use strict';
const $=id=>document.getElementById(id);
const state={run:null,trial:null,runs:[],paused:false,busy:false,signature:'',view:'timeline',page:1,pageSize:20,query:'',pagination:null,listSignature:'',revision:0,pending:false,artifactScope:'',artifactRevision:0,eventStart:null,eventWindow:null,eventScope:'',eventOpen:new Map(),eventNested:new Map()};
function node(tag,text,className){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(className)e.className=className;return e;}
function json(value){return JSON.stringify(value,null,2);}
function secs(n){return typeof n==='number'?`${n.toFixed(1)}s`:'—';}
function statusClass(s,stopKind){if(stopKind)return ['error','startup'].includes(stopKind)?'bad':'limited';return ['passed','complete'].includes(s)?'good':['failed','runtime nonconformance','correct code / handoff failed','supported blocker / handoff failed','unsupported blocker','stopped with error','read failed','transport stopped','attempt ended / tool receipt unavailable','attempt deadline reached','request timed out','attempt ended / response unavailable'].includes(s)?'bad':['live','in progress','executing','reading','adapter pending','awaiting response'].includes(s)?'live':'';}
function badge(s,stopKind){return node('span',s,`badge ${statusClass(s,stopKind)}`);}
async function api(path,args={}){const r=await fetch(`/api/${path}?${new URLSearchParams(args)}`,{cache:'no-store'});const d=await r.json();if(!r.ok)throw new Error(d.error||`HTTP ${r.status}`);return d;}
function requestRefresh(){state.revision++;refresh(true);}
function select(run,trial=null){state.run=run;state.trial=trial;state.signature='';resetEvents();resetArtifact();$('follow').checked=false;runList();requestRefresh();}
function changePage(page){if(!state.pagination)return;state.page=Math.max(1,Math.min(page,state.pagination.pages));$('follow').checked=false;requestRefresh();}
function resetEvents(){state.eventStart=null;state.eventWindow=null;state.eventScope='';state.eventOpen.clear();state.eventNested.clear();}
function changeEventPage(direction){
  const page=state.eventWindow;if(!page)return;
  const start=direction==='older'?page.older_start:direction==='newer'?page.newer_start:null;
  if(direction!=='latest'&&start==null)return;
  state.eventStart=start;$('follow').checked=false;requestRefresh();
}
function eventNavigation(trace, archived=false){
  const page=trace?.event_window;state.eventWindow=page??null;
  $('older-events').disabled=page?.older_start==null;
  $('newer-events').disabled=page?.newer_start==null;
  $('latest-events').disabled=!page||page.latest;
  $('event-page-info').textContent=page?`Events ${(page.total_events??page.total_requests)?page.start+1:0}–${page.end} of ${page.total_events??page.total_requests} · ${archived?'Recorded excerpt':page.latest?(trace.summary?.result_recorded?'Latest recorded events':'Latest (updates as events arrive)'):'History (position held)'} · up to ${page.limit} per view`:'';
}
function runOutcomeSummary(run){
  const trials=run.trials;
  if(run.kind==='workload')return run.episode_count+' workload episodes';
  if(run.kind==='replay')return replayOutcome(run.replay);
  if(run.kind==='harbor')return run.state;
  if(run.kind==='delegated')return `Delegated work · ${trials.at(-1)?.state||'preparing'}`;
  if(run.kind==='diagnostic')return `${trials.filter(t=>t.state==='diagnostic reviewed').length}/${trials.length} diagnostics reviewed`;
  if(trials.some(t=>t.comparison_review)){
    const accepted=trials.filter(t=>t.comparison_review?.status==='accepted').length;
    const invalid=trials.filter(t=>t.comparison_review?.status==='operationally_invalid').length;
    const pending=trials.filter(t=>t.comparison_review?.status==='pending_outer_review').length;
    const without=trials.filter(t=>!t.comparison_review).length;
    return `${accepted}/${trials.length-invalid-without} accepted${invalid?` · ${invalid} operationally invalid`:''}${pending?` · ${pending} awaiting review`:''}${without?` · ${without} without comparison review`:''}`;
  }
  if(run.kind==='control'||!trials.some(t=>t.adjudication))return `${trials.filter(t=>t.state==='passed').length}/${trials.length} ${run.kind==='control'?'controls':'trials'} passed`;
  const counts={coding:0,blocker:0,pending:0,failed:0,rejected:0,stopped:0,live:0,unfinished:0};
  for(const t of trials){
    if(t.state==='passed')counts.coding++;
    else if(t.state==='supported blocker')counts.blocker++;
    else if(t.state==='runtime nonconformance')counts.rejected++;
    else if(t.state==='failed'||t.state==='unsupported blocker'||t.state==='supported blocker / handoff failed'||t.state==='correct code / handoff failed')counts.failed++;
    else if(/unsafe cleanup|cancelled|stopped/.test(t.state))counts.stopped++;
    else if(t.adjudication?.status==='pending_outer_rubric')counts.pending++;
    else if(t.state==='in progress')counts.live++;
    else counts.unfinished++;
  }
  return [
    [counts.coding,'coding pass','coding passes'],[counts.blocker,'supported blocker','supported blockers'],
    [counts.rejected,'nonconforming run','nonconforming runs'],
    [counts.pending,'awaiting review','awaiting review'],[counts.failed,'failed trial','failed trials'],
    [counts.stopped,'stopped trial','stopped trials'],[counts.live,'in progress','in progress'],
    [counts.unfinished,'unfinished','unfinished']
  ].filter(([n])=>n).map(([n,one,many])=>`${n} ${n===1?one:many}`).join(' · ');
}
function diagnosticMetrics(current,adjudication){
  const result=adjudication?.diagnostic_results;
  if(current?.diagnostic_kind==='input-probe')return [
    ['Diagnostic review',adjudication?.status==='adjudicated'?'REVIEWED':'PENDING'],
    ['Probe format',result?result.format_valid?'VALID':'INVALID':'PENDING'],
    ['Inputs within contract',result?result.inputs_valid?'YES':'NO':'PENDING'],
    ['Deterministic replay',result?result.deterministic?'YES':'NO':'PENDING'],
    ['Behavioral difference',result?result.format_valid&&result.inputs_valid&&result.deterministic?result.difference_found?'FOUND':'NOT FOUND':'UNQUALIFIED':'PENDING'],
    ['Clean completion',current?.clean===true?'YES':current?.clean===false?'NO':'PENDING'],
    ['Probe-author time',secs(current?.seconds)],['Coding-goal credit','NONE']];
  return [['Diagnostic review',adjudication?.status==='adjudicated'?'REVIEWED':'PENDING'],
    ['Soundness controls',result?result.sound_on_controls?'PASS':'FAIL':'PENDING'],
    ['Defect detection',result?result.sound_on_controls?`${result.incorrect_controls_detected}/${result.incorrect_controls_total}`:'UNSOUND TESTS':'PENDING'],
    ['Clean completion',current?.clean===true?'YES':current?.clean===false?'NO':'PENDING'],
    ['Author time',secs(current?.seconds)],['Coding-goal credit','NONE']];
}
function runList(){
  const p=state.pagination;if(!p)return;
  $('run-count').textContent=p.query?`${p.matching} / ${p.total}`:String(p.total);
  const start=p.matching?(p.page-1)*p.page_size+1:0;
  $('page-info').textContent=`${start}–${Math.min(p.page*p.page_size,p.matching)} of ${p.matching} · Page ${p.page}/${p.pages}`;
  $('previous-page').disabled=p.page<=1;$('next-page').disabled=p.page>=p.pages;
  const outside=state.run&&!state.runs.some(r=>r.name===state.run);
  $('selected-campaign').hidden=!outside;
  $('selected-campaign').textContent=outside?`Viewing ${state.run} (outside this page)`:'';
  $('page-warning').hidden=!p.unavailable?.length;
  $('page-warning').textContent=p.unavailable?.length?`${p.unavailable.length} campaign(s) temporarily unavailable; retrying on refresh.`:'';
  const signature=json([state.runs,state.run,p.query]);if(signature===state.listSignature)return;
  state.listSignature=signature;
  const frag=document.createDocumentFragment();
  for(const r of state.runs){
    const b=node('button',undefined,`run ${r.name===state.run?'selected':''}`);
    b.append(node('span',r.assignment_label || r.name,'run-name'));
    if(r.assignment_label)b.append(node('span',r.name,'run-meta'));
    const outcome=r.kind==='harbor'?runOutcomeSummary(r):`${r.kind==='replay'?replayState(r):r.state} · ${runOutcomeSummary(r)}`;
    b.append(node('span',outcome,'run-meta'));
    b.onclick=()=>select(r.name);
    frag.append(b);
  }
  if(!p.matching)frag.append(node('p',p.query?'No matching campaigns.':'No campaigns yet.','hint'));
  $('runs').replaceChildren(frag);
}
function block(parent,title,value){if(value===undefined||value===null||value==='')return;parent.append(node('h3',title),node('pre',typeof value==='string'?value:json(value)));}
function rawDetails(parent,title,value){const d=node('details');d.append(node('summary',title),node('pre',typeof value==='string'?value:json(value)));parent.append(d);}
function editText(parent,args){
  block(parent,'Path',args.path);
  for(const [key,title] of [['old_text','Old text'],['new_text','New text']]){
    if(typeof args[key]==='string'){
      parent.append(node('h3',title),node('pre',args[key]));
      if(args[key]==='')parent.append(node('span','Empty string','meta'));
    }
  }
}
function writeText(parent,args){
  block(parent,'Path',args.path);
  if(typeof args.content==='string'){
    parent.append(node('h3','Content'),node('pre',args.content));
    if(args.content==='')parent.append(node('span','Empty string','meta'));
  }
}
function requestedTools(parent,calls){
  if(!calls?.length)return;
  block(parent,'Requested tools','Decoded for inspection; this does not establish acceptance or execution.');
  for(const call of calls){
    const f=call?.function;
    if(!f)continue;
    block(parent,'Tool',f.name);
    let args=f.arguments;
    try{if(typeof args==='string')args=JSON.parse(args);}catch{block(parent,'Arguments','Not valid JSON; inspect raw payload below.');continue;}
    if(!args||typeof args!=='object'||Array.isArray(args))continue;
    if(f.name==='bash'&&typeof args.command==='string')block(parent,'Command',args.command);
    else if(f.name==='edit_file')editText(parent,args);
    else if(f.name==='write_file')writeText(parent,args);
    else block(parent,'Decoded arguments',args);
  }
  rawDetails(parent,'Raw requested tools (API representation)',calls);
}
const shellStatusHint = 'For Bash calls, exit 0 can hide an earlier failure. A pipeline normally reports the status of its last stage.';

function handoffEvidence(envelope) {
  const panel = $('handoff-evidence');
  const handoff = envelope?.handoff;
  panel.replaceChildren();
  panel.hidden = !handoff;
  if (!handoff) return;
  panel.append(node('h2', 'Worker handoff and cited evidence'));
  block(panel, 'Worker summary', handoff.summary);
  const receipt = envelope.execution_receipt;
  const observations = receipt?.selected_observations?.observations ?? [];
  if (observations.length) panel.append(node('p', shellStatusHint, 'hint'));
  for (const item of handoff.evidence ?? []) {
    if (item.kind === 'public_contract') {
      block(panel, 'Public contract clause cited by Worker', item.public_clause);
      block(panel, 'Worker interpretation', item.supports);
      continue;
    }
    const row = observations.find(record => record.observation_id === item.observation_id);
    panel.append(node('h3', 'Worker citation · ' + item.observation_id));
    if (item.supports) panel.append(node('p', item.supports));
    if (!row) {
      panel.append(node('p', 'Recorded operation unavailable in this summary.'));
      continue;
    }
    block(panel, row.command_clipped ? 'Recorded command (clipped)' : 'Recorded command', row.command);
    const flags = [];
    if (row.originally_truncated) flags.push('original tool output truncated');
    if (row.excerpt_clipped) flags.push('excerpt clipped for display');
    const status = row.returncode == null ? 'exit status unavailable' : 'exit ' + row.returncode;
    block(panel, ['Recorded response', status, ...flags].join(' · '), row.original_visible_excerpt || '(no excerpt recorded)');
  }
  if (handoff.unverified?.length) block(panel, 'Worker limitations', handoff.unverified.join('\n'));
  const files = receipt?.current_public_state;
  if (files?.file_comparison === 'captured') {
    block(panel, 'Harness file comparison since task start', {
      changed_files: files.changed_files, omitted: files.changed_files_omitted
    });
  } else if (files) {
    panel.append(node('p', 'File comparison since task start unavailable.'));
  }
  panel.append(node('p', 'Inspect final-handoff.json in Raw artifacts for the original cited observations. Compare verification claims in the submitted files as well.', 'hint'));
}

function progressReport(parent,report,measurement){
  if(report==null)return;
  const panel=node('section');
  panel.append(node('h4','Progress report · model claims'));
  panel.append(node('p','Reported progress is unverified. Citations are historical; passing check claims and empty remaining work do not establish correctness.'));
  if(typeof report!=='object'||Array.isArray(report)){block(panel,'Malformed report',report);parent.append(panel);return;}
  block(panel,'Change since prior report or task start',report.change??'unknown');
  block(panel,'Implemented · claimed',report.implemented);
  block(panel,'Check outcomes · claimed',report.checks);
  block(panel,'Remaining or unverified requirements',report.remaining);
  block(panel,'Obstacle',report.obstacle===''?'None reported':report.obstacle);
  block(panel,'Next action',report.next_action);
  block(panel,'Historical citations',report.evidence);
  block(panel,'Reporting cost',measurement??{note:'See checkpoint request time and tokens. Marginal report overhead is not separately observed.'});
  parent.append(panel);
}
function snapshots(card,body,event){
  for(const {event:id,digest,size} of event.snapshots||[]){
    const query=new URLSearchParams({run:state.run,trial:state.trial,event:id,digest});
    const figure=node('figure',undefined,'snapshot');
    const image=node('img');
    image.alt='Recorded PNG from '+id;
    [image.width,image.height]=size;
    const caption=node('figcaption',`Recorded view · ${size.join(' × ')} px · ${id}`);
    image.addEventListener('error',()=>{
      image.hidden=true;
      caption.textContent='Recorded view unavailable or changed · '+id;
    });
    // Do not load images from collapsed cards on every live refresh.
    function show(){
      if(card.open&&!image.src)image.src='/api/snapshot?'+query;
    }
    card.addEventListener('toggle',show);
    show();
    figure.append(image,caption);
    body.append(figure);
  }
}
function trajectoryCard(event,open){
  const step=event.step;
  const card=node('details',undefined,'event model');
  card.dataset.event=event.id;
  card.open=open;
  const title=node('summary');
  const actions=(step.tool_calls||[]).map(call=>call.function_name).filter(Boolean);
  const label=String(step.message||'').trim() || actions.join(', ') ||
    (step.reasoning_content?'Reasoning only':step.observation?'Recorded observation':'Recorded step');
  const kind = {answer:'ANSWER',length:'LENGTH',compaction:'COMPACT',reopen:'REOPEN'}[event.pi_kind];
  title.append(node('span',event.id,'sequence'),node('span',kind||step.source,'event-kind'),
    node('span',label.split('\n')[0].slice(0,120),'event-title'));
  const body=node('div',undefined,'event-body');
  block(body,event.pi_kind==='compaction'?'Session summary':event.pi_kind==='answer'?'Visible pi answer':'Message',step.message);
  if(event.pi_kind)block(body,'Session event',step.extra);
  block(body,'Reasoning',step.reasoning_content);
  block(body,'Terminal actions',step.tool_calls);
  snapshots(card,body,event);
  block(body,'Observed terminal output',step.observation);
  block(body,'Recorded usage',step.metrics);
  card.append(title,body);
  return card;
}
// Refresh rebuilds event cards. Keep the last few user-opened traces across refreshes.
const interruptedReasoningCache = new Map();
function replyHeading(label, omission) {
  if (!omission) return label;
  const count = n => n.toLocaleString('en-US');
  return label + ' · display omits ' + count(omission.omitted_chars) + ' of ' +
    count(omission.original_chars) + ' characters';
}

function interruptedReasoning(event) {
  const selection = {run: state.run, trial: state.trial, event: event.id};
  const key = JSON.stringify(selection);
  const details = node('details');
  const output = node('pre', 'Loading recorded reasoning…');
  const maintainer = event.interrupted_reasoning === 'maintainer';
  const partial = maintainer || event.interrupted_reasoning === 'deadline';
  const evidence = node('p');
  details.append(node('summary', maintainer ? 'Recorded reasoning before Maintainer stop' : partial ? 'Recorded reasoning before deadline' : 'Reasoning emitted before interruption'));
  if (partial) details.append(evidence);
  details.append(output);
  details.addEventListener('toggle', async () => {
    if (!details.open) return;
    let pending = interruptedReasoningCache.get(key);
    if (!pending) {
      pending = api('interrupted-reasoning', selection);
      interruptedReasoningCache.set(key, pending);
      if (interruptedReasoningCache.size > 4) {
        interruptedReasoningCache.delete(interruptedReasoningCache.keys().next().value);
      }
    }
    try {
      const result = await pending;
      if (partial) {
        const frameTime = new Date(result.last_frame_created * 1000);
        const last = result.last_frame_created == null || !Number.isFinite(frameTime.getTime()) ? 'unrecorded' : frameTime.toISOString();
        evidence.textContent = [
          `${result.frames} intact data frames`,
          `Last frame’s backend timestamp: ${last}`,
          `Agent phase ended: ${result.agent_finished_at ?? 'unrecorded'}`,
          result.incomplete_tail ? 'Incomplete trailing frame omitted' : 'Archive ends at a frame boundary',
          'Exact token usage unknown',
        ].join(' · ');
      }
      output.textContent = result.text || (partial ? 'No reasoning text in the intact frames.' : '');
    } catch (error) {
      if (interruptedReasoningCache.get(key) === pending) interruptedReasoningCache.delete(key);
      output.textContent = 'Recorded reasoning unavailable. ' + error.message;
    }
  });
  return details;
}
function originalRead(decision){
  const tool=decision.source_tool;
  if(!/^tool-\d{3,4}$/.test(tool))return null;
  const selection={run:state.run,trial:state.trial,name:tool+'.result.json'};
  const details=node('details'), preview=node('pre','Loading returned text…');
  details.append(node('summary',`Earlier read · ${decision.source_observation} · ${tool}`),preview);
  let loaded=false;
  details.addEventListener('toggle',async()=>{
    if(!details.open||loaded)return;
    loaded=true;
    try{
      const artifact=await api('artifact',selection);
      const visible=JSON.parse(artifact.text).visible;
      if(artifact.truncated||visible?.file_read?.contents_returned!==true||typeof visible.output!=='string'){
        throw new Error('Earlier text unavailable');
      }
      preview.textContent=visible.output;
    }catch(error){preview.textContent=error.message;loaded=false;}
  });
  return details;
}

function readRepeats(usage){
  const panel=$('read-repeats');
  // Keep already opened source text across live updates to unrelated costs.
  const scope=json([state.run,state.trial]);
  const sources=panel.readScope===scope?panel.readSources:new Map();
  panel.readScope=scope;
  panel.readSources=new Map();
  panel.replaceChildren();
  panel.hidden=!Array.isArray(usage?.repeats)||!usage.repeats.length;
  if(panel.hidden)return;
  panel.append(node('p','Next read tracks the first later request for the same range and file digest. A later read alone cannot establish wasted work.','hint'));
  for(const row of usage.repeats){
    const next=row?.next_read;
    const result=row?.suppressed?`${row.output_bytes_avoided} output bytes avoided`:'text returned · suppression off';
    const follow=next?`${next.tool} · ${next.reread?'explicit reread':next.suppressed?'suppressed again':'read again'}`:'no later matching read recorded';
    panel.append(node('p',`${row?.tool} · ${result} → ${follow}`));
    const key=json([row?.tool,row?.source_tool,row?.source_observation]);
    const original=sources.get(key)||(row&&originalRead(row));
    if(original){
      panel.readSources.set(key,original);
      panel.append(original);
    }
  }
}

function resetInputLabel(counts){
  if(!counts)return 'Input measurement unavailable';
  const count=n=>n.toLocaleString('en-US');
  const delta=-counts.reclaimed;
  const change=delta===0?'no change':(delta>0?'+':'−')+count(Math.abs(delta));
  return `Input ${count(counts.before)} → ${count(counts.after)} tokens (${change})`;
}

function eventCard(e,open){if(e.kind==='atif')return trajectoryCard(e,open);const d=node('details',undefined,`event ${e.kind}`);d.dataset.event=e.id;d.open=open;const title=node('summary');const kind=e.kind==='context'?(e.phase==='reset'?'RESET':e.phase==='scope'?'SCOPE':e.phase==='continuation'?'CONTINUATION':'CHECKPOINT'):e.kind==='model'?'MODEL':e.tool_name==='checkpoint_context'?'CHECKPOINT':e.tool_name==='return_scope'?'RETURN':e.review_control?'REVIEW':e.adapter_control?'FINALIZE':e.tool_name==='edit_file'?'EDIT':e.tool_name==='write_file'?'WRITE':e.tool_name==='view_image'?'IMAGE':e.tool_name==='read_file'?'READ':e.tool_name==='run_checks'?'CHECK':e.tool_name==='starter_bash'?'STARTER':e.tool_name==='starter_job'?'JOB':!e.tool_name||['bash','execute'].includes(e.tool_name)?'BASH':'TOOL';let desc;if(e.kind==='context'){desc=e.reason||e.state;}else if(e.kind==='model'){desc=`${e.finish||e.state} · ${e.usage?.completion_tokens??(e.request_end?'unknown':'…')} output tokens · ${secs(e.seconds)}`;}else{desc=e.adapter_control?`${e.tool_name} · ${e.tool_name==='checkpoint_context'?(e.checkpoint_control?'unverified memory saved':e.state):e.tool_name==='return_scope'?'return recorded; not submitted':e.review_control?'review requested; not submitted':e.terminal_control||'pending'} · no command execution`:['edit_file','write_file','read_file','view_image'].includes(e.tool_name)?`${e.tool_name} · ${e.arguments?.path||'pending'}${e.tool_name==='read_file'?` · from line ${e.arguments?.start_line??1}, up to ${e.arguments?.max_lines??200} lines`:''}`:(e.command||'').split('\n')[0].slice(0,120)||e.state;}
  const reset=e.kind==='context' && e.phase==='reset' && 'reset_counts' in e;
  if(reset)desc=resetInputLabel(e.reset_counts)+(e.reason?' · '+e.reason:'');
  if(e.display_omissions)desc+=' · shortened display';
  if(e.context?.budget_notice)desc='Budget notice · '+desc;
  if(e.context_limited_reply)desc=`Context cap ${e.limit} · ${desc}`;
  if(e.result?.stopped_by==='agent_time_reserve'&&e.result.executed===false)desc='Not started · handoff reserve · '+desc;
  if(e.result?.stopped_by==='tool_wall_limit')desc='Tool time limit · '+desc;
  const read=e.tool_name==='read_file'&&e.result?.read_decision;
  if(read?.suppressed)desc=`Reused ${read.source_observation} · ${read.output_bytes_avoided} bytes avoided · ${desc}`;
  else if(read?.reread)desc='Explicit reread · '+desc;
  else if(read?.eligible)desc='Eligible · suppression off · '+desc;
  const job=e.starter_job||e.result?.starter_job;
  if(e.tool_name==='starter_job'){
    desc=e.arguments?.cancel?'Cancel':e.arguments?.wait_seconds?'Wait up to '+secs(e.arguments.wait_seconds):'Poll';
    if(job?.state==='running'&&!e.result?.output)desc+=' · no output yet';
  }
  if(e.tool_name==='starter_bash'&&e.result?.returncode===-1&&e.result?.exception_info){
    desc='Launch refused · '+e.result.exception_info;
  }else if(job)desc=job.handle+' '+job.state+' at '+secs(job.age_seconds)+' · '+desc;
  title.append(node('span',e.id,'sequence'),node('span',kind,'event-kind'),node('span',desc,'event-title'));
  // Keep elapsed time visible even when the command or file path is ellipsized.
  if(e.kind==='tool' && Number.isFinite(e.result?.wall_seconds)){
    const wall=e.result.wall_seconds;
    const elapsed=node('span',wall>0&&wall<0.1?Math.round(wall*1000)+' ms':secs(wall));
    elapsed.title='Recorded tool wall time';
    title.append(elapsed);
    if(Number.isFinite(e.result.reaped_cpu_seconds)){
      const cpu=node('span',e.result.reaped_cpu_seconds.toFixed(3)+' CPU s');
      cpu.title='User and system CPU for reaped command processes through cleanup. May undercount auto-reaped children or exceed elapsed time with parallel work.';
      if(wall>=5)title.append(cpu);
      else elapsed.title+=' · '+cpu.textContent+' · '+cpu.title;
    }
  }
  const budget=e.result?.command_budget??e.command_budget;
  const showBudget=e.result
    ? e.result.executed!==false&&(Number.isFinite(budget?.requested_seconds)||e.result.stopped_by==='tool_wall_limit')
    : e.state==='executing';
  if(showBudget&&Number.isFinite(budget?.effective_seconds)){
    const limit=node('span','Tool '+secs(budget.effective_seconds)+' limit');
    const requested=budget.requested_seconds;
    limit.title='Effective time limit for the whole tool call, including any shell timeout.';
    if(Number.isFinite(requested)&&requested!==budget.effective_seconds){
      limit.title+=' Requested '+secs(requested)+'.';
    }
    title.append(limit);
  }
  const shellExit = kind === 'BASH' && e.state === 'returned' &&
    e.result?.executed !== false && !e.result?.stopped_by &&
    Number.isInteger(e.result?.returncode) && e.result.returncode >= 0;
  const hasStderr = shellExit && typeof e.result.stderr === 'string' && e.result.stderr.length > 0;
  const status = shellExit ? 'exit ' + e.result.returncode + (hasStderr ? ' · stderr' : '') : e.state;
  title.append(badge(status));d.append(title);const body=node('div',undefined,'event-body');
  if (shellExit) {
    const note = hasStderr ? ' Inspect stderr for diagnostics or routine messages.' : '';
    body.append(node('p', shellStatusHint + note, 'hint'));
  }
  if(reset){
    block(body,'Rendered input',resetInputLabel(e.reset_counts));
    body.append(node('p',e.reset_counts
      ?'The second count includes reset notices. The change measures prompt size only. Cache reuse and generated tokens are separate.'
      :'The reset measurement and the next request’s context record are missing, incomplete or inconsistent.','hint'));
  }
  if(job)block(body,'Starter job at this turn',job);
  if(budget)block(body,'Command budget',budget);
  if(e.result?.quiescence?.reaped_descendants)block(body,'Background processes stopped',e.result.quiescence.reaped_descendants);
  if(e.tool_name==='starter_job'||e.tool_name==='starter_bash'){
    block(body,'Call',e.arguments);
    block(body,'Call status',e.result?{wall_seconds:e.result.wall_seconds,returncode:e.result.returncode,exception_info:e.result.exception_info,truncated:e.result.truncated}:e.state);
    block(body,job?.state==='running'?'Partial output':'Output',e.result?.output);
  }else if(e.kind==='context'){block(body,'Context recovery',e.lifecycle);block(body,'Receipt',e.artifact);}else if(e.kind==='model'){block(body,'Request', {seed:e.seed,max_tokens:e.limit,messages:e.messages,finish_reason:e.finish,usage:e.usage});block(body,'Attached image snapshots',e.image_refs);block(body,'Request ended',e.request_end);block(body,'Interrupted reasoning recovery',e.preloop);block(body,'Recovered excerpt retired',e['preloop-eviction']);block(body,'Parser-control evidence',e.control_case);block(body,'Context policy',e.context);block(body,'Context accounting',e.context_usage);if(e.initial_prompt){const prompt=node('details');prompt.append(node('summary','Initial system & task prompts'),node('pre',json(e.initial_prompt)));body.append(prompt);}if(e.interrupted_reasoning){body.append(interruptedReasoning(e));}else if(e.reasoning){const reasoning=node('details');reasoning.append(node('summary',replyHeading('Reasoning emitted by model',e.display_omissions?.reasoning)),node('pre',e.reasoning));body.append(reasoning);}block(body,replyHeading('Assistant content',e.display_omissions?.content),e.content);requestedTools(body,e.tool_calls);}else if(e.adapter_control){block(body,'Tool',e.tool_name);if(e.tool_name==='checkpoint_context')progressReport(body,e.arguments?.progress,e.progress_measurement);block(body,e.tool_name==='checkpoint_context'?'Checkpoint (unverified memory)':'Model handoff (unverified)',e.arguments);block(body,'Adapter status',{terminal:(e.review_control||['checkpoint_context','return_scope'].includes(e.tool_name))?'not submitted':e.terminal_control??'pending',review:e.review_control??null,checkpoint:e.checkpoint_control??null,scope:e.scope_control??null,request_accepted:e.result?.ok??null,executed:e.executed,cleanup_required:e.cleanup_required,notice:e.executed===false?'No shell command executed. No new sandbox cleanup receipt is required.':'Execution status not established.'});block(body,'Adapter message',e.result?.stdout);block(body,'Adapter error',e.result?.stderr);if(e.cleanup)block(body,'Unexpected cleanup artifact (inspect raw evidence)',e.cleanup);}else if(e.tool_name==='view_image'){
  snapshots(d,body,e);
  block(body,'PNG snapshot',e.arguments);
  block(body,'Image read status',e.result);
}else if(e.tool_name==='read_file'){
  const result=e.result,visible=result?.visible;
  block(body,'Tool','read_file');
  block(body,'Read request',e.arguments);
  if(read?.suppressed){
    const original=originalRead(read);
    if(original)body.append(original);
  }
  block(body,'Read status',result?{ok:result.ok,seconds:result.wall_seconds,returncode:visible?.returncode,truncated:visible?.truncated,exception_info:visible?.exception_info,executed:result.executed,read_only:result.read_only,cleanup_required:result.cleanup_required,notice:result.executed===false&&result.read_only===true?'Read-only workspace snapshot inspection; no shell process or new sandbox cleanup required.':'Inspect raw receipt for execution status.'}:{state:e.state});
  block(body,'File identity and range',visible?.file_read);
  block(body,visible?.file_read?.contents_returned===false?'Existing context reference':'Returned text',visible?.output);
  if(e.cleanup)block(body,'Unexpected cleanup artifact (inspect raw evidence)',e.cleanup);
}else{if(e.tool_name==='edit_file'){block(body,'Tool','edit_file');editText(body,e.arguments||{});rawDetails(body,'Exact edit arguments (API representation)',e.arguments);}else if(e.tool_name==='write_file'){block(body,'Tool','write_file');writeText(body,e.arguments||{});rawDetails(body,'File write arguments (API representation)',e.arguments);}else{block(body,'Tool',e.tool_name);block(body,'Command',e.command);if(!e.command)block(body,'Arguments',e.arguments);}const result=e.result;block(body,'Tool status',result?{returncode:result.returncode,stopped_by:result.stopped_by,seconds:result.wall_seconds,ok:result.ok}:{state:e.state,timeout:e.timeout});block(body,'stdout',result?.stdout||e.transport_stdout);block(body,'stderr',result?.stderr||e.transport_stderr);block(body,'Check record (historical; not a correctness verdict)',e.check_record);block(body,'Workspace snapshot',result?.snapshot);if(result?.scratch_snapshot){block(body,'Attempt scratch snapshot',result.scratch_snapshot);block(body,'Scratch scope','Files preserved between tools in this attempt; excluded from the submitted workspace and evaluator. This receipt does not establish task correctness.');}block(body,'Cleanup',e.cleanup?{verified:e.cleanup.verified,active_state:e.cleanup.active_state}:null);}d.append(body);return d;}
function costBreakdown(value){
  $('cost-breakdown').hidden=!value;
  if(!value)return;
  $('cost-state').textContent=value.status;
  const fields=[
    ['Task time',secs(value.task_seconds)],
    ['First structured edit attempt ≈',secs(value.first_structured_edit_seconds_approx)],
    ['After last structured edit attempt ≈',secs(value.after_last_structured_edit_seconds_approx)],
    ['Recorded model request time',secs(value.model_request_seconds)],
    ['Checkpoint requests · within model time',secs(value.checkpoint_request_seconds)],
    ['Finalization requests · within model time',secs(value.finalization_request_seconds)],
    ['Backend prefill · overlaps model time',secs(value.backend_prompt_seconds)],
    ['Backend generation · overlaps model time',secs(value.backend_predicted_seconds)],
    ['Automatic evaluator',secs(value.verification_seconds)],
    ['Applied context resets',value.context_resets??'—'],
    ['Checkpoint tool calls',value.checkpoint_calls??'—'],
    ['read_file calls',value.read_usage?.direct_reads??value.read_calls??'—']
  ];
  if(value.reasoning_interruptions){
    fields.push(['Reasoning interruptions',value.reasoning_interruptions],
      ['Interrupted requests · within model time',secs(value.interrupted_request_seconds)],
      ['Interrupted token debit · upper bound',value.interrupted_completion_debit??'—']);
  }
  const usage=value.read_usage;
  if(typeof usage?.enabled==='boolean'){
    fields.push(['Duplicate suppression',usage.enabled?'On':'Off'],
      ['Eligible repeats',usage.eligible_repeats],['Suppressed reads',usage.suppressions],
      ['Explicit rereads',usage.explicit_rereads],['Output bytes avoided',usage.output_bytes_avoided]);
  }
  readRepeats(usage);
  $('cost-metrics').replaceChildren(...fields.map(([label,value])=>{
    const item=node('div',undefined,'metric');item.append(node('strong',value),node('span',label));return item;
  }));
  const c=value.coverage;
  $('cost-coverage').textContent=c?`Full-trial coverage: ${c.timed_requests}/${c.requests} request timings; ${c.responses}/${c.requests} responses; backend prefill/generation reports ${c.backend_prompt_reports}/${c.backend_decode_reports}. ${c.trajectory_available?'Checkpoint counts and legacy read counts use the latest saved trajectory.':'Saved trajectory unavailable. Only separately recorded counts are shown.'}${c.trajectory_truncated?' Trajectory exceeds the display reader’s size bound.':''}`:'';
  $('cost-note').textContent=value.note||'';
}
function relatedJobs(run){
  const panel=$('related'), jobs=$('related-jobs');
  const group=run.related_assignments;
  panel.hidden=!group?.attempts?.length;
  if(panel.dataset.run!==run.name){
    panel.open=false;
    panel.dataset.run=run.name;
  }
  jobs.replaceChildren();
  if(panel.hidden)return;
  $('related-title').textContent=`${group.attempts.length} jobs with this public contract · ${group.public_contract_sha256.slice(0,12)}`;
  const table=node('table'), header=node('tr');
  for(const title of ['Assignment and session','Model profile','Worker time','Clean submission','Lab review and delivery']){
    header.append(node('th',title));
  }
  table.append(header);
  for(const attempt of group.attempts){
    const row=node('tr'), job=node('td'), review=node('td');
    const current=attempt.run===run.name;
    const name=node(current?'strong':'a',attempt.label||attempt.run);
    if(current)row.setAttribute('aria-current','true');
    else name.setAttribute('href','/?'+new URLSearchParams({run:attempt.run}));
    job.append(name,node('small',attempt.session_id||'Session unavailable'),
      node('small',(current?'Selected · ':'')+attempt.run));
    review.append(node('span',attempt.review||'No Lab review recorded'));
    if(attempt.delivery){
      const {pr,state,observed_at}=attempt.delivery;
      const link=node('a',`PR #${pr.split('/').pop()} · ${state.toLowerCase()}`);
      link.setAttribute('href',pr);
      review.append(link,node('small','Observed '+observed_at));
      if(attempt.delivery.head_changed)review.append(node('small','PR head differs from the checked revision.'));
    }
    const clean=attempt.clean===true?'Yes':attempt.clean===false?'No':'Unknown';
    row.append(job,node('td',attempt.profile||'Unknown'),node('td',secs(attempt.worker_seconds)),node('td',clean),review);
    table.append(row);
  }
  jobs.append(table);
}
function deliverySteps(run,trace,decision,verified){
  const panel=$('delivery'), rows=$('delivery-steps');
  panel.hidden=run.kind!=='delegated';
  rows.replaceChildren();
  if(panel.hidden)return;
  const job=run.delegation;
  function row(label,...content){
    const value=node('dd');value.append(...content);rows.append(node('dt',label),value);
  }
  const result=job?.result?.result, check=result?.checks_passed??trace?.summary?.independent_checks_passed;
  const original=result?.artifact?.manifest_sha256||(verified && job.outer_review.artifact==='artifact'?job.outer_review.artifact_sha256:null);
  const review=verified?job.outer_review:null;
  const id=value=>node('code',value);
  const txt=value=>node('span',value);
  const submission=original?id(original):txt(job?.state?.state==='running'?'Worker running':'Artifact identity unavailable');
  if(trace?.diff){
    const button=node('button','View submitted patch');
    button.onclick=()=>{document.querySelector('.tab[data-tab="result"]').click();$('diff-title').scrollIntoView();};
    row('Worker submission',submission,button);
  }else row('Worker submission',submission);
  row('Frozen verifier',txt(check===true?'Passed on the Worker submission':check===false?'Failed on the Worker submission':'Result unavailable'));
  row('Lab review at handoff',txt(decision||'Awaiting job evidence'),...(review?.notes?[txt(review.notes)]:[]));
  if(review?.artifact_sha256)row('Reviewed artifact',id(review.artifact_sha256));
  if(review?.artifact==='reviewed-artifact' && job.reviewed_diff){
    const details=node('details');
    details.append(node('summary','View repaired patch'),node('pre',job.reviewed_diff));
    row('Reviewed changes',details);
  }
  if(review?.verification)row('Maintainer verification',txt(review.verification));
  const record=job?.delivery;
  const applied=decision?.endsWith(' · applied to checkout');
  if(!record || !applied || record.error){
    let next='Lab Maintainer · review or record delivery';
    if(!job || ['accepted','starting','queued','running'].includes(job.state?.state))next='Delegate · awaiting job completion';
    if(review?.decision==='rejected')next='Lab Maintainer · rejected this submission';
    if(decision?.includes('reconciliation') || record?.error || (record && !applied))next='Lab Maintainer · reconcile receipts';
    row('Receiver',txt('No verified receiving observation'));
    row('Next decision',txt(next));
    return;
  }
  const repo=record.pr.slice(0,record.pr.lastIndexOf('/pull/'));
  function link(label,url){
    const a=node('a',label);a.setAttribute('href',url);return a;
  }
  row('Proposed revision',link(record.revision,repo+'/commit/'+record.revision),txt('Tree '+record.tree));
  row('Checks on proposed revision',txt(record.checks));
  row('Receiver',link('Receiving PR #'+record.pr.split('/').pop(),record.pr),
      txt(record.state.toLowerCase()+' · observed '+record.observed_at),
      txt('Observed PR head '+record.head));
  if(record.merge_commit)row('Merge commit',link(record.merge_commit,repo+'/commit/'+record.merge_commit));
  if(record.head!==record.revision)row('Revision changed',txt('The observed PR head differs from the checked proposal. Its checks require separate evidence.'));
  const history=job.deployments;
  if(history?.error){
    row('Deployment history',txt(history.error));
  }else if(history?.length){
    row('Deployment history',txt('Past observations only. Current state is unknown. Different bytes alone do not establish a regression.'));
    for(const entry of history){
      const result=entry.attestation
        ? 'Receiver attestation · '+entry.attestation
        : 'Receiver-supplied SHA-256 · '+(entry.matches?'matches reviewed file':'differs from reviewed file');
      row('Observation',txt(entry.environment+' · '+(entry.deployment??'deployment unknown')),
          txt(entry.observed_at),txt(result),txt(entry.scope),
          ...(entry.path?[id(entry.path),id(entry.sha256)]:[]),
          txt('Evidence · '+entry.evidence));
    }
  }else{
    row('Deployment',txt('No deployment observations recorded.'));
  }
  row('Next decision',txt(record.state==='OPEN'?'Receiving maintainer · review on the PR':'PR '+record.state.toLowerCase()+' · see the receiving discussion for what landed'));
}
function delegatedMetrics(run,trace){
  const job=run.delegation, result=job?.result?.result, summary=trace?.summary;
  const check=result?.checks_passed??summary?.independent_checks_passed;
  const useKind=job?.classification?.kind;
  const stop=trace?.worker_stop;
  const verdict=run.trials.find(t=>t.name===state.trial)?.state;
  return [['Use',useKind==='lifecycle_acceptance'?'LIFECYCLE CHECK':useKind==='diagnostic_replay'?'DIAGNOSTIC REPLAY':useKind==='useful_work'?'USEFUL WORK':'UNCLASSIFIED'],['Execution',job?.state?.state||run.state],
    ...(run.host_profile==='dedicated'?[['Host policy','Dedicated GPU · no managed services']]:[]),
    ...(stop?[['Worker exit',stop.status,stop.reason]]:[]),
    ['Independent checks',check===true?'PASS':check===false?'FAIL':'UNVERIFIED'],
    ['Clean model completion',summary?.clean_agent_completion===true?'YES':summary?.clean_agent_completion===false?'NO':run.archived_example?'UNAVAILABLE':'PENDING'],
    ['Outer acceptance',verdict?.startsWith('outer review ')?verdict.slice('outer review '.length).split(' · ')[0]:run.archived_example?'UNAVAILABLE':'PENDING'],
    ['Applied to checkout',verdict?.endsWith(' · applied to checkout')?'YES':job?.application?'UNCONFIRMED':run.archived_example?'UNAVAILABLE':'NO'],
    ['Dispatch to artifact',secs(job?.result?.dispatch_seconds??job?.state?.dispatch_seconds)],
    ['Worker task time',secs(summary?.task_wall_seconds)],
    ['Cleanup',job?.state?.cleanup_verified===true?'VERIFIED':'PENDING']];
}
function jobDetails(run,trace){
  const delegated=run.kind==='delegated';
  const excerpt=$('excerpt-note');
  excerpt.hidden=!run.archived_example;
  excerpt.textContent=run.archived_example?'Recorded excerpt · one selected tool call. Model turns, per-request timings, full configuration and server logs are omitted.':'';
  const review=$('review-note');
  const selected=run.trials.find(t=>t.name===state.trial);
  const decision=selected?.state;
  const label=run.delegation?.outer_review?.decision?.replaceAll('_',' ');
  const verifiedReview=label && (decision===`outer review ${label}` || decision===`outer review ${label} · applied to checkout`);
  review.hidden=!(verifiedReview && run.delegation?.outer_review?.notes);
  review.textContent=review.hidden?'':run.delegation.outer_review.notes;
  relatedJobs(run);
  deliverySteps(run,trace,decision,verifiedReview);
  $('job-details').hidden=!delegated;
  $('outcome-title').textContent=delegated?'Worker result and unverified handoff':run.kind==='harbor'?(harborNative(selected?.runner||trace?.runner)?'Harbor verifier':'Harbor verifier and Worker handoff'):'Verified outcome';
  const diffFormat={compact:'Compact review diff',mixed:'Compact and recorded hunks',recorded:'Recorded diff',recorded_truncated:'Recorded diff · preview truncated'};
  const patchTitle=delegated?'Original worker patch · outer repairs are recorded separately':run.kind==='harbor'?'Submitted artifact':'Final patch';
  const format=trace?.diff && (delegated || trace.diff_format==='recorded_truncated') && diffFormat[trace.diff_format];
  $('diff-title').textContent=format?`${patchTitle} · ${format}`:patchTitle;
  $('job-evidence').textContent=delegated?json(run.delegation||{status:'Preparing durable job evidence'}):'';
  $('record-type').textContent=delegated?(run.delegation?.classification?.kind==='lifecycle_acceptance'?'DELEGATION LIFECYCLE ACCEPTANCE':'DELEGATED REPOSITORY WORK'):run.kind==='harbor'?'HARBOR TRIAL':run.kind==='continuation'?'CONTROLLED CONTINUATION EXPERIMENT':'EXPERIMENT RECORD';
  $('timing-note').textContent=delegated?'Dispatch includes setup, task, verification and cleanup; outer review is separate':run.kind==='harbor'?'Agent and verifier times are phases of the whole Harbor trial. Backend loading and prompt warming precede it.':run.kind==='continuation'?'Timings begin at a saved boundary; earlier work and priming are reported separately':'Refreshes every 2 seconds · task timing excludes model loading';
}
function replayState(run){
  const {counts,comparison_complete}=run.replay;
  if(comparison_complete===false && counts.measured && counts.skipped && !counts.failed && run.restored===true){
    return 'incomplete comparison';
  }
  return run.state;
}

function replayOutcome(replay){
  const counts=Object.entries(replay.counts).filter(([,count])=>count>0);
  return counts.length?counts.map(([label,count])=>count+' '+label).join(' · '):'Diagnostic replay';
}

function replayCallTable(calls){
  const table=node('table',undefined,'replay-calls');
  const header=node('tr');
  for(const label of ['Request','Prompt tokens evaluated','Cached tokens','Output tokens','Prefill tok/s','Decode tok/s','Wall time']){
    const th=node('th',label);
    th.setAttribute('scope','col');
    header.append(th);
  }
  const head=node('thead');
  head.append(header);
  table.append(head);
  const body=node('tbody');
  for(const call of calls){
    const timing=call.timings??call.server_timings??{};
    const rate=n=>Number.isFinite(n)?n.toFixed(1):'—';
    const row=node('tr');
    for(const value of [call.phase??call.arm??'—',timing.prompt_n,timing.cache_n,timing.predicted_n,
      rate(timing.prompt_per_second),rate(timing.predicted_per_second),secs(call.wall_s??call.wall_seconds)]){
      row.append(node('td',value??'—'));
    }
    body.append(row);
  }
  table.append(body);
  return table;
}

function renderReplay(run){
  const panel=$('replay-panel'), replay=run.replay;
  const experiment=run.lifecycle?.experiment??{};
  const blocks=experiment.blocks??experiment.rows??[];
  const background=run.lifecycle?.background??{};
  $('record-type').textContent='DIAGNOSTIC REPLAY';
  $('title').textContent=run.name;
  $('subtitle').textContent=[run.model,replay.context_tokens?replay.context_tokens.toLocaleString('en-US')+'-token context':null,typeof replay.description==='string'?replay.description:null].filter(Boolean).join(' · ');
  $('run-state').textContent=replayState(run);
  $('run-state').className='badge '+statusClass(replayState(run));
  $('excerpt-note').hidden=true;
  $('source').textContent=run.source??run.name;
  $('timing-note').textContent='Times are per recorded inference request.';
  const meta=[replayOutcome(replay)];
  if(replay.tools_executed!=null)meta.push(replay.tools_executed+' tools executed');
  if(background.command_exit_code!=null)meta.push('wrapper exit '+background.command_exit_code);
  if(run.restored!=null)meta.push(run.restored?'background restored':'background restoration failed');
  panel.replaceChildren(node('p',meta.join(' · '),'hint'));
  for(const arm of replay.arms){
    const receipt=blocks[arm.index];
    const section=node('section',undefined,'replay-arm');
    section.append(node('h2',(receipt.label??'Measurement')+' · '+arm.state));
    if(arm.state==='skipped'){
      if(receipt.predicted_free_mib!=null)section.append(node('p','Projected free VRAM: '+receipt.predicted_free_mib+' MiB'));
    }else if(receipt.all_min_free_mib!=null){
      section.append(node('p','Minimum sampled free VRAM: '+receipt.all_min_free_mib+' MiB'));
    }
    if(receipt.error)section.append(node('p',receipt.error));
    if(Array.isArray(receipt.calls)&&receipt.calls.length)section.append(replayCallTable(receipt.calls));
    rawDetails(section,'Recorded measurement',receipt);
    panel.append(section);
  }
  if(!replay.arms.length)panel.append(node('p',Object.keys(background).length?'No arm measurements were recorded.':'Waiting for the measurement receipt.'));
  rawDetails(panel,'Setup and restoration',{configuration:run.config,freeze_sha256:replay.freeze_sha256,background,
    voice:run.lifecycle?.voice,ollama:run.lifecycle?.ollama,terminal:experiment.terminal,restoration_sha256:experiment.restoration_sha256});
}

function renderWorkload(run){
  $('record-type').textContent='WORKLOAD CAMPAIGN';
  $('title').textContent=run.name;
  $('subtitle').textContent=[run.workload.rule,Array.isArray(run.workload.seeds)?'Seed order '+run.workload.seeds.join(', '):null].filter(Boolean).join(' · ');
  $('run-state').textContent=run.state;
  $('run-state').className='badge '+statusClass(run.state);
  $('source').textContent=run.source;
  $('timing-note').textContent='Elapsed times are recorded per episode through the last observation.';
  $('excerpt-note').hidden=true;
  const panel=$('workload-panel');
  panel.replaceChildren();
  for(const episode of run.workload.episodes){
    const section=node('section',undefined,'replay-arm');
    const tasks=Object.keys(episode.quotas);
    const filled=tasks.filter(task=>episode.deficits[task]===0).length;
    section.append(node('h2',episode.name),node('p',[
      episode.state, filled+' of '+tasks.length+' task quotas filled',
      episode.attempts.length+' attempts'
    ].join(' · ')));
    if(episode.profile)section.append(node('p',episode.profile,'hint'));
    section.append(node('p',episode.clock+' · '+secs(episode.observed_s)+' observed / '+secs(episode.budget_s)+' budget'));
    if(episode.opened)section.append(node('p','Opened '+episode.opened,'hint'));
    if(episode.time_to_quota_s!==null)section.append(node('p','Time to fill all quotas: '+secs(episode.time_to_quota_s)));
    if(episode.stop_reason)section.append(node('p','Stop reason: '+episode.stop_reason.replaceAll('_',' ')));
    const counts=node('ul');
    for(const task of tasks){
      counts.append(node('li',task+' · '+episode.accepted_toward_quota[task]+'/'+episode.quotas[task]+' accepted · '+episode.deficits[task]+' remaining'));
    }
    section.append(counts);
    if(episode.attempts.length){
      const table=node('table',undefined,'replay-calls');
      const head=node('thead'),header=node('tr');
      for(const title of ['Attempt','Seed','Disposition','Dispatched','Pilot returned','Verdict']){
        const cell=node('th',title);cell.setAttribute('scope','col');header.append(cell);
      }
      head.append(header);table.append(head);
      const body=node('tbody');
      for(const attempt of episode.attempts){
        const row=node('tr'),cell=node('td');
        if(attempt.run){
          const link=node('a',attempt.task);
          const query=new URLSearchParams({run:attempt.run});
          if(attempt.trial)query.set('trial',attempt.trial);
          link.setAttribute('href','/?'+query.toString());
          cell.append(link);
        }else cell.textContent=attempt.task;
        row.append(cell);
        for(const value of [attempt.seed??'—',attempt.state,secs(attempt.dispatch_offset_s),secs(attempt.pilot_return_offset_s),secs(attempt.verdict_s)])row.append(node('td',value));
        body.append(row);
        if(attempt.review_reason){
          const reason=node('tr'),note=node('td','Outer review · '+attempt.review_reason);
          note.setAttribute('colspan','6');
          reason.append(note);body.append(reason);
        }
      }
      table.append(body);section.append(table);
    }
    panel.append(section);
  }
}
function renderMemoryGuard(container, evidence) {
  container.replaceChildren();
  container.hidden = !evidence;
  if (!evidence) return;
  container.append(node('h2', 'Memory guard'), node('p', evidence.phase));

  function addQuantities(sample) {
    const list = node('dl', undefined, 'memory-guard-quantities');
    for (const [key, label, unit] of [
      ['elapsed_s', 'Time since this monitor’s baseline', 's'],
      ['swap_growth_mib', 'System-wide swap-out growth', 'MiB'],
      ['available_gib', 'Available RAM', 'GiB'],
      ['stall_percent', 'Full memory stalls over the sample interval', '%'],
    ]) {
      const value = sample[key];
      const text = Number.isFinite(value) ? Number(value.toFixed(2)) + ' ' + unit : 'Not measured';
      list.append(node('dt', label), node('dd', text));
    }
    container.append(list);
  }

  if (evidence.inner) {
    container.append(node('h3', 'Server owner stopped'), node('p', evidence.inner.reason));
    addQuantities(evidence.inner);
  }
  const outer = evidence.outer;
  if (outer) {
    const state = outer.triggered === true ? 'triggered' :
      outer.triggered === false ? 'no trigger recorded' : 'trigger unknown';
    container.append(node('h3', 'Whole-command watchdog · ' + state));
    for (const reason of outer.reasons) container.append(node('p', reason));
    container.append(node('p', outer.sample_label));
    addQuantities(outer);
  }
  const cleanup = evidence.cleanup_verified;
  container.append(node('p', 'Scope cleanup · ' +
    (cleanup === true ? 'verified' : cleanup === false ? 'verification failed' : 'unknown')));
  container.append(node('p', 'Each monitor measures from its own baseline. Swap writes cover the entire host.', 'hint'));
}

function piMetrics(ending, resume){
  const rows=[];
  if(resume)rows.push(['Pi reopened after length stop',`step-${resume.cutoff_step} → step-${resume.prompt_step}`,
    `${resume.calls_left} request${resume.calls_left===1?'':'s'} and ${secs(resume.seconds_left)} left at reopen`]);
  if(!ending)return rows;
  const answer=ending.kind==='answer';
  rows.push([answer?'Visible pi answer':'Pi length stop',`step-${ending.step}`,
    answer?'Check the trial outcome separately.':'No clean final answer.']);
  if(ending.trailing_compactions){
    const total=ending.total_output_tokens;
    rows.push([answer?'Output tokens after answer':'Output tokens after length stop',
      ending.trailing_output_tokens?.toLocaleString('en-US')??'Unknown',
      `${ending.trailing_compactions} trailing compaction${ending.trailing_compactions===1?'':'s'}`+
      (total==null?'':` · ${total.toLocaleString('en-US')} total recorded output tokens`)]);
  }
  return rows;
}
function miniMetrics(outcome){
  const count=outcome?.summary_requests;
  if(!Number.isSafeInteger(count)||count<=0)return [];
  const replacements=Number.isSafeInteger(outcome.compactions)?outcome.compactions:'—';
  const rows=outcome.summary_attempts;
  const metrics=[['Summary requests',count,`${replacements} replacement${replacements===1?"":"s"} installed`]];
  if(!Array.isArray(rows)||rows.length!==count){
    metrics.push(['Summary finishes','Unknown','No complete per-request breakdown recorded.']);
    return metrics;
  }
  for(const row of rows){
    const state=({complete:'Stop',empty:'Empty',clipped:'Clipped',context_rejected:'Context rejected'})[row?.state];
    const detail=[
      row?.finish_reason?`finish ${row.finish_reason}`:null,
      row?.replaced===true?'installed':row?.replaced===false?'not installed':null,
      Number.isSafeInteger(row?.headroom_tokens)?`${row.completion_tokens} of ${row.headroom_tokens} available tokens`:null,
      Number.isSafeInteger(row?.next_prompt_tokens)?`next prompt ${row.next_prompt_tokens} tokens`:null,
    ];
    metrics.push([`Summary request ${row?.request??'—'}`,typeof state==='string'?state:'Unknown',detail.filter(Boolean).join(' · ')]);
  }
  return metrics;
}

function terminusMetrics(cost){
  if(!cost)return [];
  const count=n=>n.toLocaleString('en-US');
  const metrics=[];
  if(cost.harbor_tokens!=null){
    metrics.push(['Harbor output tokens',count(cost.harbor_tokens),
      cost.harbor_episodes!=null?`${count(cost.harbor_episodes)} reported episodes`:undefined]);
  }
  if(cost.status==='unknown'){
    metrics.push(['Server comparison','Unknown',cost.reason]);
    return metrics;
  }
  const missing=cost.status==='unrepresented';
  metrics.push(['Server output tokens',count(cost.server_tokens),
    `${count(cost.server_generations)} generations excluding warmup · `+
    (missing?'One extra truncated generation':'Matches native steps')]);
  if(missing){
    metrics.push(['Output tokens missing from Harbor',count(cost.extra_tokens),
      `${secs(cost.extra_decode_seconds)} of decoding already included in agent time.`]);
  }
  return metrics;
}

function harborCheckMetrics(summary){
  if(summary?.startup_exit)return [['Client startup','Exit '+summary.startup_exit,'No upstream grade.']];
  if(summary?.host_guard){
    const guard=summary.host_guard;
    return [['Host guard','Interrupted',`${guard.by} · ${guard.reason} · ${guard.container_cleanup_note}`]];
  }
  if(summary?.pytest_crash){
    return [['Pytest process',summary.pytest_crash,'Reported by the verifier shell. No complete pytest case count.']];
  }
  const cases=summary?.pytest_cases;
  const entries=summary?.ctrf_summary?.tests;
  const recorded=Number.isSafeInteger(entries)&&entries>=0;
  const label=entries===1?'CTRF entry':'CTRF entries';
  if(!cases){
    return recorded?[[label,entries,'No confirmed pytest case count. One entry can group several cases.']]:[];
  }
  const notes=[];
  if(cases.deselected)notes.push(`${cases.deselected} deselected`);
  if(recorded)notes.push(`${entries} ${label}`);
  if(recorded&&entries!==cases.total)notes.push('Entry and case counts differ.');
  return [['Pytest cases passed',`${cases.passed} / ${cases.total}`,notes.join(' · ')]];
}

function testDeliveryMetric(delivery){
  if(!delivery)return [];
  const label=delivery.passed===true?'PASS':delivery.passed===false?'FAIL':'UNAVAILABLE';
  const note=delivery.error??({
    no_added_pass:'No additional passing test discovered',
    discovery_failed:delivery.stopped_by??'Discovery failed',
    supplied_suite_changed:'Supplied suite changed',
    passed:delivery.tests_run+' run, '+delivery.ignored+' ignored, '+delivery.supplied_tests+' supplied',
  })[delivery.status];
  return [['Test delivery',label,note]];
}

function fileScopeMetric(scope){
  if(!scope)return [];
  if(scope.passed===true)return [['File scope','PASS']];
  if(scope.passed!==false)return [['File scope','UNAVAILABLE',scope.error]];
  const violations=scope.violations??[];
  const notes=violations.slice(0,3).map(v=>v.operation+' '+JSON.stringify(v.path));
  const more=scope.violation_count-notes.length;
  if(more>0)notes.push('and '+more+' more');
  return [['File scope','FAIL',notes.join(' · ')]];
}

function exportMetrics(summary){
  const group=summary?.export_choice;
  const rows=[];
  if(group){
    const note=[group.paths.join(' or ')];
    if(group.received.length)note.push('Collected '+group.received.join(', '));
    if(group.absent_alternatives.length)note.push('Unused alternative absent '+group.absent_alternatives.join(', '));
    rows.push(['Alternative export',group.state,note.join(' · ')]);
    if(group.missing_required.length)rows.push(['Required export','Missing',group.missing_required.join(', ')]);
    if(group.unresolved.length)rows.push(['Transfer status','Unresolved',group.unresolved.join(', ')]);
  }
  const failures=summary?.failed_exports?.filter(p=>!group?.unresolved.includes(p));
  if(failures?.length)rows.push(['Artifact export','Failed',failures.join(', ')]);
  return rows;
}

function harborNative(runner){
  return Boolean(runner)&&runner!=='Worker';
}

function harborVariant(trial){
  const config=trial.configuration;
  if(!config)return '';
  if(trial.runner==='Terminus-2'){
    if(config.adapter==='terminus_recovery:BoundedTerminus2')return 'Bounded recovery';
    if(config.adapter==='terminus_pacing:PacedTerminus2')return 'Completion-aware pacing';
    return '';
  }
  if(trial.runner==='mini-SWE-agent (Lab)'){
    const threshold=config.mini_threshold==null?'':` at ${Math.round(config.mini_threshold*100)}%`;
    return [config.mini_version,config.mini_context==='compact'?'Automatic compaction'+threshold:null]
      .filter(Boolean).join(' · ');
  }
  if(trial.runner!=='pi')return '';
  return [
    config.pi_keep_recent_tokens!=null?`Keep ${config.pi_keep_recent_tokens.toLocaleString('en-US')} tokens`:null,
    config.pi_bash_preview?'8 KiB Bash preview':null,
    config.pi_skip_final_compaction?'Skip final compaction':null,
    config.pi_continue_on_length?'Reopen on length':null,
    config.pi_image_hint?'Image hint':null,
  ].filter(Boolean).join(' · ');
}
function renderBenchmark(run){
  const panel=$('benchmark'), report=run.benchmark;
  panel.hidden=!report;
  if(!report){panel.replaceChildren();return;}
  const summary=node('summary',run.state);
  panel.replaceChildren(summary);
  if(report.error)return;
  const title=node('p',`${report.dataset} · ${report.selected} of ${report.dataset_size} dataset tasks selected · ${report.expected} scheduled attempts`);
  title.title=`Dataset ${report.version}\nFreeze SHA-256 ${report.freeze_sha256}`;
  const pending=Object.entries(report.counts).filter(([k])=>k!=='valid').map(([k,n])=>`${n} ${k}`);
  const stops=Object.entries(report.stops).map(([k,n])=>`${n} ${k} stop${n===1?'':'s'}`);
  panel.append(title,node('p',['Upstream rewards only',...pending,...stops].join(' · '),'hint'));
  const clocks=node('div',undefined,'benchmark-clocks');
  for(const [key,label] of [['client','Client'],['warmup','Warm-up'],['trial','Whole trial'],['environment','Setup'],['agent','Agent'],['verifier','Verifier']]){
    const t=report.timing[key], box=node('div');
    box.append(node('span',label,'meta'),node('strong',t.recorded?secs(t.seconds):'—'));
    if(t.recorded!==report.expected)box.append(node('small',`${t.recorded}/${report.expected} recorded`,'meta'));
    clocks.append(box);
  }
  panel.append(clocks,node('p','Totals for scheduled attempts. Client includes warm-up and trial. Trial includes setup, agent and verifier. Extra attempts and backend launches are excluded.','hint'));
  const list=node('div',undefined,'benchmark-grid'), seen=new Set(run.trials.map(t=>t.name));
  for(const e of [...report.entries,...report.extra.map(name=>({name,task:name,status:'extra'}))]){
    const label=e.status==='valid'?`reward ${e.reward}`:e.status;
    const button=node('button',undefined,'trial'+(state.trial===e.name?' selected':''));
    button.title=[e.name,e.profile,e.seed!=null?`seed ${e.seed}`:null].filter(Boolean).join(' · ');
    button.append(node('span',e.task),node('strong',[label,e.stop].filter(Boolean).join(' · ')));
    button.disabled=!seen.has(e.name);
    if(!button.disabled)button.onclick=()=>select(run.name,e.name);
    button.dataset.result=e.stop||e.status!=='valid'?'inspect':String(e.reward);
    list.append(button);
  }
  panel.append(list);
}
function render(run,trace){
  renderBenchmark(run);
  renderMemoryGuard($('memory-guard'),run.memory_guard);
  const replay=run.kind==='replay';
  const workload=run.kind==='workload';
  $('trial-panels').hidden=replay||workload;
  $('workload-panel').hidden=!workload;
  $('replay-panel').hidden=!replay;
  if(workload){renderWorkload(run);return;}
  if(replay){renderReplay(run);return;}
  const scope=json([run.name,state.trial]);if(scope!==state.artifactScope){resetArtifact();state.artifactScope=scope;}if(scope===state.eventScope){for(const row of document.querySelectorAll('details.event'))state.eventOpen.set(row.dataset.event,row.open);for(const d of document.querySelectorAll('details.event details'))state.eventNested.set(json([d.closest('.event').dataset.event,d.querySelector('summary').textContent]),d.open);}else{state.eventOpen.clear();state.eventNested.clear();state.eventScope=scope;}const beforeOpen=new Set([...state.eventOpen].filter(([,open])=>open).map(([id])=>id));const nestedOpen=[...state.eventNested].filter(([,open])=>open).map(([key])=>JSON.parse(key));eventNavigation(trace,run.archived_example);handoffEvidence(trace?.summary?.final_handoff);costBreakdown(trace?.cost_breakdown);jobDetails(run,trace);const closeToBottom=state.signature&&window.innerHeight+window.scrollY>=document.body.scrollHeight-160;const scroll=window.scrollY;$('title').textContent=run.delegation?.label||run.name;const current=run.trials.find(t=>t.name===state.trial);
const headerModel=run.kind==='harbor'&&current?current.model:run.model;
if(run.kind==='harbor'&&current)$('title').textContent=current.task;
const trialIdentity=run.kind==='harbor'&&current?[current.runner,harborVariant(current),current.seed!=null?`seed ${current.seed}`:null,run.name]:[];
$('subtitle').textContent=[headerModel||(run.kind==='control'?'':'Model not recorded'),...trialIdentity,run.protocol||(run.kind==='control'?'Parser-only control':'Original MVP protocol'),run.kind==='harbor'&&current?.agent_limit_seconds!=null?`${current.agent_limit_seconds}s agent ceiling`:run.kind==='continuation'?'Controlled fixed-world continuations; original budgets retained':run.budget?`${run.budget}s task ceiling`:''].filter(Boolean).join(' · ');const displayState=run.kind==='harbor'&&current?current.state:run.state;$('run-state').textContent=displayState;$('run-state').className=`badge ${statusClass(displayState,current?.stop_kind)}`;
const summary=trace?.summary;const control=current?.kind==='control';const adjudication=current?.adjudication??trace?.outer_adjudication??summary?.task_adjudication;const pending=['pending_outer_rubric','pending_outer_review'].includes(adjudication?.status);const reviewed=adjudication?.status==='adjudicated';const blocker=reviewed&&adjudication?.disposition==='supported_blocker';const rejectedBlocker=reviewed&&adjudication?.disposition==='unsupported_blocker';const nonconforming=reviewed&&adjudication?.disposition==='nonconforming_run';const metrics=run.kind==='harbor'&&!current?[]:run.kind==='harbor'?[
  ...(current?.prefix_warmup?[['Prefix warmup',current.prefix_warmup.state==='complete'?secs(current.prefix_warmup.seconds):'Requested',current.prefix_warmup.state==='complete'?`${current.prefix_warmup.prompt_tokens??'Unknown'} prompt tokens · before trial start`:'Completion has not been recorded.']]:[]),
  ['Upstream reward',current?.reward_valid===false?'INVALID':current?.reward??'—',current?.reward_valid===false?(current.reward==null?'Harbor recorded no usable reward.':`Harbor marked the recorded value ${current.reward} invalid.`):current?.reward_status==='unconfirmed'?'Harbor did not record validity.':current?.reward==null?'No upstream reward recorded.':'Reported by the separate Harbor verifier.'],
  ...(trace?.stop_request ? [['Stop requested',trace.stop_request.by,
    `${trace.stop_request.reason} · ${trace.stop_request.requested_at} · No acknowledgement recorded.`]] : []),
  ...(summary?.maintainer_stop ? [['Maintainer stop',summary.maintainer_stop.by,
    `${summary.maintainer_stop.reason} · requested ${summary.maintainer_stop.requested_at} · observed ${summary.maintainer_stop.observed_at}`]] : []),
  ...(summary?.rlm_ending==='extracted'?[['DSPy RLM ending','Iteration limit',
    'DSPy extracted an answer from history without a successful SUBMIT. Check the workspace separately.']]:
    summary?.rlm_ending==='submitted'?[['DSPy RLM ending','SUBMIT',
    'The REPL returned a solution. Check the workspace separately.']]:[]),
  ...exportMetrics(summary),
  ...harborCheckMetrics(summary),
  ...miniMetrics(summary?.agent_outcome),
  ...terminusMetrics(summary?.terminus_cost),
  ...piMetrics(summary?.pi_ending,summary?.pi_continuation),
  ...(harborNative(current?.runner)?[]:[['Worker exit',current?.outcome??'—']]),['Agent time',secs(current?.seconds),current?.agent_limit_seconds!=null?`${current.agent_limit_seconds}s execution limit`:undefined],['Verifier phase',secs(current?.verifier_seconds),current?.verifier_limit_seconds!=null?`${current.verifier_limit_seconds}s verification limit`:undefined],['Whole Harbor trial',secs(current?.whole_trial_seconds),'Includes setup, transfer, grading and teardown. Model loading and prompt warming precede the trial.']
]:run.kind==='delegated'?delegatedMetrics(run,trace):current?.kind==='diagnostic'?diagnosticMetrics(current,adjudication):control?[['Control result',current?.passed===true?'PASS':current?.passed===false?'FAIL':'PENDING'],['Commands executed',current?.commands_executed??'PENDING'],['Control time',secs(current?.seconds)],['Service restoration',run.host_profile==='dedicated'?'NO MANAGED SERVICES':run.restored===true?'VERIFIED':run.restored===false?'FAILED':'PENDING']]:[[(blocker||rejectedBlocker)?'Blocker review':'Verified correctness',blocker?'SUPPORTED':rejectedBlocker?'UNSUPPORTED':nonconforming?'UNQUALIFIED':pending?'PENDING OUTER REVIEW':current?.correct===true?'PASS':current?.correct===false?'FAIL':'PENDING'],...fileScopeMetric(summary?.write_scope),...testDeliveryMetric(summary?.test_delivery),...(nonconforming?[['Runtime conformance','FAIL']]:[]),...(blocker?[['Canonical checks (diagnostic)',summary?.canonical_correctness===true?'SATISFIED':summary?.canonical_correctness===false?'NOT SATISFIED':'UNAVAILABLE','Coding checks are diagnostic for a supported blocker; a coding pass is not required.']]:((pending||reviewed)&&summary?.canonical_correctness!=null?[['Canonical checks'+(summary?.agent_outcome?.exit_status==='Blocked'?' (diagnostic)':''),summary?.canonical_correctness===true?'PASS':summary?.canonical_correctness===false?'FAIL':'PENDING']]:[])),[(pending||reviewed)&&summary?.agent_outcome?.exit_status==='Blocked'?'Clean halt':'Clean completion',(pending||reviewed)&&summary?.agent_outcome?.exit_status==='Blocked'?(summary?.clean_agent_halt===true?'YES':'NO'):current?.clean===true?'YES':current?.clean===false?'NO':'PENDING'],[current?.continuation?'Continuation time':'Task time',secs(current?.seconds),current?.continuation?'From sealed historical boundary; excludes prior work and inert cache priming. Not whole-task timing.':undefined],['Service restoration',run.host_profile==='dedicated'?'NO MANAGED SERVICES':run.restored===true?'VERIFIED':run.restored===false?'FAILED':'PENDING']];if(current?.comparison_review){const status=current.comparison_review.status;metrics.unshift(['Full-result review',status==='accepted'?'ACCEPTED':status==='rejected'?'REJECTED':status==='operationally_invalid'?'OPERATIONALLY INVALID':'PENDING',status==='operationally_invalid'?'Test scores below are preserved diagnostics; this attempt is excluded from model-quality comparisons.':'Source and handoff review is separate from canonical checks.']);}$('metrics').replaceChildren(...metrics.map(([label,value,note])=>{const m=node('div',undefined,'metric');m.append(node('strong',value),node('span',label));if(note)m.append(node('small',note));return m;}));
$('trials').replaceChildren(...run.trials.map(t=>{
  const button=node('button',undefined,`trial ${t.name===state.trial?'selected':''}`);
  const label=t.kind==='control'?(t.control_kind||t.task):`${t.task}${t.continuation?` · ${t.continuation.arm}`:''} · seed ${t.seed??'pending'}`;
  const identity=node('span',label);
  if(run.kind==='harbor' && t.model){
    button.title=t.name;
    identity.className='trial-identity';
    identity.append(node('strong',[t.runner,t.model].filter(Boolean).join(' · ')));
    const variant=harborVariant(t);
    if(variant)identity.append(node('small',variant,'meta'));
    if(run.trials.some(other=>other!==t&&other.task===t.task&&other.seed===t.seed&&other.model===t.model&&other.runner===t.runner)){
      identity.append(node('small',t.name,'meta'));
    }
    if(t.stop_kind==='error'&&t.error_type)identity.append(node('small',t.error_type,'meta'));
    if(t.stop_kind&&t.reward_status==='valid')identity.append(node('small',`Upstream reward ${t.reward}`,'meta'));
    if(t.stop_kind&&t.reward_status==='invalid')identity.append(node('small','Invalid upstream reward','meta'));
  }
  button.append(identity,badge(t.state,t.stop_kind),node('span',secs(t.seconds),'meta'));
  button.onclick=()=>select(run.name,t.name);
  return button;
}));
$('events').replaceChildren(...(trace?.events.length?trace.events.map(e=>eventCard(e,beforeOpen.has(e.id))):[node('div',trace?.trace_note|| (run.archived_example?'No events available in this excerpt.':run.kind==='harbor'?(trace?.summary?.result_recorded?'No model or tool events were recorded.':'Waiting for trial evidence.'):'No model/tool events yet. Setup and server loading are visible in the Setup & restoration tab.'),'empty')]));for(const [id,title]of nestedOpen){for(const d of document.querySelectorAll('details.event details'))if(d.closest('.event').dataset.event===id&&d.querySelector('summary').textContent===title)d.open=true;}
$('trace-hint').textContent=harborNative(trace?.runner)?'Native ATIF steps · expand a turn for terminal actions and observed output':trace?`${trace.events.length} displayed events${trace.event_window?.unreadable_requests?` · ${trace.event_window.unreadable_requests} unreadable request artifacts`:''} · ${control?(current.commands_executed===0?'parser control; commands were not executed':'parser control; see execution count'):run.kind==='harbor'?'Worker tools operate in the isolated Harbor task environment':(trace.events.some(e=>e.adapter_control)?'shell commands use disposable sandboxes; adapter controls execute no commands':'commands run in disposable sandboxes')} · click a row to inspect`:'Awaiting the first trial.';
$('outcome').textContent=summary?json(control||run.kind==='harbor'?summary:{success:reviewed?(blocker?null:current?.passed):pending?null:summary.success,correct:reviewed?adjudication.coding_correctness:pending?null:summary.verified_correctness??summary.canonical_correctness,...((pending||reviewed)?{adjudication,raw_success:summary.success,raw_verified_correctness:summary.verified_correctness,blocker_claim:summary.spec_blocker_claim,clean_halt:summary.clean_agent_halt}:{}),...(summary.continuation?{continuation:summary.continuation,new_usage:summary.continuation_usage}:{}),model_handoff:summary.final_handoff,canonical_suite:summary.canonical_correctness,external_behavior:summary.behavioral_correctness,write_scope:summary.write_scope,test_delivery:summary.test_delivery,clean:summary.clean_agent_completion,interventions:summary.human_interventions,elapsed_seconds:summary.task_wall_seconds,outcome:summary.agent_outcome,error:summary.agent_error,verification:summary.verification,behavioral_verification:summary.behavioral_verification,verification_error:summary.verification_error}):'No verified result yet.';$('diff').textContent=control?'Parser controls do not produce a coding patch.':(trace?.diff||(run.kind==='harbor'?'Harbor collects the submitted artifact in its trial directory.':run.archived_example?'Patch unavailable in this excerpt.':'No final patch yet.'));const picked=$('artifact').value;$('artifact').replaceChildren(node('option','Choose an artifact…'),...(trace?.artifacts||[]).map(a=>{const o=node('option',a);o.value=a;return o;}));$('artifact').firstChild.value='';if((trace?.artifacts||[]).includes(picked))$('artifact').value=picked;$('config').textContent=json(run.kind==='harbor'?current?.configuration:run.config);$('lifecycle').textContent=json(run.kind==='harbor'?current?.boundary:run.lifecycle);$('server').textContent=run.server_tail||(run.kind==='harbor'?'See the backend session log in the experiment directory.':run.archived_example?'Server log omitted from excerpt.':'Server log not available yet.');$('source').textContent=`${run.source||run.name}${state.trial?(run.kind==='harbor'?'/'+state.trial+(harborNative(current?.runner)?'/agent/trajectory.json':'/agent/worker'):'/experiment/'+state.trial):''}`;if($('follow').checked&&closeToBottom&&state.view==='timeline')window.scrollTo(0,document.body.scrollHeight);else window.scrollTo(0,scroll);}
async function refresh(force=false){
  if(state.busy){if(force)state.pending=true;return;}
  if(state.paused&&!force)return;
  state.busy=true;const revision=state.revision;
  try{
    const page=await api('runs',{page:state.page,page_size:state.pageSize,q:state.query});
    if(revision!==state.revision)return;
    state.pagination=page;state.page=page.page;state.runs=page.runs;
    if($('follow').checked||!state.run){if(state.run!==page.newest)resetEvents();state.run=page.newest;}
    runList();
    if(state.run){
      const run=await api('run',{run:state.run});if(revision!==state.revision)return;
      if($('follow').checked||!run.trials.some(t=>t.name===state.trial)){const trial=run.trials.at(-1)?.name||null;if(trial!==state.trial)resetEvents();state.trial=trial;}
      const selected=run.trials.find(t=>t.name===state.trial);
      const trace=state.trial&&selected?.has_trace!==false?await api('trace',{run:state.run,trial:state.trial,...(state.eventStart===null?{}:{start:state.eventStart})}):null;
      if(revision!==state.revision)return;
      const signature=json([run,trace]);if(signature!==state.signature){render(run,trace);state.signature=signature;}
    }
    $('connection').textContent=state.paused?'Updates paused':'● Connected · read-only';
    $('updated').textContent=`Updated ${new Date().toLocaleTimeString()}`;
    $('error').hidden=!page.catalog_warning;
    if(page.catalog_warning)$('error').textContent=page.catalog_warning;
  }catch(e){
    if(revision!==state.revision)return;
    $('connection').textContent='Disconnected';$('error').hidden=false;
    $('error').textContent=`Could not refresh: ${e.message}. Existing evidence remains visible; retrying.`;
  }finally{state.busy=false;if(state.pending){state.pending=false;refresh(true);}}
}
let filterTimer;
$('filter').addEventListener('input',()=>{
  clearTimeout(filterTimer);state.revision++;
  filterTimer=setTimeout(()=>{state.query=$('filter').value;state.page=1;requestRefresh();},200);
});
$('older-events').onclick=()=>changeEventPage('older');
$('newer-events').onclick=()=>changeEventPage('newer');
$('latest-events').onclick=()=>changeEventPage('latest');
$('previous-page').onclick=()=>changePage(state.page-1);
$('next-page').onclick=()=>changePage(state.page+1);
$('pause').onclick=()=>{state.paused=!state.paused;$('pause').textContent=state.paused?'Resume updates':'Pause updates';if(state.paused)$('connection').textContent='Updates paused';else refresh();};
$('follow').onchange=()=>{state.signature='';if($('follow').checked){resetEvents();state.page=1;state.query='';$('filter').value='';clearTimeout(filterTimer);}requestRefresh();};
for(const tab of document.querySelectorAll('.tab'))tab.onclick=()=>{state.view=tab.dataset.tab;for(const b of document.querySelectorAll('.tab')){b.classList.toggle('active',b===tab);b.setAttribute('aria-selected',String(b===tab));}for(const id of ['timeline','result','setup'])$(id).hidden=id!==state.view;};function resetArtifact(){state.artifactRevision++;$('raw').textContent='Select a recorded artifact. Display is bounded; complete evidence remains on disk.';}
$('artifact').onchange=()=>resetArtifact();
$('load-artifact').onclick=async()=>{
  if(!state.trial||!$('artifact').value)return;
  const selection={run:state.run,trial:state.trial,name:$('artifact').value};
  const revision=++state.artifactRevision;
  const current=()=>revision===state.artifactRevision&&selection.run===state.run&&selection.trial===state.trial&&selection.name===$('artifact').value;
  $('raw').textContent=`Loading ${selection.name}…`;
  try{const d=await api('artifact',selection);if(current())$('raw').textContent=d.text+(d.truncated?'\n\n[Display truncated; full artifact is on disk.]':'');}
  catch(e){if(current())$('raw').textContent=e.message;}
};
const initialSelection=new URLSearchParams(window.location?.search);
if(initialSelection.get('run')){
  state.run=initialSelection.get('run');state.trial=initialSelection.get('trial');$('follow').checked=false;
}
refresh();setInterval(()=>refresh(),2000);
