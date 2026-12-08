export type Reference = {file:string; page?:number; sheet?:number; section?:number; line?:number; line_end?:number; row?:number; sheet_name?:string; cell_range?:string; address?:string; column?:number; excerpt?:string; sha256?:string; cells?:{line:number;column:number;value:number}[]};
export type Claim = {id:string;statement:string;verdict:string;reported?:number;recalculated?:number;claim_source:Reference;evidence:Reference[];verification?:string;verification_basis?:string;preliminary_assessment?:string;direct_confirmation?:Reference;invalid_reference_rejected?:boolean};
export type Dossier = {paper_id:string;claims:Claim[];reporting_gaps:(string|{claim_id?:string;issue:string})[];processing_limitations?:string[];missing_information?:{claim_id?:string;needed:string}[]};
export type Archive = {archive:string;name:string;files:{path:string;size:number}[]};
export type Collection = {paper_count:number;model:string|null;analysis_mode?:"collection"|"documents";dossiers:{paper_id:string;dossier:string}[]};
export type FolderInput = {name:string; files:File[]; ignored:number; bytes:number};
export type ClaimFilter = "all" | "flagged" | "gaps";
