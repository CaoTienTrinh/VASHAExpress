const feature=(type,coordinates,properties={})=>({type:'Feature',geometry:{type,coordinates},properties});
const collection=features=>({type:'FeatureCollection',features});
function distance(a,b){
  return Math.hypot((a[0]-b[0])*Math.cos((a[1]+b[1])*Math.PI/360),a[1]-b[1])*111195;
}
// Exploratory undirected graph. Only shared OSM tile vertices form junctions.
function routes(map,a,b){
  const graph=new Map();
  function vertex(p){
    const key=p.map(n=>n.toFixed(6)).join(',');
    if(!graph.has(key))graph.set(key,{p,edges:new Map()});
    return graph.get(key);
  }
  for(const f of map.querySourceFeatures('osm',{sourceLayer:'transportation'})){
    if(!['primary','secondary','tertiary','minor','service','living_street','residential','unclassified'].includes(f.properties.class))continue;
    const g=f.geometry;
    for(const line of g.type==='LineString'?[g.coordinates]:g.type==='MultiLineString'?g.coordinates:[]){
      let prev;
      for(const p of line){
        const v=vertex(p);
        if(prev&&prev!==v){
          const length=distance(prev.p,p);
          prev.edges.set(v,length);v.edges.set(prev,length);
        }
        prev=v;
      }
    }
  }
  function nearest(point){
    let min=250,result;
    for(const v of graph.values()){
      const d=distance(point,v.p);
      if(d<min){min=d;result=v;}
    }
    return result;
  }
  const start=nearest(a),end=nearest(b);
  if(!start||!end||start===end)return [];
  function search(penalty){
    const cost=new Map([[start,0]]),from=new Map(),open=new Map([[start,0]]);
    while(open.size){
      let v,min=Infinity;
      for(const [key,score] of open)if(score<min){v=key;min=score;}
      if(v===end){
        const points=[];let meters=0;
        while(v){
          points.unshift(v.p);
          const parent=from.get(v);
          if(parent)meters+=v.edges.get(parent);
          v=parent;
        }
        return {points,meters,from};
      }
      open.delete(v);
      for(const [w,d] of v.edges){
        const next=cost.get(v)+d*(penalty?.get(w)===v?4:1);
        if(next>=(cost.get(w)??Infinity))continue;
        cost.set(w,next);from.set(w,v);
        open.set(w,next+distance(w.p,end.p));
      }
    }
  }
  const first=search();
  if(!first)return [];
  const primary=new Map();
  for(let v=end;v!==start;v=first.from.get(v))primary.set(v,first.from.get(v));
  const second=search(primary);
  return second&&JSON.stringify(first.points)!==JSON.stringify(second.points)?[first,second]:[first];
}

export function groupTasks(rows,center) {
  const drivers=new Map(),bins=new Map();
  if(!rows.length)return {drivers,groups:[]};
  const [x,y]=center,k=111195*Math.cos(y*Math.PI/180);
    for(const r of rows){
      if(r.driver){
        if(!drivers.has(r.driver))drivers.set(r.driver,[]);
        drivers.get(r.driver).push(r);
      }
      // Axial hex grid on a local tangent plane, radius 95 metres.
      const u=(r.lng-x)*k/95,v=(r.lat-y)*111195/95;
      const q=2*u/3,s=v/Math.sqrt(3)-u/3,t=-q-s;
      let a=Math.round(q),b=Math.round(s),c=Math.round(t);
      const da=Math.abs(a-q),db=Math.abs(b-s),dc=Math.abs(c-t);
      if(da>db&&da>dc)a=-b-c;else if(db>dc)b=-a-c;
      const key=a+','+b;
      if(!bins.has(key)){
        const p=[x+95*1.5*a/k,y+95*Math.sqrt(3)*(b+a/2)/111195];
        const ring=Array.from({length:6},(_,j)=>[p[0]+87*Math.cos(j*Math.PI/3)/k,p[1]+87*Math.sin(j*Math.PI/3)/111195]);
        bins.set(key,{key,p,ring:[...ring,ring[0]],n:0,items:[]});
      }
      const bin=bins.get(key);bin.n++;bin.items.push(r);
    }

  return {drivers,groups:[...bins.values()].sort((a,b)=>b.n-a.n)};
}
export {feature, collection,distance,routes};
