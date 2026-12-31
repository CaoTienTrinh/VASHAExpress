import {VashaIcons} from '../../utils/icons'
import {readSpatial as api} from '../../services/spatial'
import {node,button,select} from './controls'
import {baseLayers,labelLayers,labelZoom,logistics,insights,registry,unavailable,tools,paths,darkMode,english,nameKeys,placeNames,mapLocale,night,layerColor,style} from './layers'
import {feature,collection,distance,routes,groupTasks} from './geometry'
import '../../graphics/building-tiles'
let library;
function loadLibrary(){
  if(!library)library=new Promise((resolve,reject)=>{
    const script=node('script',document.head);
    script.onload=resolve;script.onerror=()=>{library=null;reject(Error());};
    script.src='/vendor/maplibre/maplibre-gl.js';
  });
  return library;
}
export async function openMap({main,signal,accountId}){
  const params=new URLSearchParams(location.search);
  let city='',day=params.get('day')||'',end=params.get('end')||day,mode=params.get('task_type')||'all',hour=24;
  const savedHour=Number(params.get('hour'));
  if(Number.isInteger(savedHour)&&savedHour>=1&&savedHour<=24)hour=savedHour;
  if(!['delivery','pickup'].includes(mode))mode='all';
  let tool=0,tab=0,rows=[],all=[],drivers,groups,chosen=[],kind='tasks',area=[],zones=[],drawing='',pathsFound=[],preset='custom',ready=false,stamp='',version=0;
  let search='',region='',quality='',page=0,notice='',map,request;
  const enabled=new Set([...Object.keys(baseLayers),'tasks','density']);
  const opacity={building:.9,density:.72};
  const root=document.createElement('section');
  root.className='sp';main.replaceChildren(root);
  const top=node('div',root,null,'sp-top');
  const citySelect=select(top,'Thành phố',{'':'Tất cả thành phố'},city,setScope);
  const startInput=node('input',top),endInput=node('input',top);
  for(const [input,label,date] of [[startInput,'Từ ngày',day],[endInput,'Đến ngày',end]]){
    input.type='date';input.value=date;input.setAttribute('aria-label',label);input.title=label;
    input.onchange=()=>{
      if(!input.value){input.value=input===startInput?day:end;return;}
      if(input===startInput){day=input.value;if(!end||end<day)end=endInput.value=day;}
      else{end=input.value;if(!day||day>end)day=startInput.value=end;}
      reload(false);
    };
  }
  select(top,'Nghiệp vụ',{all:'Tất cả nghiệp vụ',delivery:'Giao hàng',pickup:'Lấy hàng'},mode,v=>{mode=v;reload(false);});
  node('span',top,'LaDe · Lịch sử','sp-tag');
  const lookup=node('input',top);lookup.type='search';lookup.placeholder='Tìm thành phố';lookup.setAttribute('aria-label',lookup.placeholder);
  const suggestions=node('datalist',top);suggestions.id='sp-cities';lookup.setAttribute('list',suggestions.id);
  lookup.onchange=()=>{
    const match=catalog.find(r=>r.city.toLowerCase()===lookup.value.trim().toLowerCase());
    if(match){lookup.value='';setScope(match.city);}
    else if(lookup.value)message('Không tìm thấy thành phố.');
  };
  lookup.onkeydown=e=>{if(e.key==='Enter')lookup.blur();};
  const kpi=node('div',top,null,'sp-kpi');
  const body=node('div',root,null,'sp-body');
  const rail=node('nav',body,null,'sp-rail');
  const drawer=node('aside',body,null,'sp-drawer');
  const stage=node('div',body,null,'sp-stage');
  const container=node('div',stage,null,'sp-map');
  const msg=node('div',stage,null,'sp-message');msg.setAttribute('role','status');
  const legend=node('div',stage,null,'sp-legend');
  const inspector=node('aside',body,null,'sp-inspector');
  const reveal=button(stage,'Thông tin',()=>showInspector(true),'sp-reveal');
  function showInspector(show){
    inspector.hidden=!show;reveal.hidden=show;
    if(show&&innerWidth<1100){drawer.hidden=true;rail.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed','false'));}
  }
  showInspector(innerWidth>=1100);
  drawer.hidden=false;
  const bottom=node('div',root,null,'sp-bottom');
  const clock=node('b',bottom);
  const slider=node('input',bottom);slider.type='range';slider.min=1;slider.max=24;slider.value=hour;
  slider.setAttribute('aria-label','Giờ nhận tích lũy');
  slider.oninput=()=>{hour=+slider.value;schedule();};
  node('span',bottom,'24:00');
  button(bottom,'Cả ngày',()=>{slider.value=24;hour=24;reload(false);});
  function message(text,retry){
    msg.textContent=text;msg.hidden=!text;
    if(retry)button(msg,'Thử lại',retry);
  }
  message('Đang tải bản đồ…');
  citySelect.disabled=true;
  let extraBuildings=false;
  try{
    await loadLibrary();
    if(signal.aborted)return;
    extraBuildings=window.VashaBuildings?.install(maplibregl)??false;
    map=new maplibregl.Map({container,locale:mapLocale,style:style(extraBuildings),center:[116,36],zoom:4,pitch:0,bearing:0,maxPitch:75,attributionControl:false});
  }catch{
    message('Không khởi tạo được bản đồ. Kiểm tra WebGL và tải lại.',()=>location.reload());return;
  }
  map.addControl(new maplibregl.NavigationControl({visualizePitch:true}));
  map.addControl(new maplibregl.FullscreenControl({container:root}));
  map.addControl(new maplibregl.ScaleControl({unit:'metric'}),'bottom-left');
  map.addControl(new maplibregl.AttributionControl({compact:false}));
  const observer=new ResizeObserver(()=>map.resize());
  observer.observe(stage);
  signal.addEventListener('abort',()=>{clearTimeout(delay);request?.abort();observer.disconnect();map.remove();},{once:true});
  map.on('error',e=>{

    if(!ready||e.sourceId==='osm')message('Không tải được một phần bản đồ OpenFreeMap.',()=>location.reload());
  });
  const buttons=tools.map((name,i)=>{
    const b=button(rail,'',()=>{
      if(tool===i)drawer.hidden=!drawer.hidden;
      else{tool=i;drawer.hidden=false;search=region=quality='';page=0;drawing='';area=[];paint();}
      if(innerWidth<1100&&!drawer.hidden)showInspector(false);
      drawDrawer();
    });
    b.title=name;b.setAttribute('aria-label',name);
    b.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="'+paths[i]+'"/></svg>';
    return b;
  });
  const overlay=matchMedia('(max-width: 1099px)');
  overlay.addEventListener('change',()=>showInspector(!overlay.matches),{signal});
  const camera=node('div',stage,null,'sp-camera');
  const views={top:'Từ trên xuống',angle:'Góc nghiêng',low:'Góc thấp',free:'Tự do'};
  const view=select(camera,'Góc nhìn',views,'top',v=>{
    if(v==='free'){message('Giữ chuột phải và kéo để xoay hoặc nghiêng.');return;}
    status(phase);map.easeTo({pitch:{top:0,angle:53,low:72}[v],duration:duration()});
  });
  map.on('pitchstart',e=>{if(e.originalEvent)view.value='free';});
  button(camera,'Đặt lại',reset);
  button(camera,'Toàn cảnh',()=>setScope(''),'sp-home');
  function reset(){
    if(city&&chosen.length){chosen=[];pathsFound=[];notice='';tab=0;paint();inspect();drawDrawer();}
    position(city);
  }
  // A single camera serves the network, city, area, street and entity views.
  const metrics={tasks:'Tổng tác vụ',groups_count:'Nhóm tài xế',pickup:'Tác vụ lấy hàng',delivery:'Tác vụ giao hàng',mean:'Tác vụ / nhóm'};
  const formatters={en:new Intl.NumberFormat('en-US',{maximumFractionDigits:1}),vi:new Intl.NumberFormat('vi-VN',{maximumFractionDigits:1})};
  const fmt=n=>n==null?'—':formatters[english()?'en':'vi'].format(n);
  const duration=()=>matchMedia('(prefers-reduced-motion: reduce)').matches?0:550;
  const query=()=>new URLSearchParams({task_type:mode,hour,...(day?{day,end}:{} )});
  let cityBounds=new Map();
  let catalog=[],network=[],compare=[],markers=[],metric='tasks',columns=true,columnAlpha=1;
  let phase='loading',level=1,band=2,delay,areaName='',overviewReady=false;
  const crumb=node('nav',root,null,'sp-crumb');
  root.insertBefore(crumb,body);
  const businessState={
    loading:'Đang tải dữ liệu…',empty:'Không có dữ liệu trong khoảng đã chọn.',
    error:'Dữ liệu LaDe chưa khả dụng. Bạn vẫn có thể xem bản đồ.',
    partial:'Dữ liệu một phần',success:'',stale:'Dữ liệu cũ'
  };
  function status(state){
    phase=root.dataset.status=state;
    message(businessState[state],state==='error'?()=>reload(false):null);
  }
  function totals(pairs){
    kpi.replaceChildren();
    for(const [n,name] of pairs){
      const item=node('div',kpi);node('b',item,fmt(n));node('span',item,name);
    }
  }
  function position(scope,animate=true){
    if(!map||!catalog.length)return;
    const bounds=new maplibregl.LngLatBounds();
    if(scope){
      const data=cityBounds.get(scope);
      const ref=catalog.find(r=>r.city===scope);
      if(!ref)return;
      const box=data?.tasks?[[data.west,data.south],[data.east,data.north]]:ref.bounds;
      box.forEach(p=>bounds.extend(p));
      bounds.extend(ref.center);
    }else{
      for(const r of network.length?network:catalog)bounds.extend(r.center);
    }
    const side=Math.min(82,Math.round(stage.clientWidth*.21));
    const vertical=Math.min(130,Math.round(stage.clientHeight*.24));
    map.stop();
    view.value=scope?'angle':'top';
    map.fitBounds(bounds,{padding:{left:side,right:side,top:vertical,bottom:scope?Math.min(vertical,90):vertical},
      maxZoom:scope?11.5:6,pitch:scope?36:0,bearing:0,duration:animate?duration():0,linear:true});
  }
  function setScope(next){
    if(next!==city)resetTraffic();
    city=next;compare=[];citySelect.value=city;tool=0;tab=0;region=search=quality='';
    areaName='';band=2;chosen=[];notice='';pathsFound=[];zones=[];drawing='';area=[];
    position(city);reload(false);
  }
  const areaZoom=14.5;
  function breadcrumb(){
    crumb.replaceChildren();
    root.dataset.level='L'+level;
    node('b',crumb,'L'+level);
    button(crumb,'Toàn cảnh',()=>setScope(''));
    if(!city)return;
    const back=(zoom,pitch)=>{
      chosen=[];notice='';pathsFound=[];tab=0;
      if(!zoom){areaName='';position(city);}
      else map.easeTo({zoom,pitch,duration:duration()});
      paint();inspect();drawDrawer();
    };
    button(crumb,city,()=>back());
    if(level>=3)button(crumb,areaName||'Khu vực',()=>back(areaZoom,38));
    if(level===4||level===5&&band===4)button(crumb,'Đường phố',()=>back(16,56));
    if(level===5)node('span',crumb,kind==='drivers'?'Tài xế '+chosen.join(', '):'Tác vụ '+selected().map(r=>'#'+r.order_id).join(', '));
  }
  function visible(id){
    if(!enabled.has(id))return false;
    if(id in labelZoom)return !city||map.getZoom()>=labelZoom[id];
    if(!city)return ['place','park','water','boundary'].includes(id);
    if(id==='density')return level<4;
    if(['tasks','drivers','delivery','pickup','work'].includes(id))return band>=3;
    if(logistics[id])return level===5||band>=3;
    return true;
  }
  const thresholds=Object.values(labelZoom);
  let previousZoom=-1;
  function zoomState(){
    if(!ready)return;
    const z=map.getZoom();
    // Hysteresis around the detail floors of task symbols (12) and streets (15).
    const next=z>=15.2?4:band===4&&z>=14.7?4:z>=12.35?3:band>=3&&z>=12?3:2;
    const crossed=thresholds.some(min=>(previousZoom<min)!==(z<min));
    previousZoom=z;
    const changed=crossed||band!==next;
    band=next;
    if(!city)return;
    if(changed){
      syncLayers();drawDrawer();inspect();
    }
  }
  function setMetric(id){
    metric=id;renderNetwork();drawDrawer();inspect();
  }
  function toggleCity(name){
    if(compare.includes(name))compare=compare.filter(c=>c!==name);
    else if(compare.length<4)compare.push(name);
    else{message('Chỉ so sánh tối đa 4 thành phố. Hãy bỏ chọn một thành phố trước.');return;}
    status(phase);
    renderNetwork();drawDrawer();inspect();showInspector(true);
  }
  function renderNetwork(){
    markers.forEach(m=>m.remove());markers=[];
    if(city)return;
    const valid=network.filter(r=>r.tasks!=null);
    const sum=id=>valid.length?valid.reduce((n,r)=>n+r[id],0):null;
    totals([[valid.length||null,'Số thành phố'],[sum('tasks'),'Tác vụ'],[sum('groups_count'),'Nhóm tài xế']]);
    const peak=Math.max(0,...valid.map(r=>r[metric]||0));
    for(const r of network){
      const active=compare.includes(r.city);
      const pin=document.createElement('div');pin.className='sp-pin';
      const target=button(pin,'',e=>{e.stopPropagation();toggleCity(r.city);},'sp-city');
      target.setAttribute('aria-pressed',String(active));
      target.dataset.name=r.city;
      if(compare.length&&!active)pin.classList.add('muted');
      const height=columns&&peak?Math.round(76*(r[metric]||0)/peak):0;
      target.style.setProperty('--height',height+'px');
      if(height){
        const prism=node('span',target,null,'sp-prism');
        prism.style.opacity=columnAlpha;
        for(const face of ['front','side','cap'])node('i',prism,null,face);
      }
      const label=node('span',target,null,'sp-label');
      node('b',label,r.city);
      node('span',label,fmt(r[metric]));
      const text=r.city+' · '+fmt(r.tasks)+' tác vụ'+(metric==='tasks'?'':' · '+metrics[metric]+' '+fmt(r[metric]));
      target.setAttribute('aria-label',text);
      node('span',target,text,'sp-tooltip');
      const marker=new maplibregl.Marker({element:pin,anchor:'center'}).setLngLat(r.center).addTo(map);
      markers.push(marker);
    }
    placeLabels();
    legend.replaceChildren();legend.hidden=false;
    node('strong',legend,columns?metrics[metric]:'Thành phố');
    node('small',legend,columns&&peak?'Chiều cao tuyến tính · 0 – '+fmt(peak):'Vị trí địa lý');
  }
  function placeLabels(){
    if(city||!markers.length)return;
    const positions=markers.map(m=>map.project(m.getLngLat()));
    positions.forEach((p,i)=>{
      const pin=markers[i].getElement();
      const close=positions.filter((q,j)=>j!==i&&Math.abs(q.x-p.x)<106&&Math.abs(q.y-p.y)<100).sort((a,b)=>Math.abs(a.y-p.y)-Math.abs(b.y-p.y))[0];
      pin.dataset.align=close?(p.x<close.x?'left':'right'):p.x<60?'right':p.x>stage.clientWidth-80?'left':'center';
      pin.classList.toggle('below',!!close&&p.y>close.y);
    });
  }
  function networkDrawer(){
    node('h3',drawer,'Chỉ số hiển thị');
    const metricInput=select(drawer,'Chỉ số hiển thị',metrics,metric,setMetric);
    for(const name of ['Mật độ tác vụ','Số cảnh báo','Đơn có nguy cơ chậm','Rủi ro vận hành']){
      const option=new Option(name+' · chưa có dữ liệu','');option.disabled=true;metricInput.add(option);
    }
    node('h3',drawer,'Hiển thị toàn cảnh');
    for(const [id,title] of [['columns','Cột dữ liệu 3D'],['building','Công trình 3D'],['place','Tên địa điểm'],['boundary','Ranh giới']]){
      const line=node('div',drawer,null,'sp-layer'),label=node('label',line),box=node('input',label);
      box.type='checkbox';box.checked=id==='columns'?columns:enabled.has(id);
      node('span',label,title);
      box.onchange=()=>{
        if(id==='columns')columns=box.checked;
        else if(box.checked)enabled.add(id);else enabled.delete(id);
        syncLayers();renderNetwork();
      };
    }
    const field=node('label',drawer,'Độ rõ của cột','sp-alpha');
    const range=node('input',field);range.type='range';range.min=15;range.max=100;range.value=columnAlpha*100;
    range.oninput=()=>{columnAlpha=range.value/100;renderNetwork();};
    node('h3',drawer,'So sánh thành phố · '+compare.length+'/4');
    for(const r of network){
      const b=button(drawer,r.city,()=>toggleCity(r.city),'sp-row');
      VashaIcons.add(b,'city');
      b.setAttribute('aria-pressed',String(compare.includes(r.city)));
    }
    node('p',drawer,'Chọn tối đa 4 thành phố. Công trình, tuyến đường và tác vụ hiện khi khám phá sâu hơn.');
  }
  function inspectorTitle(title){
    const head=node('header',inspector);
    node('h2',head,title);
    button(head,'›',()=>showInspector(false)).setAttribute('aria-label','Thu gọn thông tin');
  }
  function networkInspector(){
    const picked=compare.map(name=>network.find(r=>r.city===name)).filter(Boolean);
    const valid=network.filter(r=>r.tasks!=null);
    inspectorTitle(picked.length>1?'So sánh thành phố':picked[0]?.city||'Tổng quan mạng lưới');
    if(phase==='partial')node('p',inspector,businessState[phase]);
    if(picked.length){
      for(const r of picked){
        if(picked.length>1)node('h3',inspector,r.city);
        if(r.tasks!=null){
          for(const [key,name] of Object.entries(metrics)){
            const row=node('div',inspector,null,'sp-stat');
            node('span',row,name);node('b',row,fmt(r[key]));
          }
          node('small',inspector,r.days+' ngày có tác vụ · '+fmt(100*r.pickup/r.tasks)+'% lấy hàng');
        }else node('p',inspector,'Chưa có số liệu.');
        button(inspector,'Khám phá thành phố',()=>setScope(r.city),'sp-action');
      }
      button(inspector,'Bỏ chọn',()=>{compare=[];status(phase);renderNetwork();drawDrawer();inspect();});
    }else if(valid.length){
      const ranked=valid.slice().sort((a,b)=>b[metric]-a[metric]);
      node('h3',inspector,'Xếp hạng · '+metrics[metric].toLowerCase());
      for(const r of ranked){
        const row=button(inspector,'',()=>toggleCity(r.city),'sp-rank');
        node('span',row,r.city);node('b',row,fmt(r[metric]));
        const bar=node('i',row);
        bar.style.width=100*(r[metric]||0)/(ranked[0][metric]||1)+'%';
      }
      node('h3',inspector,'Phân bố nghiệp vụ');
      const count=key=>valid.reduce((n,r)=>n+r[key],0);
      const share=count('pickup')/count('tasks');
      const split=node('div',inspector,null,'sp-split');
      node('i',split).style.width=share*100+'%';
      node('p',inspector,'Lấy hàng '+fmt(count('pickup'))+' · Giao hàng '+fmt(count('delivery')));
    }
    node('h3',inspector,'Nguồn dữ liệu');
    node('p',inspector,'LaDe · Silver · giờ nhận theo dữ liệu gốc'+(stamp?' · tải lúc '+stamp:''));
    node('p',inspector,'Nhóm tài xế tính riêng theo thành phố và nghiệp vụ. Chưa có nguồn cảnh báo và rủi ro.');
  }
  async function reload(fit=false){
    clearTimeout(delay);
    if(!ready)return;
    const token=++version;
    request?.abort();request=new AbortController();
    const current=()=>!signal.aborted&&token===version;
    const read=path=>api(path,request.signal);
    stamp='';all=[];network=catalog.slice();status('loading');
    filter();
    if(day&&end&&end<day){status('empty');message('Ngày kết thúc phải từ ngày bắt đầu.');inspect();return;}
    try{
      if(!catalog.length){
        const refs=await read('geography');
        if(!current())return;
        catalog=refs.filter(r=>Array.isArray(r.center)&&r.center.length===2&&r.center.every(Number.isFinite)&&Math.abs(r.center[0])<=180&&Math.abs(r.center[1])<=85);
        network=catalog.slice();options();position('',false);renderNetwork();drawDrawer();
      }
      if(!city||!day||!overviewReady){
        const summary=await read('overview?'+query());
        if(!current())return;
        const index=new Map(summary.cities.map(r=>[r.city,r]));
        const actual=catalog.filter(r=>index.has(r.city));
        if(actual.length)catalog=actual;
        if(!overviewReady && !city && actual.some(r=>r.city===params.get('city')))city=params.get('city');
        overviewReady=true;
        network=actual.map(ref=>{
          const r=index.get(ref.city);
          return {...ref,...r,mean:r.groups_count?r.tasks/r.groups_count:null};
        });
        cityBounds=new Map(network.map(r=>[r.city,r]));
        if(summary.day){day=startInput.value=summary.day;end=endInput.value=summary.end;}
        options();
        if(fit)position(city,false);
      }
      if(city&&day){
        const data=await read('tasks?'+query()+'&city='+encodeURIComponent(city));
        if(!current())return;
        all=data.map((r,i)=>({...r,p:[r.lng,r.lat],id:String(i),driver:r.courier_key,time:r.accept_dt.slice(11,16)}));
        status(!all.length?'empty':all[0].total>all.length?'partial':'success');
      }else{
        const count=network.filter(r=>r.tasks!=null).length;
        status(!count?'empty':count<network.length?'partial':'success');
      }
      stamp=new Date().toLocaleTimeString('vi-VN',{hour12:false});
    }catch{
      if(!current())return;
      status('error');
    }
    if(!current())return;
    filter();
    if(city&&phase==='success'&&all.length){
      const xs=all.map(r=>r.lng),ys=all.map(r=>r.lat);
      cityBounds.set(city,{tasks:all.length,west:Math.min(...xs),east:Math.max(...xs),south:Math.min(...ys),north:Math.max(...ys)});
    }
    if(city&&fit)position(city);
  }
  function options(){
    citySelect.replaceChildren(new Option('Tất cả thành phố',''));
    suggestions.replaceChildren();
    for(const ref of catalog){
      citySelect.add(new Option(ref.city,ref.city));
      suggestions.append(new Option(ref.city,ref.city));
    }
    citySelect.disabled=!catalog.length;citySelect.value=city;
  }
  function schedule(){
    clock.textContent='00:00 – '+String(hour).padStart(2,'0')+':00';
    clearTimeout(delay);version++;request?.abort();
    status('loading');all=[];network=catalog.slice();filter();
    delay=setTimeout(()=>reload(false),230);
  }
  function add(id,type,paint,extra={}){
    map.addSource(id,{type:'geojson',data:collection([])});
    map.addLayer({id,source:id,type,paint,...extra});
  }
  map.once('load',()=>{
    if(signal.aborted)return;
    add('traffic','line',{'line-color':trafficScale,'line-width':['interpolate',['linear'],['zoom'],8,2,16,6]},
      {layout:{visibility:'none','line-cap':'round','line-join':'round'}});
    map.moveLayer('traffic','address');
    add('density','fill-extrusion',{'fill-extrusion-color':['interpolate',['linear'],['get','ratio'],0,'#84dace',.45,'#0b7a77',.8,'#f6b43a',1,'#ed7133'],'fill-extrusion-height':['get','height']});
    add('hot','circle',{'circle-color':'#f59e0b','circle-radius':17,'circle-stroke-width':2,'circle-stroke-color':'#c45413'});
    opacity.hot=.24;
    for(const id of ['alternative','route'])add(id,'line',{'line-color':registry[id][1],'line-width':5,...(id==='alternative'?{'line-dasharray':[2,2]}:{})});
    for(const id of ['work','tasks','delivery','pickup','drivers','selection']){
      add(id,'circle',{'circle-color':registry[id]?.[1]||'#ef7612','circle-radius':id==='work'?['get','radius']:id==='selection'?9:id==='drivers'?7:5,'circle-stroke-color':'white','circle-stroke-width':1.5},{minzoom:id==='selection'?0:12});
    }
    add('sequence','symbol',{'text-color':'#0b3838','text-halo-color':'white','text-halo-width':2},{layout:{'text-field':['get','number'],'text-font':['Noto Sans Regular'],'text-offset':[0,-1],'text-size':14}});
    add('zone','line',{'line-color':'#0b3838','line-width':3,'line-dasharray':[3,2]});
    map.addSource('clusters',{type:'geojson',data:collection([]),cluster:true,clusterRadius:36,clusterMaxZoom:14});
    map.addLayer({id:'clusters',source:'clusters',type:'circle',paint:{
      'circle-color':'#0b7a77','circle-radius':['step',['coalesce',['get','point_count'],1],8,2,15,100,20],
      'circle-stroke-color':'#fff','circle-stroke-width':2}});
    map.addLayer({id:'cluster-count',source:'clusters',type:'symbol',filter:['has','point_count'],
      layout:{'text-field':['get','point_count_abbreviated'],'text-font':['Noto Sans Regular'],'text-size':12,'text-allow-overlap':true},
      paint:{'text-color':'#fff'}});
    map.on('zoom',zoomState);
    map.on('move',placeLabels);
    map.on('resize',()=>{if(!city&&catalog.length){position('',false);renderNetwork();}});
    ready=true;
    refreshTheme();
    for(const id of labelLayers)map.setLayoutProperty(id,'text-field',placeNames());
    reload(true);

  });
  // Change only the paint and labels. Keep the camera, sources and current selection.
  function refreshTheme(){
    if(!ready)return;
    for(const layer of style(extraBuildings).layers){
      for(const [key,value] of Object.entries(layer.paint)){
        if(key.endsWith('-color'))map.setPaintProperty(layer.id,key,value);
      }
    }
    for(const id of ['work','tasks','delivery','pickup','drivers']){
      map.setPaintProperty(id,'circle-color',layerColor(id));
      map.setPaintProperty(id,'circle-stroke-color',darkMode()?'#122527':'white');
    }
    map.setPaintProperty('route','line-color',layerColor('route'));
    map.setPaintProperty('zone','line-color',darkMode()?night.zone:'#0b3838');
    map.setPaintProperty('sequence','text-color',layerColor('sequence'));
    map.setPaintProperty('sequence','text-halo-color',darkMode()?'#102321':'white');
    if(groups&&city){syncLayers();if(tool===0)drawDrawer();}
  }
  window.addEventListener('vasha-display-theme',refreshTheme,{signal});
  window.addEventListener('vasha-language',()=>{
    if(!ready)return;
    popup?.remove();
    for(const id of labelLayers)map.setLayoutProperty(id,'text-field',placeNames());
    if(!groups)return;
    if(city)cityTotals();else renderNetwork();
    drawDrawer();inspect();
  },{signal});
  // Traffic is a separate measured snapshot, never inferred from logistics tasks.
  const trafficScale=['interpolate',['linear'],['get','vehicles_per_km'],0,'#22bf9d',20,'#f4c84c',50,'#ff8641',100,'#db3451'];
  let snapshot=null, trafficOn=false, trafficError=false, popup;
  function resetTraffic(){
    popup?.remove();
    snapshot=null;trafficOn=false;trafficError=false;
    map.getSource('traffic')?.setData(collection([]));
  }
  function trafficLegend(){
    map.setLayoutProperty('traffic','visibility',trafficOn?'visible':'none');
    if(!trafficOn)return;
    legend.hidden=false;
    const info=node('div',legend,null,'sp-traffic-key');
    node('strong',info,'Mật độ giao thông · xe/km');
    const scale=node('div',info,null,'sp-traffic-scale');
    for(const value of [0,20,50,100]){
      const tick=node('span',scale,value===100?'100+':value);
      tick.style.left=value+'%';
    }
    node('small',info,snapshot.source+' · '+snapshot.time).dataset.noTranslation='';
  }
  function trafficPanel(){
    node('h3',drawer,'Mật độ giao thông');
    if(snapshot){
      const line=node('label',drawer,null,'sp-traffic-toggle');
      const box=node('input',line);box.type='checkbox';box.checked=trafficOn;
      box.onchange=()=>{popup?.remove();trafficOn=box.checked;syncLayers();};
      node('span',line,'Hiện mật độ xe theo đoạn đường');
      node('p',drawer,snapshot.source+' · '+snapshot.time).dataset.noTranslation='';
      node('small',drawer,'Thời điểm của tệp độc lập với bộ lọc tác vụ.');
      button(drawer,'Gỡ dữ liệu giao thông',()=>{resetTraffic();syncLayers();drawDrawer();});
    }else{
      node('small',drawer,'Chưa có số liệu xe/km. Chọn tệp GeoJSON của thành phố này.');
      const file=node('input',drawer);file.type='file';file.accept='.geojson,.json';file.hidden=true;
      button(drawer,'Chọn tệp giao thông',()=>file.click());
      file.onchange=async()=>{
        const selected=file.files[0];
        if(!selected)return;
        const scope=city;
        try{
          if(selected.size>5*1024*1024)throw Error();
          const data=JSON.parse(await selected.text());
          if(scope!==city||signal.aborted)return;
          const {features,source,observed_at:time}=data;
          if(data.type!=='FeatureCollection'||data.city!==city||!Array.isArray(features)||!features.length||
             typeof source!=='string'||!source.trim()||source.length>100||typeof time!=='string'||
             !/^\d{4}-\d{2}-\d{2}T.*(Z|[+-]\d\d:\d\d)$/.test(time)||!Number.isFinite(Date.parse(time)))throw Error();
          const bounds=new maplibregl.LngLatBounds();
          const lines=features.map(f=>{
            const line=f.geometry.coordinates,n=f.properties.vehicles_per_km;
            if(f.type!=='Feature'||f.geometry.type!=='LineString'||!Array.isArray(line)||line.length<2||!Number.isFinite(n)||n<0)throw Error();
            for(const point of line){
              if(!Array.isArray(point)||point.length!==2||!point.every(Number.isFinite)||Math.abs(point[0])>180||Math.abs(point[1])>85)throw Error();
              bounds.extend(point);
            }
            return feature('LineString',line,{vehicles_per_km:n});
          });
          map.getSource('traffic').setData(collection(lines));
          snapshot={source,time};trafficOn=true;trafficError=false;
          map.fitBounds(bounds,{padding:48,maxZoom:16,duration:duration()});
        }catch{
          if(scope!==city||signal.aborted)return;
          trafficError=true;
        }
        syncLayers();drawDrawer();
      };
      if(trafficError)node('p',drawer,'Kiểm tra thành phố, nguồn, thời điểm và số xe/km trong tệp GeoJSON (tối đa 5 MB).').setAttribute('role','alert');
    }
  }
  function syncLayers(){
    if(!ready)return;
    level=!city?1:chosen.length?5:band;
    breadcrumb();
    for(const [i,b] of buttons.entries())b.hidden=!city&&![0,4,5].includes(i);
    camera.querySelector('.sp-home').hidden=!city;
    const cluster=city&&level<=3&&visible('density');
    for(const id of ['clusters','cluster-count'])map.setLayoutProperty(id,'visibility',cluster?'visible':'none');
    legend.replaceChildren();
    for(const l of map.getStyle().layers){
      const id=l.id.split('-')[0];
      if(!registry[id])continue;
      map.setLayoutProperty(l.id,'visibility',visible(id)?'visible':'none');
      const prop=l.type==='symbol'?'text':l.type;
      const dim=chosen.length&&['drivers','tasks','pickup','delivery','work'].includes(id);
      map.setPaintProperty(l.id,prop+'-opacity',(opacity[id]??1)*(dim ? .3 : 1));
      if(prop==='circle')map.setPaintProperty(l.id,'circle-stroke-opacity',opacity[id]??1);
    }
    if(!city){renderNetwork();return;}
    trafficLegend();
    if(!rows.length){legend.hidden=!trafficOn;return;}
    if(cluster)node('strong',legend,'Cụm · số tác vụ');
    for(const id of enabled){
      if(!visible(id))continue;
      if(baseLayers[id]||(id==='sequence'&&!chosen.length)||(['route','alternative'].includes(id)&&!pathsFound[id==='route'?0:1]))continue;
      const item=node('span',legend,id==='density'?'Tác vụ / ô · 1 – '+(groups?.[0]?.n||0):registry[id][0]);
      item.style.setProperty('--dot',id==='density'?'linear-gradient(90deg,#84dace,#0b7a77,#f6b43a,#ed7133)':layerColor(id));
    }
    if(chosen.length)node('span',legend,'Đang chọn').style.setProperty('--dot','#ef7612');
    legend.hidden=!legend.childElementCount;
  }
  function cityTotals(){
    const loaded=phase==='success'||phase==='partial';
    totals([[loaded?rows.length:null,'Tác vụ'],[loaded?drivers.size:null,'Nhóm tài xế'],[loaded?groups.length:null,'Ô có dữ liệu']]);
  }
  function filter(){
    if(!ready)return;
    rows=all.filter(r=>(mode==='all'||r.task_type===mode)&&Number(r.time.slice(0,2))<hour);
    ({drivers,groups}=groupTasks(rows,catalog.find(ref=>ref.city===city)?.center));
    chosen=[];zones=[];pathsFound=[];area=[];drawing='';notice='';page=0;region=quality=search='';
    clock.textContent='00:00 – '+String(hour).padStart(2,'0')+':00';
    const params=query();params.set('view','map');
    if(city)params.set('city',city);
    if(location.search!=='?'+params)history.replaceState(history.state,'','?'+params);
    if(city)cityTotals();
    if(city&&phase==='partial')message('Hiển thị '+fmt(all.length)+' / '+fmt(all[0].total)+' tác vụ. Thu hẹp khoảng ngày để xem đủ.');
    if(city)renderNetwork();
    paint();drawDrawer();inspect();
  }
  function selected(){
    return kind==='drivers'?chosen.flatMap(id=>drivers.get(id)||[]):chosen.map(id=>all[+id]).filter(Boolean);
  }
  function paint(){
    if(!ready||!groups)return;
    const set=(id,list)=>map.getSource(id).setData(collection(list));
    const point=r=>feature('Point',r.p,{id:r.id,driver:r.driver});
    set('clusters',rows.map(point));
    set('density',groups.map(g=>feature('Polygon',[g.ring],{key:g.key,ratio:g.n/groups[0].n,height:12+190*g.n/groups[0].n})));
    set('hot',groups.slice(0,10).map(g=>feature('Point',g.p,{key:g.key})));
    const last=[...drivers.values()].map(list=>list[list.length-1]);
    set('drivers',last.map(point));
    set('work',last.map(r=>feature('Point',r.p,{driver:r.driver,radius:4+Math.sqrt(drivers.get(r.driver).length)*2})));
    for(const id of ['tasks','pickup','delivery'])set(id,rows.filter(r=>id==='tasks'||r.task_type===id).map(point));
    const highlighted=selected();
    set('selection',highlighted.map(point));
    set('sequence',highlighted.map((r,i)=>feature('Point',r.p,{number:String(kind==='drivers'?drivers.get(r.driver).indexOf(r)+1:i+1)})));
    for(const [i,id] of ['route','alternative'].entries())set(id,pathsFound[i]?[feature('LineString',pathsFound[i].points)]:[]);
    set('zone',[...zones.map(z=>feature('LineString',z.ring)),...(area.length?[feature('LineString',[area[0],area[0]])]:[])]);
    syncLayers();

  }
  function choose(type,id,focus=true){
    areaName='';
    if(kind!==type){chosen=[];kind=type;}
    if(chosen.includes(id))chosen=chosen.filter(v=>v!==id);
    else if(chosen.length>=4){message('Chỉ so sánh tối đa 4 đối tượng.');return;}
    else chosen.push(id);
    pathsFound=[];notice='';message('');tab=0;
    const pts=selected();
    if(focus&&pts.length){
      const bounds=new maplibregl.LngLatBounds();
      pts.forEach(r=>bounds.extend(r.p));
      map.fitBounds(bounds,{padding:Math.min(64,stage.clientWidth/5),maxZoom:16,pitch:45,duration:duration()});
    }
    paint();drawDrawer();inspect();showInspector(true);
  }
  function identify(e){
    const hits=map.queryRenderedFeatures(e.point,{layers:[...labelLayers,'address','traffic']});
    const hit=hits.find(f=>f.layer.id==='traffic')||hits[0];
    if(!hit)return;
    const props=hit.properties;
    const name=hit.layer.id==='traffic'?fmt(props.vehicles_per_km)+' '+(english()?'vehicles/km':'xe/km'):hit.layer.id==='address'?props.housenumber:nameKeys().map(key=>props[key]).find(Boolean);
    const point=hit.geometry.type==='Point'?hit.geometry.coordinates:e.lngLat.toArray();
    const content=document.createElement('div');
    content.className='sp-location';
    node('strong',content,name).dataset.noTranslation='';
    if(props.name&&props.name!==name)node('div',content,props.name).dataset.noTranslation='';
    const category=hit.layer.id==='traffic'?'Mật độ giao thông':
      hit.layer.id==='civic'||hit.layer.id==='poi'?'Tên địa điểm':baseLayers[hit.layer.id][0];
    node('span',content,category);
    node('div',content,point[1].toFixed(5)+', '+point[0].toFixed(5));
    popup?.remove();
    popup=new maplibregl.Popup({offset:10,closeButton:false,maxWidth:'240px'}).setLngLat(point).setDOMContent(content).addTo(map);
  }
  map.on('click',e=>{
    if(!groups||!city)return identify(e);
    const p=e.lngLat.toArray();
    if(drawing){
      if(!area.length){area=[p];message('Chọn điểm thứ hai trên bản đồ.');return;}
      const a=area[0],ring=[a,[p[0],a[1]],p,[a[0],p[1]],a];
      if(drawing==='measure')message('Khoảng cách xấp xỉ '+distance(a,p).toFixed(0)+' m');
      else{
        const size=distance(a,ring[1])*distance(a,ring[3])/1e6;
        if(size<.00001){message('Chọn vùng lớn hơn.');return;}
        const items=rows.filter(r=>(r.lng-a[0])*(r.lng-p[0])<=0&&(r.lat-a[1])*(r.lat-p[1])<=0);
        zones=[...zones.slice(-1),{ring,items,size}];message('');
      }
      drawing='';area=[];drawer.hidden=false;paint();drawDrawer();return;
    }
    if(trafficOn&&map.queryRenderedFeatures(e.point,{layers:['traffic']}).length)return identify(e);
    const cluster=map.queryRenderedFeatures(e.point,{layers:['clusters']})[0];
    if(cluster){
      map.easeTo({center:cluster.geometry.coordinates,zoom:band===2?areaZoom:15.8,pitch:band===2?40:55,duration:duration()});
      areaName='Cụm tác vụ';return;
    }
    const hit=map.queryRenderedFeatures(e.point,{layers:['drivers','tasks','pickup','delivery','work','hot','density','selection']})[0];
    if(!hit)return identify(e);
    const {driver,id,key}=hit.properties;
    if(key)return locate(groups.find(g=>g.key===key));
    if(['work','drivers'].includes(hit.layer.id))choose('drivers',driver);
    else choose('tasks',id,false);
  });
  function locate(g){
    if(!g)return;
    areaName='Ô lục giác';map.easeTo({center:g.p,zoom:areaZoom,pitch:40,duration:duration()});
    tab=1;notice=g;inspect();showInspector(true);
  }
  function viewpoint(){
    const key='vasha-view-v4:'+accountId+':'+city;
    node('h3',drawer,'Góc nhìn cá nhân');
    const feedback=node('p',drawer);
    const restore=button(drawer,'Mở góc đã lưu',()=>{
      try{
        const {center,zoom,pitch,bearing}=JSON.parse(localStorage.getItem(key));
        if(!Array.isArray(center)||center.length!==2||![...center,zoom,pitch,bearing].every(Number.isFinite)
          ||Math.abs(center[1])>85||zoom<0||zoom>map.getMaxZoom()||pitch<0||pitch>75)throw Error();
        map.easeTo({center,zoom,pitch,bearing,duration:duration()});
        view.value='free';feedback.textContent='Đã mở góc nhìn.';
      }catch{feedback.textContent='Không đọc được góc nhìn đã lưu.';}
    });
    try{restore.hidden=!localStorage.getItem(key);}catch{restore.hidden=true;}
    button(drawer,'Lưu góc nhìn',()=>{
      try{
        localStorage.setItem(key,JSON.stringify({center:map.getCenter().toArray(),zoom:map.getZoom(),pitch:map.getPitch(),bearing:map.getBearing()}));
        restore.hidden=false;feedback.textContent='Đã lưu trên trình duyệt này.';
      }catch{feedback.textContent='Không thể lưu góc nhìn.';}
    });
  }
  function drawDrawer(){
    drawer.replaceChildren();
    buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(tool===i&&!drawer.hidden)));
    const head=node('header',drawer);
    node('h2',head,tools[tool]);
    button(head,'‹',()=>{drawer.hidden=true;drawDrawer();}).setAttribute('aria-label','Thu gọn');
    if(!ready||!groups)return;
    if(!city&&tool===0)return networkDrawer();
    if(city&&[1,2,3].includes(tool)&&!rows.length)return node('p',drawer,businessState[phase]);
    if(tool===0){
      trafficPanel();
      const presets={ops:'Vận hành',hot:'Điểm nóng',env:'Môi trường',risk:'Rủi ro',custom:'Tùy chỉnh'};
      const presetSelect=select(drawer,'Cấu hình lớp',presets,preset,v=>{
        preset=v;
        if(v!=='custom'){
          enabled.clear();
          for(const id of [...Object.keys(baseLayers),...({ops:['tasks','drivers','density'],hot:['density','hot'],env:[],risk:[]})[v]])enabled.add(id);
        }
        paint();drawDrawer();
      });
      if(['env','risk'].includes(preset))node('p',drawer,'Chưa có nguồn khả dụng cho nhóm này.');
      const count=node('small',drawer,enabled.size+' lớp đang bật');
      node('small',drawer,'Chọn một nhãn để xem tên và tọa độ.');
      for(const [name,items] of [['Bản đồ nền',baseLayers],['Logistics',logistics],['Phân tích',insights]]){
        node('h3',drawer,name);
        for(const [id,[title,color]] of Object.entries(items)){
          const line=node('div',drawer,null,'sp-layer');
          const label=node('label',line);
          const box=node('input',label);box.type='checkbox';box.checked=enabled.has(id);
          node('i',label).style.background=layerColor(id)||color;node('span',label,title+(box.checked&&!visible(id)?' · ẩn ở mức thu phóng này':''));
          const range=node('input',line);
          range.type='range';range.min=10;range.max=100;range.value=(opacity[id]??1)*100;range.disabled=!box.checked;
          range.setAttribute('aria-label','Độ rõ · '+title);
          line.title=id==='building'&&extraBuildings?'OpenStreetMap · Overture Maps':baseLayers[id]?'OpenFreeMap · OSM · chưa rõ ngày cập nhật':(id==='route'||id==='alternative'?'OSM · tính theo khung nhìn':'Silver · LaDe · tải lúc '+stamp);
          box.onchange=()=>{
            if(box.checked)enabled.add(id);else enabled.delete(id);
            range.disabled=!box.checked;count.textContent=enabled.size+' lớp đang bật';
            preset=presetSelect.value='custom';paint();drawDrawer();
          };
          range.oninput=()=>{opacity[id]=+range.value/100;syncLayers();};
        }
      }
      node('h3',drawer,'Chưa có nguồn');
      node('p',drawer,unavailable.join(' · '));
      node('p',drawer,'Chiều cao công trình có thể là ước lượng. Tài xế hiển thị tại tác vụ cuối trong bộ lọc. Chọn đối tượng để xem trình tự.');
    }else if(tool===1||tool===2)directory();
    else if(tool===3){
      for(const [key,label] of [['box','Khoanh vùng'],['measure','Đo khoảng cách']])button(drawer,drawing===key?'Hủy':label,()=>{
        area=[];drawing=drawing===key?'':key;message(drawing?'Chọn hai góc hoặc hai điểm trên bản đồ.':'');drawDrawer();
      },'sp-action');
      for(const [i,z] of zones.entries()){
        node('h3',drawer,'Vùng '+(i+1)+' · '+z.size.toFixed(3)+' km²');
        node('p',drawer,z.items.length+' tác vụ · '+new Set(z.items.map(r=>r.driver).filter(Boolean)).size+' nhóm tài xế · '+Math.round(z.items.length/z.size)+' tác vụ/km²');
      }
      if(zones.length)button(drawer,'Xóa vùng',()=>{zones=[];paint();drawDrawer();});
      node('h3',drawer,'10 ô nhiều tác vụ nhất');
      groups.slice(0,10).forEach(g=>button(drawer,g.p.map(n=>n.toFixed(3)).join(' · ')+'  /  '+g.n,()=>locate(g),'sp-row'));
    }else if(tool===4)alerts(drawer);
    else{
      node('p',drawer,'Kéo để di chuyển. Cuộn để thu phóng. Giữ chuột phải và kéo để xoay hoặc nghiêng.');
      button(drawer,'Xoay trái',()=>map.rotateTo(map.getBearing()-30));
      button(drawer,'Xoay phải',()=>map.rotateTo(map.getBearing()+30));
      button(drawer,'Vừa khung',()=>{
        if(!city)return position('');
        const bounds=new maplibregl.LngLatBounds();rows.forEach(r=>bounds.extend(r.p));
        if(rows.length)map.fitBounds(bounds,{padding:35,maxZoom:16});
        else message('Không có dữ liệu trong phạm vi này.');
      });
      viewpoint();
      node('p',drawer,'OpenFreeMap · OpenStreetMap. Công trình hiện từ mức thu phóng 13, tác vụ từ mức 12. Chiều cao có thể là ước lượng.');
      if(extraBuildings)node('p',drawer,'Overture Maps bổ sung công trình từ mức 14. Khi thiếu chiều cao, bản đồ dùng 3 m mỗi tầng hoặc 8 m nếu chưa rõ số tầng.');
    }
  }
  function taskName(type){return ({delivery:'Giao hàng',pickup:'Lấy hàng'})[type]||type;}
  function directory(){
    const isDriver=tool===1;
    if(!isDriver)node('p',drawer,'LaDe chỉ xác định tác vụ. Chưa có khóa ghép lấy và giao.');
    const input=node('input',drawer);input.type='search';input.placeholder=isDriver?'Tìm mã tài xế':'Mã tác vụ hoặc tài xế';input.value=search;
    input.setAttribute('aria-label',input.placeholder);
    select(drawer,'Khu vực',{'':'Mọi khu vực',...Object.fromEntries(rows.map(r=>[r.region_id,'Khu vực '+r.region_id]))},region,v=>{region=v;page=0;list();});
    select(drawer,'Thời lượng',{'':'Mọi thời lượng',yes:'Thời lượng hợp lệ',no:'Thiếu hoặc không hợp lệ'},quality,v=>{quality=v;page=0;list();});
    const result=node('div',drawer);
    input.oninput=()=>{search=input.value;page=0;list();};
    function list(){
      result.replaceChildren();
      const filtered=rows.filter(r=>(!region||String(r.region_id)===region)&&(!quality||!!r.is_valid_duration===(quality==='yes'))&&
        (isDriver?r.driver:r.order_id+' '+r.driver)?.toLowerCase().includes(search.toLowerCase()));
      const items=isDriver?[...new Set(filtered.map(r=>r.driver).filter(Boolean))]:filtered;
      node('small',result,items.length+' kết quả · chọn tối đa 4');
      for(const item of items.slice(page*20,page*20+20)){
        const id=isDriver?item:item.id,type=isDriver?'drivers':'tasks';
        const b=button(result,isDriver?item+' · '+drivers.get(item).length:'#'+item.order_id+' · '+taskName(item.task_type)+' · '+item.time,()=>choose(type,id),'sp-row');
        b.setAttribute('aria-pressed',String(type===kind&&chosen.includes(id)));
      }
      if(page)button(result,'Trước',()=>{page--;list();drawer.scrollTop=0;});
      if(items.length>(page+1)*20)button(result,'Tiếp',()=>{page++;list();drawer.scrollTop=0;});
    }
    list();
  }
  function alerts(parent){
    node('h3',parent,'Chưa kết nối nguồn cảnh báo');
    node('p',parent,'Chưa có kết quả AI, VLRI, thời tiết hoặc giao thông theo thời điểm tác vụ. Điểm nóng chỉ phản ánh mật độ logistics.');
  }
  function inspect(){
    inspector.replaceChildren();
    if(!city)return networkInspector();
    if(!['success','partial'].includes(phase)){
      inspectorTitle(city);
      node('p',inspector,businessState[phase]);
      button(inspector,'Toàn cảnh',()=>setScope(''));
      return;
    }
    const tabs=node('header',inspector);
    ['Thông tin','Phân tích','Cảnh báo'].forEach((title,i)=>button(tabs,title,()=>{tab=i;inspect();}).setAttribute('aria-pressed',String(i===tab)));
    button(tabs,'›',()=>showInspector(false)).setAttribute('aria-label','Thu gọn thông tin');
    if(phase==='partial')node('p',inspector,'Mẫu '+fmt(rows.length)+' / '+fmt(all[0].total)+' tác vụ theo giờ nhận.');
    if(tab===2)return alerts(inspector);
    if(tab===1){
      if(level===3)button(inspector,'Xem đường phố',()=>map.easeTo({zoom:16,pitch:55,duration:duration()}),'sp-action');
      node('h2',inspector,'Mật độ tác vụ');
      node('p',inspector,'Ô lục giác bán kính 95 m. Chiều cao và màu theo tổng tác vụ trong bộ lọc.');
      if(notice){
        node('h3',inspector,notice.n+' tác vụ · '+new Set(notice.items.map(r=>r.driver).filter(Boolean)).size+' nhóm tài xế');
        notice.items.slice(0,20).forEach(r=>button(inspector,'#'+r.order_id+' · '+r.time,()=>choose('tasks',r.id),'sp-row'));
      }else groups.slice(0,5).forEach((g,i)=>button(inspector,(i+1)+'. '+g.n+' tác vụ · '+g.p.map(n=>n.toFixed(3)).join(', '),()=>locate(g),'sp-row'));
      return;
    }
    if(!chosen.length){
      node('h2',inspector,city);
      if(level===2&&groups.length)button(inspector,'Khám phá cụm nhiều tác vụ nhất',()=>locate(groups[0]),'sp-action');
      if(level===3)button(inspector,'Xem đường phố',()=>map.easeTo({zoom:16,pitch:55,duration:duration()}),'sp-action');
      node('p',inspector,(day===end?day:day+' – '+end)+' · LaDe · '+(stamp?'Tải lúc '+stamp:'Đang tải'));
      const max=groups[0]?.n;
      const chart=node('div',inspector,null,'sp-chart');
      const counts=Array.from({length:24},(_,h)=>rows.filter(r=>+r.time.slice(0,2)===h).length);
      counts.forEach((v,h)=>{
        const bar=button(chart,'',()=>{slider.value=h+1;slider.oninput();});
        bar.style.height=Math.max(3,100*v/Math.max(1,...counts))+'%';bar.title=h+'h · '+v+' tác vụ';bar.setAttribute('aria-label',bar.title);
      });
      const ticks=node('small',inspector,null,'sp-ticks');
      for(const label of ['00:00','12:00','24:00'])node('span',ticks,label);
      node('h3',inspector,'Tác vụ theo giờ nhận');
      for(const [type,name] of [['delivery','Giao hàng'],['pickup','Lấy hàng']]){
        const line=node('div',inspector,null,'sp-stat');
        node('span',line,name);node('b',line,rows.filter(r=>r.task_type===type).length);
      }
      if(groups.length)button(inspector,'Ô cao nhất · '+max+' tác vụ',()=>locate(groups[0]),'sp-row');
      node('p',inspector,'Chọn điểm trên bản đồ hoặc tìm mã để so sánh. Mỗi nhóm tài xế được xác định theo thành phố và nghiệp vụ.');
    }else{
      node('h2',inspector,(kind==='drivers'?'Tài xế':'Tác vụ')+' · '+chosen.length+'/4');
      button(inspector,'Bỏ chọn',()=>{chosen=[];pathsFound=[];paint();inspect();drawDrawer();});
      if(kind==='tasks'&&chosen.length===2){
        const result=node('div',inspector);
        button(result,'Tính tuyến tham khảo',()=>{
          if(map.getZoom()<13||!map.isSourceLoaded('osm')){message('Phóng đến mức 13 và đợi đường phố tải xong.');return;}
          pathsFound=routes(map,...selected().map(r=>r.p));
          if(!pathsFound.length){message('Không tìm được đường trong dữ liệu đã tải.');paint();return;}
          const bounds=new maplibregl.LngLatBounds();
          pathsFound.forEach(path=>path.points.forEach(p=>bounds.extend(p)));
          selected().forEach(r=>bounds.extend(r.p));
          map.fitBounds(bounds,{padding:Math.min(64,stage.clientWidth/5),pitch:30,maxZoom:16,duration:duration()});
          message('');enabled.add('route');enabled.add('alternative');enabled.add('sequence');preset='custom';paint();drawDrawer();inspect();
        },'sp-action');
        pathsFound.forEach((r,i)=>node('p',result,(i?'Thay thế':'Đề xuất')+' · '+Math.round(r.meters)+' m'+(i?' · Δ '+Math.round(r.meters-pathsFound[0].meters)+' m':'')));
        node('p',result,'A* · đường hai chiều trong các ô OSM đã tải. Ghép đỉnh trong 250 m. Chưa xét cấm rẽ, một chiều, thời gian hay rủi ro. Chỉ dùng để phân tích.');
      }
      for(const id of chosen){
        if(kind==='drivers'){
          const items=drivers.get(id);
          node('h3',inspector,id+' · '+items.length+' tác vụ');
          const details=node('details',inspector);
          node('summary',details,'Theo giờ nhận · '+items[0].time+' – '+items[items.length-1].time);
          items.forEach((r,i)=>button(details,(i+1)+'. #'+r.order_id+' · '+r.time,()=>choose('tasks',r.id),'sp-row'));
        }else{
          const r=all[+id];node('h3',inspector,'#'+r.order_id+' · '+taskName(r.task_type));
          node('p',inspector,'Nhận · '+r.accept_dt);
          node('p',inspector,'Kết thúc · '+(r.finish_dt||'—'));
          if(r.driver)button(inspector,r.driver,()=>choose('drivers',r.driver),'sp-row');
        }
      }
      node('p',inspector,'Sự kiện lịch sử · Chưa có ETA và rủi ro dự đoán.');
    }
    node('h3',inspector,'Nguồn dữ liệu');
    node('p',inspector,'LaDe → Bronze → silver.unified_tasks · WGS84 theo DE · năm tham chiếu 2021. Giờ gốc không kèm múi giờ. Tọa độ tác vụ không phải GPS trực tiếp.');
  }
}
