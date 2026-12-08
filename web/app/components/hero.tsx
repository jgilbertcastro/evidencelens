export function Hero({importOpen, onToggle}:{importOpen:boolean;onToggle:()=>void}) {
  return <section className="hero"><div><span className="eyebrow">CONSOLA DE INVESTIGACIÓN</span><h1>Revisa la evidencia.</h1>
      <p>Compara lo que afirma el documento con lo que muestran los datos.</p></div>
      <button className="primary" aria-expanded={importOpen} onClick={onToggle}>{importOpen?"Ocultar carga":"Cargar archivos"}</button></section>;
}
