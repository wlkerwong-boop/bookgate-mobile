const assert=require('node:assert/strict');
global.window=global;
require('../ios-pwa/study.js');
const part={i:0,rows:[{j:0,t:'火生於木，禍發必尅。'},{j:1,t:'日月有數，大小有定。'}]};
for(const [label,p] of [['五賊在心',1],['九竅之邪',1],['天地萬物人互盜',2]]){
 assert.throws(()=>Study.checkPart({label,p,quote:part.rows[p-1].t,claim:'不匹配'},part),/不相符/);
}
const opts=Study.sentences(part);
assert.throws(()=>Study.checkChoice({choice:2,label:'五賊在心',claim:'不匹配'},part,opts));
assert.throws(()=>Study.checkChoice({choice:2,p:1,claim:'不匹配'},part,opts));
assert.throws(()=>Study.checkChoice({choice:1,claim:'prompt 残留'},part,opts));
assert.throws(()=>Study.chinese('Section0001.xhtml'));
const text='甲'.repeat(20020);
assert.equal(Study.chunks([{blocks:[text]}]).flatMap(x=>x.rows.map(r=>r.t)).join(''),text);
assert.throws(()=>Study.validateMap({groups:[],edges:[]},[{}]));
const cache={},cs=Array.from({length:5},(_,i)=>({title:'章'+i,blocks:['这是一句真实的测试文字。']}));
let pause=false,n=0;
const args={cs,project:'观察',get:k=>cache[k],put:(k,v)=>cache[k]=v,stop:()=>pause,tick:()=>{},call:async stage=>{
 if(stage==='全书归纳')throw Error('暂停检查');
 n++;pause=n===3;return JSON.stringify({claim:'测试文字',choice:1});
}};
(async()=>{
 await assert.rejects(Study.study(args),/已暂停/);
 assert.equal(n,3);
 pause=false;await assert.rejects(Study.study(args),/暂停检查/);
 assert.equal(n,5);
 console.log('三处旧错引、假段号、假标签、英文泄漏、文件名、超长分段、结构拒绝、暂停及续跑复用均符合预期。');
})();
