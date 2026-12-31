import {workspaceQuery} from '../../utils/workspaceQuery'
import {node,button,select} from '../map/controls'
import {readSpatial as api} from '../../services/spatial'
const sections={ai:'AI',pipeline:'Luồng dữ liệu',routing:'Tối ưu hóa',simulation:'Mô phỏng'};
async function moduleView(area,id,signal){
  const panel=node('section',area,null,'analysis-panel sp-module');
  node('h2',panel,sections[id]);
  if(id==='ai')return node('p',panel,'ETA, nguy cơ chậm giao và VLRI chưa khả dụng. Chưa có kết quả mô hình đã kiểm định.');
  if(id==='routing'){
    node('p',panel,'Chọn hai tác vụ trên bản đồ để so sánh đường đi trên mạng đường OSM trong khung nhìn.');
    const link=node('a',panel,'Mở bản đồ tác vụ');
    link.href='?'+workspaceQuery(location.search,'map')+'&tool=2';return;
  }
  if(id==='simulation'){
    node('p',panel,'Chưa có dịch vụ phát sự kiện và cách ly phiên. Chưa thể chạy hoặc xem kết quả mô phỏng.');
    const list=node('ol',panel);
    ['Vận hành bình thường','Mưa lớn','Ùn tắc giao thông','Quá tải tác vụ','Rủi ro tổng hợp','Tùy chỉnh'].forEach((s,i)=>node('li',list,'SC-0'+(i+1)+' · '+s));
    return;
  }
  node('p',panel,'Prefect · build-logistics-medallion · 5 lần chạy gần nhất');
  const content=node('div',panel);
  async function refresh(){
    content.textContent='Đang tải dữ liệu…';
    try{
      const runs=await api('pipeline',signal);
      if(signal.aborted)return;
      content.replaceChildren();
      if(!runs.length)return node('p',content,'Chưa có lần chạy.');
      select(content,'Lần chạy',Object.fromEntries(runs.map((r,i)=>[i,r.name+' · '+r.state_type])),0,draw);
      const graph=node('div',content,null,'sp-dag');
      const info=node('div',content);
      function draw(i){
        graph.replaceChildren();
        const run=runs[i];
        const stages=[['sync-lade','Bronze','LaDe → DuckDB Bronze'],['build-silver','Silver','Bronze → silver.unified_tasks'],['build-gold','Gold','Silver → các bảng tổng hợp Gold']];
        stages.forEach(([prefix,name,lineage],j)=>{
          const task=run.tasks.find(t=>t.name.startsWith(prefix));
          const state=task?.state_type||'Chưa có bản ghi';
          const b=button(graph,name+' · '+state,()=>{
            info.replaceChildren();
            node('h3',info,lineage);
            if(task)node('p',info,[task.name,task.start_time,task.total_run_time+' s'].join(' · '));
            node('p',info,'Nhật ký chi tiết và kiểm tra chất lượng chưa có trong API hiển thị.');
          });
          b.dataset.state=state;
          if(j===1)b.click();
        });
      }
      draw(0);
    }catch{if(!signal.aborted)content.textContent='Không đọc được lịch sử Prefect.';}
    finally{if(!signal.aborted)button(content,'Tải lại',refresh,'analysis-button');}
  }
  refresh();
}
export {sections,moduleView};
