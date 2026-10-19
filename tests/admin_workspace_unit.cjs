const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
class Body{
 constructor(form){this.data=new Map(Object.entries(form?.fields||{}));}
 get(k){return this.data.get(k)??null}set(k,v){this.data.set(k,String(v))}append(k,v){this.data.set(k,v)}[Symbol.iterator](){return this.data[Symbol.iterator]()}
}
const events={},requests=[],fields={action:'course_save',course_id:'1',title:'One'};
const form={fields,dataset:{},querySelector(){return this.input||null},append(input){this.input=input;Object.defineProperty(input,'value',{get:()=>fields.__edit_version,set:v=>fields.__edit_version=v})}};
const ctx={URL,FormData:Body,Promise,Map,Set,Error,Number,Response,location:{href:'https://test/admin/',origin:'https://test',pathname:'/admin/',search:''},
 NASTAUNIK_EDIT_VERSIONS:{'course:1':'initial'},fetch:(url,opts)=>new Promise(resolve=>requests.push({url,opts,resolve})),
 document:{querySelectorAll:()=>[form],createElement:()=>({}),body:{classList:{add(){}}}},addEventListener:(k,fn)=>events[k]=fn};
ctx.window=ctx;ctx.self={};ctx.top={};vm.runInNewContext(fs.readFileSync('mini_app/static/admin_workspace.js','utf8'),ctx);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 assert.equal(fields.__edit_version,'initial');
 let data=new Body(form);data.set('title','One');const first=ctx.fetch('/admin/action',{method:'POST',body:data});
 data=new Body(form);data.set('title','Two');const second=ctx.fetch('/admin/action',{method:'POST',body:data});
 await tick();assert.equal(requests.length,1,'same-entity requests serialized');
 assert.equal(requests[0].opts.body.get('__edit_version'),'initial');requests[0].resolve(new Response(JSON.stringify({ok:true,_edit_key:'course:1',_edit_version:'next'}),{headers:{'Content-Type':'application/json'}}));
 await first;await tick();assert.equal(requests.length,2);assert.equal(requests[1].opts.body.get('__edit_version'),'next','queued request gets fresh token');
 requests[1].resolve(new Response(JSON.stringify({ok:true,_edit_key:'course:1',_edit_version:'final'}),{headers:{'Content-Type':'application/json'}}));await second;
 assert.equal(fields.__edit_version,'final');assert.equal(fields.title,'One','token updates do not overwrite unsaved text');
 console.log('PASS same-entity serialization, fresh CAS token, unsaved text retained');
})().catch(e=>{console.error(e);process.exit(1)});
