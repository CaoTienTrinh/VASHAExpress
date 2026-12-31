const {chromium}=require('playwright');
(async()=>{
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
try{
const p=await browser.newPage({viewport:{width:1440,height:900}});
p.setDefaultTimeout(9000);
p.on('pageerror',e=>console.log('ERROR',e.message));
p.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,100))});
p.on('requestfailed',r=>{if(!r.failure().errorText.includes('ABORT'))console.log(r.url().slice(0,90),r.failure().errorText)});
const role=process.argv[2]||'user';
const assert=require('node:assert/strict');
const base=process.env.VASHA_URL||'http://127.0.0.1:3000';
const errors=[];
p.on('pageerror',e=>errors.push(e.message));
const click=async s=>p.locator(s).first().click();
await p.goto(base+'/login');
await p.waitForSelector('#username');
const prefix="E2E_"+role.toUpperCase()+"_";
await p.fill('#username',process.env[prefix+"USERNAME"]);
await p.fill('#password',process.env[prefix+"PASSWORD"]);
assert(await p.isEnabled('#login-form .submit'));
await click('#login-form .submit');
await p.waitForURL('**/vasha-'+role+'.html');

const apiCalls=[];
p.on('request',req=>{if(new URL(req.url()).pathname.startsWith('/api/'))apiCalls.push(req.url())});
await click('.va-nav [data-nav=analysis]');
const tabs=p.locator('.analysis-heading + nav a');
await tabs.first().waitFor();
assert.equal(await tabs.count(),5);
for(let i=0;i<5;i++){
  await tabs.nth(i).click();
  await p.locator('.analysis-content .analysis-panel').first().waitFor();
}
await click('.sp-modules a[href*="section=pipeline"]');
await p.locator('.sp-dag button').first().waitFor();
await click('.va-nav [data-nav=map]');
await p.waitForSelector('.sp[data-status=success]');
await p.waitForSelector('.sp-map canvas');
for(const width of [1440,1024,1920]){
  await p.setViewportSize({width,height:900});
  await p.waitForFunction(()=>{
    const map=document.querySelector('.sp-map');
    const canvas=map.querySelector('canvas');
    return map.clientHeight>100 && map.clientWidth>100 &&
      Math.abs(map.clientHeight-canvas.clientHeight)<=1 &&
      Math.abs(map.clientWidth-canvas.clientWidth)<=1;
  });
}
assert(apiCalls.some(url=>url.includes('/map-overview')));
const result=p.waitForResponse(r=>r.url().includes('/map-tasks?')&&r.ok());
await p.selectOption('.sp-top select:first-child','Jilin');
const rows=await (await result).json();
assert(rows.length>0 && rows.length<=5000);
await p.waitForSelector('.sp[data-status=success],.sp[data-status=partial]');
assert.equal(await p.locator('.sp-top select').first().inputValue(),'Jilin');
await p.reload();
await p.waitForSelector('.sp[data-status=success],.sp[data-status=partial]');
assert.equal(await p.locator('.sp-top select').first().inputValue(),'Jilin');
await click('.va-nav [data-nav=analysis]');
await p.fill('input[name=date_from]','2021-06-08');
await p.fill('input[name=date_to]','2021-06-08');
await p.waitForURL(/date_to=2021-06-08/);
await click('.va-nav [data-nav=map]');
await p.waitForSelector('.sp[data-status=success]');
assert.equal(await p.locator('.sp-top input[type=date]').first().inputValue(),'2021-06-08');
assert.equal(await p.locator('.sp-top select').first().inputValue(),'Jilin');
console.log(role,rows.length,'tasks loaded, filters retained');
assert.deepEqual(errors,[]);
}finally{await browser.close()}
})()
