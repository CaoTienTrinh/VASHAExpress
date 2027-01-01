import {VashaIcons} from '../../utils/icons'
const actions=new Map([
  ['Đặt lại','reset'],['Toàn cảnh','network'],['Cả ngày','clock'],['Thử lại','reset'],['Tải lại','reset'],
  ['Khám phá thành phố','pin'],['Xem đường phố','street'],['Khám phá cụm nhiều tác vụ nhất','fit'],
  ['Thông tin','info'],['Phân tích','analysis'],['Cảnh báo','alert'],['Bỏ chọn','close'],
  ['Khoanh vùng','area'],['Đo khoảng cách','measure'],['Xóa vùng','close'],['Hủy','close'],
  ['Xoay trái','reset'],['Xoay phải','rotate'],['Vừa khung','fit'],['Mở góc đã lưu','eye'],
  ['Lưu góc nhìn','save'],['Tính tuyến tham khảo','routing'],['Trước','left'],['Tiếp','right'],
  ['‹','left'],['›','right']
]);
const headings=new Map([
  ['Chỉ số hiển thị','analysis'],['Hiển thị toàn cảnh','eye'],['So sánh thành phố','compare'],
  ['Tổng quan mạng lưới','network'],['Xếp hạng','analysis'],['Phân bố nghiệp vụ','split'],
  ['Nguồn dữ liệu','database'],['Góc nhìn cá nhân','save'],['Tác vụ theo giờ nhận','clock'],
  ['Bản đồ nền','map'],['Logistics','overview'],['Phân tích','analysis'],['Cảnh báo','alert'],
  ['Mật độ tác vụ','analysis'],['Chưa kết nối nguồn cảnh báo','alert']
]);
function node(tag, parent, value, cls) {
  const n=document.createElement(tag);
  if(cls)n.className=cls;
  if(value!=null)n.textContent=value;
  if(tag==='h2'||tag==='h3'){
    const symbol=headings.get(value?.split(' · ')[0]);
    if(symbol)VashaIcons.add(n,symbol);
  }
  parent.append(n);
  return n;
}
function button(parent,title,click,cls) {
  const b=node('button',parent,title,cls);
  b.type='button'; b.onclick=click;
  if(actions.has(title)){
    if(title==='‹'||title==='›')b.textContent='';
    VashaIcons.add(b,actions.get(title));
  }
  return b;
}
function select(parent,label,items,current,change){
  const s=node('select',parent);
  s.setAttribute('aria-label',label);
  for(const [id,name] of Object.entries(items))s.add(new Option(name,id));
  s.value=current;
  s.onchange=()=>change(s.value);
  return s;
}
export {node,button,select};
