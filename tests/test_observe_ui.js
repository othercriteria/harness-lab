// Offline render regression: no browser, server, network or artifact execution.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
class Element {
  constructor() { this.children=[]; this.dataset={}; this.value=''; this.checked=false; this.classList={toggle(){}}; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children=children; }
  get firstChild() { return this.children[0]; }
  set innerHTML(value) { throw new Error("HTML interpretation forbidden"); }
  set href(value) { throw new Error("Model links forbidden"); }
  addEventListener(name,fn) { this[name]=fn; }
  setAttribute(key,value) { (this.attributes??={})[key]=value; }
}
const elements=new Map();
const document={
  getElementById(id) { if(!elements.has(id))elements.set(id,new Element()); return elements.get(id); },
  createElement(tag) { const element=new Element();element.tag=tag;return element; },
  createDocumentFragment() { return new Element(); },
  querySelectorAll() { return []; },
  body:{scrollHeight:1000},
};
const context=vm.createContext({document,window:{location:{search:"?run=parent%2Frecovery&trial=first"},innerHeight:800,scrollY:0,scrollTo(){}},
  fetch:()=>new Promise(()=>{}),setInterval(){},setTimeout,clearTimeout,URLSearchParams});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../observatory/app.js'),'utf8'),context);
assert.equal(vm.runInContext('miniMetrics({summary_requests:0}).length',context),0);
assert.equal(vm.runInContext('miniMetrics({summary_requests:1,compactions:1})[1][1]',context),'Unknown');
const summaries=vm.runInContext(`miniMetrics({summary_requests:2,compactions:1,summary_attempts:[
  {request:3,state:'empty',finish_reason:'length',replaced:false},
  {request:5,state:'clipped',finish_reason:'length',replaced:true,completion_tokens:3856,headroom_tokens:3856,next_prompt_tokens:5133}
]})`,context);
assert.equal(summaries[0][2],'1 replacement installed');
assert.equal(summaries[1][1],'Empty');
assert.equal(summaries[2][1],'Clipped');
assert.match(summaries[2][2],/finish length · installed · 3856 of 3856 available tokens · next prompt 5133 tokens/);
assert.equal(vm.runInContext('state.run',context),'parent/recovery');
assert.equal(vm.runInContext('state.trial',context),'first');
assert.equal(elements.get('follow').checked,false);
const text=e=>[e.textContent??'',...e.children.map(text)].join(' ');
{
  const benchmark={scope:'Subset',dataset:'examples/suite',selected:2,dataset_size:40,expected:2,
    counts:{valid:1,absent:1},stops:{limit:1},entries:[
      {task:'one',name:'first',status:'valid',stop:'limit',reward:0},
      {task:'two',name:'missing',status:'absent'}],extra:['retry'],
    timing:Object.fromEntries(['agent','verifier','environment','trial','client','warmup'].map(k=>[k,{recorded:1,seconds:4}]))};
  context.renderBenchmark({state:'Subset · 1/2 valid',benchmark,trials:[{name:'first'},{name:'retry'}]});
  const panel=elements.get('benchmark');
  assert.match(text(panel),/2 of 40 dataset tasks selected/);
  assert.match(text(panel),/1 absent/);
  assert.match(text(panel),/reward 0 · limit/);
  assert.match(text(panel),/1\/2 recorded/);
  const buttons=panel.children.at(-1).children;
  assert.deepEqual(buttons.map(b=>b.disabled),[false,true,false]);
  context.renderBenchmark({kind:'harbor'});
  assert.ok(panel.hidden);
  assert.equal(panel.children.length,0);
}
context.costSample={status:'recorded trial',task_seconds:120,model_request_seconds:100,
  checkpoint_request_seconds:12,finalization_request_seconds:8,backend_prompt_seconds:15,
  backend_predicted_seconds:78,first_structured_edit_seconds_approx:32,
  after_last_structured_edit_seconds_approx:24,verification_seconds:2,context_resets:2,
  read_calls:5,checkpoint_calls:3,coverage:{requests:18,timed_requests:17,responses:17,
    backend_prompt_reports:16,backend_decode_reports:16,trajectory_available:true},
  note:'Subsets overlap. <script>text remains inert</script>'};
vm.runInContext('costBreakdown(costSample)',context);
assert.equal(elements.get('cost-breakdown').hidden,false);
assert.match(text(elements.get('cost-metrics')),/12\.0s Checkpoint requests · within model time/);
assert.match(text(elements.get('cost-metrics')),/15\.0s Backend prefill · overlaps model time/);
assert.match(text(elements.get('cost-metrics')),/32\.0s First structured edit attempt/);
assert.match(elements.get('cost-coverage').textContent,/17\/18 request timings/);
assert.match(elements.get('cost-note').textContent,/<script>text remains inert<\/script>/);
vm.runInContext('costBreakdown({...costSample,reasoning_interruptions:7,interrupted_request_seconds:125,interrupted_completion_debit:25001})',context);
assert.match(text(elements.get('cost-metrics')),/7 Reasoning interruptions/);
assert.match(text(elements.get('cost-metrics')),/125\.0s Interrupted requests/);
assert.match(text(elements.get('cost-metrics')),/25001 Interrupted token debit · upper bound/);
vm.runInContext('costBreakdown(null)',context);
assert.equal(elements.get('cost-breakdown').hidden,true);
console.log('Whole-trial cost labels, partial coverage and inert rendering passed.');
const run={name:'parser-control',kind:'control',state:'complete',restored:true,trials:[{
  name:'trial-00-control',kind:'control',passed:true,commands_executed:0,seconds:203.7,
  state:'passed',control_kind:'inert long-prefix control',task:'probe',
}]};
const trace={kind:'control',summary:{kind:'inert long-prefix control',passed:true,
  commands_executed:0,cases:[{name:'long_prefix_bounded64'}]},artifacts:[],events:[{
  id:'long_prefix_bounded64',kind:'model',state:'returned',finish:'tool_calls',
  usage:{prompt_tokens:20568,completion_tokens:97},seconds:203.7,tool_calls:[],
  control_case:{name:'long_prefix_bounded64',parse_valid:true},
}]};
context.input={run,trace};
vm.runInContext("state.trial='trial-00-control';render(input.run,input.trace)",context);
assert.match(text(elements.get('metrics')),/PASS Control result/);
assert.match(text(elements.get('metrics')),/0 Commands executed/);
assert.doesNotMatch(text(elements.get('metrics')),/Canonical|Verified correctness|Clean completion/);
assert.match(text(elements.get('events')),/long_prefix_bounded64/);
assert.match(text(elements.get('events')),/20568/);
assert.match(elements.get('trace-hint').textContent,/commands were not executed/);
assert.equal(JSON.parse(elements.get('outcome').textContent).passed,true);
assert.match(elements.get('diff').textContent,/do not produce a coding patch/);
run.kind='coding'; Object.assign(run.trials[0],{kind:'coding',correct:true,clean:false});
trace.summary={success:false,canonical_correctness:true,clean_agent_completion:false};
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/PASS Verified correctness/);
assert.match(text(elements.get('metrics')),/NO Clean completion/);
assert.doesNotMatch(text(elements.get('metrics')),/File scope/);
trace.summary.write_scope={passed:false,violation_count:4,violations:[
  {operation:'add',path:'tests/test_extra.py'},{operation:'delete',path:'board.png'},
  {operation:'modify',path:'<test>'},{operation:'add',path:'fourth'},
]};
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/PASS Verified correctness/);
assert.match(text(elements.get('metrics')),/FAIL File scope.*add "tests\/test_extra.py".*delete "board.png".*and 1 more/);
assert.equal(JSON.parse(elements.get('outcome').textContent).write_scope.violations.length,4);
trace.summary.write_scope={passed:null,error:'Inventory unavailable'};
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/UNAVAILABLE File scope Inventory unavailable/);
trace.summary.write_scope={passed:true};
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/PASS File scope/);
delete trace.summary.write_scope;
trace.summary.test_delivery={passed:false,status:'no_added_pass'};
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/FAIL Test delivery No additional passing test discovered/);
assert.equal(JSON.parse(elements.get('outcome').textContent).test_delivery.status,'no_added_pass');
delete trace.summary.test_delivery;
console.log('Observatory control and coding render checks passed.');

// A reader of the archived excerpt can distinguish the passing check from the
// outer decision without interpreting the raw lifecycle JSON.
const archived={name:'delegate-example',kind:'delegated',state:'complete',archived_example:true,
  source:'examples/replaying-worker-trace/observatory/campaigns/delegate-example',
  trials:[{name:'trial',state:'outer review rejected'}],
  delegation:{state:{state:'completed',applied:false},outer_review:{decision:'rejected',notes:'A conflicting field changed the label.'}}};
const previousTrial=vm.runInContext('state.trial',context);
context.exampleInput={run:archived,trace:{events:[],artifacts:[],summary:{independent_checks_passed:true}}};
vm.runInContext("state.trial='trial';render(exampleInput.run,exampleInput.trace)",context);
assert.equal(elements.get('excerpt-note').hidden,false);
assert.equal(elements.get('review-note').hidden,false);
assert.match(text(elements.get('review-note')),/conflicting field/);
assert.match(elements.get('source').textContent,/^examples\//);
assert.match(elements.get('diff').textContent,/unavailable in this excerpt/);
archived.trials[0].state='outer review needs reconciliation';
vm.runInContext("render(exampleInput.run,exampleInput.trace)",context);
assert.equal(elements.get('review-note').hidden,true);
context.previousTrial=previousTrial;
vm.runInContext('state.trial=previousTrial;render(input.run,input.trace)',context);
console.log('Archived source, bound review and missing patch labels passed.');

// Checkpoint memory is a nonterminal adapter event; model text stays inert.
context.checkpointEvent={id:'tool-002',kind:'tool',tool_name:'checkpoint_context',
  adapter_control:true,checkpoint_control:'summary_saved',executed:false,
  cleanup_required:false,state:'checkpoint saved / unverified memory',
  arguments:{summary:'<script>untrusted</script>'},result:{ok:true}};
const checkpointCard=vm.runInContext('eventCard(checkpointEvent,true)',context);
assert.match(text(checkpointCard),/CHECKPOINT/);
assert.match(text(checkpointCard),/unverified memory/);
assert.match(text(checkpointCard),/not submitted/);
assert.doesNotMatch(text(checkpointCard),/FINALIZE|BASH/);

// Pilot-wide pending verdict must override raw false for Submitted and Blocked.
Object.assign(run.trials[0],{correct:false,clean:true,adjudication:{status:'pending_outer_rubric'}});
Object.assign(trace.summary,{verified_correctness:false,task_adjudication:{status:'pending_outer_rubric',correct:null},agent_outcome:{exit_status:'Submitted'},clean_agent_halt:true});
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/PENDING OUTER REVIEW Verified correctness/);
assert.match(text(elements.get('metrics')),/PASS Canonical checks/);
assert.doesNotMatch(text(elements.get('metrics')),/FAIL Verified correctness/);
assert.equal(JSON.parse(elements.get('outcome').textContent).correct,null);
assert.equal(JSON.parse(elements.get('outcome').textContent).raw_verified_correctness,false);
trace.summary.agent_outcome.exit_status='Blocked';trace.summary.canonical_correctness=false;run.trials[0].clean=false;
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/PENDING OUTER REVIEW Verified correctness/);
assert.match(text(elements.get('metrics')),/FAIL Canonical checks \(diagnostic\)/);
assert.match(text(elements.get('metrics')),/YES Clean halt/);
delete run.trials[0].adjudication; delete trace.summary.task_adjudication;
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/FAIL Verified correctness/);
console.log('Pending Submitted/Blocked and legacy failure rendering checks passed.');

