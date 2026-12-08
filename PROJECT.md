# EvidenceLens 0.12 | Documento del proyecto

EvidenceLens convierte una colección de artículos y sus anexos en dossiers de revisión que un lector puede comprobar en los archivos originales. Se ejecuta localmente: la auditoría no necesita búsqueda web ni APIs externas.

## Cómo funciona

1. **Organiza la colección.** La CLI recibe un ZIP o una carpeta y asocia cada artículo con sus archivos de respaldo. Si el agrupamiento es ambiguo, se puede declarar con un manifiesto.
2. **Extrae e indexa las fuentes.** Conserva la página del PDF, la línea de un CSV o la hoja y el rango de celdas de una planilla cuando están disponibles. Registra la huella de los archivos para identificar fuentes idénticas.
3. **Revisa las afirmaciones.** Ollama ejecuta el modelo local para proponer afirmaciones y fuentes. El programa valida las referencias contra el material extraído. Una referencia válida localiza la evidencia; por sí sola no prueba que el resultado sea reproducible.
4. **Comprueba y reporta.** El cotejo directo puede confirmar una cifra declarada cuando corresponde a una celda localizada y coinciden la medida, el alcance y la unidad. Se reporta aparte del recálculo determinista, que se limita a conteos explícitos de participantes en tablas compatibles. El modelo por sí solo no convierte un indicio en verificación. El sistema genera un dossier JSON por artículo, un informe HTML y un resumen de colección. Separa problemas documentados, información que haría falta y límites del análisis.

## Dos formas de uso

- **Navegador:** permite revisar documentos individuales y auditar un ZIP completo con el mismo motor que la CLI. La interfaz Next.js se exporta a archivos estáticos y la API Python la sirve en localhost.
- **CLI:** `evidencelens audit` agrupa los artículos con sus anexos y genera un dossier JSON por artículo, `collection.json` e `informe.html`. Este fue el flujo usado en la corrida de práctica.

El frontend está dividido en nueve componentes en [`web/app/components`](web/app/components/). [`page.tsx`](web/app/page.tsx) coordina el estado y las acciones de la pantalla. Los tipos y las funciones de formato se comparten entre componentes.

Consulta el [README](README.md) para instalar y ejecutar ambos flujos. La [demo en español](https://github.com/jgilbertcastro/evidencelens/releases/download/hackathon-demo/EvidenceLens-demo-Kaggle.mp4), narrada por Jesús Gilbert, muestra el navegador y la consola.

## Corrida de práctica (antes de incorporar el cotejo directo)

- **Entorno:** Windows, NVIDIA RTX 3090 de 24 GB, Ollama local, `qwen3-coder:30b-a3b-q4_K_M`.
- **Entrada:** colección de práctica oficial del reto, sin manifiesto manual, sin recuperación de evidencia externa. Los archivos del reto y los reportes generados no se distribuyen aquí.
- **Tiempo:** 30,6 s para cinco artículos (aprox. 6,1 s por artículo en promedio). Medición de una corrida con el modelo ya cargado; excluye instalación, descarga y arranque en frío.
- **Costo:** USD 0 en APIs externas por artículo. No se midió el consumo eléctrico ni se imputó el costo del equipo.
- **Salida:** cinco dossiers, 17 afirmaciones, seis con citas a tablas y 16 archivos de datos inventariados. Las 17 quedaron como `Cannot be assessed`; no se completó un recálculo independiente. Estos resultados describen una corrida local, no una puntuación oficial ni una medición de precisión.

## Fallo real: la tabla citada no permitió repetir el cálculo

En un dossier de la corrida de práctica, se pudo localizar la afirmación en el PDF y confirmar dos filas exactas citadas de los anexos. Sin embargo, esas filas no permitían identificar qué valores correspondían a los operandos del cálculo reportado. No se pudo reproducir el resultado, por lo que el sistema conservó `Cannot be assessed`.

El fallo está en la comprobación: se encontraron referencias, pero no se pudo reconstruir el cálculo con lo recuperado. La corrida no demuestra que el resultado sea falso ni que la evidencia necesaria esté ausente de toda la colección. No se incluyen aquí texto, cifras, nombres ni localizadores del material restringido.

Para resolver casos como este, la siguiente mejora es separar la cobertura de la búsqueda de la capacidad de comprobación y registrar qué operandos, fórmula o criterio no pudieron vincularse. El prototipo actual muestrea texto y tablas; no realiza OCR, no inspecciona exhaustivamente todas las figuras y no ejecuta código aportado por los artículos.
