import type { Claim, ClaimFilter } from "../types";
import { Badge } from "./evidence";

type Props = {claims:Claim[]; flagged:Claim[]; filtered:Claim[]; gaps:string[]; claim?:Claim;
  filter:ClaimFilter; setFilter:(filter:ClaimFilter)=>void; onSelect:(id:string)=>void};

export function ClaimList({claims,flagged,filtered,gaps,claim,filter,setFilter,onSelect}:Props) {
  return <section className="card findings"><div className="panel-head"><h3>Afirmaciones</h3><span className="count">{claims.length}</span></div>
          <div className="filters" role="group" aria-label="Filtrar resultados">
            <button aria-pressed={filter==="all"} onClick={()=>setFilter("all")}>Todas <span>{claims.length}</span></button>
            <button aria-pressed={filter==="flagged"} onClick={()=>setFilter("flagged")}>Por revisar <span>{flagged.length}</span></button>
            <button aria-pressed={filter==="gaps"} onClick={()=>setFilter("gaps")}>Errores y avisos <span>{gaps.length}</span></button>
          </div>
          {filter==="gaps"?gaps.length?<ul className="gaps">{gaps.map((gap,i)=><li key={i}>{gap}</li>)}</ul>:<p className="empty">Sin errores ni avisos en este informe.</p>
          :filtered.length?<ul className="claims">{filtered.map(c=><li key={c.id}><button aria-pressed={c.id===claim?.id} onClick={()=>onSelect(c.id)}>
             <span className="claim-meta"><b>{c.id}</b><Badge verdict={c.verdict}/></span><span className="claim-preview">{c.statement}</span>
          </button></li>)}</ul>:<p className="empty">{filter==="flagged"?"No hay afirmaciones pendientes de revisión.":"No se extrajeron afirmaciones verificables."}{filter==="all"&&gaps.length>0&&<> <button className="link" onClick={()=>setFilter("gaps")}>Ver errores y avisos</button></>}</p>}
        </section>;
}
