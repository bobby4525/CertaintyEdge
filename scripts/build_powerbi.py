"""Generate CertaintyEdge's native, self-contained Power BI project (PBIP/PBIR/TMSL).
Only historical aggregate observations are embedded; the source warehouse is read-only.
"""
from pathlib import Path
import argparse, base64, csv, hashlib, json, sqlite3, zlib, uuid
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://developer.microsoft.com/json-schemas/fabric/"
NAME = "CertaintyEdge BI"
NS = uuid.UUID("9fcaa951-0f0b-42d4-a4d2-dd9fcb43f5b7")
def guid(name): return str(uuid.uuid5(NS, name))
def ident(name, size=20): return hashlib.sha256(name.encode()).hexdigest()[:size]
def js(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf-8")
def schema(path, data): return {"$schema": BASE+path+"/schema.json", **data}
def report_schema(path, data): return schema("item/report/definition/"+path,data)
def read(name): return json.loads((ROOT/"results"/name).read_text())
def read_warehouse(path):
    expected=read("warehouse_report.json")
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) as db:
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        if metadata["source_sha256"] != expected["source_sha256"] or metadata["money_unit"] != "0.0001 GBP":
            raise ValueError("Warehouse source fingerprint or money scale mismatch")
        top=db.execute("""SELECT p.code,p.description,SUM(e.amount_units) AS amount
          FROM paid_merchandise_sales e JOIN products p ON e.product_code=p.code
          GROUP BY p.code,p.description ORDER BY amount DESC,p.code LIMIT 15""").fetchall()
        codes=[r[0] for r in top]
        query="""SELECT substr(occurred,1,7) AS month, COALESCE(NULLIF(country,''),'Unspecified') AS country,
            CASE WHEN product_code IN ({}) THEN product_code ELSE '__OTHER__' END AS product_group,
            SUM(amount_units), SUM(quantity), COUNT(*)
            FROM paid_merchandise_sales GROUP BY month,country,product_group
            ORDER BY month,country,product_group""".format(",".join("?" for _ in codes))
        sales=db.execute(query,codes).fetchall()
    actual=[sum(r[i] for r in sales) for i in (3,4,5)]
    paid=expected["paid_merchandise"]
    assert actual==[int(Decimal(paid["amount_gbp"])*10000),paid["units"],paid["rows"]],actual
    for month in expected["monthly_paid_merchandise"]:
        subset=[r for r in sales if r[0]==month["month"]]
        assert [sum(r[i] for r in subset) for i in (3,4,5)]==[int(Decimal(month["amount_gbp"])*10000),month["units"],month["rows"]]
    return sales,[(code,code+" · "+(desc or "Unlabelled product")) for code,desc,_ in top]+[("__OTHER__","Other paid merchandise")]
