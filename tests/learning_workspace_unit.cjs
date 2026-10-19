const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
function fixture(search=''){
 const storage=new Map(),handlers={};
 const context={URL,URLSearchParams,WeakSet,Date,JSON,Number,String,Boolean,Error,location:{pathname:'/library',search,href:'https://test/library'+search},
  history:{state:null,replaceState(_state,_title,url){const u=new URL(url,'https://test');context.location.pathname=u.pathname;context.location.search=u.search}},
  state:{data:{user:{telegram_id:43,state:'new'},materials:[{id:2,title:'A paid',locked:true,tags:[]},{id:1,title:'B free',locked:false,tags:[],viewed:true}],courses:[{id:2,title:'Z course',started:true},{id:1,title:'A course',completed:true}],tags:[]},search:'',tag:null,libraryType:'all',currentLesson:null},
  previewMode:false,NASTAUNIK_SITE:true,library:()=>'',courseProgram:c=>c.lessons.map(l=>'L'+l.id+':'+Boolean(l.locked)).join(','),home:()=>'<section>Welcome</section>',profile:()=>'<p>Payments stay here</p>',shell:()=>{},openCourseLesson:async()=>{},siteRoute:async()=>{},
  esc:s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),materialCard:m=>'M'+m.id,courseCard:c=>'C'+c.id,nav:()=>'',render:()=>{},
  matchMedia:()=>({matches:true}),localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},
  document:{querySelector:()=>null,querySelectorAll:()=>[],getElementById:()=>null,addEventListener:(name,fn)=>handlers[name]=fn},addEventListener:(name,fn)=>handlers[name]=fn};
 context.testingStorage=storage;context.window=context;vm.runInNewContext(fs.readFileSync('mini_app/static/learning_workspace.js','utf8'),context);return context;
}
let c=fixture();let html=c.library();assert(html.indexOf('M1')<html.indexOf('M2'),'free materials first');assert(html.indexOf('C2')<html.indexOf('C1'),'author course order, not free-first');
c.setWorkspaceFilter('status','done');html=c.library();assert(html.includes('M1'));assert(!html.includes('M2'));assert(html.includes('C1'));assert(!html.includes('C2'));
c.resetWorkspaceFilters();c.setWorkspaceFilter('sort','title');html=c.library();assert(html.indexOf('C1')<html.indexOf('C2'),'explicit title sort');
c=fixture('?q=free&status=done&sort=title&tag=7');assert.equal(c.state.search,'free');assert.equal(c.state.tag,7);html=c.library();assert(html.includes('Найдено: 0'));assert(c.location.search.includes('status=done'));
c=fixture();html=c.courseProgram({id:1,lessons:[{id:1,module_id:1,module_title:'One',locked:false},{id:2,module_id:1,module_title:'One',locked:true}]});assert(html.includes('workspace-module'));assert(html.includes('L2:true'),'lesson gate preserved');
assert(c.profile().includes('Payments stay here'),'profile/payment interface retained');assert(c.home().includes('Продолжить обучение'));
c=fixture();const videoEvents={},video={dataset:{courseVideoBlock:'8'},currentTime:0,duration:120,readyState:1,ended:false,getAttribute:()=>'/mini-app/media/video.mp4?expires=123&sig=private',querySelector:()=>null,addEventListener:(name,fn)=>videoEvents[name]=fn,after(){}};
c.state.currentLesson={id:1,course:{id:1}};c.document.querySelector=s=>s==='.lesson-top'?{}:null;c.document.querySelectorAll=s=>s==='main video'||s==='video'?[video]:[];c.document.createElement=()=>({append(){},setAttribute(){}});
const key='nastaunik:workspace:v1:43:real:video:course:1:1:block:8';c.testingStorage.set(key,JSON.stringify({position:73,savedAt:Date.now()}));
c.shell('');assert.equal(video.currentTime,73,'position restored with stable block identity');videoEvents.play();video.currentTime=85;videoEvents.pause();assert.equal(JSON.parse(c.testingStorage.get(key)).position,85);
video.ended=true;videoEvents.ended();assert.equal(JSON.parse(c.testingStorage.get(key)).position,0,'completed video restarts from beginning');assert(![...c.testingStorage.keys()].some(k=>k.includes('sig=')),'signed URL not stored');
console.log('PASS library combination/URL/order, module locks, profile, video restore/pause/end and signed-URL isolation');
