import { useRef } from "react";
import type { Archive, FolderInput } from "../types";
import { MiB } from "../format";
import { ZipExplorer } from "./zip-explorer";

type Props = {file?:File; folderInput?:FolderInput; archive?:Archive; pending:boolean; folder:string; selection:string[];
  onChooseFile:(file:File)=>void; onChooseDirectory:(files:FileList|null)=>void; onProcessInput:()=>void;
  setFolder:(folder:string)=>void; onChangeSelection:(path:string,checked:boolean)=>void; onProcessSelection:()=>void; onAuditArchive:()=>void};

export function ImportPanel({file,folderInput,archive,pending,folder,selection,onChooseFile,onChooseDirectory,onProcessInput,setFolder,onChangeSelection,onProcessSelection,onAuditArchive}:Props) {
  const directoryControl=useRef<HTMLInputElement>(null);
  return <section className="card intake" aria-label="Cargar documentos">
        <div className="intake-heading"><div><span className="eyebrow">01 / IMPORTACIÓN</span><h2>Cargar documentos</h2><p>Carga un archivo o una carpeta con subcarpetas. PDF, CSV, XLSX, TXT, DOC y DOCX; también puedes abrir un ZIP por separado.</p></div>
        <div className="upload-actions">
          <label className="upload-label filename" title={file?.name}><span className="filename">{file?.name??"Seleccionar archivo"}</span><input type="file" aria-label="Seleccionar archivo" accept=".pdf,.txt,.csv,.xlsx,.doc,.docx,.zip" disabled={pending} onChange={e=>{const picked=e.target.files?.[0];if(picked)onChooseFile(picked);e.target.value="";}}/></label>
          <input ref={directoryControl} hidden type="file" multiple {...{webkitdirectory:""}} aria-label="Carpeta local" disabled={pending} onChange={e=>{onChooseDirectory(e.target.files);e.target.value="";}}/>
          <button disabled={pending} onClick={()=>directoryControl.current?.click()}>Seleccionar carpeta</button>
          <button className="primary" disabled={pending||(!file&&!folderInput?.files.length)} onClick={onProcessInput}>{pending?"Procesando…":folderInput?"Analizar carpeta":file?.name.toLowerCase().endsWith(".zip")?"Abrir ZIP":"Analizar archivo"}</button>
        </div></div>
        {folderInput&&<div className="folder-preview"><b className="filename" title={folderInput.name}>{folderInput.name}</b><span>{folderInput.files.length} documentos en toda la carpeta · {(folderInput.bytes/MiB).toFixed(1)} MB{folderInput.ignored>0&&" · "+folderInput.ignored+" archivos no compatibles omitidos"}</span></div>}
        {archive && <ZipExplorer archive={archive} folder={folder} selection={selection} pending={pending}
          setFolder={setFolder} onChangeSelection={onChangeSelection} onProcess={onProcessSelection} onAudit={onAuditArchive}/>}
      </section>;
}
