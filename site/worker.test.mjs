import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import worker from "./worker.mjs";

const origin = "https://workbench-io.2amlogic.com";
const address = "Someone+test@example.org";
function setup() {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("./migrations/0001_launch.sql", import.meta.url), "utf8"));
  const env = {
    DB: {
      prepare: sql => ({
        bind: (...values) => ({
          async run() {
            db.prepare(sql).run(...values);
            return { success: true };
          }
        })
      })
    },
    SIGNUPS: {limit: async () => ({success: true})}
  };
  const post = (data, options = {}) => {
    const body = typeof data === "string" ? data : JSON.stringify(data);
    const request = new Request(origin + (options.path || "/api/signup"), {
      method: "POST",
      headers: {origin, "content-type": "application/json", "content-length": String(Buffer.byteLength(body)), ...options.headers},
      body
    });
    return worker.fetch(request, env);
  };
  const rows = () => db.prepare("SELECT * FROM launch_signups").all();
  return {env, post, rows};
}

test("new and repeat addresses receive the same response and create a single row", async () => {
  const {post, rows} = setup();
  const first = await post({email: "  " + address + " "});
  const again = await post({email: address.toLowerCase()});
  assert.equal(first.status, 200);
  assert.equal(first.headers.get("cache-control"), "no-store");
  assert.deepEqual(await first.json(), {ok:true});
  assert.deepEqual(await again.json(), {ok:true});
  assert.equal(rows().length, 1);
  assert.equal(rows()[0].email, address.toLowerCase());
  assert.equal(rows()[0].notice_version, 1);
  assert.deepEqual(Object.keys(rows()[0]), ["email", "created_at", "notice_version"]);
});

test("an apostrophe in an address is ordinary data", async () => {
  const {post, rows} = setup();
  assert.equal((await post({email:"d'angelo@example.net"})).status, 200);
  assert.equal(rows()[0].email, "d'angelo@example.net");
});

test("invalid addresses, extra fields, oversized bodies and malformed JSON never write", async () => {
  const {post, rows} = setup();
  for (const email of [null, 42, {}, "a@", "@example.org", "a@b", "a@@b.com", "a b@c.com", "a@-b.cc", "a..b@c.net",
    "a@b.cc\nmore", "a".repeat(65) + "@b.cc", "a@b-.com"]) {
    assert.equal((await post({email})).status, 400);
  }
  for (const data of ["null", "[1]", "{", {}, {email:address, payment:true}]) {
    assert.equal((await post(data)).status, 400);
  }
  assert.equal((await post("x".repeat(1025))).status, 413);
  assert.equal(rows().length, 0);
});

test("there is no read route or cross-origin submission", async () => {
  const {post, rows, env} = setup();
  for (const method of ["GET","OPTIONS","PUT","DELETE"]) {
    const response = await worker.fetch(new Request(origin + "/api/signup", {method}), env);
    assert.equal(response.status, 405);
    assert.equal(response.headers.get("allow"), "POST");
  }
  assert.equal((await post({email:address},{headers:{origin:"https://2amlogic.com"}})).status,403);
  assert.equal((await post({email:address},{headers:{"content-type":"text/plain"}})).status,415);
  assert.equal((await post({email:address},{path:"/api/signup?src=bad"})).status,403);
  assert.equal((await post({email:address},{path:"/api/list"})).status,404);
  assert.equal(rows().length,0);
});

test("throttled requests cannot write and database errors stay private", async () => {
  const {env, post, rows} = setup();
  env.SIGNUPS.limit = async () => ({success:false});
  const limited = await post({email:address});
  assert.equal(limited.status,429);
  assert.equal(limited.headers.get("retry-after"),"60");
  env.SIGNUPS.limit = async () => ({success:true});
  env.DB.prepare = () => {throw new Error("internal " + address)};
  const outage = await post({email:address});
  assert.equal(outage.status,503);
  const text = await outage.text();
  assert(!text.includes(address) && !text.includes("internal"));
  assert.equal(rows().length,0);
});
