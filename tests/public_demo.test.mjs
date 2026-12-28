import {test} from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createPublicApi,scenarioId} from "../retailiq/static/public-api.mjs";

const root = new URL("../public-demo/data/", import.meta.url);
const load = async path => JSON.parse(await readFile(new URL(path,root),"utf8"));
const api = createPublicApi(load);

test("defaults and strict scenario validation", () => {
  assert.equal(scenarioId(new URLSearchParams()),"9:20:5");
  assert.throws(() => scenarioId(new URLSearchParams("ratio=1")),/Unsupported/);
  assert.throws(() => scenarioId(new URLSearchParams("fee=-1")),/Unsupported/);
});
test("public overview and all 27 scenarios match exported evidence", async () => {
  const overview = await api("/api/v2/research");
  assert.equal(overview.warehouse.raw_rows,1067371);
  assert.equal(overview.research.observations,12000);
  assert.equal(overview.products.length,1500);
  const stored = await load("scenarios.json");
  assert.equal(Object.keys(stored).length,27);
  for (const [key, expected] of Object.entries(stored)) {
    const [ratio,capacity,fee] = key.split(":");
    const actual = await api("/api/v2/scenario?"+new URLSearchParams({ratio,capacity,fee}));
    assert.deepEqual(actual,expected);
  }
});
test("SKU trace reconstructs targets and rationale across folds and settings", async () => {
  const overview = await api("/api/v2/research");
  for (const fold of ["spring","summer","autumn"]) {
    const code = overview.products.find(p => p.fold === fold).product_code;
    const stored = await load("products/"+fold+"/"+code+".json");
    for (const [key, rows] of Object.entries(stored.scenarios)) {
      const [ratio,capacity,fee] = key.split(":");
      const actual = await api("/api/v2/product/"+code+"?"+new URLSearchParams({fold,ratio,capacity,fee}));
      assert.deepEqual(actual.forecasts,stored.forecasts);
      assert.equal(actual.trace.length,16);
      for (let i=0; i<rows.length; i++) {
        const [m,a] = actual.trace.slice(i*2,i*2+2);
        assert.deepEqual([m.target,a.target,a.switched,a.calibration_advantage],rows[i]);
      }
    }
  }
});
test("invalid routes and fold parameters reject before file access", async () => {
  const fail = createPublicApi(() => {throw Error("Unexpected file access");});
  await assert.rejects(fail("/api/v2/product/../../secret"),/Unsupported/);
  await assert.rejects(fail("/api/v2/product/123?fold=secret"),/Unknown/);
  await assert.rejects(fail("/api/v2/scenario?capacity=99"),/Unsupported/);
  await assert.rejects(fail("https://other.invalid/api/v2/research"),/Unsupported/);
});
test("failed fetch can be retried", async () => {
  let calls = 0;
  const mock = createPublicApi(async () => { if (++calls === 1) throw Error("temporary failure"); return {ok:true}; });
  await assert.rejects(mock("/api/v2/research"),/temporary/);
  assert.deepEqual(await mock("/api/v2/research"),{ok:true});
});