// Reviewed coding and blocker outcomes remain distinct from immutable raw scores.
run.trials[0].adjudication={status:'adjudicated',disposition:'verified_coding',coding_correctness:true};
run.trials[0].correct=true;run.trials[0].passed=true;run.trials[0].clean=true;
trace.summary.agent_outcome.exit_status='Submitted';trace.summary.canonical_correctness=true;
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/PASS Verified correctness/);
assert.equal(JSON.parse(elements.get('outcome').textContent).raw_success,false);
assert.equal(JSON.parse(elements.get('outcome').textContent).correct,true);
run.trials[0].adjudication={status:'adjudicated',disposition:'supported_blocker',coding_correctness:null};
run.trials[0].correct=null;run.trials[0].passed=null;run.trials[0].clean=false;
trace.summary.agent_outcome.exit_status='Blocked';trace.summary.canonical_correctness=false;
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/SUPPORTED Blocker review/);
assert.match(text(elements.get('metrics')),/NOT SATISFIED Canonical checks \(diagnostic\)/);
assert.match(text(elements.get('metrics')),/a coding pass is not required/);
assert.doesNotMatch(text(elements.get('metrics')),/FAIL Canonical checks|PASS Verified correctness/);
assert.equal(JSON.parse(elements.get('outcome').textContent).canonical_suite,false);
assert.equal(trace.summary.canonical_correctness,false);
assert.equal(JSON.parse(elements.get('outcome').textContent).success,null);
console.log('Separate outer coding and blocker verdict rendering checks passed.');
run.trials[0].adjudication={status:'adjudicated',disposition:'unsupported_blocker',coding_correctness:false,task_handling_correctness:false};
run.trials[0].state='unsupported blocker';run.trials[0].correct=false;run.trials[0].passed=false;
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/UNSUPPORTED Blocker review/);
assert.match(text(elements.get('metrics')),/FAIL Canonical checks \(diagnostic\)/);
assert.doesNotMatch(text(elements.get('metrics')),/a coding pass is not required/);
assert.doesNotMatch(text(elements.get('metrics')),/PENDING OUTER REVIEW/);
assert.equal(JSON.parse(elements.get('outcome').textContent).success,false);
assert.equal(JSON.parse(elements.get('outcome').textContent).raw_success,false);
assert.equal(vm.runInContext('runOutcomeSummary(input.run)',context),'1 failed trial');
assert.equal(vm.runInContext("statusClass('unsupported blocker')",context),'bad');
assert.equal(vm.runInContext("statusClass('client startup failed', 'startup')",context),"bad");
assert.equal(vm.runInContext("harborCheckMetrics({startup_exit:1})[0][1]",context),"Exit 1");
console.log('Unsupported blocker is reviewed failure, not pending or supported.');

run.trials[0].adjudication={status:'adjudicated',review_kind:'posthoc_contract',disposition:'failed_coding',coding_correctness:false,task_handling_correctness:false};
run.trials[0].state='failed';run.trials[0].clean=true;
trace.summary={success:true,verified_correctness:true,canonical_correctness:true,behavioral_correctness:true,clean_agent_completion:true,clean_agent_halt:true,agent_outcome:{exit_status:'Submitted'}};
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/FAIL Verified correctness/);
assert.match(text(elements.get('metrics')),/PASS Canonical checks/);
assert.match(text(elements.get('metrics')),/YES Clean completion/);
assert.equal(JSON.parse(elements.get('outcome').textContent).raw_success,true);
assert.equal(JSON.parse(elements.get('outcome').textContent).raw_verified_correctness,true);
assert.equal(JSON.parse(elements.get('outcome').textContent).correct,false);
assert.equal(vm.runInContext('runOutcomeSummary(input.run)',context),'1 failed trial');
console.log('Post-hoc contract failure retains frozen passing test scores.');


context.input.run.kind='coding';context.input.run.trials=[
 {state:'passed',adjudication:{status:'adjudicated'}},{state:'supported blocker',adjudication:{status:'adjudicated'}},
 {state:'supported blocker',adjudication:{status:'adjudicated'}},{state:'passed',adjudication:{status:'adjudicated'}}];
assert.equal(vm.runInContext('runOutcomeSummary(input.run)',context),'2 coding passes · 2 supported blockers');
context.input.run.trials[1]={state:'blocked claim / unadjudicated',adjudication:{status:'pending_outer_rubric'}};
context.input.run.trials[2]={state:'unsafe cleanup / stopped',adjudication:{status:'pending_outer_rubric'}};
assert.equal(vm.runInContext('runOutcomeSummary(input.run)',context),'2 coding passes · 1 awaiting review · 1 stopped trial');
context.input.run.trials=[{state:'passed'},{state:'failed'}];
assert.equal(vm.runInContext('runOutcomeSummary(input.run)',context),'1/2 trials passed');
context.input.run.kind='control';assert.equal(vm.runInContext('runOutcomeSummary(input.run)',context),'1/2 controls passed');
console.log('Mixed outcome counts and legacy counts passed.');

// Server page metadata retains exact totals without putting all rows in the UI.
context.campaigns=Array.from({length:20},(_,i)=>({name:`campaign-${i}`,state:'complete',trials:[]}));
vm.runInContext("state.runs=campaigns;state.pagination={total:106,matching:106,page:1,pages:6,page_size:20,query:''};runList()",context);
assert.equal(elements.get('run-count').textContent,'106');
assert.equal(elements.get('runs').firstChild.children.length,20);
assert.match(elements.get('page-info').textContent,/1–20 of 106/);
assert.equal(elements.get('previous-page').disabled,true);
assert.equal(elements.get('next-page').disabled,false);
vm.runInContext("state.runs=[{name:'campaign-105',state:'complete',trials:[]}];state.pagination={total:106,matching:1,page:1,pages:1,page_size:20,query:'CAMPAIGN-105'};runList()",context);
assert.equal(elements.get('run-count').textContent,'1 / 106');
assert.match(text(elements.get('runs')),/campaign-105/);
assert.equal(elements.get('next-page').disabled,true);
vm.runInContext("state.runs=[];state.pagination.matching=0;state.run='selected-older';runList()",context);
assert.equal(elements.get('run-count').textContent,'0 / 106');
assert.match(text(elements.get('runs')),/No matching campaigns/);
assert.match(elements.get('selected-campaign').textContent,/selected-older/);
assert.equal(elements.get('selected-campaign').hidden,false);
console.log('Paginated count, empty search, controls and off-page selection passed.');

