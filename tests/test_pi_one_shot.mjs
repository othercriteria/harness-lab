import assert from 'node:assert/strict';
import oneShot from '../examples/harbor-terminus/pi/one-shot.mjs';

const handlers = {};
oneShot({on: (type, listener) => { handlers[type] = listener; }});
const answer = {role:'assistant', stopReason:'stop', content:[{type:'text', text:'done'}]};
const before = (message, fields={}, pending=false) => handlers.session_before_compact({
  branchEntries:[{type:'message', message}], reason:'threshold', willRetry:false, ...fields
}, {hasPendingMessages:()=>pending});
assert.equal(before(answer), undefined);
handlers.agent_end({messages:[answer]});
assert.deepEqual(before(answer), {cancel:true});
assert.equal(before({...answer}), undefined);
assert.equal(before(answer, {}, true), undefined);
for(const fields of [{reason:'overflow'}, {reason:'manual'}, {willRetry:true}, {branchEntries:[]}]){
  assert.equal(before(answer, fields), undefined);
}
for(const fields of [{role:'user'}, {stopReason:'length'}, {stopReason:'error'},
    {content:[{type:'text',text:' '}]}, {content:[{type:'thinking'}]},
    {content:[...answer.content, {type:'toolCall'}]}]){
  const message = {...answer, ...fields};
  handlers.agent_end({messages:[message]});
  assert.equal(before(message), undefined);
}
