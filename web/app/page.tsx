"use client";
import { useEffect, useRef, useState } from "react";

type Reference = {file:string; page?:number; sheet?:number; section?:number; line?:number; excerpt?:string; sha256?:string; cells?:{line:number;column:number;value:number}[]};
type Claim = {id:string;statement:string;verdict:string;reported?:number;recalculated?:number;claim_source:Reference;evidence:Reference[];verification?:string;invalid_reference_rejected?:boolean};
type Dossier = {paper_id:string;claims:Claim[];reporting_gaps:string[]};
type Archive = {archive:string;name:string;files:{path:string;size:number}[]};
type Collection = {paper_count:number;model:string|null;dossiers:{paper_id:string;dossier:string}[]};
const labels:Record<string,[string,string]> = {
  "Supported":["Respaldada","good"], "Partially supported":["Respaldo parcial","warn"],
  "Not supported":["No respaldada","bad"], "Cannot be assessed":["No evaluable","neutral"]
};
const basename=(path:string)=>path.split(/[\\/]/).filter(Boolean).pop()??path;
const documentExtension=/\.(pdf|txt|csv|xlsx|doc|docx)$/i;
const MiB=1024*1024;
const number=(n:number)=>n.toLocaleString("en-US");
const location=(r:Reference)=>[
  r.page!=null&&"Página "+r.page,r.sheet!=null&&"Hoja "+r.sheet,
  r.section!=null&&"Sección "+r.section,r.line!=null&&"Línea "+r.line
].filter(Boolean).join(" · ");
function Badge({verdict}:{verdict:string}) {
  const [label,tone]=labels[verdict]??[verdict,"neutral"];
  return <span className={"badge "+tone}>{label}</span>;
}
function ReferenceCard({refData:r,excerpt}:{refData:Reference;excerpt?:string}) {
  return <div className="reference">
    <div className="source-meta"><b className="filename" title={r.file}>{basename(r.file)}</b>{location(r)&&<span>{location(r)}</span>}</div>
    {excerpt&&<blockquote>{excerpt}</blockquote>}
    {!!r.cells?.length&&<div className="scroll-table" tabIndex={0} aria-label="Celdas de evidencia"><table><thead><tr><th>Línea</th><th>Columna</th><th>Valor</th></tr></thead><tbody>
      {r.cells.map((c,i)=><tr key={i}><td>{c.line}</td><td>{c.column}</td><td>{number(c.value)}</td></tr>)}
    </tbody></table></div>}
    {r.sha256&&<small className="digest" title={r.sha256}>SHA-256 {r.sha256.slice(0,16)}…</small>}
  </div>;
}
export default function Viewer() {
  const [collection,setCollection]=useState<Collection>();
  const [dossier,setDossier]=useState<Dossier>();
  const [docId,setDocId]=useState("");
  const [active,setActive]=useState("");
  const [status,setStatus]=useState("");
  const [loading,setLoading]=useState(true);
  const [run,setRun]=useState("");
  const [file,setFile]=useState<File>();
  const [folderInput,setFolderInput]=useState<{name:string; files:File[]; ignored:number; bytes:number}>();
  const directoryControl=useRef<HTMLInputElement>(null);
  const [pending,setPending]=useState(false);
  const [archive,setArchive]=useState<Archive>();
  const [folder,setFolder]=useState("");
  const [selection,setSelection]=useState<string[]>([]);
  const [filter,setFilter]=useState<"all"|"flagged"|"gaps">("all");
  const [importOpen,setImportOpen]=useState(true);
  const dossierRequest=useRef(0);
  const detail=useRef<HTMLElement>(null);
  const confirmClear=useRef<HTMLDialogElement>(null);
  const workspace=useRef<HTMLDivElement>(null);
  const prefix=folder?folder+"/":"";
  const display=archive?.files.filter(x=>x.path.startsWith(prefix))??[];
  const folders=[...new Set(display.flatMap(x=>{const rel=x.path.slice(prefix.length);return rel.includes("/")?[rel.split("/")[0]]:[];}))].sort();
  const visible=display.filter(x=>!x.path.slice(prefix.length).includes("/"));
  async function select(id:string, runId=run) {
    const request=++dossierRequest.current;
    setDocId(id);setDossier(undefined);setActive("");setFilter("all");
    try {
      const response=await fetch("/api/dossiers/"+encodeURIComponent(id)+(runId?"?run="+encodeURIComponent(runId):""),{cache:"no-store"});
      if(!response.ok)throw new Error();
      const data:Dossier=await response.json();
      if(request!==dossierRequest.current)return;
      setDossier(data);setActive(data.claims[0]?.id??"");
    } catch {if(request===dossierRequest.current)setStatus("No se pudo abrir ese informe.");}
  }
  async function refresh(id=run) {
    setLoading(true);setStatus("");
    try {
      const response=await fetch("/api/collection"+(id?"?run="+encodeURIComponent(id):""),{cache:"no-store"});
      if(!response.ok)throw new Error();
      const data:Collection=await response.json();setCollection(data);
      if(data.dossiers[0])await select(data.dossiers[0].dossier,id);
      else {setDossier(undefined);setDocId("");setActive("");}
    } catch {setCollection(undefined);setDossier(undefined);setStatus(id?"No se encontró ese análisis. Selecciona un archivo o una carpeta para comenzar.":"");}
    finally {setLoading(false);}
  }
  useEffect(()=>{
    const params=new URLSearchParams(window.location.search);
    const id=params.get("run")??"";setRun(id);setImportOpen(!id||params.has("archive"));void refresh(id);
    const z=params.get("archive");
    if(z)void fetch("/api/archives/"+encodeURIComponent(z)).then(r=>r.ok?r.json():null).then(r=>{if(r)setArchive(r);}).catch(()=>{});
  },[]);
  function keepUrl(id:string, archiveId?:string) {
    const params=new URLSearchParams();
    if(id)params.set("run",id);
    if(archiveId)params.set("archive",archiveId);
    window.history.replaceState(null,"",params.size?"?"+params.toString():"/");
  }
  async function acceptRun(id:string, archiveId?:string) {
    setRun(id);keepUrl(id,archiveId);await refresh(id);setImportOpen(false);
    requestAnimationFrame(()=>workspace.current?.scrollIntoView({block:"start"}));
  }
  async function clearData() {
    if(pending)return;
    confirmClear.current?.close();
    setPending(true);setStatus("Limpiando los datos guardados…");
    try {
      const response=await fetch("/api/storage/clear",{method:"POST",
        headers:{"X-EvidenceLens-Import":"1","X-EvidenceLens-Confirm":"clear"}});
      const result=await response.json();
      if(!response.ok||!result.cleared)throw new Error(typeof result.detail==="string"?result.detail:"No se pudo completar la limpieza.");
      ++dossierRequest.current;
      setCollection(undefined);setDossier(undefined);setDocId("");setActive("");setFilter("all");
      setRun("");setArchive(undefined);setFolder("");setSelection([]);setFile(undefined);setFolderInput(undefined);
      setImportOpen(true);keepUrl("");setStatus("Datos limpiados. Ya puedes iniciar otro análisis.");
    }catch(error){setStatus(error instanceof Error?error.message:"No se pudo completar la limpieza.");}
    finally{setPending(false);}
  }
  async function processSelected() {
    if(!archive||!selection.length)return;
    setPending(true);setStatus("Analizando los archivos seleccionados en tu PC…");
    try {
      const response=await fetch("/api/archives/"+encodeURIComponent(archive.archive)+"/review",{method:"POST",
        headers:{"Content-Type":"application/json","X-EvidenceLens-Import":"1"},body:JSON.stringify({paths:selection})});
      const result=await response.json();
      if(!response.ok)throw new Error(typeof result.detail==="string"?result.detail:"No se pudo analizar la selección.");
      await acceptRun(result.run,archive.archive);
    } catch(error){setStatus(error instanceof Error?error.message:"Error al procesar.");}
    finally{setPending(false);}
  }
  function chooseDirectory(list: FileList|null) {
    const all=Array.from(list??[]);
    if(!all.length)return;
    const files=all.filter(f=>documentExtension.test(f.name)).sort((a,b)=>a.webkitRelativePath.localeCompare(b.webkitRelativePath));
    const name=all[0].webkitRelativePath.split("/")[0];
    setFile(undefined);setArchive(undefined);setFolder("");setSelection([]);keepUrl(run);
    setFolderInput({name,files,ignored:all.length-files.length,bytes:files.reduce((sum,f)=>sum+f.size,0)});
    setStatus(files.length?"":"La carpeta no tiene documentos en un formato compatible.");
  }
  async function reviewDirectory() {
    if(!folderInput?.files.length)return;
    const {files,bytes}=folderInput;
    const tooLarge=files.find(f=>f.size>(/\.csv$/i.test(f.name)?256:64)*MiB);
    if(tooLarge){setStatus("El archivo "+tooLarge.name+" supera el límite por documento.");return;}
    if(files.length>500||bytes>512*MiB){setStatus("La carpeta supera 500 documentos compatibles o 512 MB. Divídela en tandas.");return;}
    setPending(true);setStatus("Analizando "+files.length+" documentos y sus subcarpetas en tu PC…");
    try {
      const manifest=new TextEncoder().encode(JSON.stringify(files.map(f=>({path:f.webkitRelativePath,size:f.size}))));
      const body=new Blob([String(manifest.byteLength)+"\n",manifest,...files],{type:"application/octet-stream"});
      const response=await fetch("/api/folder/review",{method:"POST",headers:{"X-EvidenceLens-Import":"1"},body});
      const result=await response.json();
      if(!response.ok)throw new Error(typeof result.detail==="string"?result.detail:"No se pudo analizar la carpeta.");
      await acceptRun(result.run);
    }catch(error){setStatus(error instanceof Error?error.message:"Error al analizar la carpeta.");}
    finally{setPending(false);}
  }
  async function upload() {
    if(!file)return;
    setPending(true);setStatus("Procesando el archivo en tu PC…");
    try {
      const response=await fetch("/api/import?filename="+encodeURIComponent(file.name),{
        method:"POST",headers:{"X-EvidenceLens-Import":"1"},body:file
      });
      const result=await response.json();
      if(!response.ok)throw new Error(typeof result.detail==="string"?result.detail:"No se pudo procesar el archivo.");
      if(result.archive){
        setArchive(result);setFolder("");setSelection([]);setStatus("");keepUrl(run,result.archive);return;
      }
      await acceptRun(result.run,archive?.archive);
    } catch(error){setStatus(error instanceof Error?error.message:"Error al cargar el archivo.");}
    finally{setPending(false);}
  }
  const claims=dossier?.claims??[];
  const gaps=dossier?.reporting_gaps??[];
  const flagged=claims.filter(c=>c.verdict!=="Supported");
  const filtered=filter==="flagged"?flagged:claims;
  const claim=filtered.find(c=>c.id===active)??filtered[0];
  const deterministic=claim?.verification!=="model_judgment"&&claim?.reported!=null;
  const original=claim?.claim_source.excerpt||(deterministic?claim?.statement:undefined);
  return <main>
    <header className="masthead"><div className="mast-inner"><div className="brand">
      <div className="mark" aria-hidden="true"><svg width="25" height="25" viewBox="0 0 24 24" fill="none"><circle cx="10.5" cy="10.5" r="6.5" stroke="currentColor" strokeWidth="1.75"/><path d="m15.5 15.5 4.5 4.5M7.5 11l2 2 4-5" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"/></svg></div>
      <div><strong>EvidenceLens</strong><span>Auditoría de evidencia</span></div></div>
      <span className="local"><i/> Procesamiento local</span></div></header>
    <div className="shell">
      <section className="hero"><div><span className="eyebrow">CONSOLA DE INVESTIGACIÓN</span><h1>Revisa la evidencia.</h1>
      <p>Compara lo que afirma el documento con lo que muestran los datos.</p></div>
      <button className="primary" aria-expanded={importOpen} onClick={()=>setImportOpen(!importOpen)}>{importOpen?"Ocultar carga":"Cargar archivos"}</button></section>
      {importOpen&&<section className="card intake" aria-label="Cargar documentos">
        <div className="intake-heading"><div><span className="eyebrow">01 / IMPORTACIÓN</span><h2>Cargar documentos</h2><p>Carga un archivo o una carpeta con subcarpetas. PDF, CSV, XLSX, TXT, DOC y DOCX; también puedes abrir un ZIP por separado.</p></div>
        <div className="upload-actions">
          <label className="upload-label filename" title={file?.name}><span className="filename">{file?.name??"Seleccionar archivo"}</span><input type="file" aria-label="Seleccionar archivo" accept=".pdf,.txt,.csv,.xlsx,.doc,.docx,.zip" disabled={pending} onChange={e=>{const picked=e.target.files?.[0];if(picked){setFile(picked);setFolderInput(undefined);setStatus("");}e.target.value="";}}/></label>
          <input ref={directoryControl} hidden type="file" multiple {...{webkitdirectory:""}} aria-label="Carpeta local" disabled={pending} onChange={e=>{chooseDirectory(e.target.files);e.target.value="";}}/>
          <button disabled={pending} onClick={()=>directoryControl.current?.click()}>Seleccionar carpeta</button>
          <button className="primary" disabled={pending||(!file&&!folderInput?.files.length)} onClick={()=>void (folderInput?reviewDirectory():upload())}>{pending?"Procesando…":folderInput?"Analizar carpeta":file?.name.toLowerCase().endsWith(".zip")?"Abrir ZIP":"Analizar archivo"}</button>
        </div></div>
        {folderInput&&<div className="folder-preview"><b className="filename" title={folderInput.name}>{folderInput.name}</b><span>{folderInput.files.length} documentos en toda la carpeta · {(folderInput.bytes/MiB).toFixed(1)} MB{folderInput.ignored>0&&" · "+folderInput.ignored+" archivos no compatibles omitidos"}</span></div>}
        {archive&&<div className="explorer">
          <div className="explorer-head"><div className="filename" title={archive.name}><strong>{archive.name}</strong></div><span>{archive.files.length} archivos</span></div>
          <nav aria-label="Carpetas del ZIP"><button onClick={()=>setFolder("")}>Raíz</button>{folder.split("/").filter(Boolean).map((part,i)=><button key={i} className="filename" title={part} onClick={()=>setFolder(folder.split("/").slice(0,i+1).join("/"))}>{part}</button>)}</nav>
          <ul>{folders.map(name=><li key={name}><button className="filename" title={name} onClick={()=>setFolder(prefix+name)}>▸ {name}</button></li>)}
          {visible.map(item=><li key={item.path}><label title={item.path}><input type="checkbox" disabled={pending||(!selection.includes(item.path)&&selection.length>=12)} checked={selection.includes(item.path)} onChange={e=>setSelection(s=>e.target.checked?(s.length<12?[...s,item.path]:s):s.filter(v=>v!==item.path))}/><span className="filename">{basename(item.path)}</span><small>{Math.max(1,Math.round(item.size/1024))} KB</small></label></li>)}</ul>
          <button className="primary" disabled={pending||!selection.length} onClick={()=>void processSelected()}>Analizar selección ({selection.length}/12)</button>
        </div>}
      </section>}
      {status&&<p className="status" role="status">{status}</p>}
      <div ref={workspace} className="review-head"><div><span className="eyebrow">02 / RESULTADOS</span><h2>Panel de revisión</h2></div>
        <div className="review-actions">
          <button disabled={pending||loading} onClick={()=>void refresh()}>Actualizar</button>
          <button className="clear-action" disabled={pending||loading} onClick={()=>confirmClear.current?.showModal()}>Limpiar datos</button>
        </div>
      </div>
      <div className="workspace" aria-busy={loading}>
        <aside className="card documents"><div className="panel-head"><h3>Documentos</h3><span className="count">{collection?.paper_count??0}</span></div>
          {collection?.dossiers.length?<ul>{collection.dossiers.map(item=><li key={item.dossier}><button title={item.paper_id} aria-current={docId===item.dossier?"true":undefined} onClick={()=>void select(item.dossier)}>
            <span className="doc-icon" aria-hidden="true">▤</span><span className="filename">{basename(item.paper_id)}</span></button></li>)}</ul>:<p className="empty">{loading?"Cargando…":"Sin documentos analizados."}</p>}
          <div className="model"><small>MODELO LOCAL</small><b className="filename" title={collection?.model??undefined}>{collection?.model??"Sin inferencia en este análisis"}</b></div>
        </aside>
        <section className="card findings"><div className="panel-head"><h3>Afirmaciones</h3><span className="count">{claims.length}</span></div>
          <div className="filters" role="group" aria-label="Filtrar resultados">
            <button aria-pressed={filter==="all"} onClick={()=>setFilter("all")}>Todas <span>{claims.length}</span></button>
            <button aria-pressed={filter==="flagged"} onClick={()=>setFilter("flagged")}>Por revisar <span>{flagged.length}</span></button>
            <button aria-pressed={filter==="gaps"} onClick={()=>setFilter("gaps")}>Errores y avisos <span>{gaps.length}</span></button>
          </div>
          {filter==="gaps"?gaps.length?<ul className="gaps">{gaps.map((gap,i)=><li key={i}>{gap}</li>)}</ul>:<p className="empty">Sin errores ni avisos en este informe.</p>
          :filtered.length?<ul className="claims">{filtered.map(c=><li key={c.id}><button aria-pressed={c.id===claim?.id} onClick={()=>{setActive(c.id);if(matchMedia("(max-width: 850px)").matches)requestAnimationFrame(()=>detail.current?.scrollIntoView({block:"start"}));}}>
             <span className="claim-meta"><b>{c.id}</b><Badge verdict={c.verdict}/></span><span className="claim-preview">{c.statement}</span>
          </button></li>)}</ul>:<p className="empty">{filter==="flagged"?"No hay afirmaciones pendientes de revisión.":"No se extrajeron afirmaciones verificables."}{filter==="all"&&gaps.length>0&&<> <button className="link" onClick={()=>setFilter("gaps")}>Ver errores y avisos</button></>}</p>}
        </section>
        <section className="card detail" ref={detail}><div className="panel-head"><h3>Detalle del hallazgo</h3>{filter!=="gaps"&&claim&&<Badge verdict={claim.verdict}/>}</div>
          {filter==="gaps"?<div className="detail-body"><h4>Errores y avisos del documento</h4><p className="muted">Estos mensajes describen límites del análisis o datos faltantes. No son veredictos sobre las afirmaciones.</p></div>
          :claim?<div className="detail-body" key={claim.id+docId}>
            <section><span className="eyebrow">{deterministic?"COMPROBACIÓN NUMÉRICA":"EVALUACIÓN DEL MODELO"}</span><h4>{claim.statement}</h4></section>
            {claim.reported!=null&&<div className="compare"><div><small>Reportado</small><strong>{number(claim.reported)}</strong></div><div><small>Recalculado</small><strong>{claim.recalculated==null?"Sin verificar":number(claim.recalculated)}</strong></div></div>}
            <section className="original"><h4>Afirmación original</h4>
              <p className="muted">{deterministic?"Texto literal identificado en el documento.":"Pasaje fuente citado por el modelo. La afirmación de arriba puede estar resumida."}</p>
              <ReferenceCard refData={claim.claim_source} excerpt={original}/>
              {!original&&<p className="muted">Este análisis no guardó una transcripción literal del pasaje.</p>}
            </section>
            <section className="evidence"><h4>Evidencia de verificación <span className="count">{claim.evidence.length}</span></h4>
              {claim.invalid_reference_rejected&&<p className="notice">El modelo citó referencias inválidas. Se descartaron y el hallazgo quedó sin verificar.</p>}
              {claim.evidence.length?claim.evidence.map((r,i)=><ReferenceCard key={i} refData={r} excerpt={r.excerpt}/>):<p className="muted">Este análisis no aportó evidencia independiente.</p>}
            </section>
          </div>:<p className="empty">Selecciona una afirmación para ver su texto original y su evidencia.</p>}
        </section>
      </div>
      <dialog ref={confirmClear} className="clear-dialog" aria-labelledby="clear-title" aria-describedby="clear-detail">
        <div><span className="eyebrow">ALMACENAMIENTO LOCAL</span><h2 id="clear-title">¿Limpiar los datos?</h2>
        <p id="clear-detail">Se borrarán los análisis y los ZIP guardados en EvidenceLens. No se tocarán los archivos ni las carpetas originales, ni los respaldos externos a la app.</p>
        <div className="dialog-actions"><button autoFocus onClick={()=>confirmClear.current?.close()}>Cancelar</button>
        <button className="danger" onClick={()=>void clearData()}>Sí, limpiar datos</button></div></div>
      </dialog>
      <footer>EvidenceLens <span>·</span> Proyecto independiente de auditoría científica</footer>
    </div>
  </main>;
}

