import type { Archive } from "../types";
import { basename } from "../format";

type Props = {archive:Archive; folder:string; selection:string[]; pending:boolean;
  setFolder:(folder:string)=>void; onChangeSelection:(path:string,checked:boolean)=>void; onProcess:()=>void; onAudit:()=>void};

export function ZipExplorer({archive,folder,selection,pending,setFolder,onChangeSelection,onProcess,onAudit}:Props) {
  const prefix=folder?folder+"/":"";
  const display=archive.files.filter(x=>x.path.startsWith(prefix));
  const folders=[...new Set(display.flatMap(x=>{const rel=x.path.slice(prefix.length);return rel.includes("/")?[rel.split("/")[0]]:[];}))].sort();
  const visible=display.filter(x=>!x.path.slice(prefix.length).includes("/"));
  return <div className="explorer">
          <div className="explorer-head"><div className="filename" title={archive.name}><strong>{archive.name}</strong></div><span>{archive.files.length} archivos</span></div>
          <nav aria-label="Carpetas del ZIP"><button onClick={()=>setFolder("")}>Raíz</button>{folder.split("/").filter(Boolean).map((part,i)=><button key={i} className="filename" title={part} onClick={()=>setFolder(folder.split("/").slice(0,i+1).join("/"))}>{part}</button>)}</nav>
          <ul>{folders.map(name=><li key={name}><button className="filename" title={name} onClick={()=>setFolder(prefix+name)}>▸ {name}</button></li>)}
          {visible.map(item=><li key={item.path}><label title={item.path}><input type="checkbox" disabled={pending||(!selection.includes(item.path)&&selection.length>=12)} checked={selection.includes(item.path)} onChange={e=>onChangeSelection(item.path,e.target.checked)}/><span className="filename">{basename(item.path)}</span><small>{Math.max(1,Math.round(item.size/1024))} KB</small></label></li>)}</ul>
          <div className="upload-actions">
            <button className="primary" disabled={pending} onClick={onAudit}>Auditar ZIP completo</button>
            <button disabled={pending||!selection.length} onClick={onProcess}>Revisar selección ({selection.length}/12)</button>
          </div>
          <p className="muted">Para el mismo análisis que la CLI, audita el ZIP completo. Revisar la selección trata los archivos como documentos individuales.</p>
        </div>;
}
