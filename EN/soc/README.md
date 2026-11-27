# SOC IA Native y la Máquina / AI-Native SOC and the Machine

Código educativo original y datos sintéticos de las ediciones R7 publicadas en español e inglés. Original educational code and synthetic data for the published Spanish and English R7 editions.

Las carpetas ES y EN contienen el mismo laboratorio ejecutable; se conservan los nombres de archivo y rutas usados en ambos libros. ES and EN contain identical executable labs; filenames and paths match both books. Documentation inside the lab includes bilingual guidance where available.

## Uso / Usage

Desde esta carpeta / From this directory (Python 3.11+):

```powershell
python -B -m unittest discover -s LibroSOC/ejemplos -p "test_*.py" -v
python -B -m unittest discover -s LibroSOC/ejemplos/soc_native -p "test_*.py" -v
```

Consulta / See [SOC AI Native lab](LibroSOC/ejemplos/soc_native/README.md) for the five runnable scenarios and model configuration. Its commands start inside `LibroSOC`.

MIT para código y fixtures originales. No incluye manuscritos, portadas ni código de plataformas privadas. MIT covers original educational code and fixtures only. No manuscripts, covers or private platform code are included.

Tests, fixtures and baseline modes are deterministic controls, not new AI inference. Historical model results remain labelled by their original dates. Configure your own compatible model explicitly; no paid provider or remote transmission is enabled by these test commands.
