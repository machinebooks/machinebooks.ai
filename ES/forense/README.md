# IA Forensic y la Máquina / AI Forensics and the Machine

Código educativo original y datos sintéticos de las ediciones R7 publicadas en español e inglés. Original educational code and synthetic data for the published Spanish and English R7 editions.

Las carpetas ES y EN contienen el mismo laboratorio ejecutable; se conservan los nombres de archivo y rutas usados en ambos libros. ES and EN contain identical executable labs; filenames and paths match both books. Documentation inside the lab includes bilingual guidance where available.

## Uso / Usage

Desde esta carpeta / From this directory (Python 3.11+):

```powershell
python -B LibroForense/ejemplos/test_ia_contracts.py
python -B -m unittest discover -s LibroForense/ejemplos/caso-toolkit -p "test_toolkit.py" -v
```

Consulta / See [full laboratory instructions](LibroForense/ejemplos/README.md) for synthetic cases, queries, tool generation, negative tests and model configuration.

MIT para código y fixtures originales. No incluye manuscritos, portadas ni código de plataformas privadas. MIT covers original educational code and fixtures only. No manuscripts, covers or private platform code are included.

Tests, fixtures and baseline modes are deterministic controls, not new AI inference. Historical model results remain labelled by their original dates. Configure your own compatible model explicitly; no paid provider or remote transmission is enabled by these test commands.
