"use client";
import { useEffect, useRef, useState } from "react";
import type { Archive, ClaimFilter, Collection, Dossier, FolderInput } from "./types";
import { documentExtension, MiB } from "./format";
import { Masthead } from "./components/masthead";
import { Hero } from "./components/hero";
import { ImportPanel } from "./components/import-panel";
import { DocumentList } from "./components/document-list";
import { ClaimList } from "./components/claim-list";
import { ClaimDetail } from "./components/claim-detail";
import { ClearDialog } from "./components/clear-dialog";

export default function Viewer() {
  const [collection,setCollection]=useState<Collection>();
  const [dossier,setDossier]=useState<Dossier>();
  const [docId,setDocId]=useState("");
  const [active,setActive]=useState("");
  const [status,setStatus]=useState("");
  const [loading,setLoading]=useState(true);
  const [run,setRun]=useState("");
  const [file,setFile]=useState<File>();
  const [folderInput,setFolderInput]=useState<FolderInput>();
  const [pending,setPending]=useState(false);
  const [archive,setArchive]=useState<Archive>();
  const [folder,setFolder]=useState("");
  const [selection,setSelection]=useState<string[]>([]);
  const [filter,setFilter]=useState<ClaimFilter>("all");
  const [importOpen,setImportOpen]=useState(true);
  const dossierRequest=useRef(0);
  const detail=useRef<HTMLElement>(null);
  const confirmClear=useRef<HTMLDialogElement>(null);
  const workspace=useRef<HTMLDivElement>(null);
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
  async function auditArchive() {
    if(!archive||pending)return;
    setPending(true);setStatus("Auditando la colección completa con el motor de la CLI…");
    try {
      const response=await fetch("/api/archives/"+encodeURIComponent(archive.archive)+"/audit",{method:"POST",
        headers:{"X-EvidenceLens-Import":"1"}});
      const result=await response.json();
      if(!response.ok)throw new Error(typeof result.detail==="string"?result.detail:"No se pudo auditar el ZIP.");
      await acceptRun(result.run,archive.archive);
    } catch(error){setStatus(error instanceof Error?error.message:"Error al auditar el ZIP.");}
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
  const gaps=[
    ...(dossier?.reporting_gaps??[]).map(g=>typeof g==="string"?g:[g.claim_id,g.issue].filter(Boolean).join(" · ")),
    ...(dossier?.processing_limitations??[]),
    ...(dossier?.missing_information??[]).map(g=>[g.claim_id,g.needed].filter(Boolean).join(" · ")),
  ];
  const flagged=claims.filter(c=>c.verdict!=="Verified");
  const filtered=filter==="flagged"?flagged:claims;
  const claim=filtered.find(c=>c.id===active)??filtered[0];
  function chooseFile(picked:File) {
    setFile(picked);
    setFolderInput(undefined);
    setStatus("");
  }
  function changeSelection(path:string, checked:boolean) {
    setSelection(s=>checked?(s.length<12?[...s,path]:s):s.filter(v=>v!==path));
  }
  function selectClaim(id:string) {
    setActive(id);
    if(matchMedia("(max-width: 850px)").matches) {
      requestAnimationFrame(()=>detail.current?.scrollIntoView({block:"start"}));
    }
  }

  return <main>
    <Masthead/>
    <div className="shell">
      <Hero importOpen={importOpen} onToggle={()=>setImportOpen(!importOpen)}/>
      {importOpen&&<ImportPanel file={file} folderInput={folderInput} archive={archive} pending={pending}
        folder={folder} selection={selection} onChooseFile={chooseFile} onChooseDirectory={chooseDirectory}
        onProcessInput={()=>void (folderInput?reviewDirectory():upload())}
        setFolder={setFolder} onChangeSelection={changeSelection} onProcessSelection={()=>void processSelected()} onAuditArchive={()=>void auditArchive()}/>}
      {status&&<p className="status" role="status">{status}</p>}
      <div ref={workspace} className="review-head"><div><span className="eyebrow">02 / RESULTADOS</span><h2>Panel de revisión</h2></div>
        <div className="review-actions">
          <button disabled={pending||loading} onClick={()=>void refresh()}>Actualizar</button>
          <button className="clear-action" disabled={pending||loading} onClick={()=>confirmClear.current?.showModal()}>Limpiar datos</button>
        </div>
      </div>
      <div className="workspace" aria-busy={loading}>
        <DocumentList collection={collection} docId={docId} loading={loading} onSelect={id=>void select(id)}/>
        <ClaimList claims={claims} flagged={flagged} filtered={filtered} gaps={gaps} claim={claim}
          filter={filter} setFilter={setFilter} onSelect={selectClaim}/>
        <ClaimDetail claim={claim} docId={docId} filter={filter} detail={detail}/>
      </div>
      <ClearDialog confirmClear={confirmClear} onConfirm={()=>void clearData()}/>
      <footer>EvidenceLens <span>·</span> Proyecto independiente de auditoría científica</footer>
    </div>
  </main>;
}

