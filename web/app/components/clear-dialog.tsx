import type { RefObject } from "react";

type Props = {confirmClear:RefObject<HTMLDialogElement|null>; onConfirm:()=>void};

export function ClearDialog({confirmClear,onConfirm}:Props) {
  return <dialog ref={confirmClear} className="clear-dialog" aria-labelledby="clear-title" aria-describedby="clear-detail">
        <div><span className="eyebrow">ALMACENAMIENTO LOCAL</span><h2 id="clear-title">¿Limpiar los datos?</h2>
        <p id="clear-detail">Se borrarán los análisis y los ZIP guardados en EvidenceLens. No se tocarán los archivos ni las carpetas originales, ni los respaldos externos a la app.</p>
        <div className="dialog-actions"><button autoFocus onClick={()=>confirmClear.current?.close()}>Cancelar</button>
        <button className="danger" onClick={onConfirm}>Sí, limpiar datos</button></div></div>
      </dialog>;
}
