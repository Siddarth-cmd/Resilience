import {webkit} from "playwright-core";
import {execFileSync} from "node:child_process";
import assert from "node:assert/strict";
import {performance} from "node:perf_hooks";
const backend=process.env.BACKEND_ID, directory=process.env.EVIDENCE;
assert.match(backend,/^[a-f0-9]{64}$/);
const url="http://127.0.0.1:8084";
const browser=await webkit.launch();
let stopped=false;
try {
  const page=await browser.newPage();
  await page.goto(url);
  await page.getByText("Connected",{exact:true}).waitFor();
  for(const name of ["Services","Workloads","Pipelines","Deployments","Security","Monitoring","Incidents","Recovery Lab","Settings","Overview"]){
    await page.getByRole("navigation").getByRole("button",{name,exact:true}).click();
    await page.getByRole("heading",{name,level:1,exact:true}).waitFor();
  }
  await page.screenshot({path:directory+"/overview.png",fullPage:true});
  execFileSync("podman",["stop",backend]); stopped=true;
  assert.ok((await fetch(url+"/readyz")).status>=500);
  await page.getByRole("button",{name:"Refresh",exact:true}).click();
  await page.getByRole("alert").waitFor();
  await page.screenshot({path:directory+"/disconnected.png"});
  const start=performance.now();
  execFileSync("podman",["start",backend]); stopped=false;
  await page.getByText("Connected",{exact:true}).waitFor({timeout:90000});
  console.log("10 pages passed; automatic UI recovery milliseconds",performance.now()-start);
  await page.screenshot({path:directory+"/reconnected.png"});
} finally {
  try {if(stopped)execFileSync("podman",["start",backend]);} finally {await browser.close();}
}
