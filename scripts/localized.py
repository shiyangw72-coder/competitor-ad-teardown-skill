"""English and Spanish rendering of validated fields. Do not translate quoted evidence."""
import normalize_ads as n
import evidence

def render(lang,task,plan,snap,checks,bank,targets,copies,prepared,seen,counts,sections,draft):
    es=lang=="es"
    def t(en,spanish):
        return spanish if es else en
    def text(*args):
        return " · ".join(n.md(a if a not in (None,"") else "—") for a in args)
    def source(a):
        return text(a["origin"].split("-",1)[-1],t("record","registro")+" "+str(a["row"]),
                    a["platform"],a["country"],a["id"],a["publisher"],a["observed_at"])
    names={"copy":t("Competitor copy","Anuncios de la competencia"),"media":t("Creative review","Revisión de creatividades"),
           "full":t("Competitor ad analysis","Análisis de anuncios"),"market":t("Market sample","Muestra de mercado")}
    lines=["# "+text(names[task],checks["profile"].get("product"),snap["as_of"],plan["reviewer"]),"",
       t("Evidence links checked locally. The reviewer is responsible for interpretation. No account changes.",
         "Referencias verificadas localmente. La interpretación corresponde al revisor. No se modificó ninguna cuenta."),"",
       t("Only the observed sample is described. It cannot establish targeting, profitability or continuous spend.",
         "La muestra observada no permite verificar la segmentación, la rentabilidad ni el gasto continuo."),""]
    if any(n.scavio_record(a) for a in targets):
        lines+=[t("Third-party data. Original platform not verified.","Datos de terceros. Plataforma original sin verificar."),""]
    if checks["coverage_limited"] or not checks["coverage_confirmed"]:
        lines+=[t("Limited or unconfirmed coverage. No market ranking.","Cobertura limitada o sin confirmar. Sin clasificación de mercados."),""]
    for item in plan.get("copies",[]):
        ref=item["ref"]
        b=bank[ref]
        a=copies[ref]
        lines+=["## "+ref+" · "+source(a),"",text(a["source_url"] or t("File evidence","Fuente local"),a["source_type"]),
          text(t("Start","Inicio"),a["start_date"],t("Title","Título"),b["title"],"CTA",b["cta"]),
          t("Status at cutoff unknown.","Estado en la fecha de corte desconocido.") if a["stale_observation"]
          else text(t("Active at observation","Activo durante la observación"),a["is_active"]),"",
          text(t("Copy","Texto") if b["excerpt_field"]=="body" else t("Title","Título"),
               t("Version","Versión"),b["excerpt_version"],t("Card","Tarjeta"),b["excerpt_card"]),n.md(b["excerpt"]),""]
        if not item.get("same_language"):
            lines +=[text(t("Meaning","Traducción"),item["translation"]),""]
        lines +=[text(t("Structure","Estructura"),item["structure"]),text(t("Risk","Riesgo"),item["risk"]),""]
    lines+=["## "+t("Sampling","Muestreo"),"",text(t("Input","Entradas"),sum(i["raw"] for i in snap["inputs"]),
            t("Rejected","Rechazados"),len(snap["rejected"]),"ID",snap["unique_ad_ids"])]
    for q in snap["queries"]:
        lines+=["- "+text(q["origin"].split("-",1)[-1],q.get("keyword"),t("Pages recorded","Páginas registradas"),
            len(q["pages"]) if isinstance(q.get("pages"),list) else q.get("pages"),q.get("stop_reason"),t("Cost","Coste"),q.get("cost"),t("Balance","Saldo"),q.get("remaining"))]
    for q in checks["keywords"]:
        lines+=["- "+text(q["country"],q["platform"],q["keyword"],q["decision"],t("Noise","Ruido"),
                        f'{q["after"]["noise"]}/{q["after"]["assessed"]}')]
    stages=dict(older_observation=t("Older observations","Observaciones anteriores"),catalog=t("Catalog","Catálogo"),status_or_date=t("Status or date missing","Falta estado o fecha"),
            isolated_query=t("Isolated","Aislados"),unreviewed=t("Unreviewed","Sin revisar"),
            irrelevant=t("Off target","Fuera de alcance"),verified=t("Reviewed active","Activos revisados"))
    for m in checks["verified_markets"]:
        lines+=["","### "+text(m["country"],m["platform"],t("Groups","Grupos"),m["groups"]),
            text(*(stages[k]+" "+str(v) for k,v in m["stages"].items())),
            text(t("Entities","Entidades"),m["entities"],t("Dated groups","Grupos con fecha"),m["dated"],
                 t("Median observed days","Mediana de días observados"),m["median"],"≥90",m["long"])]
        if m["ranking_blocks"]:
            lines += [t("Not eligible for ranking. See sampling.json for the checks.","Sin clasificación. Consulte los controles de sampling.json.")]
        for k,v in m["seasons"].items():
            lines+=["- "+text(t("Seasonal signal","Señal estacional") if k=="flagged" else t("Unmarked","Sin marca"),v["dated"],v["median"])]
    for g in checks["associated_pages"]:
        lines+=["- "+text(t("Possible overlap","Posible vinculación"),*g["names"])]
    if task=="market":
        lines+=["",n.md(plan["comparability"])]
    for claim in plan.get("commonalities",[]):
        rows=[copies.get(ref) or next(a for a in targets if evidence.code(a)==ref) for ref in claim["refs"]]
        lines+=["",text(claim["finding"],t("Entities","Entidades"),len({a["verified_entity"] for a in rows}))]
        for a in rows:
            lines+=["- "+source(a)+" · "+text(evidence.code(a),a["entity_id"],a["entity_basis"])]
    if task in ("media","full"):
        lines+=["","## "+t("Creative review","Revisión de creatividades"),""]
        for key,en,sp in [("image","Independent images","Imágenes independientes"),("cover","Video covers","Portadas de vídeo"),("video","Videos","Vídeos"),("landing","Pages","Páginas")]:
            lines+=["- "+text(t(en,sp),t("Prepared","Preparados"),prepared[key],t("Reviewed","Revisados"),counts[key])]
        lines+=["- "+text(t("Downloaded","Descargas"),prepared["downloaded"],t("Local files","Archivos locales"),prepared["local"],
                           t("Frames","Fotogramas"),prepared["frames"],t("Failed","Fallos"),prepared["failed"])]
        lines+=["- "+text(t("Audio reviewed","Audios escuchados"),counts["listened"])]
        for x,note in seen:
            lines+=["",text(x["key"],x["id"],x["accessed"],note["reviewer"]),n.md(note["observation"])]
            original=next(a for a in targets if a["origin"]==x["origin"] and a["row"]==x["row"])
            lines.append(text(original["publisher"],original["source_url"]))
            if original.get("verified_entity"):
                lines.append(text(original["entity_id"],original["entity_basis"]))
            if x["kind"]=="landing":
                lines+=[text(x["final_url"],note["quote"],note["first_screen"],note["action"],note["destination"])]
            if x["kind"]=="video":
                lines+=[text(t("Frame times (s)","Fotogramas (s)"),note["frame_times"]),
                        text(note["listen"],note["heard"]) if note.get("listen") else t("Audio not reviewed","Audio sin revisar")]
    if task=="full":
        fields=t("Hook|Body|Title|Description|CTA|Rationale|Hypothesis","Gancho|Texto|Título|Descripción|CTA|Motivo|Hipótesis").split("|")
        for i,d in enumerate(plan["drafts"],1):
            lines+=["","## "+text(t("Original draft","Borrador original"),i,d["ref"]),""]
            lines+=["- "+text(label,d[k]) for k,label in zip(draft,fields)]
        for k,label in zip(sections,t("Objective|Audience|Creative test|Budget|Scaling|Follow-up",
                                  "Objetivo|Público|Prueba creativa|Presupuesto|Ampliación|Seguimiento").split("|")):
            lines+=["","### "+label,""]+["- "+n.md(plan["advice"][k][field]) for field in sections[k][1]]
        for source_name,value in checks["profile"].get("facts",{}).items():
            lines+=["- "+text(source_name,value)]
    return lines+["","## "+t("Limitations and next step","Limitaciones y próximo paso"),"",n.md(plan["limitations"]),"",n.md(plan["next_step"]),""]

