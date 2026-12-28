// Static equivalent of the read-only research API. No backend, credentials, or raw transactions.
const cache=new Map();
async function json(name){
  if(!cache.has(name))cache.set(name,fetch(new URL("./data/"+name,import.meta.url)).then(r=>{
    if(!r.ok)throw Error("Demo data unavailable ("+r.status+")");return r.json();
  }).catch(e=>{cache.delete(name);throw e;}));
  return cache.get(name);
}
export function productFromFold(data,code,ratio,key){
  const pos=data.codes.indexOf(code);
  if(pos<0)throw Error("Product not in this test window.");
  const r=data.ratios[ratio],mask=data.switches[key];
  if(!r||!mask)throw Error("Unknown scenario.");
  const forecasts=[],trace=[];
  data.origins.forEach((origin,i)=>{
    const j=i*data.codes.length+pos;
    const [actual,q50,lower,upper]=data.forecasts[j], [ml,emp,adv]=r[j], switched=mask[j]==="1";
    forecasts.push({origin,actual,q50,lower,upper});
    trace.push({policy:"ml",origin,target:ml},{policy:"adaptive",origin,target:switched?emp:ml,switched,calibration_advantage:adv});
  });
  return {forecasts,trace};
}
export async function api(path){
  const u=new URL(path,"https://demo.invalid"), p=u.searchParams;
  if(u.pathname==="/api/v2/research")return json("overview.json");
  const ratio=p.get("ratio")||"9",cap=p.get("capacity")||"20",fee=p.get("fee")||"5",key=[ratio,cap,fee].join(":");
  if(!["4","9","19"].includes(ratio)||!["10","20","40"].includes(cap)||!["0","5","20"].includes(fee))throw Error("Unknown scenario.");
  if(u.pathname==="/api/v2/scenario")return (await json("scenarios.json"))[key];
  if(u.pathname.startsWith("/api/v2/product/")){
    const fold=p.get("fold")||"autumn";
    if(!["spring","summer","autumn"].includes(fold))throw Error("Unknown test window.");
    return productFromFold(await json(fold+".json"),decodeURIComponent(u.pathname.split("/").at(-1)),ratio,key);
  }
  throw Error("Unsupported demo endpoint.");
}
