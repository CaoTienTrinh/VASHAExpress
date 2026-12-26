"""Export a local, searchable snapshot of Backend and DE Docker logs."""
import argparse
import re
import subprocess
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / ".local-storage" / "nhat-ky-api.html"
SOURCES = [
    ("Backend", ROOT / "docker-compose.yml", "api"),
    ("DE", ROOT.parent / "dataengineer/docker-compose.yml", "fastapi"),
]
ACCESS = re.compile(r'"([A-Z]+) (\S+) HTTP/[\d.]+" (\d{3})')
FILTERS = {"city", "task_type", "top_regions", "date_from", "date_to",
           "limit", "min_tasks", "sort_by", "aoi_type"}


def read_logs(source, compose, service, tail):
    command = ["docker", "compose", "-f", str(compose), "logs", "--no-color",
               "--no-log-prefix", "--timestamps", "--tail", str(tail), service]
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    for line in result.stdout.splitlines():
        stamp, _, message = line.partition(" ")
        if not message:
            continue
        match = ACCESS.search(message)
        if match:
            method, url, status = match.groups()
            path = urlsplit(url)
            params = " · ".join(f"{k}={v}" for k, v in parse_qsl(path.query) if k in FILTERS)
            yield stamp, source, status, method, path.path, params
        else:
            if re.search(r"(?i)authorization|api.key|secret|password|token|cookie|bearer", message):
                message = "[Đã ẩn dòng có thể chứa thông tin xác thực]"
            level = "Lỗi" if re.search(r"ERROR|CRITICAL|Traceback", message) else "Log"
            yield stamp, source, level, "", message, ""


def render_row(row):
    stamp, source, status, method, path, params = row
    local = datetime.fromisoformat(stamp[:23] + "+00:00").astimezone()
    group = "error" if status == "Lỗi" or status.startswith(("4", "5")) else "ok" if status.startswith("2") else "info"
    health = int(path == "/health")
    return f"""<tr data-source="{source}" data-group="{group}" data-health="{health}">
    <td>{local:%d/%m %H:%M:%S}</td><td>{source}</td><td><b class="{group}">{status}</b></td>
    <td>{escape(method)}</td><td>{escape(path)}<small>{escape(params)}</small></td></tr>"""


PAGE = """<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VASHAExpress · Nhật ký API</title>
<style>
body{background:#f2f5fa;color:#183248;font:15px/1.5 system-ui;margin:4% auto;padding:0 4%;max-width:1180}
h1{margin:4px 0}header{color:#146a70;font-weight:700;letter-spacing:2px}
section{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:24px 0 12px}
input,select{padding:10px;border:1px solid #ccd6e0;border-radius:8px;font:inherit}
div{overflow:auto;background:white;border-radius:12px;max-height:65vh}
table{border-collapse:collapse;text-align:left;width:100%}td,th{padding:12px;border-bottom:1px solid #e6ebf0;white-space:nowrap}
th{background:#173447;color:white;position:sticky;top:0}td:last-child{white-space:normal;overflow-wrap:anywhere;font:14px/1.6 monospace}
small{display:block;color:#506780;font:14px system-ui}b{padding:4px 9px;border-radius:6px}
.ok{background:#dcf6eb;color:#046344}.error{background:#ffe4e3;color:#962020}.info{background:#e7eef9}
</style>
<header>VASHAEXPRESS / BACKEND</header><h1>Nhật ký API</h1>
<small>Xuất lúc @TIME · Mới nhất ở trên · @SUMMARY</small>
<p>@NOTE</p>
<section><input type="search" placeholder="Tìm đường dẫn, mã HTTP…" aria-label="Tìm kiếm">
<select id="source"><option value="">Mọi dịch vụ</option><option>Backend</option><option>DE</option></select>
<select id="group"><option value="">Mọi trạng thái</option><option value="ok">Thành công</option>
<option value="error">Lỗi</option><option value="info">Thông tin</option></select>
<label><input type="checkbox" id="health"> Hiện /health</label><strong id="count"></strong></section>
<div><table><thead><tr><th>Thời gian</th><th>Dịch vụ</th><th>Kết quả</th><th>HTTP</th><th>Đường dẫn và chi tiết</th></tr></thead>
<tbody>@ROWS</tbody></table></div>
<script>
const get=id=>document.getElementById(id);
function filter(){
 const term=document.querySelector('input[type=search]').value.toLowerCase().trim();
 let n=0;
 for(const r of document.querySelectorAll('tbody tr')){
  r.hidden=(!get('health').checked && r.dataset.health==='1') ||
    ['source','group'].some(k=>get(k).value && get(k).value!==r.dataset[k]) ||
    !r.textContent.toLowerCase().includes(term);
  if(!r.hidden)n++;
 }
 get('count').textContent=n+' dòng';
}
document.addEventListener('input',filter);filter();
</script></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tail", type=int, default=1000, help="Số dòng gần nhất mỗi dịch vụ")
    args = parser.parse_args()
    if args.tail < 1:
        parser.error("--tail phải lớn hơn 0")
    rows = []
    for source, compose, service in SOURCES:
        rows.extend(read_logs(source, compose, service, args.tail))
    counts = {s: sum(r[1] == s and bool(r[3]) and r[4] != "/health" for r in rows)
              for s, _, _ in SOURCES}
    note = "" if counts["DE"] else "DE chưa có dòng truy cập HTTP ngoài /health trong phần log đã đọc."
    summary = " · ".join(f"{s}: {n} lượt HTTP ngoài /health" for s, n in counts.items())
    page = PAGE.replace("@TIME", datetime.now().astimezone().strftime("%d/%m/%Y %H:%M %Z"))
    page = page.replace("@SUMMARY", summary).replace("@NOTE", note)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(page.replace("@ROWS", "".join(map(render_row, sorted(rows, reverse=True)))), encoding="utf-8")
    OUTPUT.chmod(0o600)
    print(OUTPUT)


if __name__ == "__main__":
    main()
