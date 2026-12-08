import type { Reference } from "../types";
import { basename, location, number } from "../format";

const labels:Record<string,[string,string]> = {
  "Verified":["Verificada","good"], "Contradicted":["Contradicha","bad"],
  "Cannot be assessed":["No evaluable","neutral"],
  "Supported":["Respaldo preliminar","warn"], "Partially supported":["Respaldo parcial","warn"],
  "Not supported":["Discrepancia preliminar","warn"]
};
export function Badge({verdict}:{verdict:string}) {
  const [label,tone]=labels[verdict]??[verdict,"neutral"];
  return <span className={"badge "+tone}>{label}</span>;
}
export function ReferenceCard({refData:r,excerpt}:{refData:Reference;excerpt?:string}) {
  return <div className="reference">
    <div className="source-meta"><b className="filename" title={r.file}>{basename(r.file)}</b>{location(r)&&<span>{location(r)}</span>}</div>
    {excerpt&&<blockquote>{excerpt}</blockquote>}
    {!!r.cells?.length&&<div className="scroll-table" tabIndex={0} aria-label="Celdas de evidencia"><table><thead><tr><th>Línea</th><th>Columna</th><th>Valor</th></tr></thead><tbody>
      {r.cells.map((c,i)=><tr key={i}><td>{c.line}</td><td>{c.column}</td><td>{number(c.value)}</td></tr>)}
    </tbody></table></div>}
    {r.sha256&&<small className="digest" title={r.sha256}>SHA-256 {r.sha256.slice(0,16)}…</small>}
  </div>;
}
