import {VashaInsights} from './insights'
const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 });
const format = value => value == null ? '—' : number.format(value);
const dateLabel = value => value.split('-').reverse().join('/');


const labels = { delivery: 'Giao hàng', pickup: 'Lấy hàng' };
const bucketLabels = Object.fromEntries([
  '0_invalid_or_zero', '1_0_15m', '2_15_30m', '3_30_60m', '4_1_2h',
  '5_2_4h', '6_4_8h', '7_8_24h', '8_over_24h',
].map((key, index) => [key, ['Không hợp lệ / 0', '0–15 phút', '15–30 phút', '30–60 phút',
  '1–2 giờ', '2–4 giờ', '4–8 giờ', '8–24 giờ', 'Trên 24 giờ'][index]]));

const cityOrder = ['Shanghai', 'Yantai', 'Hangzhou', 'Chongqing', 'Jilin'];



function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function table(headers, rows) {
  if (!rows.length) return element('p', 'Không có dữ liệu trong phạm vi này.', 'analysis-empty');
  const wrap = element('div', null, 'analysis-table');
  wrap.tabIndex = 0;
  const grid = element('table');
  const head = grid.createTHead().insertRow();
  headers.forEach(label => {
    const cell = element('th', label);
    cell.scope = 'col';
    head.append(cell);
  });
  const body = grid.createTBody();
  rows.forEach(values => {
    const row = body.insertRow();
    values.forEach((value, index) => {
      const cell = element(index === 0 ? 'th' : 'td', value);
      if (index === 0) cell.scope = 'row';
      row.append(cell);
    });
  });
  wrap.append(grid);
  return wrap;
}

function panel(title, contents, note) {
  const section = element('section', null, 'analysis-panel');
  section.append(element('h2', title));
  if (note) section.append(element('p', note, 'analysis-note'));
  section.append(contents);
  return section;
}

function metrics(values) {
  const list = element('dl', null, 'analysis-metrics');
  values.forEach(([label, value]) => {
    const block = element('div');
    block.append(element('dt', label), element('dd', value));
    list.append(block);
  });
  return list;
}

