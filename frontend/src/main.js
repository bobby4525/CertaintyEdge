import React,{useState,useEffect,useMemo} from "react";
import {createRoot} from "react-dom/client";
import {api,params,comparison,fmt,pct,modelLabels,policyNames,forecastChart} from "../../retailiq/static/lab-helpers.mjs";
import "../../retailiq/static/lab.css";
const h=React.createElement;
const options=(values)=>values.map(([value,label])=>h("option",{value,key:value},label));
const control=(label,value,change,values,wide=false)=>h("label",{className:wide?"wide":undefined},label,h("select",{value,onChange:e=>change(e.target.value)},options(values)));
const Card=({id,children})=>h("section",{className:"card",id},children);
const Kpi=({label,value,detail})=>h("div",{className:"kpi"},h("span",null,label),h("strong",null,value),h("small",null,detail));
const Bar=({name,value,max,best})=>h("div",{className:"barrow"},h("span",null,name),h("div",{className:"track"},
 h("div",{className:"fill "+(best?"best":""),style:{width:Math.min(100,Math.max(0,100*value/max))+"%"}})),h("strong",null,fmt(value)));
const table=(headers,rows)=>h("div",{className:"table-wrap"},h("table",null,h("thead",null,h("tr",null,headers.map(x=>h("th",{key:x},x)))),h("tbody",null,rows)));
const heading=(title,desc)=>h(React.Fragment,null,h("h2",null,title),h("p",null,desc));
function useRequest(path){
 const [result,setResult]=useState({data:null,error:null,loading:!!path});
 useEffect(()=>{
  let alive=true;if(!path){setResult({data:null,error:null,loading:false});return;}
  setResult({data:null,error:null,loading:true});
  api(path).then(data=>{if(alive)setResult({data,error:null,loading:false});},error=>{if(alive)setResult({data:null,error:error.message,loading:false});});
  return()=>{alive=false;};
 },[path]);
 return result;
}
function Sidebar(){
 return h("aside",{className:"sidebar"},h("a",{className:"brand",href:"/studio/"},h("span",{className:"brand-icon"},"C"),h("span",null,"CertaintyEdge")),
  h("div",{className:"workspace"},"RESEARCH STUDIO"),h("nav",null,[["overview","Overview"],["evaluation","Forecast evaluation"],["decision","Decision simulator"],["product","SKU explorer"],["method","Methodology"]].map(([id,label])=>h("a",{key:id,href:"#"+id},label))),
  h("div",{className:"sidebar-footer"},h("a",{href:"/lab"},"No-build studio ↗"),h("a",{href:"/"},"V1 transaction dashboard ↗"),h("a",{href:"/docs"},"REST API ↗"),h("span",null,"Historical research · 2011")));
}
function ForecastPanel({report}){
 const entries=Object.entries(report.point_metrics),max=Math.max(...entries.map(([,x])=>x.mae)),min=Math.min(...entries.map(([,x])=>x.mae));
 return h("section",{className:"grid2",id:"evaluation"},
  h(Card,null,heading("Point forecast performance","Mean absolute error · weekly units · lower is better"),
   entries.map(([key,v])=>h(Bar,{key,name:modelLabels[key],value:v.mae,max,best:v.mae===min})),
   h("p",{className:"fine"},"ML median vs historical median: "+pct(1-report.point_metrics.q50.mae/report.point_metrics.emp_q50.mae)+" lower MAE overall.")),
  h(Card,null,heading("Chronological evaluation","Separate training, calibration and test windows"),
   report.folds.map(f=>{const s=f.splits,n=s.train.rows+s.calibration.rows+s.test.rows;return h("div",{className:"fold",key:f.id},
    h("strong",null,f.id[0].toUpperCase()+f.id.slice(1)),h("div",null,h("span",{className:"dates"},s.test.start+" – "+s.test.end),
    h("div",{className:"fold-track"},["train","calibration","test"].map(k=>h("span",{key:k,title:k+" "+fmt(s[k].rows),style:{width:(100*s[k].rows/n)+"%"}})))),h("b",null,fmt(f.point_metrics.q50.mae)));}),
   h("div",{className:"interval-summary"},h("span",null,"Train / calibrate / test"),h("strong",null,"MAE at right"))));
}
function PolicyPanel({query,ratio,setRatio,cap,setCap,fee,setFee}){
 const [fold,setFold]=useState("aggregate");const response=useRequest("/api/v2/scenario?"+query);
 const controls=h("div",{className:"controls"},
  control("Shortage penalty",ratio,setRatio,[["4","4 : 1 (q80)"],["9","9 : 1 (q90)"],["19","19 : 1 (q95)"]]),
  control("Switch capacity per week",cap,setCap,[["10","10%"],["20","20%"],["40","40%"]]),
  control("Cost per switch",fee,setFee,[["0","0 cost units"],["5","5 cost units"],["20","20 cost units"]]),
  control("Evaluate",fold,setFold,[["aggregate","All test windows"],["spring","May–June"],["summer","July–August"],["autumn","October–November"]]));
 let body=h("p",null,response.error||"Loading scenario…");
 if(response.data){
  const p=fold==="aggregate"?response.data.aggregate:response.data.folds[fold],c=comparison(p);
  body=h(React.Fragment,null,h("div",{className:"grid2 inner"},
   h("div",null,h("h3",null,"Simulated total cost"),c.entries.map(([k,v])=>h(Bar,{key:k,name:policyNames[k],value:v.total_cost,max:c.max,best:v.total_cost===c.min}))),
   h("div",{className:"insight","aria-live":"polite"},h("h3",null,"Lowest evaluated cost"),h("span",{className:"big"},fmt(c.min)),h("p",null,c.winners.join(" / ")),
    h("p",null,"Adaptive vs ML: "+(c.adaptiveDelta>=0?"+":"")+pct(c.adaptiveDelta)+"; switch rate "+pct(p.adaptive.review_rate)+"; fill rate "+pct(p.adaptive.fill_rate)+"."))),
   table(["Policy","Fill rate","Unmet units","Holding cost","Switch cost","Total cost","Switch rate"],c.entries.map(([k,v])=>h("tr",{key:k,className:v.total_cost===c.min?"best":""},[policyNames[k],pct(v.fill_rate),fmt(v.unmet),fmt(v.holding_cost),fmt(v.review_cost),fmt(v.total_cost),pct(v.review_rate)].map((x,i)=>h("td",{key:i},x))))));
 }
 return h(Card,{id:"decision"},heading("Inventory decision simulator","One-unit holding cost; cost-matched quantiles; hypothetical fees."),controls,body,
  h("p",{className:"fine"},"Costs are hypothetical. Switches represent a fallback to a historical quantile, not a human intervention."));
}
function ProductPanel({products,query}){
 const [fold,setFold]=useState("autumn"),[code,setCode]=useState("");
 const available=useMemo(()=>products.filter(x=>x.fold===fold),[products,fold]);
 const selected=available.find(x=>x.product_code===code)||available[0];
 const response=useRequest(selected?"/api/v2/product/"+encodeURIComponent(selected.product_code)+"?fold="+fold+"&"+query:null);
 let body=h("p",null,response.error||"Loading product…");
 if(response.data){
  const d=response.data,traces=Object.fromEntries(d.trace.map(t=>[t.policy+":"+t.origin,t]));
  body=h(React.Fragment,null,h("div",{className:"sku-name"},selected.product_code+" · "+selected.description),
   h("div",{className:"chart",dangerouslySetInnerHTML:{__html:forecastChart(d.forecasts)}}),
   h("div",{className:"legend"},h("span",null,h("i",{className:"actual"}),"Actual units"),h("span",null,h("i",{className:"median"}),"Median"),h("span",null,h("i",{className:"interval"}),"Nominal 80% interval")),
   table(["Week","Actual","Median","ML target","Adaptive target","Switch","Calibration advantage"],d.forecasts.map(f=>{
    const m=traces["ml:"+f.origin],a=traces["adaptive:"+f.origin];return h("tr",{key:f.origin},[f.origin,fmt(f.actual),fmt(f.q50),fmt(m.target),fmt(a.target),a.switched?"Switched":"ML retained",fmt(a.calibration_advantage)].map((v,i)=>h("td",{key:i,className:i===5&&a.switched?"switch":""},v)));})));
 }
 return h(Card,{id:"product"},heading("Product decision explorer","Weekly observations, interval estimates and decision rationale."),
  h("div",{className:"controls"},control("Test window",fold,setFold,[["spring","May–June"],["summer","July–August"],["autumn","October–November"]]),
  control("SKU",selected?.product_code||"",setCode,available.map(p=>[p.product_code,p.product_code+" · "+p.description]),true)),body,
  h("p",{className:"fine"},"Switch allocations use the complete fold cohort. Calibration advantage is estimated at group level; not a guaranteed saving."));
}
function App(){
 const response=useRequest("/api/v2/research"),[ratio,setRatio]=useState("9"),[cap,setCap]=useState("20"),[fee,setFee]=useState("5");
 const q=params(ratio,cap,fee),d=response.data;
 const body=!d?h("p",{role:response.error?"alert":undefined},response.error||"Loading research results…"):h(React.Fragment,null,
  h("section",{className:"kpis"},
   h(Kpi,{label:"Original transactions",value:fmt(d.warehouse.raw_rows),detail:"Auditable source lineage"}),
   h(Kpi,{label:"Product-week tests",value:fmt(d.research.observations),detail:fmt(d.research.unique_products)+" distinct SKUs"}),
   h(Kpi,{label:"MAE reduction",value:pct(1-d.research.point_metrics.q50.mae/d.research.point_metrics.rolling_mean.mae),detail:"vs four-week mean"}),
   h(Kpi,{label:"Interval coverage",value:pct(d.research.interval.coverage),detail:"80% nominal"})),
  h(ForecastPanel,{report:d.research}),h(PolicyPanel,{query:q,ratio,setRatio,cap,setCap,fee,setFee}),h(ProductPanel,{products:d.products,query:q}),
  h(Card,{id:"method"},h("h2",null,"Evidence and limitations"),h("div",{className:"method-grid"},
   [["Data lineage",fmt(d.warehouse.raw_rows)+" original rows, "+fmt(d.warehouse.matched_copies)+" verified overlaps."],
    ["Training protocol","Disjoint test windows, per-fold historical cohort selection. Autumn repeats v1."],
    ["Calibration-informed switch","Rank estimates of one-period cost advantage by uncertainty and recent activity groups; apply a capacity cap."],
    ["Research boundaries","Observed paid sales proxy, zero lead time, hypothetical costs. No claims about operational performance or academic novelty."]].map(([title,desc])=>h("div",{key:title},h("h3",null,title),h("p",null,desc)))),
   h("p",{className:"fine"},"Dataset: Chen, D. (2012). Online Retail II, UCI, CC BY 4.0. ",h("a",{href:"https://doi.org/10.24432/C5CG6D"},"Citation"))));
 return h(React.Fragment,null,h(Sidebar),h("main",null,h("header",{className:"header",id:"overview"},h("div",null,h("span",{className:"eyebrow"},"DECISION SCIENCE / RETAIL ANALYTICS"),
  h("h1",null,"Forecast to decision"),h("p",null,"Evidence, uncertainty, and replenishment trade-offs across three historical windows.")),h("div",{className:"status"},d?"Backtest results loaded":"Loading…")),body,h("footer",null,"CertaintyEdge v2.0 · React studio · Historical research")));
}
createRoot(document.getElementById("root")).render(h(App));
