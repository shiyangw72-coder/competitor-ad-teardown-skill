"""Optional private continuation for bounded paid queries. Never infer a next cursor."""
from pathlib import Path
import json
import os
import normalize_ads as n
import research

def options(p):
    p.add_argument("--state",type=Path,help="private continuation file, never distribute")
    p.add_argument("--resume",action="store_true",help="continue to a higher cumulative page limit")
    p.add_argument("--profile",type=Path,help="profile for incremental yield and early stop")

def configured(args):
    if args.state and args.state.resolve()==args.out.resolve():
        raise ValueError("Separate private and public outputs")
    return Session(args.state,args.resume,research.profile(args.profile))

class Session:
    def __init__(self,path=None,resume=False,cfg=None):
        self.path=path
        self.resume=resume
        self.cfg=cfg or {}
        self.urls={}
        self.cursors=set()
        self.next=None
        self.lock=None

    def begin(self,result,limit,token):
        self.scope=n.digest([result["observed_at"],result["platform"],result["filters"],self.cfg])
        p=self.path
        if self.resume:
            if not p or not p.is_file() or p.is_symlink():
                raise ValueError("Missing private state. A new search may repeat paid pages.")
            d=research.read(p)
            if d.get("scope")!=self.scope or d.get("phase") not in ("page_limit","review_candidates"):
                raise ValueError("Changed, expired, stopped or interrupted query. Check usage before restarting.")
            old=d["public"]
            if not isinstance(d.get("urls"),dict) or not isinstance(d.get("seen"),list):
                raise ValueError("Invalid continuation record")
            if (old["filters"]!=result["filters"] or old["status"]!="ok" or not old["truncated"]
                    or not 0<len(old["pages"])<limit or token in json.dumps(d,ensure_ascii=False)):
                raise ValueError("Invalid state or cumulative page limit")
            self.next=d.get("next")
            self.cursors=set(d["seen"])
            if result["platform"]=="meta" and (not self.next or self.next in self.cursors):
                raise ValueError("No fresh cursor. Restarting could duplicate charges.")
            self.urls=d["urls"]
            result.update(old)
            result.pop("stop_reason",None)
        elif p and (p.exists() or p.is_symlink()):
            raise ValueError("Existing state. Use --resume only after checking usage.")
        if p:
            self.lock=p.with_name(p.name+".lock")
            try:
                fd=os.open(self.lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                os.close(fd)
            except FileExistsError:
                raise ValueError("Concurrent or interrupted. Reconcile charges before removing lock.") from None
            if (self.resume and research.read(p)!=d) or (not self.resume and p.exists()):
                self.lock.unlink()
                raise ValueError("State changed. Refusing replay.")
        result["page_limit"]=limit
        return len(result["pages"])+1

    def store(self,result,phase):
        if self.path:
            from scavio import save
            save(self.path,dict(scope=self.scope,phase=phase,public=result,seen=sorted(self.cursors),
                                next=self.next,urls=self.urls))

    def finish(self,result):
        if self.path:
            self.store(result,result.get("stop_reason","interrupted"))
            self.lock.unlink()

    def capture(self,obj):
        if not self.path:
            return
        if isinstance(obj,dict):
            for k,v in obj.items():
                if k in ("snapshot","cards","images","videos","video_info","video","image","data","ads","list","materials","cover","landing_page") or "url" in k or k=="src":
                    self.capture(v)
        elif isinstance(obj,list):
            for v in obj:
                self.capture(v)
        elif isinstance(obj,str) and obj.startswith("https://") and n.clean_url(obj):
            self.urls[n.clean_url(obj)]=obj

    def measure(self,result):
        usage=result["pages"][-1]
        rows=n.normalize(result["data"],n.parse_date(result["observed_at"]))
        research.brand_groups(rows,self.cfg)
        by_page={}
        for r in rows:
            label,_=research.classify(r,self.cfg)
            by_page.setdefault(str(r["source_page"]),[]).append((r,label))
        batch=by_page.get(str(usage["page"]),[])
        candidates=[r for items in by_page.values() for r,label in items if label=="direct"]
        groups=len(n.dedupe(candidates))
        brands=len({r["brand_cluster"] for r in candidates if r["publisher"]})
        verified=len({r["verified_entity"] for r in candidates if r["verified_entity"]})
        prev=result["pages"][-2] if len(result["pages"])>1 else {}
        usage.update(candidate_groups=groups,brand_clusters=brands,verified_entities=verified,
                     new_groups=groups-prev.get("candidate_groups",0),net_brands=brands-prev.get("brand_clusters",0),
                     net_entities=verified-prev.get("verified_entities",0),
                     catalogs=sum(label=="catalog" for _,label in batch),
                     off_target=sum(label in ("exclude","adjacent") for _,label in batch),
                     undecided=sum(label=="unknown" for _,label in batch))
        if not self.cfg.get("include"):
            return
        if usage["catalogs"]*2>len(batch):
            return "refine_catalog"
        if usage["off_target"]*2>len(batch)-usage["catalogs"]:
            return "refine_noise"
        if groups>=self.cfg.get("goal_groups",30) and brands>=self.cfg.get("goal_brands",5):
            return "review_candidates"
        if prev and usage["new_groups"]<=0 and prev.get("new_groups",1)<=0:
            return "low_yield"