function trendChart(rows, formatLabel, signal) {
  if (!rows.length) return element('p', 'Không có tác vụ trong phạm vi này.', 'analysis-empty');
  const root = element('div', null, 'analysis-trend');
  const legend = element('ul', null, 'analysis-legend');
  for (const [label, className] of [['Giao hàng', 'delivery'], ['Lấy hàng', 'pickup'], ['Tổng tác vụ', 'total']]) {
    legend.append(element('li', label, className));
  }
  const details = element('output', null, 'analysis-readout');
  const plot = element('div', null, 'analysis-plot');
  const canvas = element('canvas');
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', 'Biểu đồ miền giao hàng và lấy hàng, kèm đường tổng tác vụ');
  plot.append(canvas);
  canvas.tabIndex = 0;
  root.append(legend, details, plot);
  const ctx = canvas.getContext('2d');
  if (!ctx) return root;

  const peak = Math.max(1, ...rows.map(row => row.delivery + row.pickup));
  const step = 10 ** Math.floor(Math.log10(peak / 4));
  const maximum = Math.ceil(peak / (step * 4)) * step * 4;
  let selected = 0;
  let chartWidth = 1;
  let bounds = { left: 52, right: 1 };

  function select(index) {
    selected = index;
    const row = rows[index];
    const date = formatLabel(row.id);
    details.textContent = document.documentElement.lang === 'en'
      ? `${date} · ${format(row.delivery + row.pickup)} tasks · ${format(row.delivery)} deliveries · ${format(row.pickup)} pickups`
      : `${date} · ${format(row.delivery + row.pickup)} tác vụ · ${format(row.delivery)} giao · ${format(row.pickup)} lấy`;
    draw();
  }

  function draw() {
    const unit = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16;
    const width = plot.clientWidth / unit;
    const height = plot.clientHeight / unit;
    if (!width || !height) return;
    const scale = (window.devicePixelRatio || 1) * unit;
    if (canvas.width !== Math.round(width * scale) || canvas.height !== Math.round(height * scale)) {
      canvas.width = Math.round(width * scale);
      canvas.height = Math.round(height * scale);
    }
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const left = 54;
    const right = width - 18;
    const top = 12;
    const bottom = height - 32;
    chartWidth = width;
    bounds = { left, right };
    const x = index => left + (right - left) * (rows.length === 1 ? 0.5 : index / (rows.length - 1));
    const y = value => bottom - (bottom - top) * value / maximum;

    const dark = document.documentElement.dataset.theme === 'dark';
    const ink = dark ? '#e4f0eb' : '#193b3a';
    const muted = dark ? '#c4d7cf' : '#46534f';
    ctx.font = '11px system-ui';
    ctx.fillStyle = muted;
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    ctx.lineWidth = 1;
    for (let tick = 0; tick <= 4; tick++) {
      const value = maximum * tick / 4;
      ctx.strokeStyle = dark ? '#37554f' : '#dae6e1';
      ctx.beginPath();
      ctx.moveTo(left, y(value));
      ctx.lineTo(right, y(value));
      ctx.stroke();
      ctx.fillText(format(value), left - 7, y(value));
    }

    const deliveryTotal = row => row.delivery;
    const total = row => row.delivery + row.pickup;
    function area(upper, lower, color) {
      ctx.fillStyle = color;
      ctx.beginPath();
      rows.forEach((row, index) => ctx.lineTo(x(index), y(upper(row))));
      for (let index = rows.length - 1; index >= 0; index--) ctx.lineTo(x(index), y(lower(rows[index])));
      ctx.closePath();
      ctx.fill();
    }
    area(deliveryTotal, () => 0, dark ? '#50bca9' : '#c6e7dd');
    area(total, deliveryTotal, dark ? '#deb45b' : '#f9e7a5');
    ctx.beginPath();
    rows.forEach((row, index) => ctx.lineTo(x(index), y(total(row))));
    ctx.strokeStyle = ink;
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = muted;
    ctx.textBaseline = 'top';
    const count = Math.min(rows.length, Math.max(2, Math.floor((right - left) / 95)));
    for (let tick = 0; tick < count; tick++) {
      const index = count === 1 ? 0 : Math.round(tick * (rows.length - 1) / (count - 1));
      ctx.textAlign = tick === 0 ? 'left' : tick === count - 1 ? 'right' : 'center';
      ctx.fillStyle = dark ? '#edf7f2' : '#172522';
      ctx.fillText(formatLabel(rows[index].id), x(index), bottom + 10);
    }
    const selectedX = x(selected);
    ctx.beginPath();
    ctx.moveTo(selectedX, top);
    ctx.lineTo(selectedX, bottom);
    ctx.strokeStyle = '#347871';
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(selectedX, y(total(rows[selected])), 4, 0, 2 * Math.PI);
    ctx.fillStyle = ink;
    ctx.fill();
  }

  canvas.addEventListener('pointermove', event => {
    const offset = (event.clientX - canvas.getBoundingClientRect().left) * chartWidth / canvas.clientWidth;
    const ratio = (offset - bounds.left) / Math.max(1, bounds.right - bounds.left);
    select(Math.min(rows.length - 1, Math.max(0, Math.round(ratio * (rows.length - 1)))));
  });
  canvas.addEventListener('keydown', event => {
    const step = event.key === 'ArrowLeft' ? -1 : event.key === 'ArrowRight' ? 1 : 0;
    if (!step) return;
    event.preventDefault();
    select(Math.min(rows.length - 1, Math.max(0, selected + step)));
  });
  const resize = new ResizeObserver(draw);
  resize.observe(plot);
  window.addEventListener('vasha-analysis-theme', draw, { signal });
  signal.addEventListener('abort', () => resize.disconnect(), { once: true });
  select(0);
  return root;
}

const modes = ['delivery', 'pickup'];
const views = { trends: 'Khối lượng giao nhận theo thời gian', regions: 'So sánh giữa các khu vực', operations: 'Chi tiết vận hành', quality: 'Chất lượng dịch vụ' };
const minutes = value => value == null ? '—' : format(value) + (document.documentElement.lang === 'en' ? ' min' : ' phút');

function regionRows(data, modeData, city, taskType) {
  const all = !city;
  const rows = all ? [...data.by_city].sort((a, b) =>
    b.task_count - a.task_count || cityOrder.indexOf(a.city) - cityOrder.indexOf(b.city)
  ) : data.top_regions;
  return rows.map(row => {
    const totals = modes.map(mode => all
      ? modeData.by_city.find(item => item.city === row.city && item.task_type === mode)?.task_count
      : row.task_type === mode ? row.task_count : null);
    const total = all ? modeData.overall.reduce((sum, item) => sum + item.task_count, 0)
      : data.by_city.find(item => item.city === city)?.task_count;
    const share = (!all || taskType === 'all') && total ? ` · ${format(row.task_count * 100 / total)}%` : '';
    return {
      label: all ? row.city : `Vùng ${row.region_id} · ${labels[row.task_type]}`,
      tasks: row.task_count,
      cells: [
        totals.map((count, index) => taskType !== 'all' && taskType !== modes[index] ? '—' : format(count)).join(' / '),
        format(row.task_count) + share, '—', '—', minutes(row.avg_duration_min),
      ],
    };
  });
}

