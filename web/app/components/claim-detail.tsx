import type { RefObject } from "react";
import type { Claim, ClaimFilter } from "../types";
import { number } from "../format";
import { Badge, ReferenceCard } from "./evidence";

type Props = {claim?:Claim; docId:string; filter:ClaimFilter; detail:RefObject<HTMLElement|null>};

export function ClaimDetail({claim,docId,filter,detail}:Props) {
  const deterministic=claim?.verification!=="model_judgment"&&claim?.reported!=null;
  const original=claim?.claim_source.excerpt||(deterministic?claim?.statement:undefined);
  const preliminary=claim?.preliminary_assessment??claim?.verdict;
  const modelNote=preliminary==="Supported"?"El modelo encontró respaldo preliminar.":
    preliminary==="Partially supported"?"El modelo encontró respaldo parcial.":
    preliminary==="Not supported"?"El modelo señaló una posible discrepancia.":"";
  return <section className="card detail" ref={detail}><div className="panel-head"><h3>Detalle del hallazgo</h3>{filter!=="gaps"&&claim&&<Badge verdict={claim.verdict}/>}</div>
          {filter==="gaps"?<div className="detail-body"><h4>Errores y avisos del documento</h4><p className="muted">Estos mensajes describen límites del análisis o datos faltantes. No son veredictos sobre las afirmaciones.</p></div>
          :claim?<div className="detail-body" key={claim.id+docId}>
            <section><span className="eyebrow">{deterministic?"COMPROBACIÓN NUMÉRICA":"EVALUACIÓN DEL MODELO"}</span><h4>{claim.statement}</h4></section>
            {claim.verification_basis==="direct_table_match"&&<p className="muted">Verificada por respaldo directo. La cifra coincide con la fuente; no hubo recálculo.</p>}
            {claim.verification_basis==="deterministic_recalculation"&&<p className="muted">Veredicto basado en un recálculo.</p>}
            {claim.verification==="model_judgment"&&claim.verdict!=="Verified"&&claim.verdict!=="Contradicted"&&modelNote&&
              <p className="muted">{modelNote} No equivale a una verificación ni a una contradicción.</p>}
            {claim.reported!=null&&<div className="compare"><div><small>Reportado</small><strong>{number(claim.reported)}</strong></div><div><small>Recalculado</small><strong>{claim.recalculated==null?"Sin verificar":number(claim.recalculated)}</strong></div></div>}
            <section className="original"><h4>Afirmación original</h4>
              <p className="muted">{deterministic?"Texto literal identificado en el documento.":"Pasaje fuente citado por el modelo. La afirmación de arriba puede estar resumida."}</p>
              <ReferenceCard refData={claim.claim_source} excerpt={original}/>
              {!original&&<p className="muted">Este análisis no guardó una transcripción literal del pasaje.</p>}
            </section>
            <section className="evidence"><h4>Evidencia de verificación <span className="count">{claim.evidence.length}</span></h4>
              {claim.invalid_reference_rejected&&<p className="notice">El modelo citó referencias inválidas. Se descartaron y el hallazgo quedó sin verificar.</p>}
              {claim.direct_confirmation&&<ReferenceCard refData={claim.direct_confirmation} excerpt={claim.direct_confirmation.excerpt}/>}
              {claim.evidence.length?claim.evidence.map((r,i)=><ReferenceCard key={i} refData={r} excerpt={r.excerpt}/>):<p className="muted">Este análisis no aportó evidencia independiente.</p>}
            </section>
          </div>:<p className="empty">Selecciona una afirmación para ver su texto original y su evidencia.</p>}
        </section>;
}
