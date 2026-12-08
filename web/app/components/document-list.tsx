import type { Collection } from "../types";
import { basename } from "../format";

type Props = {collection?:Collection; docId:string; loading:boolean; onSelect:(id:string)=>void};

export function DocumentList({collection,docId,loading,onSelect}:Props) {
  return <aside className="card documents"><div className="panel-head"><h3>{collection?.analysis_mode==="collection"?"Artículos":"Documentos"}</h3><span className="count">{collection?.paper_count??0}</span></div>
          {collection?.dossiers.length?<ul>{collection.dossiers.map(item=><li key={item.dossier}><button title={item.paper_id} aria-current={docId===item.dossier?"true":undefined} onClick={()=>onSelect(item.dossier)}>
            <span className="doc-icon" aria-hidden="true">▤</span><span className="filename">{basename(item.paper_id)}</span></button></li>)}</ul>:<p className="empty">{loading?"Cargando…":"Sin documentos analizados."}</p>}
          <div className="model"><small>MODELO LOCAL</small><b className="filename" title={collection?.model??undefined}>{collection?.model??"Sin inferencia en este análisis"}</b></div>
        </aside>;
}
