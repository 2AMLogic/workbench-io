// Runs the real public/app.js against a stand-in for the page, with the response held back until the test releases it.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("./public/app.js", import.meta.url), "utf8");
const first = "first@example.invalid";
const second = "second@example.invalid";
const settle = () => new Promise(resolve => setImmediate(resolve));

function element() {
  const handlers = {};
  const attributes = new Map();
  return {
    handlers, attributes, value: "", textContent: "", className: "", hidden: false, disabled: false, readOnly: false,
    addEventListener: (type, handler) => { handlers[type] = handler; },
    setAttribute: (name, value) => attributes.set(name, String(value)),
    removeAttribute: name => attributes.delete(name),
    replaceChildren() {}, append() {}, focus() {}, click() {},
  };
}

function page() {
  const elements = new Map();
  const get = key => elements.get(key) || elements.set(key, element()).get(key);
  const form = get("signup"), email = get("email"), notice = get("notice"), submit = element();
  submit.disabled = true; // as in index.html
  form.querySelector = () => submit;
  form.reset = () => { email.value = ""; };

  const requests = [];
  const timers = new Map();
  let timerId = 0;
  vm.runInNewContext(source, {
    document: {getElementById: get, querySelector: get, querySelectorAll: () => [], createElement: element},
    window: element(),
    location: {hash: ""},
    AbortController,
    setTimeout: (callback, delay) => { timers.set(++timerId, {callback, delay}); return timerId; },
    clearTimeout: id => timers.delete(id),
    fetch: (url, options) => new Promise((resolve, reject) => {
      options.signal.addEventListener("abort", () => reject(options.signal.reason));
      requests.push({
        url, method: options.method, body: JSON.parse(options.body), fail: reject,
        respond: (status, data) => resolve(Response.json(data, {status})),
      });
    }),
  });

  return {
    form, email, notice, submit, requests, timers,
    // A visitor cannot type into a read-only field.
    type: value => { if (!email.readOnly) email.value = value; },
    send: () => form.handlers.submit({preventDefault() {}}),
  };
}

function assertPending({form, email, submit, notice}, address) {
  assert.equal(email.readOnly, true);
  assert.equal(submit.disabled, true);
  assert.equal(email.value, address);
  assert.equal(form.hidden, false);
  assert.equal(form.attributes.get("aria-busy"), "true");
  assert.equal(notice.textContent, "Saving your email…");
}

async function assertSuccess(view) {
  await settle();
  assert.equal(view.form.hidden, true);
  assert.equal(view.notice.className, "success");
  assert.match(view.notice.textContent, /on the list/);
  assert.equal(view.timers.size, 0);
}

test("the address is held while the request is pending, then the confirmation replaces the form", async () => {
  const view = page();
  assert.equal(view.submit.disabled, false);
  assert.equal(view.email.readOnly, false);
  view.type(first);
  view.send();
  await settle();
  assertPending(view, first);

  view.type(second);
  view.send();
  await settle();
  assertPending(view, first);
  assert.equal(view.requests.length, 1);
  const [{url, method, body}] = view.requests;
  assert.deepEqual({url, method, body}, {url: "/api/signup", method: "POST", body: {email: first}});

  view.requests[0].respond(200, {ok: true});
  await assertSuccess(view);
});

const failures = {
  "an API error": [view => view.requests[0].respond(400, {ok: false, message: "Please enter a valid email address."}),
    /^Please enter a valid email address\.$/],
  "a network error": [view => view.requests[0].fail(new TypeError("Failed to fetch")), /couldn’t confirm your signup/],
  "a timeout": [view => {
    const [{callback, delay}] = view.timers.values();
    assert.equal(delay, 15000);
    callback();
  }, /couldn’t confirm your signup/],
};

for (const [name, [fail, message]] of Object.entries(failures)) {
  test(`after ${name} the address can be corrected and sent again`, async () => {
    const view = page();
    view.type(first);
    view.send();
    await settle();
    assertPending(view, first);

    fail(view);
    await settle();
    assert.equal(view.form.hidden, false);
    assert.match(view.notice.textContent, message);
    assert.equal(view.email.value, first);
    assert.equal(view.email.readOnly, false);
    assert.equal(view.submit.disabled, false);
    assert.equal(view.form.attributes.has("aria-busy"), false);
    assert.equal(view.timers.size, 0);

    view.type(second);
    view.send();
    await settle();
    assertPending(view, second);
    assert.equal(view.requests.length, 2);
    assert.deepEqual(view.requests[1].body, {email: second});
    view.requests[1].respond(200, {ok: true});
    await assertSuccess(view);
  });
}
