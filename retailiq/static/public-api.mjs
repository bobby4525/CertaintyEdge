// Static, read-only transport for the public demo. The full API stays in FastAPI.
const root = new URL("../data/", import.meta.url);
const allowed = {ratio: ["4","9","19"], capacity: ["10","20","40"], fee: ["0","5","20"]};
export function scenarioId(params) {
  const values = ["ratio","capacity","fee"].map((name,i) => {
    const value = params.get(name) ?? ["9","20","5"][i];
    if (!allowed[name].includes(value)) throw Error("Unsupported scenario.");
    return value;
  });
  return values.join(":");
}
async function fetchJSON(path) {
  const response = await fetch(new URL(path,root));
  if (!response.ok) throw Error("Could not load demo data (" + response.status + ").");
  return response.json();
}
export function createPublicApi(loader=fetchJSON) {
  const cache = new Map();
  function read(path) {
    if (!cache.has(path)) {
      const promise = Promise.resolve().then(() => loader(path)).catch(error => {
        cache.delete(path);
        throw error;
      });
      cache.set(path,promise);
      if (cache.size > 16) cache.delete(cache.keys().next().value);
    }
    return cache.get(path);
  }
  return async function api(path) {
    const url = new URL(path,"https://static-demo.invalid");
    if (url.origin !== "https://static-demo.invalid") throw Error("Unsupported route.");
    if (url.pathname === "/api/v2/research") return read("research.json");
    if (url.pathname === "/api/v2/scenario") {
      const key = scenarioId(url.searchParams);
      const result = (await read("scenarios.json"))[key];
      if (!result) throw Error("Scenario unavailable.");
      return result;
    }
    const match = url.pathname.match(/^\/api\/v2\/product\/([A-Za-z0-9_-]+)$/);
    if (!match) throw Error("Unsupported route.");
    const fold = url.searchParams.get("fold") ?? "autumn";
    if (!["spring","summer","autumn"].includes(fold)) throw Error("Unknown test window.");
    const key = scenarioId(url.searchParams);
    const product = await read("products/"+fold+"/"+match[1]+".json");
    const packed = product.scenarios[key];
    if (!packed || packed.length !== product.forecasts.length) throw Error("Incomplete product scenario.");
    const trace = product.forecasts.flatMap((row,i) => [
      {policy:"ml",origin:row.origin,target:packed[i][0]},
      {policy:"adaptive",origin:row.origin,target:packed[i][1],switched:packed[i][2],calibration_advantage:packed[i][3]}
    ]);
    return {product_code:product.product_code,fold:product.fold,forecasts:product.forecasts,trace};
  };
}
export const api = createPublicApi();
