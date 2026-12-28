"""Extract the embedded aggregate Power BI snapshot to CSV for alternative BI imports."""
from pathlib import Path
import argparse,base64,csv,json,re,zlib
ROOT=Path(__file__).resolve().parents[1]
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=ROOT/"bi_csv")
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    model=json.loads((ROOT/"bi/CertaintyEdge BI.SemanticModel/model.bim").read_text())
    for table in model["model"]["tables"]:
        chunks=json.loads("["+re.search(r"Encoded = Text.Combine\(\{(.*?)\}\)","\n".join(table["partitions"][0]["source"]["expression"])).group(1)+"]")
        data=json.loads(zlib.decompress(base64.b64decode("".join(chunks)),-15))
        with (args.output/(table["name"]+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.writer(f);writer.writerow([c["name"] for c in table["columns"]]);writer.writerows(data)
    print("Exported",len(model["model"]["tables"]),"aggregate tables to",args.output)
