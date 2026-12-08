# EvidenceLens

Auditor local de artículos científicos para el AI Robotix Hackathon. Revisa las afirmaciones con referencias a las fuentes y genera dossiers individuales, un resumen de colección y un informe HTML.

[Video de la demo (1:21, en español)](https://github.com/jgilbertcastro/evidencelens/releases/download/hackathon-demo/EvidenceLens-demo-Kaggle.mp4) · [Documento del proyecto y caso de fallo](PROJECT.md)

| Quiero… | Uso |
| --- | --- |
| Cargar y explorar documentos individuales | [Navegador](#navegador) |
| Auditar un ZIP o una carpeta como colección, agrupando artículos y anexos | [CLI: `evidencelens audit`](#cli) |

## Ejecutar

Instala **Python 3.11 o superior**. Para inferencia necesitas Ollama y un modelo ya descargado. Node.js **20.9 o superior** se necesita solo para compilar la web, no para la CLI. Una vez instaladas las dependencias y descargado el modelo, la auditoría funciona sin internet.

Desde la raíz del proyecto, crea y activa un entorno virtual con un intérprete compatible. Si `python3` o `python` apuntan a otra versión, usa el comando explícito de tu instalación.

**macOS / Linux** (ejemplo con Python 3.14):

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python --version
python -m pip install .
```

**Windows PowerShell** (ejemplo con Python 3.12):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
python -m pip install .
```

Si pip dice que no encuentra `fastapi` o `uvicorn`, comprueba `python --version` y `python -m pip --version`. En Mac, el Python 3.9 que incluye Xcode no es compatible. Si el entorno se creó con esa versión, vuelve a crearlo con un Python compatible; actualizar pip no cambia el intérprete.

Si una instalación anterior muestra el aviso `fontTools is required` al leer un PDF, ejecuta `python -m pip install .` desde la versión actual del proyecto. La instalación incluye FontTools para interpretar fuentes CFF incluidas en algunos PDF.

## CLI

Inicia Ollama y comprueba los modelos instalados con `ollama list`. El modelo de la prueba del hackathon fue `qwen3-coder:30b-a3b-q4_K_M` en una RTX 3090. Si tu equipo no lo puede cargar, pasa el nombre de un modelo instalado compatible; el resultado puede variar.

```sh
evidencelens audit "ruta/a/coleccion.zip" --out "resultados/auditoria-01" --model qwen3-coder:30b-a3b-q4_K_M
```

Puedes pasar una carpeta en vez del ZIP. Elige una salida nueva o vacía. Ahí encontrarás:

- `dossier-0001.json`, etc.: un dossier por artículo.
- `collection.json`: índice y resumen de colección.
- `informe.html`: visor de los resultados que abre sin servidor.

Para probar la instalación sin inferencia, reemplaza `--model …` por `--no-model`. Esa prueba no equivale a la auditoría con IA.

Si el agrupamiento es ambiguo, pasa `--manifest archivo.json`. El manifiesto contiene un objeto `papers` con entradas `article` (ruta relativa del artículo) y `support` (lista de rutas relativas de los anexos). Mantenlo local si corresponde a una colección restringida.

## Navegador

Compila la interfaz Next.js desde la raíz del proyecto con el entorno Python activo:

```sh
npm --prefix web ci
npm --prefix web run build
```

### Configurar el modelo de Ollama

Inicia Ollama y ejecuta `ollama list` para confirmar que tienes el modelo. Si no aparece, descárgalo una vez con `ollama pull qwen3-coder:30b-a3b-q4_K_M`.

Define `EVIDENCELENS_WEB_MODEL` y arranca el servidor **desde la misma terminal**:

**macOS / Linux**

```sh
export EVIDENCELENS_WEB_MODEL="qwen3-coder:30b-a3b-q4_K_M"
evidencelens serve --assets web/out --results resultados/web
```

**Windows PowerShell**

```powershell
$env:EVIDENCELENS_WEB_MODEL = "qwen3-coder:30b-a3b-q4_K_M"
evidencelens serve --assets web/out --results resultados/web
```

Abre [http://127.0.0.1:8000](http://127.0.0.1:8000). Si el servidor ya estaba abierto, detenlo y vuelve a iniciarlo después de definir la variable. Repite la asignación si abres otra terminal; no necesitas crear un archivo `.env`.

Sin la variable, **Revisar selección** funciona sin inferencia; **Auditar ZIP completo** usa Qwen3-Coder por defecto. En la CLI, puedes elegir explícitamente el modelo con `--model`, como en el ejemplo anterior.

Al abrir un ZIP, **Auditar ZIP completo** ejecuta el mismo motor que `evidencelens audit` y conserva la relación de cada artículo con sus anexos. Utiliza el mismo modelo y ZIP para una comparación justa. **Revisar selección** sigue tratando los archivos como documentos individuales. Las dos vistas distinguen respaldo preliminar, cotejo directo y recálculo; los resultados antiguos no se modifican.

## Estructura del repositorio

- [`src/evidencelens/`](src/evidencelens/): CLI, agrupamiento, extracción, inferencia local, API y generación de informes.
- [`web/app/page.tsx`](web/app/page.tsx): coordina el estado y las acciones de la página.
- [`web/app/components/`](web/app/components/): nueve componentes para carga, exploración del ZIP, documentos, afirmaciones, evidencia y confirmación de limpieza, entre otros.
- [`web/app/types.ts`](web/app/types.ts) y [`web/app/format.ts`](web/app/format.ts): tipos y funciones de formato compartidas.
- [`tests/`](tests/): pruebas del núcleo, extracción, informes y API.

## Qué comprueba y qué no

Las referencias apuntan a páginas, líneas o rangos de celdas cuando se pueden ubicar en las fuentes. Una cifra puede quedar verificada por cotejo directo cuando coincide en una celda localizada con la medida, el alcance y la unidad de la afirmación. El dossier lo distingue del recálculo, que se limita a conteos de participantes en tablas compatibles. La coincidencia de un número por sí sola no basta. El sistema muestrea texto y tablas, no hace OCR, no revisa exhaustivamente las figuras y no ejecuta código de los artículos.

En la prueba de práctica anterior a este ajuste: **5 dossiers en 30,6 s** (unos **6,1 s por artículo** con el modelo ya cargado), **USD 0 en APIs externas** y **ningún recálculo independiente completado**. Consulta el [documento del proyecto](PROJECT.md) para el entorno, el caso de fallo y el alcance de la medición.

## Pruebas

```sh
python -m pip install ".[test]"
python -m unittest discover -s tests -v
```

El repositorio no incluye material restringido del reto, los dossiers generados, modelos descargados ni credenciales.