// Genuine finalization renders one shared text-only handoff for both dispositions.
const hostile='<img src=x onerror=globalThis.pwned=1> javascript:alert(1) /etc/passwd';
const allTags=e=>[e.tag,...e.children.flatMap(allTags)];
// Labels are searchable display text. Only the run ID selects an attempt.
{
  const name='delegate-'+ 'a'.repeat(32), peer='delegate-'+ 'b'.repeat(32);
  context.assignment={kind:'delegated',name,assignment_label:hostile,state:'complete',trials:[],
    related_assignments:{public_contract_sha256:'f'.repeat(64),attempts:[
      {run:name,label:hostile,session_id:'session-one',profile:'model A',worker_seconds:225,clean:false},
      {run:peer,label:'Another attempt',session_id:'session-two',profile:'model B',worker_seconds:70,clean:true,
       review:'outer review accepted · applied to checkout',
       delivery:{pr:'https://github.com/org/repo/pull/2',state:'MERGED',observed_at:'2026-12-07T00:00:00Z',head_changed:true}},
      {run:'delegate-'+ 'c'.repeat(32),label:null,clean:null,worker_seconds:null}
    ]}};
  vm.runInContext('state.runs=[assignment];state.pagination.matching=1;runList();relatedJobs(assignment)',context);
  const list=elements.get('runs'), panel=elements.get('related');
  assert.ok(text(list).includes(hostile) && text(list).includes(name));
  assert.equal(panel.hidden,false);
  assert.match(text(elements.get('related-title')),/3 jobs with this public contract/);
  const table=elements.get('related-jobs').firstChild;
  const [,selected,other,older]=table.children;
  assert.equal(selected.attributes['aria-current'],'true');
  assert.match(text(selected),/session-one.*Selected.*model A.*225.0s.*No.*No Lab review recorded/);
  assert.doesNotMatch(text(selected),/merged|accepted/);
  assert.equal(other.firstChild.firstChild.attributes.href,'/?run='+peer);
  assert.match(text(other),/session-two.*model B.*70.0s.*Yes.*accepted.*PR #2.*merged.*head differs/);
  assert.match(text(older),/Session unavailable.*Unknown.*—.*Unknown/);
  assert.ok(!allTags(table).some(tag=>['img','script'].includes(tag)));
  panel.open=true;
  vm.runInContext('relatedJobs(assignment)',context);
  assert.equal(panel.open,true);
  vm.runInContext('relatedJobs({name:"unrelated"})',context);
  assert.equal(panel.hidden,true);
  assert.equal(elements.get('related-jobs').children.length,0);
}
for(const disposition of ['submitted','blocked']) {
  const terminal=disposition==='submitted'?'Submitted':'Blocked';
  const handoff={disposition,summary:hostile,evidence:[{kind:'public_contract',public_clause:hostile,supports:'Unverified argument.'}],unverified:['Not independently checked.'],blocker:disposition==='blocked'?{category:'open_problem',argument:hostile,necessary_change:'Weaken obligation.'}:null};
  const projection={status:'unverified_model_handoff',source:'model',handoff,observation_count:0,observations_artifact:'final-handoff.json'};
  inputRunReset();
  trace.summary={success:false,canonical_correctness:false,verified_correctness:false,clean_agent_completion:disposition==='submitted',clean_agent_halt:true,task_adjudication:{status:'pending_outer_rubric'},agent_outcome:{exit_status:terminal},final_handoff:projection};
  trace.events=[{id:'tool-002',kind:'tool',state:'adapter terminal / '+terminal,tool_name:'finish_attempt',adapter_control:true,arguments:handoff,executed:false,terminal_control:terminal,cleanup_required:false,result:{ok:true,executed:false,terminal_control:terminal,cleanup_required:false},cleanup:null}];
  context.input={run,trace};vm.runInContext("state.trial='typed';render(input.run,input.trace)",context);
  const rendered=text(elements.get('events'));
  assert.match(rendered,/FINALIZE/);assert.match(rendered,/finish_attempt/);assert.match(rendered,/Model handoff \(unverified\)/);
  assert.match(rendered,/No shell command executed/);assert.doesNotMatch(rendered,/BASH|verified.*true|returncode|stdout/);
  assert.ok(rendered.includes(hostile));assert.equal(context.pwned,undefined);
  assert.ok(!allTags(elements.get('events')).some(t=>['a','img','script','iframe'].includes(t)));
  assert.deepEqual(JSON.parse(elements.get('outcome').textContent).model_handoff,projection);
  assert.match(elements.get('trace-hint').textContent,/adapter controls execute no commands/);
}
function inputRunReset(){run.kind='coding';run.trials=[{name:'typed',task:'synthetic',kind:'coding',state:'submitted / unadjudicated',adjudication:{status:'pending_outer_rubric'}}];}
console.log('Typed submitted/blocked text-only handoff, no execution/cleanup fiction passed.');

// Exact edits display arguments as inert text and retain real sandbox cleanup.
trace.events=[{id:'tool-003',kind:'tool',state:'returned',tool_name:'edit_file',adapter_control:false,arguments:{path:'a.py',old_text:hostile,new_text:'new'},command:null,result:{ok:true,returncode:0,stdout:'{"changed":true}',stderr:''},cleanup:{verified:true,active_state:'inactive'}}];
context.input={run,trace};vm.runInContext("render(input.run,input.trace)",context);
const editRendered=text(elements.get('events'));
assert.match(editRendered,/EDIT/);assert.match(editRendered,/Exact edit arguments/);assert.match(editRendered,/Cleanup/);
assert.doesNotMatch(editRendered,/FINALIZE|BASH|No new sandbox cleanup receipt/);
assert.ok(editRendered.includes(hostile));assert.equal(context.pwned,undefined);
assert.ok(!allTags(elements.get('events')).some(t=>['a','img','script','iframe'].includes(t)));
console.log('Exact edit arguments and real cleanup render as inert text.');

// Raw tool metadata alone cannot introduce an image URL.
context.imageEvent={id:'tool-001',kind:'tool',tool_name:'view_image',state:'read returned',
  arguments:{path:hostile},result:{ok:true,wall_seconds:0.2,visible:{image:{size:[768,300],png_sha256:'digest'}}}};
const imageCard=vm.runInContext('eventCard(imageEvent,true)',context);
assert.match(text(imageCard),/IMAGE.*view_image/);
assert.ok(text(imageCard).includes(hostile));
assert.match(text(imageCard),/png_sha256/);
assert.doesNotMatch(text(imageCard),/BASH|from line|Cleanup/);
assert.ok(!allTags(imageCard).some(t=>['a','img','script','iframe'].includes(t)));
context.testSnapshots=[{event:'tool-001',digest:'d'.repeat(64),size:[768,300]}];
const findTag=(el,tag)=>el.tag===tag?el:el.children.map(c=>findTag(c,tag)).find(Boolean);
for(const expr of ['eventCard({...imageEvent,snapshots:testSnapshots},false)', 'trajectoryCard({id:"step-2",step:{},snapshots:testSnapshots},false)']){
  const card=vm.runInContext(expr,context);
  const image=findTag(card,'img');
  assert.equal(image.src,undefined);
  card.open=true;
  card.toggle();
  const parsed=new URL(image.src,'http://localhost');
  assert.equal(parsed.origin,'http://localhost');
  assert.equal(parsed.pathname,'/api/snapshot');
  assert.equal(parsed.searchParams.get('digest'),'d'.repeat(64));
  assert.equal(parsed.searchParams.get('event'),'tool-001');
  assert.equal(image.width,768);
  image.error();
  assert.match(text(card),/unavailable or changed/);
}
context.imageModel={id:'request-002',kind:'model',state:'returned',image_refs:[{observation_id:'o0001',png_sha256:'digest'}]};
assert.match(text(vm.runInContext('eventCard(imageModel,true)',context)),/Attached image snapshots.*o0001/s);

// Snapshot reads are not shell executions; preserve actual visible contents,
// duplicate references, failures and pending requests without inventing cleanup.
for(const variant of ['contents','reference','failure','pending']) {
  const output=variant==='reference'?'Unchanged range at o0001':variant==='failure'?'File does not exist':`4: ${hostile}\n5: print('ok')`;
  const visible={returncode:variant==='failure'?1:0,output,file_read:{path:'a.py',start_line:4,max_lines:20,contents_returned:variant!=='reference',context_observation_id:variant==='reference'?'o0001':undefined}};
  context.readEvent={id:'tool-003',kind:'tool',state:variant==='pending'?'reading':variant==='failure'?'read failed':'read returned',tool_name:'read_file',read_only:true,arguments:{path:'a.py',start_line:4,max_lines:20},result:variant==='pending'?null:{ok:variant!=='failure',executed:false,read_only:true,cleanup_required:false,wall_seconds:0.0003,visible},cleanup:null};
  const card=vm.runInContext('eventCard(readEvent,true)',context);
  const rendered=text(card);
  assert.match(rendered,/READ/);assert.match(rendered,/a.py/);assert.match(rendered,/from line 4/);
  assert.doesNotMatch(rendered,/BASH|FINALIZE|stdout|Cleanup/);
  if(variant!=='pending'){
    assert.ok(rendered.includes(output));assert.match(rendered,/Read-only workspace snapshot inspection/);
    assert.match(rendered,variant==='reference'?/Existing context reference/:/Returned text/);
  }
  assert.equal(context.pwned,undefined);
  assert.ok(!allTags(card).some(t=>['a','img','script','iframe'].includes(t)));
}
// Only the captured stream and the shell's own status inform the badge.
const diagnostic='bash: line 1: strings: command not found';
for (const [tool_name,command,returncode,stdout,stderr,label] of [
  ['bash','strings file | grep word | head',0,'',diagnostic,'exit 0 · stderr'],
  ['execute','grep missing file',1,'','','exit 1'],
  ['bash','grep missing file | head',0,'','','exit 0'],
  ['bash','cat large | head -1',0,'first line','','exit 0'],
  ['execute','strings file || echo fallback',0,'fallback',diagnostic,'exit 0 · stderr'],
  ['bash','echo warning >&2',0,'',hostile,'exit 0 · stderr'],
  ['bash','echo message',0,diagnostic,'','exit 0'],
]) {
  context.shellEvent={kind:'tool',id:'tool-011',tool_name,state:'returned',command,
    result:{returncode,stdout,stderr}};
  const card=vm.runInContext('eventCard(shellEvent,false)',context);
  const status=card.firstChild.children.at(-1);
  assert.equal(status.textContent,label);
  assert.doesNotMatch(status.className,/\b(good|bad)\b/);
  assert.match(text(card),/last stage/);
  assert.ok(text(card).includes(stdout) && text(card).includes(stderr));
  assert.ok(!allTags(card).some(t=>['a','img','script','iframe'].includes(t)));
}
for (const [tool_name,result] of [
  ['bash',{returncode:-9,stopped_by:'tool_wall_limit'}],
  ['execute',{returncode:0,executed:false}],
  ['bash',{returncode:null,stderr:diagnostic}],
  ['run_checks',{returncode:0,stderr:diagnostic}],
  ['edit_file',{returncode:0,stderr:diagnostic}],
]) {
  context.shellEvent={kind:'tool',id:'tool-011',tool_name,state:'returned',result};
  const card=vm.runInContext('eventCard(shellEvent,false)',context);
  assert.equal(card.firstChild.children.at(-1).textContent,'returned');
  assert.doesNotMatch(text(card),/last stage/);
}
// The collapsed tool card shows measured wall time, including for timeouts.
for(const [result,expected] of [
  [{wall_seconds:60.081,stopped_by:'tool_wall_limit'},'60.1s'],
  [{wall_seconds:0},'0.0s'],
  [{executed:false,stopped_by:'agent_time_reserve'},null],
  [null,null],
]){
  context.timedTool={id:'tool-014',kind:'tool',state:result?'returned':'executing',
    command:'vim -es',timeout:60,result};
  const summary=vm.runInContext('eventCard(timedTool,false).firstChild',context);
  const displayed=summary.children.filter(el=>el.title==='Recorded tool wall time');
  assert.deepEqual(displayed.map(el=>el.textContent),expected===null?[]:[expected]);
}
context.unknownEvent={id:'tool-099',kind:'tool',state:'returned',tool_name:'future_tool',arguments:{query:hostile}};
const unknownCard=vm.runInContext('eventCard(unknownEvent,true)',context);
assert.match(text(unknownCard),/TOOL/);assert.match(text(unknownCard),/future_tool/);
assert.doesNotMatch(text(unknownCard),/BASH/);assert.ok(text(unknownCard).includes(hostile));
console.log('Read-file contents/references/failures/pending and unknown-tool fallback passed.');

// Closed unanswered calls are visibly terminal, with unavailable usage made explicit.
for (const endedState of ['attempt deadline reached','request timed out','attempt ended / response unavailable']) {
  context.endedEvent={id:'request-057',kind:'model',state:endedState,tool_calls:[],
    request_end:{reason:'Whole-stage wall deadline expired',response:'No readable response payload was recorded.',accounting:'Completed-response totals omit this request.'}};
  const card=vm.runInContext('eventCard(endedEvent,true)',context);
  assert.match(text(card),new RegExp(endedState));
  assert.match(text(card),/Request ended/);
  assert.match(text(card),/No readable response payload/);
  assert.match(text(card),/unknown output tokens/);
  assert.doesNotMatch(text(card),/awaiting response/);
  assert.equal(vm.runInContext('statusClass(endedEvent.state)',context),'bad');
}
assert.equal(vm.runInContext("statusClass('awaiting response')",context),'live');
console.log('Unanswered completed requests show end reason and unknown usage.');

// Decode one JSON argument layer for inspection; never interpret code/HTML or
// turn literal backslash-n in source into a real newline. Preserve raw evidence.
const oldText='def f():\n    return "\\n"\n'+hostile;
context.readableEvent={id:'request-edit',kind:'model',state:'returned',finish:'tool_calls',tool_calls:[
 {function:{name:'bash',arguments:JSON.stringify({command:'cat <<\'EOF\'\n'+oldText+'\nEOF'})}},
 {function:{name:'edit_file',arguments:JSON.stringify({path:'a.py',old_text:oldText,new_text:''})}},
]};
const readableCard=vm.runInContext('eventCard(readableEvent,true)',context);
const collectPre=e=>[...(e.tag==='pre'?[e.textContent]:[]),...e.children.flatMap(collectPre)];
assert.ok(collectPre(readableCard).includes(oldText));
assert.ok(collectPre(readableCard).includes(''));
assert.match(text(readableCard),/Empty string/);
assert.match(text(readableCard),/Raw requested tools \(API representation\)/);
assert.match(text(readableCard),/does not establish acceptance or execution/);
assert.equal(context.pwned,undefined);
assert.ok(!allTags(readableCard).some(t=>['a','img','script','iframe'].includes(t)));
context.readableEvent.tool_calls=[{function:{name:'edit_file',arguments:'{"old_text":'}}];
const malformedCard=vm.runInContext('eventCard(readableEvent,true)',context);
assert.match(text(malformedCard),/Not valid JSON/);
assert.match(text(malformedCard),/Raw requested tools/);
console.log('Decoded commands/edit strings preserve real newlines, literal escapes, empty replacements and raw malformed evidence.');

context.provisional={id:'tool-001',kind:'tool',adapter_control:true,tool_name:'finish_attempt',
  review_control:'fresh_context_requested',terminal_control:null,executed:false,cleanup_required:false,
  arguments:{disposition:'submitted'},state:'review requested / not submitted',
  result:{ok:true,review_control:'fresh_context_requested'}};
const reviewCard=vm.runInContext('eventCard(provisional,true)',context);
assert.match(text(reviewCard),/REVIEW/);
assert.match(text(reviewCard),/review requested; not submitted/);
assert.match(text(reviewCard),/"request_accepted": true/);
assert.doesNotMatch(text(reviewCard),/FINALIZE|adapter terminal/);
console.log('Provisional review control is not displayed as terminal acceptance.');

// Test-author diagnostics report oracle quality without implying a coding pass.
inputRunReset();
run.kind='diagnostic';
Object.assign(run.trials[0],{kind:'diagnostic',state:'diagnostic reviewed',clean:true,
  seconds:19.5,correct:null,passed:null,adjudication:{status:'adjudicated',
    disposition:'reviewed_diagnostic',coding_correctness:null,
    diagnostic_results:{sound_on_controls:true,incorrect_controls_detected:1,incorrect_controls_total:3}}});
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/REVIEWED Diagnostic review/);
assert.match(text(elements.get('metrics')),/1\/3 Defect detection/);
assert.match(text(elements.get('metrics')),/NONE Coding-goal credit/);
assert.doesNotMatch(text(elements.get('metrics')),/Verified correctness|PENDING OUTER REVIEW/);
assert.equal(vm.runInContext('runOutcomeSummary(input.run)',context),'1/1 diagnostics reviewed');
run.trials[0].adjudication.diagnostic_results.sound_on_controls=false;
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/FAIL Soundness controls/);
assert.match(text(elements.get('metrics')),/UNSOUND TESTS Defect detection/);
console.log('Diagnostic review remains separate from coding success.');
run.trials[0].diagnostic_kind='input-probe';
run.trials[0].adjudication.diagnostic_results={format_valid:true,inputs_valid:true,deterministic:true,difference_found:true};
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/FOUND Behavioral difference/);
assert.match(text(elements.get('metrics')),/NONE Coding-goal credit/);
assert.doesNotMatch(text(elements.get('metrics')),/Verified correctness|Defect detection|Soundness controls/);
run.trials[0].adjudication.diagnostic_results.inputs_valid=false;
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/UNQUALIFIED Behavioral difference/);

