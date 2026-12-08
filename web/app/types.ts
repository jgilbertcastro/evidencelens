export type Reference = {file:string; page?:number; sheet?:number; section?:number; line?:number; excerpt?:string; sha256?:string; cells?:{line:number;column:number;value:number}[]};
export type Claim = {id:string;statement:string;verdict:string;reported?:number;recalculated?:number;claim_source:Reference;evidence:Reference[];verification?:string;invalid_reference_rejected?:boolean};
export type Dossier = {paper_id:string;claims:Claim[];reporting_gaps:string[]};
export type Archive = {archive:string;name:string;files:{path:string;size:number}[]};
export type Collection = {paper_count:number;model:string|null;dossiers:{paper_id:string;dossier:string}[]};
export type FolderInput = {name:string; files:File[]; ignored:number; bytes:number};
export type ClaimFilter = "all" | "flagged" | "gaps";
