import { webkit } from "playwright-core";
import { spawn } from "node:child_process";
import { resolve } from "node:path";
import { once } from "node:events";
import { mkdtemp, rm, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import assert from "node:assert/strict";
const evidence = resolve(process.env.E2E_EVIDENCE || "../docs/evidence/phase-04");
const host = "http://127.0.0.1:5173";
const python = resolve(process.platform === "win32" ? "../.venv/Scripts/python.exe" : "../.venv/bin/python");
function backend() {
  return spawn(
    python,
    [
      "-u",
      "-c",
      'import threading,sys,uvicorn; s=uvicorn.Server(uvicorn.Config("backend.app.main:app",host="127.0.0.1",port=8000,access_log=False)); threading.Thread(target=lambda:(sys.stdin.readline(),setattr(s,"should_exit",True)),daemon=True).start(); s.run()',
    ],
    { cwd: resolve(".."), env:childEnv, stdio: ["pipe", "ignore", "inherit"] },
  );
}
async function stop(p) {
  if (p.exitCode === null) {
    const end = once(p, "exit");
    p.stdin.end("\n");
    await end;
  }
}
async function waitHealth() {
  for (let i = 0; i < 100; i++) {
    try {
      const r = await fetch(host + "/api/health", {
        signal: AbortSignal.timeout(1500),
      });
      if ((await r.json()).status === "healthy") return;
    } catch {}
    await new Promise((r) => setTimeout(r, 250));
  }
  throw Error("Proxy health failed");
}
for (const port of [5173, 8000]) {
  try {
    await fetch("http://127.0.0.1:" + port, {
      signal: AbortSignal.timeout(1000),
    });
  } catch {
    continue;
  }
  throw Error(
    "Stop existing lab listener on " + port + " before running the smoke test",
  );
}
const scratch = await mkdtemp(resolve(tmpdir(),"resilience-e2e-"));
const childEnv={...process.env,RESILIENCE_DB_PATH:resolve(scratch,"history.db")};
for(const key of ["KUBERNETES_API_URL","JENKINS_URL","PROMETHEUS_URL","TRIVY_REPORT_PATH"]) delete childEnv[key];
let api = backend(),
  browser;
const vite = spawn(process.execPath, ["node_modules/vite/bin/vite.js"], {
  stdio: "ignore",
});
try {
  await waitHealth();
  const cors = await fetch("http://127.0.0.1:8000/api/health", {
    headers: { Origin: host },
  });
  assert.equal(cors.headers.get("access-control-allow-origin"), host);
  for (const path of [
    "/api/health",
    "/readyz",
    "/api/version",
    "/api/services",
    "/api/kubernetes/pods",
    "/api/kubernetes/deployments",
    "/api/kubernetes/events",
    "/api/pipelines",
    "/api/deployments",
    "/api/security/latest",
    "/api/monitoring/summary",
    "/api/incidents",
  ]) {
    const r = await fetch(host + path);
    assert.equal(r.status, 200);
    const data = await r.json();
    if (data.availability) assert.equal(data.availability,"not_configured");
    console.log(
      path,
      r.status,
      data.availability ?? (Array.isArray(data) ? data.length : "available"),
    );
  }
  await stop(api);
  const down = await fetch(host + "/api/health");
  assert(!down.ok);
  console.log("Backend stopped; proxy HTTP", down.status);
  api = backend();
  await waitHealth();
  console.log("Reconnected; proxy healthy");
  if (process.argv.includes("--http-only")) {
    console.log("HTTP smoke passed");
  } else {
    browser = await webkit.launch();
    const page = await browser.newPage({
      viewport: { width: 1440, height: 1000 },
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    await page.goto(host);
    await page.getByText("Connected", { exact: true }).waitFor();
    await page.evaluate(() => document.fonts.ready);
    const snap = async (name) =>
      page.screenshot({
        path: resolve(evidence, name + ".png"),
        fullPage: true,
      });
    await snap("overview-dark");
    const raw = await page.evaluate(async () => ({
      origin: location.origin,
      health: await (await fetch("/api/health")).json(),
      ready: await (await fetch("/readyz")).json(),
    }));
    assert.equal(raw.health.status,"healthy"); assert.equal(raw.ready.status,"ready");
    console.log("Browser proxy", JSON.stringify(raw));
    await page.getByLabel("Switch theme").click();
    await page.reload();
    await page.getByText("Connected", { exact: true }).waitFor();
    assert.equal(
      await page.locator("html").getAttribute("data-theme"),
      "light",
    );
    await snap("overview-light");
    await page.getByLabel("Switch theme").click();
    for (const name of [
      "Services",
      "Workloads",
      "Pipelines",
      "Deployments",
      "Security",
      "Monitoring",
      "Incidents",
      "Recovery Lab",
      "Settings",
    ]) {
      await page
        .getByRole("navigation")
        .getByRole("button", { name, exact: true })
        .click();
      await page
        .getByRole("heading", { name, exact: true, level: 1 })
        .waitFor();
      await snap(name.toLowerCase().replaceAll(" ", "-"));
    }
    await page.keyboard.press("Control+k");
    await page.getByLabel("Find a page").fill("Overview");
    await page.keyboard.press("Enter");
    await page
      .getByRole("heading", { name: "Overview", exact: true })
      .waitFor();
    await page.getByLabel("Toggle sidebar").click();
    await snap("collapsed");
    await page.getByLabel("Toggle sidebar").click();
    for (const width of [1024, 768, 390]) {
      await page.setViewportSize({ width, height: 844 });
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await snap("overview-" + width);
    }
    await page.getByLabel("Open navigation").click();
    await page
      .getByRole("navigation")
      .getByRole("button", { name: "Services", exact: true })
      .click();
    await page
      .getByRole("heading", { name: "Services", exact: true })
      .waitFor();
    assert.deepEqual(errors, []);
    await stop(api);
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await page.getByRole("alert").waitFor();
    await snap("disconnected");
    api = backend();
    await waitHealth();
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await page.getByText("Connected", { exact: true }).waitFor();
    await snap("reconnected");
    await page.goto(host + "/api/health");
    await snap("proxy-health");
    await page.goto("about:blank");
    const build = await readFile(resolve(evidence, "build.txt"), "utf8");
    await page.locator("body").evaluate((el, text) => {
      const pre = document.createElement("pre");
      pre.textContent = text;
      el.append(pre);
    }, build);
    await page.setViewportSize({ width: 1440, height: 900 });
    await snap("build-output");
    console.log(
      "PASS: 10 pages, 4 widths, themes, persisted theme, sidebar, mobile navigation, keyboard palette, no connected-state console errors, actual disconnect and reconnect.",
    );
  }
} finally {
  await browser?.close();
  vite.kill();
  await stop(api);
  await rm(scratch,{recursive:true,force:true});
}
