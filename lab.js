import {modelLabels,policyNames,fmt,pct,esc,api,params,comparison,forecastChart} from "./lab-helpers.mjs";
const $=id=>document.getElementById(id);
let research, products, scenario, generation=0, policyGeneration=0;
const kpi=(label,value,detail)=>'<div class="kpi"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong><small>'+esc(detail)+'</small></div>';
const bar=(name,val,max,best)=>'<div class="barrow"><span>'+esc(name)+'</span><div class="track"><div class="fill '+(best?"best":"")+'" style="width:'+Math.min(100,Math.max(0,100*val/max))+'%"></div></div><strong>'+esc(fmt(val))+'</strong></div>';
function fail(e){$("error").hidden=false;$("error").textContent=e.message;}
function query(){return params($("ratio").value,$("capacity").value,$("fee").value);}
function showPolicy(){
 const view=$("scenario-fold").value,policies=view==="aggregate"?scenario.aggregate:scenario.folds[view];
 const c=comparison(policies),adaptive=policies.adaptive;
 $("policy-bars").innerHTML=c.entries.map(([k,p])=>bar(policyNames[k],p.total_cost,c.max,p.total_cost===c.min)).join("");
 $("insight").innerHTML='<h3>Lowest evaluated cost</h3><span class="big">'+esc(fmt(c.min))+'</span><p>'+esc(c.winners.join(" / "))+'</p><p>Adaptive switch cost relative to ML: <strong>'+esc((c.adaptiveDelta>=0?"+":"")+pct(c.adaptiveDelta))+'</strong>. Switch rate: <strong>'+pct(adaptive.review_rate)+'</strong>; fill rate: <strong>'+pct(adaptive.fill_rate)+'</strong>.</p>';
 $("policy-table").innerHTML=c.entries.map(([k,p])=>'<tr class="'+(p.total_cost===c.min?"best":"")+'"><td>'+esc(policyNames[k])+'</td><td>'+pct(p.fill_rate)+'</td><td>'+fmt(p.unmet)+'</td><td>'+fmt(p.holding_cost)+'</td><td>'+fmt(p.review_cost)+'</td><td>'+fmt(p.total_cost)+'</td><td>'+pct(p.review_rate)+'</td></tr>').join("");
}
function fillSku(){const fold=$("sku-fold").value,old=$("sku").value;$("sku").replaceChildren();products.filter(p=>p.fold===fold).forEach(p=>{const opt=document.createElement("option");opt.value=p.product_code;opt.textContent=p.product_code+" · "+p.description;$("sku").append(opt);});if(Array.from($("sku").options).some(o=>o.value===old))$("sku").value=old;}
async function loadProduct(){
 const id=++generation,fold=$("sku-fold").value,code=$("sku").value;
 if(!code)return;
 const p=await api("/api/v2/product/"+encodeURIComponent(code)+"?fold="+fold+"&"+query());
 if(id!==generation)return;
 $("sku-heading").textContent=$("sku").selectedOptions[0]?.textContent||code;
 $("sku-chart").innerHTML=forecastChart(p.forecasts);
 const traces=Object.fromEntries(p.trace.map(t=>[t.policy+":"+t.origin,t]));
 $("sku-table").innerHTML=p.forecasts.map(f=>{const m=traces["ml:"+f.origin],a=traces["adaptive:"+f.origin];return '<tr><td>'+esc(f.origin)+'</td><td>'+fmt(f.actual)+'</td><td>'+fmt(f.q50)+'</td><td>'+fmt(m.target)+'</td><td>'+fmt(a.target)+'</td><td class="'+(a.switched?"switch":"")+'">'+(a.switched?"Switched":"ML retained")+'</td><td>'+fmt(a.calibration_advantage)+'</td></tr>';}).join("");
}
async function loadScenario(){const id=++policyGeneration,data=await api("/api/v2/scenario?"+query());if(id!==policyGeneration)return;scenario=data;showPolicy();await loadProduct();}
async function init(){
 const d=await api("/api/v2/research");research=d.research;products=d.products;
 const m=research.point_metrics,maeGain=1-m.q50.mae/m.rolling_mean.mae;
 $("status").textContent="Backtest results loaded";
 $("kpis").innerHTML=kpi("Original transactions",fmt(d.warehouse.raw_rows),"Auditable source lineage")+kpi("Product-week tests",fmt(research.observations),fmt(research.unique_products)+" distinct SKUs across folds")+kpi("MAE reduction",pct(maeGain),"vs four-week mean")+kpi("Interval coverage",pct(research.interval.coverage),"80% nominal; width "+fmt(research.interval.mean_width)+" units");
 const max=Math.max(...Object.values(m).map(v=>v.mae)),min=Math.min(...Object.values(m).map(v=>v.mae));
 $("forecast-metrics").innerHTML=Object.entries(m).map(([k,v])=>bar(modelLabels[k],v.mae,max,v.mae===min)).join("")+'<p class="fine">ML median vs historical median: '+pct(1-m.q50.mae/m.emp_q50.mae)+' lower MAE overall.</p>';
 $("folds").innerHTML=research.folds.map(f=>{const s=f.splits,n=s.train.rows+s.calibration.rows+s.test.rows;return '<div class="fold"><strong>'+esc(f.id[0].toUpperCase()+f.id.slice(1))+'</strong><div><span class="dates">'+esc(s.test.start+" – "+s.test.end)+'</span><div class="fold-track">'+[s.train,s.calibration,s.test].map(x=>'<span style="width:'+100*x.rows/n+'%" title="'+fmt(x.rows)+' examples"></span>').join("")+'</div></div><b>'+fmt(f.point_metrics.q50.mae)+'</b></div>';}).join("");
 $("interval").innerHTML='<span><i style="color:#91b5bc">■</i> Train &nbsp; <i style="color:#e1b96d">■</i> Calibrate &nbsp; <i style="color:#39ad93">■</i> Test</span><strong>MAE at right</strong>';
 $("lineage").textContent=fmt(d.warehouse.raw_rows)+" original rows, "+fmt(d.warehouse.matched_copies)+" verified matching copies, "+fmt(d.warehouse.canonical_rows)+" canonical rows. Paid merchandise demand is a heuristic.";
 ["ratio","capacity","fee"].forEach(id=>$(id).addEventListener("change",()=>loadScenario().catch(fail)));
 $("scenario-fold").addEventListener("change",()=>{if(scenario)showPolicy();});
 $("sku-fold").addEventListener("change",()=>{fillSku();loadProduct().catch(fail);});
 $("sku").addEventListener("change",()=>loadProduct().catch(fail));
 fillSku();await loadScenario();
}
init().catch(fail);