function regionTable(rows, city) {
  return table([city ? 'Nhóm khu vực' : 'Thành phố', 'Khối lượng giao / lấy', 'Tổng · Tỷ trọng',
    'Nhân viên', 'Tác vụ / nhân viên', 'Xử lý TB'], rows.map(row => [row.label, ...row.cells]));
}

function horizontal(rows) {
  if (!rows.length) return element('p', 'Không có dữ liệu.', 'analysis-empty');
  const axisMax = niceMax(Math.max(1, ...rows.map(row => row.tasks)));
  const list = element('ul', null, 'analysis-bars');
  list.tabIndex = 0;
  list.setAttribute('aria-label', 'Số tác vụ theo nhóm');
  for (const row of rows) {
    const item = element('li');
    const fill = element('div', null, 'analysis-bar-fill');
    fill.style.setProperty('--size', `${row.tasks * 100 / axisMax}%`);
    const track = element('div', null, 'analysis-bar-track');
    track.tabIndex = 0;
    track.title = VashaPreferences.translate(row.label)+' · '+format(row.tasks)+(document.documentElement.lang==='en'?' tasks':' tác vụ');
    track.setAttribute('aria-label', track.title);
    track.append(fill, element('span', format(row.tasks), 'analysis-bar-tip'));
    item.append(element('span', row.label), track);
    list.append(item);
  }
  const axis = element('div', null, 'analysis-bar-axis');
  for (let x = 0; x <= 4; x++) axis.append(element('span', format(axisMax * x / 4)));
  const group = element('div', null, 'analysis-horizontal');
  group.append(list, axis, element('p', 'Số tác vụ', 'analysis-axis-caption'));
  return group;
}

function niceMax(peak) {
  const step = 10 ** Math.floor(Math.log10(Math.max(1, peak / 4)));
  return Math.ceil(peak / (step * 4)) * step * 4;
}

function donut(data) {
  const total = data.overall.reduce((sum, item) => sum + item.task_count, 0);
  if (!total) return element('p', 'Không có dữ liệu.', 'analysis-empty');
  const shares = Object.fromEntries(data.overall.map(item => [item.task_type, item.task_count]));
  const root = element('div', null, 'analysis-mix');
  const ring = element('div', null, 'analysis-donut');
  ring.style.setProperty('--delivery-share', `${(shares.delivery ?? 0) * 100 / total}%`);
  const center = element('div');
  center.append(element('strong', format(total)), element('span', 'Tổng tác vụ'));
  ring.append(center);
  const legend = element('ul', null, 'analysis-mix-legend');
  modes.forEach(mode => {
    const count = shares[mode] ?? 0;
    const item = element('li');
    item.append(element('span', labels[mode], mode), element('strong', format(count)), element('span', `${format(count * 100 / total)}%`));
    legend.append(item);
  });
  root.append(ring, legend);
  return root;
}

const scopeNote = 'Toàn kỳ';
const regionalNote = 'Giao / lấy · Tỷ trọng · Nhân viên · Tải công việc · Thời gian xử lý';

function control(label, options, value, change) {
  const field = element('label', label, 'analysis-field');
  const input = element('select');
  options.forEach(([id, text]) => input.add(new Option(text, id)));
  input.value = value;
  input.addEventListener('change', () => change(input.value));
  field.append(input);
  return field;
}