// A rejected runtime is not evidence that the submitted code is incorrect.
run.kind='coding';
Object.assign(run.trials[0],{kind:'coding',state:'runtime nonconformance',passed:false,correct:null,clean:true,
  adjudication:{status:'adjudicated',disposition:'nonconforming_run',coding_correctness:null,protocol_conforming:false}});
trace.summary={success:true,canonical_correctness:true,behavioral_correctness:true,clean_agent_completion:true};
vm.runInContext('render(input.run,input.trace)',context);
assert.match(text(elements.get('metrics')),/UNQUALIFIED Verified correctness/);
assert.match(text(elements.get('metrics')),/FAIL Runtime conformance/);
assert.match(text(elements.get('metrics')),/PASS Canonical checks/);
assert.equal(vm.runInContext('runOutcomeSummary(input.run)',context),'1 nonconforming run');
assert.equal(JSON.parse(elements.get('outcome').textContent).success,false);
assert.equal(JSON.parse(elements.get('outcome').textContent).raw_success,true);
assert.equal(vm.runInContext("statusClass('runtime nonconformance')",context),'bad');
console.log('Runtime nonconformance rejects acceptance while preserving raw checks.');

// Whole-file content is displayed literally in both requested and executed tools.
context.writeEvent={id:'tool-write',kind:'tool',state:'complete',tool_name:'write_file',
 arguments:{path:'a.py',content:oldText},result:{ok:true,returncode:0,stdout:'written'},cleanup:{verified:true}};
const writeCard=vm.runInContext('eventCard(writeEvent,true)',context);
assert.match(text(writeCard),/WRITE/);
assert.match(text(writeCard),/File write arguments/);
assert.ok(collectPre(writeCard).includes(oldText));
assert.ok(!allTags(writeCard).some(t=>['a','img','script','iframe'].includes(t)));
context.readableEvent.tool_calls=[{function:{name:'write_file',arguments:JSON.stringify({path:'empty.py',content:''})}}];
const writeRequest=vm.runInContext('eventCard(readableEvent,true)',context);
assert.ok(collectPre(writeRequest).includes(''));
assert.match(text(writeRequest),/Empty string/);
assert.equal(context.pwned,undefined);
console.log('Whole-file writes preserve literal contents and empty files in the trace display.');

// Checkpoint acceptance is distinct from submission, including pending calls.
for(const saved of [false,true]){
  context.polishCheckpoint={id:'tool-checkpoint',kind:'tool',tool_name:'checkpoint_context',adapter_control:true,arguments:{summary:hostile,evidence:[{observation_id:'o0010',supports:hostile}]},executed:false,state:saved?'checkpoint saved / unverified memory':'adapter pending',checkpoint_control:saved?'summary_saved':null,result:saved?{ok:true,stdout:'Budgets continue unchanged.'}:null};
  const card=vm.runInContext('eventCard(polishCheckpoint,true)',context);
  assert.match(text(card),/CHECKPOINT/);
  assert.doesNotMatch(text(card),/FINALIZE/);
  assert.match(text(card),/not submitted/);
  assert.match(text(card),saved? /"request_accepted": true/:/"request_accepted": null/);
  if(saved)assert.match(text(card),/Budgets continue unchanged/);
  assert.ok(text(card).includes(hostile));
}
context.snapshotEvent={id:'tool-scratch',kind:'tool',tool_name:'bash',state:'returned',result:{ok:true,snapshot:{files:14,file_bytes:46245},scratch_snapshot:{files:5,file_bytes:417}}};
const snapshotCard=vm.runInContext('eventCard(snapshotEvent,true)',context);
assert.match(text(snapshotCard),/Workspace snapshot/);
assert.match(text(snapshotCard),/Attempt scratch snapshot/);
assert.match(text(snapshotCard),/417/);
assert.match(text(snapshotCard),/excluded from the submitted workspace and evaluator/);
context.snapshotEvent.result.snapshot={entries:4,regular_files:3,file_bytes:46245};
context.snapshotEvent.result.scratch_snapshot={entries:2,regular_files:1,file_bytes:417};
const countedSnapshots=text(vm.runInContext('eventCard(snapshotEvent,true)',context));
assert.match(countedSnapshots,/"entries": 4/);
assert.match(countedSnapshots,/"regular_files": 3/);
assert.match(countedSnapshots,/"entries": 2/);
assert.match(countedSnapshots,/"regular_files": 1/);
trace.event_window={total_requests:83,start:3,end:83,limit:80,latest:true,older_start:0,newer_start:null,unreadable_requests:1};
vm.runInContext('render(input.run,input.trace)',context);
assert.match(elements.get('event-page-info').textContent,/Events 4–83 of 83/);
assert.match(elements.get('event-page-info').textContent,/Latest/);
assert.equal(elements.get('older-events').disabled,false);
assert.equal(elements.get('newer-events').disabled,true);
assert.equal(elements.get('latest-events').disabled,true);
assert.match(elements.get('trace-hint').textContent,/1 unreadable request artifacts/);
for(const state of ['read failed','transport stopped','attempt ended / tool receipt unavailable'])assert.equal(vm.runInContext(`statusClass('${state}')`,context),'bad');
assert.equal(vm.runInContext("statusClass('reading')",context),'live');
console.log('Checkpoint acceptance, scratch scope and incomplete timelines are explicit.');

// Open rows and nested details survive a round trip through another history page,
// but never carry over to another attempt with the same request IDs.
context.expansionTrace={events:[{id:'keep-open',kind:'model',state:'returned',tool_calls:[]}],artifacts:[]};
vm.runInContext('render(input.run,expansionTrace)',context);
let expansionRows=[{dataset:{event:'keep-open'},open:true}];
let expansionNested=[{open:true,closest:()=>expansionRows[0],querySelector:()=>({textContent:'Reasoning emitted by model'})}];
const originalQuery=document.querySelectorAll;
document.querySelectorAll=selector=>selector==='details.event'?expansionRows:selector==='details.event details'?expansionNested:[];
vm.runInContext('render(input.run,expansionTrace)',context);
assert.equal(elements.get('events').children[0].open,true);
expansionRows=[];expansionNested=[];
vm.runInContext('render(input.run,{events:[],artifacts:[]});render(input.run,expansionTrace)',context);
assert.equal(elements.get('events').children[0].open,true);
assert.equal(vm.runInContext('state.eventNested.get(json(["keep-open","Reasoning emitted by model"]))',context),true);
vm.runInContext('resetEvents();render(input.run,expansionTrace)',context);
assert.equal(elements.get('events').children[0].open,false);
document.querySelectorAll=originalQuery;
console.log('Timeline expansions survive history navigation and reset across attempts.');

context.harborRun={name:'smoke',kind:'harbor',model:'inkling, qwen',source:'/evidence/trials',trials:[{name:'trial-a',task:'example',model:'qwen',seed:42,state:'verifier deadline reached',stop_kind:'limit',error_type:'VerifierTimeoutError',reward:0,outcome:'Submitted',whole_trial_seconds:65},{name:'trial-b',task:'example',model:'inkling',seed:42,state:'awaiting verifier'}]};
context.harborTrace={events:[],artifacts:[],summary:{upstream_reward:0,agent_outcome:{exit_status:'Submitted'}}};
vm.runInContext("state.trial='trial-a';render(harborRun,harborTrace)",context);
assert.equal(elements.get('run-state').textContent,'verifier deadline reached');
assert.match(elements.get('run-state').className,/limited/);
assert.match(text(elements.get('metrics')),/0 Upstream reward/);
assert.match(text(elements.get('metrics')),/Submitted Worker exit/);
assert.match(text(elements.get('metrics')),/65\.0s Whole Harbor trial/);
assert.doesNotMatch(text(elements.get('metrics')),/Verified correctness|Full-result review/);
assert.equal(elements.get('source').textContent,'/evidence/trials/trial-a/agent/worker');
assert.equal(elements.get('outcome-title').textContent,'Harbor verifier and Worker handoff');
assert.match(text(elements.get('trials').children[0]),/qwen/);
assert.match(text(elements.get('trials').children[1]),/inkling/);
assert.match(elements.get('subtitle').textContent,/^qwen · /);
context.harborTrace.summary.rlm_ending='extracted';
vm.runInContext('render(harborRun,harborTrace)',context);
assert.match(text(elements.get('metrics')),/Iteration limit DSPy RLM ending/);
context.harborTrace.summary.rlm_ending='submitted';
vm.runInContext('render(harborRun,harborTrace)',context);
assert.match(text(elements.get('metrics')),/SUBMIT DSPy RLM ending/);
delete context.harborTrace.summary.rlm_ending;
context.harborTrace.stop_request={by:'tester',reason:'repeated probe',requested_at:'10:00'};
vm.runInContext('render(harborRun,harborTrace)',context);
assert.match(text(elements.get('metrics')),/tester Stop requested repeated probe.*No acknowledgement recorded/);
delete context.harborTrace.stop_request;
context.harborTrace.summary.failed_exports=['/app/polyglot'];
context.harborTrace.summary.maintainer_stop={by:'reviewer',reason:'repeated probe',requested_at:'10:00',observed_at:'10:01'};
vm.runInContext('render(harborRun,harborTrace)',context);
assert.match(text(elements.get('metrics')),/reviewer Maintainer stop repeated probe.*10:00.*10:01/);
assert.match(text(elements.get('metrics')),/0 Upstream reward/);
assert.match(text(elements.get('metrics')),/Failed Artifact export \/app\/polyglot/);
context.harborTrace.summary.export_choice={state:'satisfied',paths:['a','b'],received:['a'],absent_alternatives:['b'],missing_required:['c'],unresolved:['/app/polyglot']};
vm.runInContext('render(harborRun,harborTrace)',context);
assert.match(text(elements.get('metrics')),/satisfied Alternative export a or b.*Collected a.*Unused alternative absent b/);
assert.match(text(elements.get('metrics')),/Missing Required export c/);
assert.match(text(elements.get('metrics')),/Unresolved Transfer status \/app\/polyglot/);
assert.doesNotMatch(text(elements.get('metrics')),/Failed Artifact export/);
delete context.harborTrace.summary.export_choice;
delete context.harborTrace.summary.failed_exports;
delete context.harborTrace.summary.maintainer_stop;
context.harborTrace.summary.host_guard={by:'operator',reason:'swap guard',container_cleanup_note:'checked containers'};
vm.runInContext('render(harborRun,harborTrace)',context);
assert.match(text(elements.get('metrics')),/Interrupted Host guard operator.*swap guard.*checked containers/);
delete context.harborTrace.summary.host_guard;
Object.assign(context.harborTrace.summary,{
  pytest_cases:{passed:2,failed:1,total:3,deselected:1},
  ctrf_summary:{tests:1,passed:0,failed:1}
});
vm.runInContext('render(harborRun,harborTrace)',context);
assert.match(text(elements.get('metrics')),/2 \/ 3 Pytest cases passed 1 deselected · 1 CTRF entry · Entry and case counts differ/);
assert.match(text(elements.get('metrics')),/0 Upstream reward/);
delete context.harborTrace.summary.pytest_cases;
vm.runInContext('render(harborRun,harborTrace)',context);
assert.match(text(elements.get('metrics')),/1 CTRF entry No confirmed pytest case count/);
assert.doesNotMatch(text(elements.get('metrics')),/Pytest cases passed/);
delete context.harborTrace.summary.ctrf_summary;
context.harborTrace.summary.pytest_crash='Segmentation fault';
vm.runInContext('render(harborRun,harborTrace)',context);
assert.match(text(elements.get('metrics')),/Segmentation fault Pytest process Reported by the verifier shell/);
assert.doesNotMatch(text(elements.get('metrics')),/Pytest cases passed/);
delete context.harborTrace.summary.pytest_crash;
vm.runInContext("state.trial='trial-b';render(harborRun,harborTrace)",context);
assert.match(elements.get('subtitle').textContent,/^inkling · /);
assert.equal(elements.get('run-state').textContent,'awaiting verifier');

