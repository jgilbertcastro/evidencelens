import type { Reference } from "./types";

export const basename=(path:string)=>path.split(/[\\/]/).filter(Boolean).pop()??path;
export const documentExtension=/\.(pdf|txt|csv|xlsx|doc|docx)$/i;
export const MiB=1024*1024;
export const number=(n:number)=>n.toLocaleString("en-US");
export const location=(r:Reference)=>[
  r.page!=null&&"Página "+r.page,r.sheet_name?"Hoja "+r.sheet_name:r.sheet!=null&&"Hoja "+r.sheet,
  r.section!=null&&"Sección "+r.section,r.line!=null&&("Línea "+r.line+(r.line_end&&r.line_end!==r.line?"–"+r.line_end:"")),
  r.row!=null&&"Fila "+r.row,r.address?"Celda "+r.address:r.cell_range?"Rango "+r.cell_range:r.column!=null&&"Columna "+r.column
].filter(Boolean).join(" · ");