export async function drawCharts(content,report,filters,update,signal){
  const {view,city,taskType,from,to,mode,courierType}=filters;
  const validDates=!from||!to||from<=to;
  const overview=view==='overview';
  const state=filters;
  const extra=VashaInsights({element,panel,metrics,table,signal,city,format,taskType});
  const fieldChoices=[['all','Tất cả nghiệp vụ'],...modes.map(mode=>[mode,labels[mode]])];
  function jump(text,section,className){
    const url=new URL(location.href);
    url.searchParams.set('section',section);
    const link=element('a',text,className);
    link.href=url.href;
    link.onclick=event=>{
      if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
      event.preventDefault();
      history.pushState(null,'',url);
    };
    return link;
  }
  function overviewTrend(points) {
    const section = element('section', null, 'analysis-panel analysis-trend-panel');
    const head = element('div', null, 'analysis-panel-head');
    const title = element('h2');
    title.append(jump('Số tác vụ giao nhận theo ngày', 'trends'));
    head.append(title, jump('Thời gian', 'trends', 'analysis-button analysis-pill'));
    section.append(head, element('p', 'Giao hàng · Lấy hàng · Tổng tác vụ', 'analysis-note'));
    if (!validDates) {
      section.append(element('p', 'Ngày kết thúc phải từ ngày bắt đầu trở đi.', 'analysis-empty'));
      return section;
    }
    section.append(trendChart(points, id => dateLabel(id), signal));
    if (points.length) extra.tools(section, points);
    return section;
  }


  let secondary;
  const {modeData,regional,points,staff}=report;
  if(overview){
        const rows = regionRows(regional, modeData, city, taskType);
        const regionalPanel = panel(views.regions, regionTable(city ? rows.slice(0, 5) : rows, city), regionalNote);
        regionalPanel.querySelector('h2').replaceChildren(jump(views.regions, 'regions', 'analysis-text-link'));
        const ops = element('section', null, 'analysis-panel');
        const title = element('h2');
        title.append(jump(views.operations, 'operations', 'analysis-text-link'));
        ops.append(title, element('p', 'Cơ cấu tác vụ · Nhân viên · Top 10 theo số tác vụ và năng suất', 'analysis-note'));
        content.append(overviewTrend(points), regionalPanel, ops);
        extra.tools(regionalPanel, city ? regional.top_regions.slice(0,5) : regional.by_city);
        secondary = extra.overview(content, modeData, report.pickupQuality);
      } else if (view === 'trends') {
        if (!validDates) content.append(element('p', 'Ngày kết thúc phải từ ngày bắt đầu trở đi.', 'analysis-empty'));
        const demand = points.length ? extra.demand(content, points, modeData) : null;
        const distribution = extra.load(content, async () => {
          const buckets = report.buckets;
          const card = panel('Phân bố thời gian xử lý', horizontal(buckets.map(row => ({
            label: bucketLabels[row.duration_bucket] ?? row.duration_bucket,
            tasks: row.task_count,
          }))), scopeNote);
          const head = element('div', null, 'analysis-panel-head');
          head.append(card.firstChild);
          if (taskType === 'all') head.append(control('Nghiệp vụ', fieldChoices.slice(1), mode, value => {
            update('mode',value);
          }));
          else head.append(element('span', labels[mode], 'analysis-note'));
          card.prepend(head);
          extra.tools(card, buckets);
          return [card];
        });
        secondary = Promise.all([demand, distribution]);
        const dailyPanel = panel('Số liệu theo ngày', table(
          ['Khoảng thời gian', 'Tổng tác vụ', 'Giao hàng', 'Lấy hàng'],
          points.map(row => [dateLabel(row.id), format(row.delivery + row.pickup), format(row.delivery), format(row.pickup)]),
        ));
        extra.tools(dailyPanel, points);
        content.append(dailyPanel);
      } else if (view === 'regions') {
        const rows = regionRows(regional, modeData, city, taskType);
        content.append(panel('So sánh khối lượng và tải công việc', regionTable(rows, city), regionalNote));
        if (!city) content.append(panel('Chi tiết khu vực', horizontal(rows)));
        extra.tools(content.firstElementChild,city ? regional.top_regions : regional.by_city);
        extra.regions(content, regional, modeData);
      } else if (view === 'quality') {
        if (!validDates) content.append(element('p', 'Ngày kết thúc phải từ ngày bắt đầu trở đi.'));
        else await extra.quality(content, report.pickupQuality);
      } else {
        const staffContent = element('div');
        const staffFilters = element('div', null, 'analysis-local-filters');
        staffFilters.append(control('Nghiệp vụ', fieldChoices, courierType, value => update('courierType', value)),
          control('Số dòng', ['10', '20', '30', '50', '100'].map(value => [value, value]), state.limit, value => update('limit', value)),
          control('Sắp xếp theo', [['total_tasks', 'Tổng tác vụ'], ['tasks_per_active_day', 'Tác vụ/ngày'],
            ['avg_duration_min', 'Thời lượng tăng dần']], state.sort, value => update('sort', value)));
        staffContent.append(staffFilters, element('p', `${format(staff.couriers.length)} / ${format(staff.summary.total_couriers)} nhóm nhân viên`, 'analysis-note'),
          table(['ID shipper', 'Thành phố', 'Nghiệp vụ', 'Tác vụ', 'Ngày hoạt động', 'Tác vụ/ngày', 'Thời lượng TB'],
            staff.couriers.map(row => [String(row.courier_id), row.city, labels[row.task_type], format(row.total_tasks),
              format(row.active_days), format(row.tasks_per_active_day), minutes(row.avg_duration_min)])));
        content.append(panel('Cơ cấu tác vụ', donut(modeData), scopeNote),
          panel('Nhóm nhân viên giao nhận', staffContent, scopeNote));
        extra.tools(content.firstElementChild,modeData.overall);
        extra.tools(staffContent.parentElement,staff.couriers);
        secondary = extra.operations(content, report.rankings);
      }

  await secondary;
}
