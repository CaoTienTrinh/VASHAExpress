const baseLayers={building:['Công trình 3D','#b8c5c4'],road:['Đường phố','#d1a677'],
  streetname:['Tên đường','#584728'],civic:['Cơ quan và dịch vụ công','#5b438d'],
  poi:['Tiện ích và điểm tham quan','#71432b'],address:['Số nhà','#536561'],
  rail:['Đường sắt','#928b97'],watername:['Tên sông hồ','#196088'],place:['Tên địa điểm','#455e61'],park:['Công viên','#9dd3a9'],water:['Mặt nước','#83cce6'],boundary:['Địa giới','#96768e']};
const labelLayers=['place','streetname','poi','civic','watername'];
const labelZoom={building:13,streetname:11,civic:13,poi:15,address:17,rail:11,watername:10,road:7};
const logistics={drivers:['Tài xế','#274b93'],tasks:['Tác vụ','#0b7a77'],pickup:['Điểm lấy hàng','#d57507'],delivery:['Điểm giao hàng','#12a6ae'],sequence:['Trình tự tác vụ','#0b3838'],route:['Tuyến đề xuất','#0b7a77'],alternative:['Tuyến thay thế','#ffc940']};
const insights={density:['Mật độ tác vụ','#0b998c'],hot:['Điểm nóng','#e87916'],work:['Khối lượng công việc','#526db8']};
const registry={...baseLayers,...logistics,...insights};
const unavailable=['Thời tiết','Lượng mưa','Nhiệt độ','Gió','Nguy cơ chậm giao','Rủi ro tổng hợp','Khu vực ảnh hưởng'];
const tools=['Lớp dữ liệu','Tài xế','Đơn hàng','Phân tích không gian','Cảnh báo','Cài đặt bản đồ'];
const paths=['M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5','M5 21v-3a7 5 0 0 1 14 0v3 M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0','M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7 5l10 5','M3 3h6v6H3z M15 15h6v6h-6z M9 6h9v9 M6 9v9h9','M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 21h4','M3 6h6m4 0h8M3 18h10m4 0h4 M9 4h4v4H9z M13 16h4v4h-4z'];
const darkMode=()=>document.documentElement.dataset.theme==='dark';
const english=()=>document.documentElement.lang==='en';
const nameKeys=()=>[...(english()?[]:['name:vi']),'name:en','name:latin','name_int','name'];
const placeNames=()=>['coalesce',...nameKeys().map(key=>['get',key])];
const mapLocale={
  'Map.Title':'Bản đồ','Marker.Title':'Điểm đánh dấu',
  'NavigationControl.ZoomIn':'Phóng to','NavigationControl.ZoomOut':'Thu nhỏ',
  'NavigationControl.ResetBearing':'Đặt lại hướng Bắc',
  'FullscreenControl.Enter':'Bật toàn màn hình','FullscreenControl.Exit':'Thoát toàn màn hình',
  'AttributionControl.ToggleAttribution':'Hiện hoặc ẩn nguồn bản đồ'
};
const night={
  ground:'#1b3034',park:'#21493d','park-cover':'#1d4138',water:'#103252',
  boundary:'#a18ba7','road-edge':'#1a292e',road:['match',['get','class'],['primary','motorway','trunk'],'#c9a56a','#51696d'],
  streetname:'#ffe2a6',civic:'#e2c8ff',poi:'#ffc397',address:'#d1e3dd',rail:'#b6a7bf',watername:'#94dafe',
  'building-extra':'#5b807f',building:'#668888',place:'#e1eeea',drivers:'#94b8ff',tasks:'#48dcba',pickup:'#ffb84c',
  delivery:'#65dcff',sequence:'#edf8f4',route:'#46e4be',work:'#b3a1ff',zone:'#f6db88'
};
const layerColor=id=>darkMode()&&night[id]||registry[id]?.[1];
function style(extraBuildings){
  const layer=(id,type,source,paint,extra={})=>{
    if(darkMode()){
      paint[(type==='symbol'?'text':type)+'-color']=night[id];
      if(type==='symbol')paint['text-halo-color']='#102321';
    }
    return {id,type,source:'osm','source-layer':source,paint,...extra};
  };
  const roadWidth=['interpolate',['linear'],['zoom'],7,.65,12,['match',['get','class'],['motorway','primary','trunk'],3,1.25],
    16,['match',['get','class'],['motorway','primary','trunk'],12,['secondary','tertiary'],8,['service','path'],2.5,5]];
  const streets=['match',['get','class'],['motorway','trunk','primary'],true,
    ['secondary','tertiary'],['>=',['zoom'],10],['minor','residential','unclassified'],['>=',['zoom'],12],
    ['service','path','track','living_street','pedestrian'],['>=',['zoom'],14],false];
  const civic=['all',['in',['get','class'],['literal',['town_hall','hospital','school','college','university','library','police','fire_station','post','courthouse','government','embassy']]],
    ['!=',['get','subclass'],'books']];
  const names=(id,source,minzoom,color,size,layout={},filter=['has','name'])=>layer(id,'symbol',source,{
    'text-color':color,'text-halo-color':'#f8fbf9','text-halo-width':1.6
  },{minzoom,filter,layout:{
    'text-field':placeNames(),'text-font':['Noto Sans Regular'],'text-size':size,
    'text-padding':5,'text-max-width':10,...layout
  }});
  const extraSource=extraBuildings?{
    footprints:{
      type:'vector',tiles:['vashabuildings://overture/{z}/{x}/{y}'],minzoom:14,maxzoom:14,
      bounds:[105,28,132,46],
      attribution:'<a href="https://docs.overturemaps.org/attribution/">Overture Maps</a> · <a href="https://doi.org/10.5281/zenodo.8174931">East Asia buildings</a>'
    }
  }:{};
  const extraLayers=extraBuildings?[{
    id:'building-extra',type:'fill-extrusion',source:'footprints','source-layer':'building',minzoom:14,
    filter:['all',['!=',['get','@geometry_source'],'OpenStreetMap'],['!=',['get','is_underground'],true]],
    paint:{
      'fill-extrusion-color':darkMode()?night['building-extra']:'#dee6e5',
      'fill-extrusion-height':['case',['>',['get','height'],0],['get','height'],
        ['>',['get','num_floors'],0],['*',3,['get','num_floors']],8],
      'fill-extrusion-opacity':.9
    }
  }]:[];
  return {version:8,glyphs:'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
    sources:{...extraSource,osm:{type:'vector',url:'https://tiles.openfreemap.org/planet',attribution:'<a href="https://openfreemap.org/">OpenFreeMap</a> © <a href="https://openmaptiles.org/">OpenMapTiles</a> © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}},
    layers:[
      {id:'ground',type:'background',paint:{'background-color':darkMode()?night.ground:'#e8eceb'}},
      layer('park','fill','park',{'fill-color':'#b6dfbf'}),
      layer('park-cover','fill','landcover',{'fill-color':'#cae6c8'},{filter:['in','class','grass','wood']}),
      layer('water','fill','water',{'fill-color':'#9fd8ed'}),
      layer('boundary','line','boundary',{'line-color':'#96768e','line-dasharray':[4,3]}),
      layer('road-edge','line','transportation',{'line-color':'#c9d2ce','line-width':roadWidth,'line-gap-width':0,'line-blur':1.6},{minzoom:7,filter:streets}),
      layer('road','line','transportation',{'line-color':['match',['get','class'],['primary','motorway','trunk'],'#ffe3a3','#ffffff'],'line-width':roadWidth},{minzoom:7,filter:streets}),
      layer('rail','line','transportation',{'line-color':'#928b97','line-width':1.6,'line-dasharray':[3,2]},{minzoom:11,filter:['in','class','rail','transit']}),
      ...extraLayers,
      layer('building','fill-extrusion','building',{'fill-extrusion-base':['coalesce',['get','render_min_height'],0],'fill-extrusion-height':['coalesce',['get','render_height'],8],'fill-extrusion-color':'#fafafa','fill-extrusion-opacity':0.9},{minzoom:13}),
      names('address','housenumber',17,'#536561',11,{'text-field':['to-string',['get','housenumber']]},['has','housenumber']),
      names('poi','poi',15,'#71432b',11.5,{'symbol-sort-key':['coalesce',['get','rank'],99]},
        ['all',['has','name'],['!',civic],['any',['>=',['zoom'],17],['in',['get','class'],['literal',['railway','bus','attraction','park','bank','ferry_terminal','museum','airport']]]]]),
      names('watername','water_name',10,'#196088',12),
      names('civic','poi',13,'#5b438d',12,{'symbol-sort-key':['coalesce',['get','rank'],99]},['all',['has','name'],civic]),
      names('streetname','transportation_name',11,'#584728',['interpolate',['linear'],['zoom'],11,11,16,13],
        {'symbol-placement':'line','symbol-spacing':340,'text-rotation-alignment':'map','text-pitch-alignment':'viewport','text-max-angle':32},
        ['all',streets,['has','name'],['==',['geometry-type'],'LineString']]),
      names('place','place',0,'#425d61',['interpolate',['linear'],['zoom'],5,12,12,14,16,16],
        {'symbol-sort-key':['coalesce',['get','rank'],99]})
    ]};
}
export {baseLayers,labelLayers,labelZoom,logistics,insights,registry,unavailable,tools,paths,darkMode,english,nameKeys,placeNames,mapLocale,night,layerColor,style};
