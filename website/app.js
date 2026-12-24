'use strict';
const $ = id => document.getElementById(id);
const esc = v => String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const cap = v => v ? v[0].toUpperCase()+v.slice(1) : '';
const pct = v => v == null ? '—' : v.toFixed(2)+'%';
const fmt = n => n == null ? '—' : n.toLocaleString('en-US');
const day = g => g.game_datetime.slice(0,10);
const clock = g => g.clock_initial == null || g.clock_increment == null ? 'Unspecified' : +(g.clock_initial/60).toFixed(3)+' + '+g.clock_increment;
const categories = ['perf','color','rated','clock','family'];
let games=[], request=0, sortKey='count', ascending=false;
const dateOrder = (a,b) => Date.parse(a.game_datetime)-Date.parse(b.game_datetime) || (a.id>b.id?1:-1);
function group(rows,key){
 const groups=new Map();
 for(const row of rows){
  const k=key(row);
  if(!groups.has(k)) groups.set(k,[]);
  groups.get(k).push(row);
 }
 return [...groups.values()].sort((a,b)=>b.length-a.length || String(key(a[0])).localeCompare(String(key(b[0]))));
}
function stats(rows){
 const [w,l,d]=['win','loss','draw'].map(result=>rows.filter(g=>g.player_result===result).length);
 const n=w+l+d;
 return {count:rows.length,w,l,d,n,rate:n?100*w/n:null};
}
function options(id,values,all){
 $(id).replaceChildren();
 if(all) $(id).add(new Option(all,''));
 for(const v of values) $(id).add(new Option(id==='player'?v:cap(v),v));
}
function reset(){
 const rated=games.filter(g=>g.rated);
 $('perf').value=group(rated.length?rated:games,g=>g.perf)[0][0].perf;
 for(const id of ['color','rated','clock','family','start','end']) $(id).value='';
 sortKey='count';ascending=false;
 render();
}
async function fetchJSON(path){
 const response = await fetch(path, { cache: 'no-cache' });
 if(!response.ok) throw Error('Could not read '+path+' ('+response.status+').');
 return response.json();
}
function waiting(message){
 $('filters').hidden=true;$('report').replaceChildren();$('message').textContent=message;
}
function fail(error){
 waiting(error.message+' ');
 const retry=document.createElement('button');retry.textContent='Retry';retry.onclick=init;$('message').append(retry);
}
async function init(){
 waiting('Loading player index…');
 try{
  const players=(await fetchJSON('./data/players.json')).players;
  if(!Array.isArray(players)||players.some(p=>typeof p!=='string'||!/^[a-z0-9_-]+$/.test(p))) throw Error('Invalid player index.');
  if(!players.length) throw Error('No players have been published yet.');
  options('player',players);
  if(players.includes('ignacioperezf')) $('player').value='ignacioperezf';
  await load();
 }catch(error){fail(error)}
}
async function load(){
 const seq=++request;
 waiting('Loading games…');
 try{
  const rows=await fetchJSON('./data/games/'+$('player').value+'.json');
  if(seq!==request)return;
  if(!Array.isArray(rows)||rows.some(g=>
   !g||typeof g.id!=='string'||typeof g.perf!=='string'||typeof g.rated!=='boolean'||
   typeof g.game_datetime!=='string'||!Number.isFinite(Date.parse(g.game_datetime))||
   !['black','white'].includes(g.player_color)||!['win','loss','draw','unknown'].includes(g.player_result)||
   (g.player_rating_after!==null&&!Number.isInteger(g.player_rating_after))||!('player_accuracy' in g)
  ))throw Error('Unexpected game data. Check the publication export.');
  if(!rows.length)throw Error('This player has no published games.');
  games=rows.sort(dateOrder);
  const list=key=>[...new Set(games.map(key).filter(Boolean))].sort();
  options('perf',list(g=>g.perf),'All');
  options('color',['white','black'],'Both');
  options('rated',['rated','casual'],'All');
  options('clock',list(clock),'All clocks');
  options('family',list(g=>g.opening_family),'All families');
  $('filters').hidden=false;$('message').textContent='';reset();
 }catch(error){if(seq===request)fail(error)}
}
function selected(){
 const f=Object.fromEntries([...categories,'start','end'].map(k=>[k,$(k).value]));
 return games.filter(g=>(!f.perf||g.perf===f.perf)&&(!f.color||g.player_color===f.color)&&
 (!f.rated||g.rated===(f.rated==='rated'))&&(!f.clock||clock(g)===f.clock)&&
 (!f.family||g.opening_family===f.family)&&(!f.start||day(g)>=f.start)&&(!f.end||day(g)<=f.end));
}
function button(key,value,content,klass='link'){
 return '<button class="'+klass+'" data-filter="'+key+'" data-value="'+esc(value)+'">'+content+'</button>';
}
function heading(i,title,note){
 return '<div class="title"><em>'+i+'.</em><h2>'+title+'</h2></div><p class="note">'+note+'</p>';
}
function table(head,body,klass=''){
 return '<div class="scroll" tabindex="0"><table class="'+klass+'"><thead><tr>'+head.map(h=>'<th scope="col">'+h+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table></div>';
}
const cell=(name,value,desc)=>'<div><div class="kicker">'+name+'</div><strong>'+value+'</strong><small>'+desc+'</small></div>';
function summary(rows,rated){
 const s=stats(rows),one=$('perf').value;
 const coverage=rows.filter(g=>g.player_accuracy!=null).length;
 return '<div class="stats">'+cell('Total games',fmt(rows.length),fmt(rated.length)+' rated')+
 cell('Win rate',pct(s.rate),s.w+' W · '+s.l+' L · '+s.d+' D')+
 '<div><div class="kicker">Last rating</div><strong id="last-rating"></strong><small>'+
 (one?esc(cap(one))+' · rated':'Select a category')+'</small></div>'+
 cell('Analyzed',fmt(coverage),pct(coverage/rows.length*100)+' coverage')+'</div>';
}
function ratings(rated){
 const one=$('perf').value;
 let html=heading('I','Rating history',esc(cap(one)||'All categories')+' · Rated games only · UTC');
 if(!rated.length)return html+'<p class="empty">No rated games in this selection.</p>';
 if(!one)return html+'<p class="empty">Choose one category to see its rating history.</p>';
 return html+'<figure id="chart"></figure>';
}
function chart(rows){
 const el=$('chart');if(!el)return;
 const valid=rows.filter(g=>g.player_rating_after!=null);
 if(!valid.length){el.textContent='No post-game ratings available.';return}
 const w=el.clientWidth,h=w<450?176:207,x0=44,right=w-12,b=h-27;
 const vals=valid.map(g=>g.player_rating_after);
 const lo=Math.min(...vals),hi=Math.max(...vals),step=Math.max(10,Math.ceil((hi-lo)/30)*10);
 const low=Math.floor(lo/step)*step,high=low+step*4;
 const start=Date.parse(rows[0].game_datetime),end=Date.parse(rows.at(-1).game_datetime);
 const X=t=>start===end?(x0+right)/2:x0+(right-x0)*(t-start)/(end-start);
 const Y=v=>b-(v-low)*(b-10)/(high-low);
 let svg='<svg role="img" viewBox="0 0 '+w+' '+h+'"><defs><linearGradient id="shade" x2="0" y2="1"><stop stop-color="var(--green)" stop-opacity=".23"/><stop offset="1" stop-color="var(--green)" stop-opacity=".015"/></linearGradient></defs>';
 for(let i=0;i<=4;i++){
  const v=low+i*step,y=Y(v);
  svg+='<path stroke="var(--rule)" stroke-dasharray="3 4" d="M44 '+y+'H'+right+'"/><text y="'+(y+4)+'" x="0">'+v+'</text>';
 }
 const ticks=start===end?1:w<450?3:5;
 for(let i=0;i<ticks;i++){
  const time=start+(end-start)*i/Math.max(1,ticks-1);
  const label=new Date(time).toLocaleDateString('en-GB',{timeZone:'UTC',month:'short',...(end-start>120*86400000?{year:'2-digit'}:{day:'numeric'})});
  svg+='<text text-anchor="'+(ticks===1?'middle':i===0?'start':i===ticks-1?'end':'middle')+'" x="'+X(time)+'" y="'+(h-4)+'">'+label+'</text>';
 }
 let segment=[],points=[];
 function draw(){
  if(!segment.length)return;
  const [x,y]=segment[0];
  if(segment.length===1)svg+='<circle cx="'+x+'" cy="'+y+'" r="3" fill="var(--green)"/>';
  else svg+='<path fill="url(#shade)" d="M'+segment.join('L')+'V'+b+'H'+x+'Z"/><path stroke="var(--green)" stroke-width="1.8" fill="none" d="M'+segment.join('L')+'"/>';
  segment=[];
 }
 for(const g of rows){
  if(g.player_rating_after==null){draw();continue}
  const x=X(Date.parse(g.game_datetime)),y=Y(g.player_rating_after);
  segment.push([x,y]);points.push({x,y,g});
 }
 draw();
 const last=points.at(-1);
 el.innerHTML=svg+'<circle fill="var(--red)" stroke="var(--paper)" stroke-width="2" cx="'+last.x+'" cy="'+last.y+'" r="5"/></svg><span id="tip" hidden></span>';
 const svgEl=el.querySelector('svg');
 svgEl.setAttribute('aria-label','Post-game ratings from '+vals[0]+' to '+vals.at(-1)+', lowest '+lo+', highest '+hi);
 svgEl.onpointermove=svgEl.onpointerdown=e=>{
  const x=e.clientX-el.getBoundingClientRect().left;
  const p=points.reduce((a,b)=>Math.abs(a.x-x)<Math.abs(b.x-x)?a:b);
  const tip=$('tip');tip.hidden=false;tip.textContent=day(p.g)+' · '+p.g.player_rating_after;
  tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,p.x-55))+'px';
 };
 svgEl.onpointerleave=()=>$('tip').hidden=true;
}
function sides(rows){
 let html=heading('II','Results by color','Select a color to filter all sections.')+
 '<div class="legend"><span><i class="win"></i>Wins</span><span><i class="draw"></i>Draws</span><span><i class="loss"></i>Losses</span></div>';
 for(const c of ['white','black']){
  const s=stats(rows.filter(g=>g.player_color===c));
  if(!s.count)continue;
  const stack=['win','draw','loss'].map((k,i)=>'<i class="'+k+'" style="width:'+([s.w,s.d,s.l][i]/(s.n||1)*100)+'%"></i>').join('');
  html+=button('color',c,'<span class="row"><b>'+(c==='white'?'♙ White':'♟ Black')+'</b><b>'+pct(s.rate)+'</b></span><span class="stack">'+stack+'</span><small>'+s.count+' games · '+s.w+' W · '+s.d+' D · '+s.l+' L</small>','side');
 }
 return html;
}
function openings(rows){
 const detail=!!$('family').value,key=detail?'opening_name':'opening_family';
 const known=rows.filter(g=>g[key]);
 const data=group(known,g=>JSON.stringify([g[key],g.player_color])).map(gs=>({...stats(gs),name:gs[0][key],color:gs[0].player_color}));
 data.sort((a,b)=>{
  const x=a[sortKey],y=b[sortKey];
  if(x==null||y==null)return (x==null)-(y==null);
  return (ascending?1:-1)*(typeof x==='string'?x.localeCompare(y):x-y);
 });
 const head=[['name',detail?'Variation':'Family'],['color','Color'],['count','Games'],['rate','Win rate']].map(([key,label])=>'<button data-sort="'+key+'">'+label+(key===sortKey?(ascending?' ↑':' ↓'):' ↕')+'</button>');
 const body=data.map(s=>{
  const bar='<span class="track"><i style="width:'+(s.rate||0)+'%"></i></span><span>'+pct(s.rate)+'</span>';
  return '<tr><td>'+(detail?esc(s.name):button('family',s.name,esc(s.name)))+'</td><td>'+button('color',s.color,cap(s.color),'plain')+'</td><td>'+s.count+'</td><td>'+button(detail?'color':'family',detail?s.color:s.name,bar,'rate')+'</td></tr>';
 }).join('');
 return heading('III','Opening explorer',detail?esc($('family').value)+' · '+button('family','','Clear family')+' · Bars filter color':'Choose a family or its bar to explore variations.')+
 (body?table(head,body,'openings'):'')+(rows.length>known.length?'<small>'+fmt(rows.length-known.length)+' games without '+(detail?'a variation name':'a family')+' excluded here.</small>':'');
}
function quality(rows){
 const metrics=[['accuracy','Accuracy'],['accuracy_opening','Opening'],['accuracy_middlegame','Middlegame'],['accuracy_endgame','Endgame'],['acpl','Centipawn loss'],['inaccuracy','Inaccuracies'],['mistake','Mistakes'],['blunder','Blunders']];
 const n=rows.filter(g=>g.player_accuracy!=null).length;
 return heading('IV','Quality of play',n+' of '+rows.length+' games analyzed · '+pct(100*n/rows.length))+
 table(['Metric','Mean','Games'],metrics.map(([k,label],i)=>{
  const values=rows.map(g=>g['player_'+k]).filter(Number.isFinite);
  const mean=values.length?values.reduce((a,b)=>a+b,0)/values.length:null;
  return '<tr><td>'+label+'</td><td>'+(mean==null?'—':i<4?pct(mean):mean.toFixed(2))+'</td><td>'+values.length+'</td></tr>';
 }).join(''),'quality')+'<small>Each mean uses only games with that metric.</small>';
}
// Rolling UTC calendar months ending on the latest published game date.
// Exclude the prior anniversary, clamped to the last day of a shorter month.
function periodDates(latest, months){
 if(!months) return ['',''];
 const [year,month,date]=latest.split('-').map(Number);
 const target=month-1-months;
 const lastDay=new Date(Date.UTC(year,target+1,0)).getUTCDate();
 const first=new Date(Date.UTC(year,target,Math.min(date,lastDay)+1));
 return [first.toISOString().slice(0,10),latest];
}
const shortcuts=document.querySelectorAll('#periods button');
for(const shortcut of shortcuts){
 shortcut.onclick=()=>{
  const dates=periodDates(day(games.at(-1)),Number(shortcut.dataset.months));
  $('start').value=dates[0];
  $('end').value=dates[1];
  render();
 };
}
function render(){
 const latest=day(games.at(-1));
 $('anchor').textContent='Latest game · '+latest+' UTC';
 for(const shortcut of shortcuts){
  const [start,end]=periodDates(latest,Number(shortcut.dataset.months));
  shortcut.setAttribute('aria-pressed',String(start===$('start').value && end===$('end').value));
 }
 const rows=selected(),rated=rows.filter(g=>g.rated);
 $('chips').innerHTML=['start','end','clock','family','color','rated'].filter(id=>$(id).value).map(id=>button(id,'',esc(({start:'From ',end:'Through ',clock:'Clock '}[id]||'')+cap($(id).value))+' ×','chip')).join('');
 const error=$('start').value&&$('end').value&&$('start').value>$('end').value?'Choose an end date on or after the start date.':!rows.length?'No matching games. Adjust the filters or reset.':'';
 $('report').innerHTML=error?'<p role="status" class="empty">'+error+'</p>':summary(rows,rated)+
 '<div class="grid"><section>'+ratings(rated)+'</section><section>'+sides(rows)+'</section></div>'+
 '<div class="grid"><section id="explorer">'+openings(rows)+'</section><section>'+quality(rows)+'</section></div>'+
 '<details><summary>How to read these figures</summary><p class="note">Win rate divides wins by wins, draws and losses combined. Unknown results count toward games only. Rating uses the post-game value from the latest matching rated game. A dash means unavailable. Time controls show minutes plus increment in seconds.</p></details>';
 if(!error)$('last-rating').textContent=$('perf').value?fmt(rated.at(-1)?.player_rating_after):'—';
 chart(rated);
}
$('player').onchange=load;
$('filters').onreset=e=>{e.preventDefault();reset()};
$('filters').onchange=render;
$('filters').onsubmit=e=>e.preventDefault();
$('more').onclick=()=>{const e=$('extra');e.hidden=!e.hidden;$('more').setAttribute('aria-expanded',String(!e.hidden))};
document.addEventListener('click',e=>{
 const b=e.target.closest('button[data-filter],button[data-sort]');if(!b)return;
 if(b.dataset.sort){
  const key=b.dataset.sort;ascending=key===sortKey?!ascending:['name','color'].includes(key);sortKey=key;
  $('explorer').innerHTML=openings(selected());
  document.querySelector('[data-sort="'+key+'"]').focus({preventScroll:true});return;
 }
 const {filter,value}=b.dataset;
 // Clearing the family in the explorer should keep the reader in place.
 const keepPosition=filter==='family' && value==='' && b.closest('#explorer');
 const previousY=window.scrollY;
 $(filter).value=filter==='color'&&$(filter).value===value?'':value;
 render();
 if(keepPosition){
  const explorer=$('explorer');
  explorer.tabIndex=-1;
  explorer.focus({preventScroll:true});
  window.scrollTo({top:previousY,behavior:'instant'});
  return;
 }
 const target=filter==='family'&&value?$('explorer'):$('filters');
 target.tabIndex=-1;target.focus({preventScroll:true});target.scrollIntoView({block:'nearest'});
});
let width=innerWidth;
window.addEventListener('resize',()=>{if(width!==innerWidth){width=innerWidth;chart(selected().filter(g=>g.rated))}});
init();
