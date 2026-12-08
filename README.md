# EvidenceLens

Auditor local de artículos científicos. Recibe una carpeta o ZIP, agrupa los artículos con sus suplementos y produce un dossier JSON por artículo, un resumen de la colección y un informe HTML que abre sin servidor.

[Documento del proyecto: arquitectura, corrida y caso de fallo](PROJECT.md)

## Ejecutar

Requiere Python 3.11+ y, para la inferencia, Ollama local con el modelo ya descargado. El nombre de modelo usado en nuestras pruebas fue **qwen3-coder:30b-a3b-q4_K_M**; usa uno compatible con tu equipo.

Primero ejecuta `python3 --version` (macOS/Linux) o `py -0p` (Windows). Usa un intérprete **Python 3.11 o superior** para crear el entorno. Estos son dos ejemplos para una instalación nueva:

**macOS / Linux** (ejemplo con Python 3.14 instalado):

    python3.14 -m venv .venv
    source .venv/bin/activate

**Windows PowerShell** (ejemplo con Python 3.12 instalado):

    py -3.12 -m venv .venv
    .venv\Scripts\Activate.ps1

Si ya creaste `.venv` con Python 3.9, crea otro entorno con un Python compatible (por ejemplo, `.venv-py314`) y activa ese entorno. Actualizar pip dentro del entorno anterior no cambia la versión de Python. Si pip no encuentra la versión fijada de Uvicorn, comprueba `python --version` y `python -m pip --version` dentro del entorno activo.

Instala y ejecuta:

    python -m pip install .
    evidencelens audit "ruta/de/coleccion.zip" --out "resultados/auditoria-01" --model qwen3-coder:30b-a3b-q4_K_M

La salida debe ser nueva o estar vacía. Abre `informe.html` para leer los dossiers y sus citas. Si tienes una carpeta, pasa su ruta en lugar del ZIP. Cuando el agrupado sea ambiguo, pasa `--manifest archivo.json`. El manifiesto contiene un objeto `papers` con una lista de pares `article` (ruta relativa) y `support` (lista de rutas relativas). No incluyas el manifiesto de una colección restringida al publicar tu trabajo.

## Interfaz web

Para compilar el visor instala Node y ejecuta, desde la raíz:

    npm --prefix web ci
    npm --prefix web run build
    evidencelens serve --assets web/out --results resultados/web

Abre http://127.0.0.1:8000. La web importa y revisa documentos individuales; el comando `audit` es el flujo para obtener un dossier por artículo con sus respaldos. La compilación y la descarga inicial de dependencias o modelos pueden necesitar internet; el análisis usa el modelo local.

## Qué comprueba y qué no

- Localiza el pasaje original y las citas de respaldo por página, línea o rango de celdas; registra la huella del archivo.
- El recálculo determinista cubre conteos explícitos de participantes cuando existe una tabla compatible de cohortes con una columna `count`. Una cita a una tabla por sí sola no implica reproducción.
- Prioriza la trazabilidad; si falta un vínculo verificable, devuelve **Cannot be assessed**. En una prueba local con la colección del reto generó cinco dossiers y no completó un recálculo independiente. No es una puntuación oficial.
- Muestrea texto y tablas; no hace OCR, no inspecciona todas las figuras, no ejecuta macros ni código suministrado. Registra estas limitaciones por separado.
- Los hallazgos de colección se limitan a datos idénticos por huella y discrepancias numéricas comparables.

## Pruebas

    python -m pip install '.[test]'
    python -m unittest discover -s tests -v

El repositorio no incluye los artículos o datos de Kaggle, las auditorías generadas, los modelos ni credenciales.
