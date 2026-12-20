const fs=require('fs'),assert=require('assert'),vm=require('vm');
const html=fs.readFileSync(__dirname+'/../HybridCasualRadar.html','utf8');
assert(!html.includes('pywebview')&&!html.includes('C:\\Users\\')&&!html.includes('RADAR_SNAPSHOT_HERE'));
const json=html.split('id="radarData">')[1].split('</script>')[0];
const state=JSON.parse(json);
assert(state.games.length>0&&state.games.every(g=>!('star' in g||'boards' in g||'note' in g)));
const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)};
function mock(){
 const classes=new Set();
 return {hidden:true,value:'',dataset:{},style:{},classList:{add:k=>classes.add(k),remove:k=>classes.delete(k),toggle:(k,v)=>v?classes.add(k):classes.delete(k),contains:k=>classes.has(k)},insertAdjacentHTML(){},setAttribute(){},addEventListener(){},showModal(){},close(){}};
}
function load(protocol='file:'){
 const ids={};
 for(const [,id] of html.matchAll(/id="(\w+)"/g))ids[id]=mock();
 ids.radarData.textContent=json;ids.period.value='7';ids.min.value='50';ids.kindPlay.classList.add('on');
 const ctx=vm.createContext({location:{protocol},window:mock(),localStorage:storage,URL,console,document:{addEventListener(){},getElementById:k=>ids[k]||=(mock()),body:mock(),documentElement:mock()}});
 vm.runInContext(html.split('<script>')[1].split('</script>')[0],ctx);
 return s=>vm.runInContext(s,ctx);
}
(async()=>{
 const run=load();
 await run('refresh(true)');
 const web=load('https:');await web('refresh(true)');
 assert(web("$('scan').innerHTML.includes('Download HTML')"));
 assert(web("$('scan').onclick();location.href")==='https://github.com/yavuz-inanc/hybrid-casual-radar/releases/latest/download/HybridCasualRadar.html');
 assert(run("$('scan').innerHTML.includes('Reload file')"));
 if(!run('list.length'))run("$('period').value='30';$('min').value='0';render()");
 assert(run("$('error').hidden&&list.length>0"));
 assert.strictEqual(run("csvCell('  =2+2')"),"'  =2+2");
 assert.strictEqual(run("csvCell(-5)"),"-5");
 assert.strictEqual(run("storePage({store:'Android',id:'aexample.game',market:'TR'})"),'https://play.google.com/store/apps/details?id=example.game&gl=tr');
 assert(html.includes('<html lang="en"'));
 assert(web("$('historyBtn').onclick();$('more').innerHTML.includes('Daily scan')"));
 assert(run("detail(list[0]);$('more').innerHTML.includes('First seen')"));
 assert(run("$('analysis').onclick();$('sheetBody').innerHTML.includes('Visibility by country')"));
 assert(run("$('why').onclick();$('more').innerHTML.includes('Genre fit score')"));
 const g=run("list[0]"),id=JSON.stringify(g.id);
 console.log('Archive',state.day,state.games.length,'games; candidates in last week',run('list.length'));
 for(const name of ['rise','hits','market','soft','boards','all']){
  run("$('"+name+"').onclick()");
  assert(run("$('grid').innerHTML.length>0"));
 }
 run("browserAPI.favorite("+id+");browserAPI.library("+id+",'sample <note>', ['Test']);browserAPI.theme('light')");
 const previous=JSON.parse(map.get('hybrid-casual-radar.v1'));
 previous.folders.push('Arayüz');
 previous.items[g.id].boards.push('Arayüz');
 map.set('hybrid-casual-radar.v1',JSON.stringify(previous));
 const reload=load();await reload('refresh(true)');
 reload("$('boards').onclick()");
 assert(reload("list.length===1&&list[0].star===1&&$('grid').innerHTML.includes('&lt;note&gt;')&&document.documentElement.dataset.theme==='light'"));
 assert(reload("list[0].boards.includes('UI')&&list[0].boards.includes('Test')"));
 assert(reload("browserAPI.related("+id+").every(item=>item.id!=="+id+")"));
 console.log('OK: navigation, local notes, theme, favorites, similar games, escaped text, no personal fields');
})().catch(err=>{console.error(err);process.exitCode=1});