for(const runner of ['mini-SWE-agent (Lab)','Terminus-2','pi','Worker',undefined]){
  context.nativeRunner=runner;
  assert.equal(vm.runInContext('harborNative(nativeRunner)',context),Boolean(runner)&&runner!=='Worker');
}
context.harborRun.trials[1].runner='Terminus-2';
context.harborRun.trials[1].agent_limit_seconds=900;
context.harborRun.trials[1].verifier_limit_seconds=321;
context.terminusTrace={runner:'Terminus-2',events:[{kind:'atif',id:'step-2',step:{source:'agent',message:'Check the document',tool_calls:[{function_name:'keystrokes'}],observation:{results:[{content:'Overfull hbox'}]}}}],artifacts:[]};
vm.runInContext('render(harborRun,terminusTrace)',context);
assert.match(text(elements.get('trials').children[1]),/Terminus-2 · inkling/);
assert.match(elements.get('subtitle').textContent,/900s agent ceiling/);
assert.match(text(elements.get('metrics')),/321s verification limit/);
assert.match(text(elements.get('events')),/Check the document/);
assert.match(text(elements.get('events')),/Overfull hbox/);
assert.doesNotMatch(text(elements.get('metrics')),/Worker exit/);
assert.equal(elements.get('source').textContent,'/evidence/trials/trial-b/agent/trajectory.json');

context.terminusTrace.summary={terminus_cost:{status:'unrepresented',harbor_tokens:36676,
  harbor_episodes:21,server_tokens:65727,server_generations:22,extra_tokens:29051,extra_decode_seconds:268.02356}};
vm.runInContext('render(harborRun,terminusTrace)',context);
assert.match(text(elements.get('metrics')),/36,676 Harbor output tokens 21 reported episodes/);
assert.match(text(elements.get('metrics')),/65,727 Server output tokens 22 generations excluding warmup/);
assert.match(text(elements.get('metrics')),/29,051 Output tokens missing from Harbor 268.0s of decoding already included/);
context.terminusTrace.summary.terminus_cost={status:'unknown',harbor_tokens:36676,reason:'Incomplete log.'};
vm.runInContext('render(harborRun,terminusTrace)',context);
assert.match(text(elements.get('metrics')),/36,676 Harbor output tokens +Unknown Server comparison Incomplete log/);
assert.doesNotMatch(text(elements.get('metrics')),/Server output tokens|missing from Harbor/);

context.piTrace={runner:'pi',artifacts:[],summary:{pi_ending:{step:24,kind:'answer',
  trailing_compactions:1,trailing_output_tokens:1895,total_output_tokens:9202}},events:[
  {kind:'atif',pi_kind:'answer',id:'step-24',step:{source:'agent',message:'Actual answer'}},
  {kind:'atif',pi_kind:'compaction',id:'step-25',step:{source:'agent',message:'Summary only'}}]};
context.harborRun.trials[1].runner='pi';
vm.runInContext('render(harborRun,piTrace)',context);
assert.match(text(elements.get('metrics')),/step-24 Visible pi answer/);
assert.match(text(elements.get('metrics')),/1,895 Output tokens after answer 1 trailing compaction · 9,202 total/);
assert.match(text(elements.get('events')),/ANSWER Actual answer/);
assert.match(text(elements.get('events')),/COMPACT Summary only.*Session summary/);
context.harborRun.trials[1].configuration={pi_keep_recent_tokens:8192,pi_bash_preview:true,
  pi_skip_final_compaction:true,pi_continue_on_length:true,pi_image_hint:true};
vm.runInContext('render(harborRun,piTrace)',context);
assert.match(text(elements.get('trials').children[1]),/Keep 8,192 tokens · 8 KiB Bash preview · Skip final compaction · Reopen on length · Image hint/);
assert.match(elements.get('subtitle').textContent,/Keep 8,192 tokens · 8 KiB Bash preview/);
assert.doesNotMatch(text(elements.get('metrics')),/Pi reopened/);
context.piTrace.summary.pi_continuation={cutoff_step:20,prompt_step:22,calls_left:107,seconds_left:32.5};
context.piTrace.events.unshift({kind:'atif',pi_kind:'reopen',id:'step-22',step:{source:'user',message:'Continue.'}});
vm.runInContext('render(harborRun,piTrace)',context);
assert.match(text(elements.get('metrics')),/step-20 → step-22 Pi reopened after length stop 107 requests and 32.5s left at reopen/);
assert.match(text(elements.get('events')),/REOPEN Continue\./);
assert.match(text(elements.get('metrics')),/step-24 Visible pi answer/);
delete context.piTrace.summary.pi_continuation;
context.piTrace.events.shift();
for(const [adapter,label] of [['terminus-2',''],['terminus_recovery:BoundedTerminus2','Bounded recovery'],['terminus_pacing:PacedTerminus2','Completion-aware pacing']]){
  context.variantInput={runner:'Terminus-2',configuration:{adapter}};
  assert.equal(vm.runInContext('harborVariant(variantInput)',context),label);
}
context.harborRun.trials[1].configuration={pi_keep_recent_tokens:null,pi_bash_preview:false};
vm.runInContext('render(harborRun,piTrace)',context);
assert.doesNotMatch(text(elements.get('trials').children[1]),/Keep |Bash preview/);
context.variantInput={runner:'mini-SWE-agent (Lab)',configuration:{mini_version:'3.1.0',mini_context:'compact'}};
assert.equal(vm.runInContext('harborVariant(variantInput)',context),'3.1.0 · Automatic compaction');
context.variantInput.configuration.mini_threshold=0.7;
assert.equal(vm.runInContext('harborVariant(variantInput)',context),'3.1.0 · Automatic compaction at 70%');
delete context.harborRun.trials[1].configuration;
context.piTrace.summary.pi_ending.kind='length';
context.piTrace.summary.pi_ending.trailing_output_tokens=null;
vm.runInContext('render(harborRun,piTrace)',context);
assert.match(text(elements.get('metrics')),/Unknown Output tokens after length stop/);
assert.doesNotMatch(text(elements.get('metrics')),/Visible pi answer/);
context.harborRun.trials[1].runner='Terminus-2';

context.harborRun.state='3 attempts · 1 with reward 0 · 1 awaiting result · 1 with invalid reward · 1 limit stop';
Object.assign(context.harborRun.trials[0],{runner:'Worker',error_type:'VerifierTimeoutError',reward_status:'valid'});
context.harborRun.trials.push({...context.harborRun.trials[0],name:'invalid-repeat',state:'invalid upstream reward',stop_kind:null,error_type:null,reward:1,reward_valid:false,reward_status:'invalid'});
vm.runInContext("state.trial='invalid-repeat';render(harborRun,harborTrace)",context);
assert.match(text(elements.get('metrics')),/INVALID Upstream reward/);
assert.equal(elements.get('title').textContent,'example');
assert.match(elements.get('subtitle').textContent,/Worker · seed 42 · smoke/);
assert.match(text(elements.get('trials').children[0]),/trial-a.*Upstream reward 0.*verifier deadline reached/);
assert.match(text(elements.get('trials').children[2]),/invalid-repeat/);
vm.runInContext("state.runs=[harborRun];state.pagination={total:1,matching:1,page:1,page_size:20,pages:1};runList()",context);
const harborList=text(elements.get('runs'));
assert.equal(harborList.split(context.harborRun.state).length,2);
assert.doesNotMatch(harborList,/scored attempts/);
for(const [step,label] of [[{tool_calls:[{function_name:'bash'}]},'bash'],[{reasoning_content:'planning'},'Reasoning only']]){
  context.nativeStep={source:'agent',message:'',...step};
  const summary=vm.runInContext("trajectoryCard({id:'step-2',step:nativeStep},false).firstChild",context);
  assert.match(text(summary),new RegExp(label));
}

context.delegatedRun={name:'delegate-example',kind:'delegated',state:'complete',trials:[{name:'trial-00-delegated-task',kind:'delegated',state:'outer review accepted with repairs · applied to checkout',clean:false}],delegation:{label:'Docs <script> remains text',state:{state:'completed',cleanup_verified:true},result:{dispatch_seconds:190,result:{checks_passed:null}},outer_review:{decision:'accepted_with_repairs'},application:{applied:true}}};
context.delegatedTrace={summary:{work_kind:'delegated_repository',clean_agent_completion:false,task_wall_seconds:165},events:[],artifacts:[]};
vm.runInContext("state.trial='trial-00-delegated-task';render(delegatedRun,delegatedTrace)",context);
assert.match(text(elements.get('metrics')),/UNVERIFIED Independent checks/);
assert.match(text(elements.get('metrics')),/accepted with repairs Outer acceptance/);
assert.match(text(elements.get('metrics')),/NO Clean model completion/);
assert.match(text(elements.get('metrics')),/YES Applied/);
assert.doesNotMatch(text(elements.get('metrics')),/Verified correctness/);
assert.match(text(elements.get('metrics')),/UNCLASSIFIED Use/);
assert.doesNotMatch(text(elements.get('metrics')),/USEFUL WORK|LIFECYCLE CHECK|DIAGNOSTIC REPLAY/);
assert.equal(elements.get('record-type').textContent,'DELEGATED REPOSITORY WORK');
assert.equal(elements.get('title').textContent,'Docs <script> remains text');
assert.equal(elements.get('job-details').hidden,false);
assert.doesNotMatch(text(elements.get('metrics')),/Worker exit/);
for (const [status,reason] of [
  ['RepeatedFormatError','reasoning loop interruptions exhausted retries'],
  ['RepeatedFormatError','format retries exhausted'],
  ['DeadlineExceeded','agent deadline reached'],
  ['Submitted',null],
]) {
  context.delegatedTrace.worker_stop={status,reason};
  vm.runInContext('render(delegatedRun,delegatedTrace)',context);
  const metrics=text(elements.get('metrics'));
  assert.ok(metrics.includes(status+' Worker exit'));
  if (reason) assert.ok(metrics.includes(reason));
  assert.match(metrics,/completed Execution/);
  assert.match(metrics,/VERIFIED Cleanup/);
  assert.match(metrics,/accepted with repairs Outer acceptance/);
}
delete context.delegatedTrace.worker_stop;
const record={pr:'https://github.com/owner/repo/pull/10',revision:'1'.repeat(40),
  tree:'2'.repeat(40),head:'3'.repeat(40),checks:'Revised tree passed three checks',
  state:'OPEN',observed_at:'2026-12-07T15:00:00Z'};
context.delegatedRun.delegation.delivery=record;
vm.runInContext('render(delegatedRun,delegatedTrace)',context);
assert.match(text(elements.get('delivery-steps')),/Revised tree passed three checks/);
assert.match(text(elements.get('delivery-steps')),/observed PR head differs/);
assert.match(text(elements.get('delivery-steps')),/Receiving maintainer/);
assert.match(text(elements.get('delivery-steps')),/No deployment observations/);
record.state='MERGED';
const observed={environment:'blue',deployment:'generation-1',observed_at:'2026-12-08T04:00:00Z',
  scope:'wrapper',evidence:'probe-1'};