def build(out, warehouse):
    sales, products=read_warehouse(warehouse)
    research=read("research_report.json"); scenarios=read("research_scenarios.json")
    weeks={}
    with (ROOT/"results"/"backtest_predictions.csv").open() as f:
        for r in csv.DictReader(f):
            key=(r["fold"].title(),r["origin"])
            a=float(r["actual"]); m=float(r["q50"]); h=float(r["emp_q50"]); b=float(r["rolling_mean"])
            row=weeks.setdefault(key,[0,0,0.,0.,0.,0.,0,0.])
            for i,v in enumerate([1,int(a),m,abs(a-m),abs(a-h),abs(a-b),int(float(r["lower"])<=a<=float(r["upper"])),float(r["upper"])-float(r["lower"])]):
                row[i]+=v
    forecast=[(*k,*v) for k,v in sorted(weeks.items())]
    n=sum(r[2] for r in forecast)
    assert n==research["observations"]
    for index,metric in [(5,"q50"),(6,"emp_q50"),(7,"rolling_mean")]:
        assert abs(sum(r[index] for r in forecast)/n-research["point_metrics"][metric]["mae"])<1e-7
    assert abs(sum(r[8] for r in forecast)/n-research["interval"]["coverage"])<1e-10
    decisions=[]; scenario_dim=[]
    for key,s in scenarios.items():
        ratio,capacity,fee=map(int,key.split(":"))
        label=f"{ratio}:1 | {capacity}% | fee {fee}"
        scenario_dim.append((label,ratio,capacity,fee))
        for fold,policies in s["folds"].items():
            for k,p in policies.items():
                decisions.append((label,fold.title(),p["label"],p["total_cost"],p["holding_cost"],p["shortage_cost"],p["review_cost"],p["fulfilled"],p["demand"],p["unmet"],p["reviews"],p["observations"]))
        for k,p in s["aggregate"].items():
            for j,field in enumerate(["total_cost","holding_cost","shortage_cost","review_cost","fulfilled","demand","unmet","reviews","observations"],3):
                assert sum(r[j] for r in decisions if r[0]==label and r[2]==p["label"])==p[field]
    model_tables=[]; relations=[]; tables={}
    def table(name, cols, rows, measures=(), hidden=False, hidden_cols=()):
        rows=[list(r) for r in rows]
        tables[name]={"columns":cols,"rows":rows}
        # Native Power Query: portable, compressed, embedded aggregate data. No external connections.
        data=json.dumps(rows, separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
        compressor=zlib.compressobj(9,wbits=-15)
        blob=base64.b64encode(compressor.compress(data)+compressor.flush()).decode()
        chunks=[blob[i:i+2000] for i in range(0,len(blob),2000)]
        names=[c[0] for c in cols]
        mtypes={"string":"type text","int64":"Int64.Type","double":"type number"}
        m=["let", "    Encoded = Text.Combine({"+", ".join(json.dumps(c) for c in chunks)+"}),",
          "    Rows = Json.Document(Binary.Decompress(Binary.FromText(Encoded, BinaryEncoding.Base64), Compression.Deflate)),",
          "    Source = Table.FromRows(Rows, {"+", ".join(json.dumps(x) for x in names)+"}),",
          "    Typed = Table.TransformColumnTypes(Source, {"+", ".join("{"+json.dumps(c)+", "+mtypes[t]+"}" for c,t in cols)+"}, \"en-US\")","in","    Typed"]
        tc=[{"name":c,"dataType":t,"sourceColumn":c,"summarizeBy":"none","lineageTag":guid(name+"."+c),**({"isHidden":True} if c in hidden_cols else {})} for c,t in cols]
        tm=[{"name":n,"expression":exp,"formatString":fmt,"lineageTag":guid(name+"."+n)} for n,exp,fmt in measures]
        model_tables.append({"name":name,"lineageTag":guid(name),"columns":tc,"partitions":[{"name":name,"mode":"import","source":{"type":"m","expression":m}}],**({"measures":tm} if tm else {}),**({"isHidden":True} if hidden else {})})
    T="string"; I="int64"; D="double"; GBP="£#,0.00"; N="#,0"; NUM="#,0.0"; P="0.0%"
    table("Month",[("Month",T)],[(m,) for m in sorted({r[0] for r in sales})])
    table("Country",[("Country",T)],[(c,) for c in sorted({r[1] for r in sales})])
    table("Product",[("Product code",T),("Product group",T)],products,hidden_cols=("Product code",))
    table("Sales",[("Month",T),("Country",T),("Product code",T),("Amount units",I),("Units",I),("Rows",I)],sales,[
      ("Paid merchandise sales","DIVIDE(SUM('Sales'[Amount units]), 10000)",GBP),
      ("Paid units","SUM('Sales'[Units])",N),
      ("Paid sale lines","SUM('Sales'[Rows])",N),
      ("Average paid unit price","DIVIDE([Paid merchandise sales], [Paid units])",GBP),
      ("Named product sales","CALCULATE([Paid merchandise sales], KEEPFILTERS('Product'[Product code] <> \"__OTHER__\"))",GBP),
      ("Other product sales","CALCULATE([Paid merchandise sales], KEEPFILTERS('Product'[Product code] = \"__OTHER__\"))",GBP),
    ],hidden_cols=("Month","Country","Product code","Amount units","Units","Rows"))
    table("Fold",[("Fold",T)],[(x["id"].title(),) for x in research["folds"]])
    table("Forecast",[("Fold",T),("Week",T),("Evaluated rows",I),("Actual units",I),("Forecast units",D),("ML absolute error",D),("Historical absolute error",D),("Mean absolute error",D),("Covered rows",I),("Interval total width",D)],forecast,[
      ("Product-week tests","SUM('Forecast'[Evaluated rows])",N),
      ("ML MAE","DIVIDE(SUM('Forecast'[ML absolute error]), [Product-week tests])",NUM),
      ("Historical median MAE","DIVIDE(SUM('Forecast'[Historical absolute error]), [Product-week tests])",NUM),
      ("Four-week mean MAE","DIVIDE(SUM('Forecast'[Mean absolute error]), [Product-week tests])",NUM),
      ("MAE reduction vs mean","1 - DIVIDE([ML MAE], [Four-week mean MAE])",P),
      ("Interval coverage","DIVIDE(SUM('Forecast'[Covered rows]), [Product-week tests])",P),
      ("Mean interval width","DIVIDE(SUM('Forecast'[Interval total width]), [Product-week tests])",NUM),
      ("Actual paid units","SUM('Forecast'[Actual units])",N),
      ("Median forecast units","SUM('Forecast'[Forecast units])",N)
    ],hidden_cols=("Fold","Evaluated rows","Actual units","Forecast units","ML absolute error","Historical absolute error","Mean absolute error","Covered rows","Interval total width"))
    table("Scenario",[("Scenario",T),("Shortage ratio",I),("Switch capacity pct",I),("Switch fee",I)],scenario_dim)
    table("Policy",[("Policy",T)],[(p["label"],) for p in next(iter(scenarios.values()))["aggregate"].values()])
    prefix="VAR S = SELECTEDVALUE('Scenario'[Scenario], \"9:1 | 20% | fee 5\") RETURN "
    def sc(exp):return prefix+"CALCULATE("+exp+", 'Scenario'[Scenario] = S)"
    table("Decision",[("Scenario",T),("Fold",T),("Policy",T),("Total cost",I),("Holding cost",I),("Shortage cost",I),("Switch cost",I),("Fulfilled",I),("Demand",I),("Unmet",I),("Switches",I),("Observations",I)],decisions,[
      ("Selected scenario","SELECTEDVALUE('Scenario'[Scenario], \"9:1 | 20% | fee 5\")",""),
      ("Simulated total cost",sc("SUM('Decision'[Total cost])"),N),
      ("Simulated holding cost",sc("SUM('Decision'[Holding cost])"),N),
      ("Simulated shortage cost",sc("SUM('Decision'[Shortage cost])"),N),
      ("Simulated switch fees",sc("SUM('Decision'[Switch cost])"),N),
      ("Simulated fill rate",sc("DIVIDE(SUM('Decision'[Fulfilled]), SUM('Decision'[Demand]))"),P),
      ("Simulated unmet units",sc("SUM('Decision'[Unmet])"),N),
      ("Simulated switch rate",sc("DIVIDE(SUM('Decision'[Switches]), SUM('Decision'[Observations]))"),P),
    ],hidden_cols=("Scenario","Fold","Policy","Total cost","Holding cost","Shortage cost","Switch cost","Fulfilled","Demand","Unmet","Switches","Observations"))
    for fact,fc,dim,dc in [("Sales","Month","Month","Month"),("Sales","Country","Country","Country"),("Sales","Product code","Product","Product code"),("Forecast","Fold","Fold","Fold"),("Decision","Fold","Fold","Fold"),("Decision","Scenario","Scenario","Scenario"),("Decision","Policy","Policy","Policy")]:
        relations.append({"name":guid(fact+fc+dim),"fromTable":fact,"fromColumn":fc,"toTable":dim,"toColumn":dc,"crossFilteringBehavior":"oneDirection"})
    sem=out/(NAME+".SemanticModel"); report=out/(NAME+".Report"); definition=report/"definition"
    js(out/(NAME+".pbip"),schema("pbip/pbipProperties/1.0.0",{"version":"1.0","artifacts":[{"report":{"path":report.name}}],"settings":{"enableAutoRecovery":True}}))
    for folder,kind in [(sem,"SemanticModel"),(report,"Report")]:
        js(folder/".platform",schema("gitIntegration/platformProperties/2.0.0",{"metadata":{"type":kind,"displayName":NAME},"config":{"version":"2.0","logicalId":guid(kind)}}))
    js(sem/"definition.pbism",schema("item/semanticModel/definitionProperties/1.0.0",{"version":"4.2","settings":{"qnaEnabled":False}}))
    js(sem/"model.bim",{"name":NAME,"compatibilityLevel":1600,"model":{"culture":"en-US","defaultPowerBIDataSourceVersion":"powerBI_V3","sourceQueryCulture":"en-US","tables":model_tables,"relationships":relations,"annotations":[{"name":"PBI_QueryOrder","value":json.dumps([t["name"] for t in model_tables])},{"name":"__PBI_TimeIntelligenceEnabled","value":"0"}]}})
    js(report/"definition.pbir",schema("item/report/definitionProperties/2.0.0",{"version":"4.0","datasetReference":{"byPath":{"path":"../"+sem.name}}}))
    js(definition/"version.json",report_schema("versionMetadata/1.0.0",{"version":"2.0.0"}))
    theme="CertaintyEdge-"+guid("theme")+".json"
    js(report/"StaticResources"/"RegisteredResources"/theme,{"name":"CertaintyEdge","dataColors":["#167B70","#244A63","#D3A24B","#859AA7","#C87355","#8786A8"],"background":"#F5F8F8","foreground":"#173C45","tableAccent":"#167B70"})
    js(definition/"report.json",report_schema("report/3.1.0",{"themeCollection":{"customTheme":{"name":theme,"reportVersionAtImport":{"visual":"2.5.0","report":"3.1.0","page":"2.3.0"},"type":"RegisteredResources"}},"resourcePackages":[{"name":"RegisteredResources","type":"RegisteredResources","items":[{"name":theme,"path":theme,"type":"CustomTheme"}]}],"settings":{"defaultDrillFilterOtherVisuals":True,"useEnhancedTooltips":True}}))
    page_ids=[]
    def page(label):
        pid="ReportSection"+ident(label,24); page_ids.append(pid); p=definition/"pages"/pid
        js(p/"page.json",report_schema("page/2.3.0",{"name":pid,"displayName":label,"displayOption":"FitToPage","height":720,"width":1280}))
        return p
    def field(table,col,measure=False):
        return {"field":{"Measure" if measure else "Column":{"Expression":{"SourceRef":{"Entity":table}},"Property":col}},"queryRef":table+"."+col,"nativeQueryRef":col,"active":True}
    def col(a,b):return field(a,b)
    def measure(a,b):return field(a,b,True)
    def literal(v):return {"expr":{"Literal":{"Value":v}}}
    def visual(p,title,typ,xy,roles=None,sort=None,objects=None):
        x,y,w,h=xy; vid=ident(p.name+title); idx=len(list((p/"visuals").glob("*/visual.json")))+1
        v={"visualType":typ}
        if roles:
            v["query"]={"queryState":{k:{"projections":v} for k,v in roles.items()}}
            if sort:v["query"]["sortDefinition"]={"sort":[{"field":sort[0]["field"],"direction":sort[1]}]}
        if objects:v["objects"]=objects
        if typ!="textbox":
            v["visualContainerObjects"]={"title":[{"properties":{"show":literal("true"),"text":literal("'"+title.replace("'","''")+"'")}}]}
        js(p/"visuals"/vid/"visual.json",report_schema("visualContainer/2.9.0",{"name":vid,"position":{"x":x,"y":y,"width":w,"height":h,"z":idx*1000,"tabOrder":idx*1000},"visual":v}))
    def text(p,title,subtitle):
        visual(p,title,"textbox",(20,8,1240,80),objects={"general":[{"properties":{"paragraphs":[{"textRuns":[{"value":title,"textStyle":{"fontFamily":"Segoe UI Semibold","fontSize":"28px","color":"#173C45"}}]},{"textRuns":[{"value":subtitle,"textStyle":{"fontFamily":"Segoe UI","fontSize":"15px","color":"#47676E"}}]}]}}]})
    def cards(p,t,labels):
        width=(1240-12*(len(labels)-1))//len(labels)
        for i,m in enumerate(labels): visual(p,m,"cardVisual",(20+i*(width+12),94,width,110),{"Data":[measure(t,m)]})
    def slicer(p,title,t,c,xy,single=False):
        visual(p,title,"slicer",xy,{"Values":[col(t,c)]},objects={"selection":[{"properties":{"singleSelect":literal("true" if single else "false")}}]})
    def chart(p,title,typ,xy,category,ys,sort=None):
        visual(p,title,typ,xy,{"Category":[category],"Y":ys},sort)
    p=page("Commercial overview")
    text(p,"CertaintyEdge | Commercial overview","Paid merchandise only · gross positive sales before returns · Dec 2009–Dec 2011 (partial final month)")
    cards(p,"Sales",["Paid merchandise sales","Paid units","Paid sale lines","Average paid unit price"])
    slicer(p,"Month","Month","Month",(20,218,210,232))
    slicer(p,"Country","Country","Country",(20,460,210,240))
    chart(p,"Monthly paid merchandise sales (GBP)","lineChart",(246,218,1014,241),col("Month","Month"),[measure("Sales","Paid merchandise sales")],(col("Month","Month"),"Ascending"))
    chart(p,"Markets by paid merchandise sales (GBP)","barChart",(246,472,1014,228),col("Country","Country"),[measure("Sales","Paid merchandise sales")],(measure("Sales","Paid merchandise sales"),"Descending"))
    p=page("Product portfolio")
    text(p,"CertaintyEdge | Product portfolio","15 highest-value products across full history; all other paid products remain in the Other group.")
    cards(p,"Sales",["Paid merchandise sales","Named product sales","Other product sales"])
    slicer(p,"Month","Month","Month",(20,218,225,233))
    slicer(p,"Country","Country","Country",(20,462,225,238))
    chart(p,"Named products ranked by paid sales","barChart",(258,218,1002,482),col("Product","Product group"),[measure("Sales","Named product sales")],(measure("Sales","Named product sales"),"Descending"))
    p=page("Forecast quality")
    text(p,"CertaintyEdge | Forecast quality","Three disjoint 2011 test windows · weekly paid units · nominal 80% interval · lower MAE is better")
    cards(p,"Forecast",["Product-week tests","ML MAE","MAE reduction vs mean","Interval coverage"])
    slicer(p,"Evaluation window","Fold","Fold",(20,218,230,180))
    chart(p,"Forecast MAE by test window","clusteredColumnChart",(265,218,995,222),col("Fold","Fold"),[measure("Forecast",m) for m in ["ML MAE","Historical median MAE","Four-week mean MAE"]])
    chart(p,"Weekly observed and summed median forecasts","lineChart",(265,452,995,248),col("Forecast","Week"),[measure("Forecast","Actual paid units"),measure("Forecast","Median forecast units")],(col("Forecast","Week"),"Ascending"))
    p=page("Inventory decisions")
    text(p,"CertaintyEdge | Inventory policy comparison","Hypothetical cost units, not real GBP savings. Select a scenario; default 9:1 shortage ratio, 20% switch cap, fee 5.")
    slicer(p,"Scenario (ratio | cap | fee)","Scenario","Scenario",(20,94,292,350),True)
    slicer(p,"Test window","Fold","Fold",(20,456,292,244))
    chart(p,"Total simulated cost by policy","barChart",(326,94,934,290),col("Policy","Policy"),[measure("Decision","Simulated total cost")],(measure("Decision","Simulated total cost"),"Ascending"))
    visual(p,"Policy outcomes","tableEx",(326,397,934,303),{"Values":[col("Policy","Policy")]+[measure("Decision",m) for m in ["Simulated total cost","Simulated fill rate","Simulated unmet units","Simulated switch rate","Simulated switch fees"]]})
    js(definition/"pages"/"pages.json",report_schema("pagesMetadata/1.1.0",{"pageOrder":page_ids,"activePageName":page_ids[0]}))
    js(out/"data_manifest.json",{"source_sha256":read("warehouse_report.json")["source_sha256"],"grain":"Month × country × 15 named product codes or Other; no transaction or customer identifiers","tables":{k:len(v["rows"]) for k,v in tables.items()},"sales_amount_units":sum(r[3] for r in sales),"sales_paid_units":sum(r[4] for r in sales),"sales_paid_rows":sum(r[5] for r in sales),"forecast_observations":n,"scenario_count":len(scenario_dim)})
    # Audit-friendly plain text SQL is in this generator; the model contains the complete compressed aggregate snapshot.
    print(f"Created {len(page_ids)} pages and {len(list(definition.glob('pages/*/visuals/*/visual.json')))} visuals; {len(sales)} sales aggregate rows, {len(decisions)} policy results; totals reconciled.")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warehouse",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=ROOT/"bi")
    args=parser.parse_args()
    build(args.output,args.warehouse)