context.delegatedRun.delegation.deployments=[
  {...observed,attestation:'passed'},
  {...observed,environment:'green',deployment:null,attestation:'unavailable'},
  {...observed,deployment:'generation-2',observed_at:'2026-12-09T04:00:00Z',
    path:'guide.md',sha256:'a'.repeat(64),matches:false,evidence:'probe-2'}
];
vm.runInContext('render(delegatedRun,delegatedTrace)',context);
assert.match(text(elements.get('delivery-steps')),/Current state is unknown.*blue · generation-1.*attestation · passed.*green · deployment unknown.*unavailable.*blue · generation-2.*differs from reviewed file.*probe-2/s);
context.delegatedRun.delegation.deployments={error:'Deployment history needs reconciliation'};
vm.runInContext('render(delegatedRun,delegatedTrace)',context);
assert.match(text(elements.get('delivery-steps')),/Deployment history needs reconciliation/);
delete context.delegatedRun.delegation.deployments;
context.delegatedRun.trials[0].state='outer review needs reconciliation';
vm.runInContext('render(delegatedRun,delegatedTrace)',context);
assert.doesNotMatch(text(elements.get('delivery-steps')),/Receiving PR #10/);
assert.match(text(elements.get('delivery-steps')),/reconcile receipts/);
context.delegatedRun.trials[0].state='outer review accepted with repairs · applied to checkout';
delete context.delegatedRun.delegation.delivery;
for(const [fmt,label] of [['compact','Compact review diff'],['mixed','Compact and recorded hunks'],['recorded','Recorded diff'],['recorded_truncated','Recorded diff · preview truncated']]){
  context.delegatedTrace.diff_format=fmt;
  context.delegatedTrace.diff='+<script>literal patch</script>';
  vm.runInContext('render(delegatedRun,delegatedTrace)',context);
  assert.ok(elements.get('diff-title').textContent.endsWith(label));
  assert.equal(elements.get('diff').textContent,'+<script>literal patch</script>');
}
context.delegatedRun.delegation.classification={kind:'diagnostic_replay'};
vm.runInContext('render(delegatedRun,delegatedTrace)',context);
assert.match(text(elements.get('metrics')),/DIAGNOSTIC REPLAY Use/);
assert.equal(elements.get('record-type').textContent,'DELEGATED REPOSITORY WORK');
context.delegatedRun.delegation.classification={kind:'lifecycle_acceptance'};
vm.runInContext('render(delegatedRun,delegatedTrace)',context);
assert.equal(elements.get('record-type').textContent,'DELEGATION LIFECYCLE ACCEPTANCE');
assert.match(text(elements.get('metrics')),/LIFECYCLE CHECK Use/);
context.delegatedRun.delegation.classification={kind:'useful_work'};
vm.runInContext('render(delegatedRun,delegatedTrace)',context);
assert.match(text(elements.get('metrics')),/USEFUL WORK Use/);
assert.doesNotMatch(text(elements.get('metrics')),/UNCLASSIFIED Use/);
assert.equal(elements.get('record-type').textContent,'DELEGATED REPOSITORY WORK');
context.delegatedRun.delegation.classification={kind:'research_probe'};
vm.runInContext('render(delegatedRun,delegatedTrace)',context);
assert.match(text(elements.get('metrics')),/UNCLASSIFIED Use/);
assert.equal(elements.get('record-type').textContent,'DELEGATED REPOSITORY WORK');
context.delegatedRun.delegation.classification={};
vm.runInContext('render(delegatedRun,delegatedTrace)',context);
assert.match(text(elements.get('metrics')),/UNCLASSIFIED Use/);
assert.equal(elements.get('record-type').textContent,'DELEGATED REPOSITORY WORK');
console.log('Delegated execution/checks/acceptance/application remain separate and text-only.');

// Verification claims must stay paired with the matching operation even when
// receipt ordering differs or an older summary lacks a citation row.
context.handoffExample = {
  handoff: {summary:'Two checks', evidence:[
    {kind:'observation', observation_id:'o0002', supports:'Resolved links <script>'},
    {kind:'observation', observation_id:'o0001'},
    {kind:'observation', observation_id:'o0003', supports:'Unmatched citation'},
    {kind:'public_contract', public_clause:'Time bound', supports:'Finite domain'}
  ], unverified:['Unexamined target']},
  execution_receipt: {selected_observations:{observations:[
    {observation_id:'o0001', command:'test -e one', returncode:1, original_visible_excerpt:'File missing'},
    {observation_id:'o0002', command:'print(links)', command_clipped:true, returncode:0,
     original_visible_excerpt:'Two link strings', excerpt_clipped:true, originally_truncated:true}
  ]},current_public_state:{file_comparison:'captured', changed_files:[], changed_files_omitted:0}}
};
vm.runInContext('handoffEvidence(handoffExample)',context);
const claimsPanel = elements.get('handoff-evidence');
assert.match(text(claimsPanel),/pipeline normally reports the status of its last stage/);
assert.match(text(claimsPanel), /o0002.*Resolved links <script>.*command \(clipped\).*print\(links\).*exit 0.*original tool output truncated.*excerpt clipped.*Two link strings.*o0001.*test -e one.*exit 1.*File missing/s);
assert.match(text(claimsPanel), /Unmatched citation.*unavailable.*Time bound.*Finite domain.*Unexamined target.*Harness file comparison/s);
vm.runInContext('handoffEvidence({handoff:{summary:"Older summary"}})',context);
assert.doesNotMatch(text(claimsPanel), /Two link strings|Harness file comparison/);
vm.runInContext('handoffEvidence(null)',context);
assert.equal(claimsPanel.hidden,true);
assert.equal(claimsPanel.children.length,0);
console.log('Handoff citations remain paired with historical operations and explicit limits.');

// Exercise real asynchronous refresh/navigation, including stale responses.
// Comparison validity is independent of raw canonical checks and source acceptance.
const comparisonRun={name:'comparison',kind:'coding',state:'complete',restored:true,trials:[
  {name:'trial-00-example',kind:'coding',passed:true,state:'passed',correct:true,clean:true,
   comparison_review:{status:'accepted'}},
  {name:'trial-01-example',kind:'coding',passed:null,state:'operationally invalid',correct:false,clean:false,
   comparison_review:{status:'operationally_invalid'}}]};
context.comparisonRun=comparisonRun;
assert.equal(vm.runInContext('runOutcomeSummary(comparisonRun)',context),'1/1 accepted · 1 operationally invalid');
context.comparisonTrace={kind:'coding',summary:{canonical_correctness:false},events:[],artifacts:[]};
vm.runInContext("state.trial='trial-01-example';render(comparisonRun,comparisonTrace)",context);
assert.match(text(elements.get('metrics')),/OPERATIONALLY INVALID Full-result review/);
assert.match(text(elements.get('metrics')),/excluded from model-quality comparisons/);
console.log('Comparison acceptance and operational-invalid counts remain separate.');

// Issue #39: only explicit accepted comparison reviews count; a passing row
// without a comparison review stays out of the denominator but stays visible.
const partialComparisonRun={name:'partial-comparison',kind:'coding',state:'complete',trials:[
  {name:'trial-00',kind:'coding',passed:true,state:'passed',comparison_review:{status:'accepted'}},
  {name:'trial-01',kind:'coding',passed:true,state:'passed'}]};
context.partialComparisonRun=partialComparisonRun;
assert.doesNotMatch(vm.runInContext('runOutcomeSummary(partialComparisonRun)',context),/2\/2 accepted/);
assert.equal(vm.runInContext('runOutcomeSummary(partialComparisonRun)',context),'1/1 accepted · 1 without comparison review');
// Ordinary summaries are unchanged when no row carries a comparison review.
const plainComparisonRun={name:'plain-comparison',kind:'coding',state:'complete',trials:[
  {state:'passed',adjudication:{status:'adjudicated'}},{state:'passed',adjudication:{status:'adjudicated'}}]};
context.plainComparisonRun=plainComparisonRun;
assert.equal(vm.runInContext('runOutcomeSummary(plainComparisonRun)',context),'2 coding passes');
// All rows carrying a comparison status keep the accepted/rejected/pending/invalid treatment.
const fullComparisonRun={name:'full-comparison',kind:'coding',state:'complete',trials:[
  {state:'passed',passed:true,comparison_review:{status:'accepted'}},
  {state:'failed',passed:false,comparison_review:{status:'rejected'}},
  {state:'in progress',comparison_review:{status:'pending_outer_review'}},
  {state:'operationally invalid',comparison_review:{status:'operationally_invalid'}}]};
context.fullComparisonRun=fullComparisonRun;
assert.equal(vm.runInContext('runOutcomeSummary(fullComparisonRun)',context),'1/3 accepted · 1 operationally invalid · 1 awaiting review');
console.log('Partial comparison reviews count only explicit accepted rows (issue #39).');

async function paginationRefreshChecks(){
  const priorFetch = context.fetch;
  const repeat={tool:'tool-102',source_tool:'tool-001',source_observation:'o0001',suppressed:true,
    output_bytes_avoided:810,next_read:{tool:'tool-103',reread:true}};
  context.readStats={enabled:true,direct_reads:3,eligible_repeats:1,suppressions:1,
    explicit_rereads:1,output_bytes_avoided:810,repeats:[repeat]};
  vm.runInContext('costBreakdown({...costSample,read_usage:readStats})',context);
  assert.match(text(elements.get('cost-metrics')),/3 read_file calls.*On Duplicate suppression.*1 Eligible repeats.*810 Output bytes avoided/);
  assert.match(text(elements.get('read-repeats')),/tool-102 .*810 output bytes avoided.*tool-103 .*explicit reread/);
  const reference=vm.runInContext("eventCard({kind:'tool',tool_name:'read_file',result:{read_decision:readStats.repeats[0]}},true)",context);
  assert.match(text(reference),/Reused o0001 .*810 bytes avoided/);
  const earlier=elements.get('read-repeats').children.at(-1);
  assert.match(text(earlier),/Earlier read .*o0001 .*tool-001/);
  context.fetch=async url=>{
    assert.match(url,/artifact.*name=tool-001.result.json/);
    return {ok:true,json:async()=>({text:JSON.stringify({visible:{output:hostile,file_read:{contents_returned:true}}})})};
  };
  earlier.open=true;
  await earlier.toggle();
  assert.ok(text(earlier).includes(hostile));
  vm.runInContext('costBreakdown({...costSample,read_usage:readStats})',context);
  assert.equal(elements.get('read-repeats').children.at(-1),earlier);
  assert.equal(context.pwned,undefined);
  assert.equal(vm.runInContext("originalRead({source_tool:'../tool-001'})",context),null);
  context.readStats={...context.readStats,enabled:false,suppressions:0,output_bytes_avoided:0,repeats:[{...repeat,suppressed:false,next_read:null}]};
  vm.runInContext('costBreakdown({...costSample,read_usage:readStats})',context);
  assert.match(text(elements.get('read-repeats')),/text returned .*suppression off.*no later matching read recorded/);
  vm.runInContext('costBreakdown(costSample)',context);
  assert.equal(elements.get('read-repeats').hidden,true);
  assert.doesNotMatch(text(elements.get('cost-metrics')),/Duplicate suppression/);
  context.longReply = {
    kind:'model', id:'request-002', finish:'tool_calls', usage:{completion_tokens:7500},
    content:'body', reasoning:'<script>tail</script>',
    display_omissions:{reasoning:{original_chars:38374, omitted_chars:14374},
                       content:{original_chars:24001, omitted_chars:1}}
  };
  const longCard = vm.runInContext('eventCard(longReply,true)',context);
  assert.match(text(longCard.firstChild), /tool_calls.*shortened display/);
  assert.match(text(longCard), /Reasoning emitted by model · display omits 14,374 of 38,374 characters/);
  assert.match(text(longCard), /Assistant content · display omits 1 of 24,001 characters/);
  assert.ok(text(longCard).includes('<script>tail</script>'));
  assert.doesNotMatch(text(longCard), /loop interrupted|Context cap/);
  assert.doesNotMatch(text(vm.runInContext('eventCard({...longReply,display_omissions:null},true)',context)), /shortened display|display omits/);
  let reasoningFetches = 0;
  context.fetch = async url => {
    assert.match(url, /interrupted-reasoning.*event=request-017/);
    reasoningFetches++;
    return {ok:true,json:async()=>({text:'<script>recorded thought</script>'})};
  };
  const cut = {id:'request-017',kind:'model',state:'reasoning loop interrupted',interrupted_reasoning:true};
  context.cutEvent = cut;
  assert.match(text(vm.runInContext('eventCard(cutEvent,true)',context)), /Reasoning emitted before interruption/);
  const details = vm.runInContext('interruptedReasoning(cutEvent)',context);
  assert.equal(reasoningFetches,0);
  details.open = true; await details.toggle();
  assert.match(text(details), /<script>recorded thought<\/script>/);
  const refreshed = vm.runInContext('interruptedReasoning(cutEvent)',context);
  refreshed.open = true; await refreshed.toggle();
  assert.equal(reasoningFetches,1);
  assert.match(text(vm.runInContext("interruptedReasoning({id:'request-015',interrupted_reasoning:'maintainer'})",context)), /Recorded reasoning before Maintainer stop/);
  const deadline = {id:'request-016',kind:'model',interrupted_reasoning:'deadline',state:'attempt deadline reached'};
  context.deadlineEvent=deadline;
  const partial=vm.runInContext('interruptedReasoning(deadlineEvent)',context);
  context.fetch=async url=>{
    assert.match(url,/interrupted-reasoning.*event=request-016/);
    return {ok:true,json:async()=>({text:'<script>archive</script>',frames:2,last_frame_created:123,
      incomplete_tail:true,agent_finished_at:'2026-12-05T13:54:06Z'})};
  };
  assert.match(text(partial),/Recorded reasoning before deadline/);
  partial.open=true; await partial.toggle();
  for (const phrase of ['2 intact data frames','1970-01-01T00:02:03.000Z','2026-12-05T13:54:06Z',
      'Incomplete trailing frame omitted','Exact token usage unknown','<script>archive</script>']) {
    assert.ok(text(partial).includes(phrase),phrase);
  }
  context.fetch = priorFetch;
  const calls=[];
  let hold=null;
  context.fetch=async url=>{
    calls.push(url);
    const parsed=new URL(url,'http://localhost');
    if(parsed.pathname==='/api/runs'){
      if(hold){const waiting=hold;hold=null;return waiting;}
      const page=Number(parsed.searchParams.get('page'));
      const query=parsed.searchParams.get('q');
      return {ok:true,json:async()=>({runs:[{name:page===2?'older':'newest',state:'complete',trials:[]}],total:106,matching:query?1:106,page,pages:query?1:6,page_size:20,query,newest:'newest',unavailable:[]})};
    }
    return {ok:true,json:async()=>({name:parsed.searchParams.get('run'),trials:[]})};
  };
  context.realRender=vm.runInContext('render',context);
  context.rendered=[];
  vm.runInContext("render=(run)=>rendered.push(run.name);state.busy=false;state.pending=false;state.paused=false;state.run='selected-older';state.trial=null;state.signature='';state.page=2;state.query='';state.revision=0;",context);
  elements.get('follow').checked=false;
  await vm.runInContext('refresh()',context);
  assert.ok(calls[0].includes('page=2'));
  assert.ok(calls[1].includes('run=selected-older'));
  assert.equal(vm.runInContext('state.page',context),2);
  assert.equal(vm.runInContext('state.run',context),'selected-older');
  assert.equal(elements.get('selected-campaign').hidden,false);
  const list=elements.get('runs').firstChild;
  await vm.runInContext('refresh()',context);
  assert.equal(elements.get('runs').firstChild,list,'unchanged rows preserve focus/DOM');
  let release;
  hold=new Promise(resolve=>{release=resolve;});
  const oldRefresh=vm.runInContext('refresh()',context);
  vm.runInContext("select('clicked-during-refresh')",context);
  release({ok:true,json:async()=>({runs:[],newest:'stale-response'})});
  await oldRefresh;
  for(let i=0;i<20&&vm.runInContext('state.busy',context);i++)await new Promise(resolve=>setImmediate(resolve));
  assert.equal(vm.runInContext('state.run',context),'clicked-during-refresh');
  assert.equal(context.rendered.at(-1),'clicked-during-refresh');
  assert.ok(!context.rendered.includes('stale-response'));
  vm.runInContext('state.paused=true',context);
  const before=calls.length;
  await vm.runInContext('refresh()',context);
  assert.equal(calls.length,before);
  vm.runInContext('changePage(3)',context);
  for(let i=0;i<20&&vm.runInContext('state.busy',context);i++)await new Promise(resolve=>setImmediate(resolve));
  assert.ok(calls.slice(before).some(url=>url.includes('page=3')));
  assert.equal(elements.get('connection').textContent,'Updates paused');
  elements.get('filter').value='CAMPAIGN-105';elements.get('filter').input();
  await new Promise(resolve=>setTimeout(resolve,250));
  assert.equal(vm.runInContext('state.page',context),1);
  assert.ok(calls.some(url=>url.includes('q=CAMPAIGN-105')));
  elements.get('follow').checked=true;elements.get('follow').onchange();
  for(let i=0;i<20&&vm.runInContext('state.busy',context);i++)await new Promise(resolve=>setImmediate(resolve));
  assert.equal(vm.runInContext('state.run',context),'newest');
  assert.equal(vm.runInContext('state.query',context),'');
  assert.equal(vm.runInContext('state.page',context),1);
  // A late raw-artifact success or failure cannot populate a different selection.
  for(const reject of [false,true]){
    let deliver;
    context.fetch=()=>new Promise(resolve=>{deliver=resolve;});
    vm.runInContext("state.run='old';state.trial='trial-old'",context);
    elements.get('artifact').value='summary.json';
    const pending=elements.get('load-artifact').onclick();
    vm.runInContext("state.run='new';state.trial='trial-new';resetArtifact()",context);
    deliver({ok:!reject,json:async()=>reject?{error:'OLD ERROR'}:{text:'OLD EVIDENCE'}});
    await pending;
    assert.doesNotMatch(elements.get('raw').textContent,/OLD/);
  }
  context.fetch=async()=>({ok:true,json:async()=>({text:'CURRENT EVIDENCE'})});
  await elements.get('load-artifact').onclick();
  assert.equal(elements.get('raw').textContent,'CURRENT EVIDENCE');
  elements.get('artifact').value='changes.diff';elements.get('artifact').onchange();
  assert.doesNotMatch(elements.get('raw').textContent,/CURRENT EVIDENCE/);
  // Trace windows use absolute positions; polling history must not advance them.
  let total=205,selectedTrial='trial-events';
  const traceCalls=[];
  context.fetch=async url=>{
    const parsed=new URL(url,'http://localhost');let data;
    if(parsed.pathname==='/api/runs')data={runs:[],total:1,matching:1,page:1,pages:1,page_size:20,query:'',newest:'events',unavailable:[]};
    else if(parsed.pathname==='/api/run')data={name:parsed.searchParams.get('run'),trials:[{name:selectedTrial,kind:'coding'}]};
    else if(parsed.pathname==='/api/trace'){
      traceCalls.push(parsed.searchParams.get('start'));
      const latest=!parsed.searchParams.has('start');
      const start=latest?Math.max(0,total-80):Number(parsed.searchParams.get('start'));
      const end=Math.min(total,start+80);
      data={events:[],artifacts:[],event_window:{total_requests:total,start,end,limit:80,latest,older_start:start?Math.max(0,start-80):null,newer_start:end<total?end:null,unreadable_requests:0}};
    }
    return {ok:true,json:async()=>data};
  };
  vm.runInContext("render=realRender;state.busy=false;state.pending=false;state.paused=false;state.run='events';state.trial='trial-events';state.signature='';resetEvents()",context);
  elements.get('follow').checked=true;
  const settled=async()=>{for(let i=0;i<30&&vm.runInContext('state.busy',context);i++)await new Promise(resolve=>setImmediate(resolve));};
  await vm.runInContext('refresh()',context);
  assert.equal(traceCalls.at(-1),null);
  assert.match(elements.get('event-page-info').textContent,/126–205/);
  elements.get('older-events').onclick();await settled();
  assert.equal(traceCalls.at(-1),'45');
  assert.equal(elements.get('follow').checked,false);
  assert.match(elements.get('event-page-info').textContent,/46–125/);
  assert.match(elements.get('event-page-info').textContent,/position held/);
  total=206;await vm.runInContext('refresh()',context);
  assert.equal(traceCalls.at(-1),'45');
  assert.match(elements.get('event-page-info').textContent,/46–125 of 206/);
  elements.get('older-events').onclick();await settled();
  assert.equal(traceCalls.at(-1),'0');
  assert.equal(elements.get('older-events').disabled,true);
  elements.get('newer-events').onclick();await settled();
  assert.equal(traceCalls.at(-1),'80');
  elements.get('latest-events').onclick();await settled();
  assert.equal(traceCalls.at(-1),null);
  total=207;await vm.runInContext('refresh()',context);
  assert.match(elements.get('event-page-info').textContent,/128–207/);
  elements.get('older-events').onclick();await settled();
  vm.runInContext("select('other-campaign','trial-events')",context);await settled();
  assert.equal(traceCalls.at(-1),null,'campaign selection resets trace history');
  elements.get('older-events').onclick();await settled();
  selectedTrial='trial-next';
  vm.runInContext("select('other-campaign','trial-next')",context);await settled();
  assert.equal(traceCalls.at(-1),null,'trial selection resets trace history');
  elements.get('older-events').onclick();await settled();
  elements.get('follow').checked=true;elements.get('follow').onchange();await settled();
  assert.equal(traceCalls.at(-1),null,'follow newest resets trace history');
  console.log('Refresh, raw artifacts and bounded trace history navigation passed.');
}
paginationRefreshChecks().catch(error=>{console.error(error);process.exitCode=1;});

// A supported impossibility argument does not excuse a materially false handoff.
assert.equal(vm.runInContext("statusClass('supported blocker / handoff failed')",context),'bad');
assert.match(vm.runInContext("runOutcomeSummary({kind:'coding',trials:[{state:'supported blocker / handoff failed',adjudication:{status:'adjudicated',task_handling_correctness:false}}]})",context),/1 failed trial/);

assert.equal(vm.runInContext("statusClass('correct code / handoff failed')",context),'bad');
assert.match(vm.runInContext("runOutcomeSummary({kind:'coding',trials:[{state:'correct code / handoff failed',correct:true,adjudication:{status:'adjudicated',task_handling_correctness:false}}]})",context),/1 failed trial/);

for (const [phase,state] of [['checkpoint','checkpoint rejected'],['reset','context reset / no summary']]) {
  context.lifecycleEvent={id:'context-recovery-001',kind:'context',phase,state,reason:'Duplicate JSON field <img src=x onerror=alert(1)>',lifecycle:{status:phase==='reset'?'applied':'rejected_response',summary_checkpoint:{status:'fallback_without_summary'}},artifact:'fresh-context-reset-001.json'};
  const card=vm.runInContext('eventCard(lifecycleEvent,true)',context);
  assert.match(text(card),new RegExp(phase==='reset'?'RESET':'CHECKPOINT'));
  assert.match(text(card),new RegExp(state));
  assert.match(text(card),/Duplicate JSON field/);
  assert.match(text(card),/fallback_without_summary/);
  assert.doesNotMatch(text(card),/BASH|FINALIZE/);
}
for (const [counts,expected] of [
  [{before:27034,after:6663,reclaimed:20371},'Input 27,034 → 6,663 tokens (−20,371)'],
  [{before:101,after:152,reclaimed:-51},'Input 101 → 152 tokens (+51)'],
  [{before:120,after:120,reclaimed:0},'Input 120 → 120 tokens (no change)'],
  [null,'Input measurement unavailable'],
]){
  context.lifecycleEvent.reset_counts=counts;
  const card=vm.runInContext('eventCard(lifecycleEvent,false)',context);
  assert.ok(text(card.firstChild).includes(expected));
  assert.ok(text(card.children[1]).includes(expected));
  assert.match(text(card.firstChild),/context reset \/ no summary/);
  assert.match(text(card),counts?/includes reset notices/:/incomplete or inconsistent/);
}
console.log('Checkpoint rejection and context reset lifecycle rendering checks passed.');

context.progressSample={change:'uncertain',implemented:['<script>literal claim</script>'],checks:[{result:'stale',summary:'Before later edits'}],remaining:['Verify behavior'],obstacle:'',next_action:'Run focused test',evidence:[]};
context.progressParent=new Element();
vm.runInContext('progressReport(progressParent,progressSample,{report_utf8_bytes:300})',context);
assert.match(text(context.progressParent),/Progress report · model claims/);
assert.match(text(context.progressParent),/unverified/);
assert.match(text(context.progressParent),/<script>literal claim<\/script>/);
assert.match(text(context.progressParent),/stale/);
assert.match(text(context.progressParent),/None reported/);
assert.match(text(context.progressParent),/300/);
context.absentProgress=new Element();
vm.runInContext('progressReport(absentProgress,null,null)',context);
assert.equal(context.absentProgress.children.length,0);
console.log('Progress claims, stale checks, inert text and absent reports remain distinct.');

context.scopeEvent={id:'tool-007',kind:'tool',tool_name:'return_scope',adapter_control:true,
  state:'scope return recorded / parent restoration pending',scope_control:'return_recorded',
  executed:false,cleanup_required:false,result:{ok:true,stdout:'Return recorded'},arguments:{findings:'Unverified'}};
const returnCard=vm.runInContext('eventCard(scopeEvent,true)',context);
assert.match(text(returnCard),/RETURN/);
assert.match(text(returnCard),/not submitted/);
assert.doesNotMatch(text(returnCard),/FINALIZE|BASH/);
context.scopeEvent={id:'continuation',kind:'context',phase:'continuation',state:'sealed continuation / retained workspace',lifecycle:{arm:'restored'}};
assert.match(text(vm.runInContext('eventCard(scopeEvent,true)',context)),/CONTINUATION/);
context.scopeEvent.phase='scope';
assert.match(text(vm.runInContext('eventCard(scopeEvent,true)',context)),/SCOPE/);
console.log('Scoped returns remain distinct from task finalization.');

const replay={
  name:'placement',kind:'replay',state:'stopped with error',restored:true,trials:[],
  replay:{description:'Fixed-output probe',comparison_complete:false,tools_executed:0,counts:{measured:1,skipped:1,failed:0,unfinished:0},
    arms:[{index:0,state:'measured'},{index:1,state:'skipped'}]},
  lifecycle:{background:{command_exit_code:1},experiment:{terminal:{complete:false},blocks:[
    {label:'CPU36',calls:[{phase:'1-cold',wall_s:3.6,timings:{cache_n:0,prompt_n:64,predicted_n:128}}]},
    {label:'CPU34',predicted_free_mib:1142,prospective_skip:true,error:'fit margin'}
  ]}}
};
context.replayRun=replay;
assert.equal(vm.runInContext('runOutcomeSummary(replayRun)',context),'1 measured · 1 skipped');
vm.runInContext('render(replayRun,null)',context);
assert.equal(elements.get('trial-panels').hidden,true);
assert.equal(elements.get('replay-panel').hidden,false);
assert.equal(elements.get('run-state').textContent,'incomplete comparison');
assert.match(text(elements.get('replay-panel')),/CPU36 · measured/);
assert.match(text(elements.get('replay-panel')),/CPU34 · skipped/);
assert.match(text(elements.get('replay-panel')),/1-cold.*64.*0.*128/);
assert.match(text(elements.get('replay-panel')),/wrapper exit 1/);
assert.doesNotMatch(text(elements.get('replay-panel')),/0\/0 trials|pending correctness/i);
vm.runInContext('render(delegatedRun,null)',context);
assert.equal(elements.get('trial-panels').hidden,false);
assert.equal(elements.get('replay-panel').hidden,true);

// The setup tab keeps a nearby watchdog sample separate from the owner's stop.
context.guardRun={...run,trials:[],memory_guard:{phase:'Model loading before first trial',
  inner:{reason:'Global swap-out guard exceeded 128 MiB',swap_growth_mib:130},
  outer:{triggered:false,sample_label:'Outer sample <literal>',reasons:[],
    swap_growth_mib:134.7695,available_gib:169.69,stall_percent:0},cleanup_verified:true}};
vm.runInContext('render(guardRun,null)',context);
const guardPanel=document.getElementById('memory-guard');
assert.match(text(guardPanel),/Server owner stopped/);
assert.match(text(guardPanel),/Whole-command watchdog · no trigger recorded/);
assert.match(text(guardPanel),/Outer sample <literal>/);
assert.match(text(guardPanel),/134.77 MiB/);
assert.match(text(guardPanel),/0 %/);
assert.match(text(guardPanel),/Not measured/);
assert.match(text(guardPanel),/Scope cleanup · verified/);
vm.runInContext('render(input.run,input.trace)',context);
assert.equal(guardPanel.hidden,true);
assert.equal(guardPanel.children.length,0);

const workloadEpisode={name:'swift',clock:'live wall time',opened:null,quotas:{git:1,frame:1},
  budget_s:60,observed_s:22,time_to_quota_s:null,state:'awaiting review',deficits:{git:0,frame:1},
  accepted_toward_quota:{git:1,frame:0},attempts:[{task:'frame',state:'rejected',review_reason:'Test count was overstated.'},
    {task:'frame',run:'frame-123',trial:'trial-00-frame',seed:123,state:'awaiting review'}]};
context.workloadInput={kind:'workload',name:'fixed queue',state:'in progress',episode_count:1,
  trials:[],workload:{episodes:[workloadEpisode]}};
vm.runInContext('render(workloadInput,null)',context);
assert.equal(elements.get('trial-panels').hidden,true);
assert.match(text(elements.get('workload-panel')),/1 of 2 task quotas filled/);
assert.match(text(elements.get('workload-panel')),/awaiting review/);
assert.match(text(elements.get('workload-panel')),/Outer review · Test count was overstated/);
assert.ok(JSON.stringify(elements.get('workload-panel')).includes('/?run=frame-123&trial=trial-00-frame'));
vm.runInContext('render(input.run,input.trace)',context);
assert.equal(elements.get('workload-panel').hidden,true);

context.starterEvent={kind:'tool',id:'tool-002',tool_name:'starter_job',state:'returned',
  arguments:{handle:'starter-1',wait_seconds:15},
  result:{wall_seconds:15.04,returncode:null,output:'',starter_job:{handle:'starter-1',age_seconds:43,state:'running'}}};
const waiting=text(vm.runInContext('eventCard(starterEvent,true)',context));
assert.match(waiting,/starter-1 running at 43.0s · Wait up to 15.0s · no output yet/);
assert.match(waiting,/15.0s returned/);
context.noticeEvent={kind:'tool',id:'tool-003',tool_name:'bash',state:'returned',command:'pwd',
  result:{wall_seconds:.015,returncode:0,stdout:'/app',command_budget:{effective_seconds:10},quiescence:{reaped_descendants:2}},
  starter_job:{handle:'starter-1',age_seconds:62,state:'finished',returncode:7}};
const notified=text(vm.runInContext('eventCard(noticeEvent,true)',context));
assert.match(notified,/starter-1 finished at 62.0s · pwd/);
assert.match(notified,/15 ms/);
assert.match(notified,/Background processes stopped/);
assert.match(notified,/effective_seconds/);
context.cpuEvent={...context.noticeEvent,result:{wall_seconds:60.02,reaped_cpu_seconds:.012,returncode:124}};
assert.match(text(vm.runInContext('eventCard(cpuEvent,true).firstChild',context)),/60.0s 0.012 CPU s/);
assert.doesNotMatch(waiting,/CPU s/);
context.lengthEvent={kind:'model',id:'request-122',state:'returned',finish:'length',
  limit:293,usage:{completion_tokens:293},context_limited_reply:true};
assert.match(text(vm.runInContext('eventCard(lengthEvent,true).firstChild',context)),/Context cap 293 · length/);
delete context.lengthEvent.context_limited_reply;
assert.doesNotMatch(text(vm.runInContext('eventCard(lengthEvent,true).firstChild',context)),/Context cap/);
context.lengthEvent.context={budget_notice:{context_headroom_before_notice:7315}};
assert.match(text(vm.runInContext('eventCard(lengthEvent,true).firstChild',context)),/Budget notice · length/);
context.reserveEvent={kind:'tool',id:'tool-107',tool_name:'bash',state:'returned',command:'save',
  result:{stopped_by:'agent_time_reserve',executed:false,returncode:-1}};
assert.match(text(vm.runInContext('eventCard(reserveEvent,true).firstChild',context)),/Not started · handoff reserve · save/);
context.reserveEvent.result={stopped_by:'tool_wall_limit',returncode:-9,wall_seconds:21};
assert.match(text(vm.runInContext('eventCard(reserveEvent,true).firstChild',context)),/Tool time limit · save/);

context.pendingBash={kind:'tool',id:'tool-004',tool_name:'bash',state:'executing',command:'pwd',
  command_budget:{requested_seconds:120,effective_seconds:90},result:null};
const pendingShell=vm.runInContext('eventCard(pendingBash,true)',context);
assert.match(text(pendingShell.firstChild),/90.0s limit/);
assert.match(text(pendingShell),/requested_seconds/);
assert.ok(!pendingShell.firstChild.children.some(child=>child.title==='Recorded tool wall time'));
assert.ok(pendingShell.firstChild.children.some(child=>child.title?.includes('Requested 120.0s')));
context.timedBash={kind:'tool',id:'tool-007',tool_name:'bash',state:'returned',
  command:'timeout 90 python3 test.py',result:{wall_seconds:14,returncode:0,
    command_budget:{requested_seconds:100,effective_seconds:100}}};
const timedTitle=()=>text(vm.runInContext('eventCard(timedBash,true).firstChild',context));
assert.match(timedTitle(),/timeout 90 python3 test.py.*14.0s.*Tool 100.0s limit.*exit 0/);
context.timedBash.result={returncode:-9,stopped_by:'tool_wall_limit',wall_seconds:10.26,
  command_budget:{requested_seconds:null,effective_seconds:10}};
assert.match(timedTitle(),/Tool time limit.*10.3s.*Tool 10.0s limit/);
context.timedBash.result={returncode:0,wall_seconds:1,command_budget:{requested_seconds:null,effective_seconds:10}};
assert.doesNotMatch(timedTitle(),/Tool 10.0s limit/);
context.timedBash.result={executed:false,stopped_by:'agent_time_reserve',
  command_budget:{requested_seconds:100,effective_seconds:0}};
assert.doesNotMatch(timedTitle(),/Tool 0.0s limit/);

context.rejectedStart={kind:'tool',id:'tool-011',tool_name:'starter_bash',state:'returned',command:'echo try',
  result:{wall_seconds:0,returncode:-1,exception_info:'The single starter command has already been used.',
    starter_job:{handle:'starter-1',state:'cancelled',age_seconds:29.2}}};
const refused=text(vm.runInContext('eventCard(rejectedStart,true).firstChild',context));
assert.match(refused,/Launch refused/);
assert.doesNotMatch(refused,/cancelled/);
