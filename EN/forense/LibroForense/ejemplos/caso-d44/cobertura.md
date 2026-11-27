# Cobertura del caso D-44

Todos los datos de esta carpeta son ficticios y se han escrito para este libro. Las fechas son UTC y los archivos CSV declaran resolución de segundos. No representan registros reales de una plataforma ni documentación de un proveedor.

- `autenticacion.csv`: muestra filtrada de dos eventos de autenticación. La identidad `cuenta-analista` es un identificador sintético; `delegated_service` describe un mecanismo técnico y no identifica a una persona.
- `documentos.csv`: muestra filtrada de actividad relacionada con D-44. No es un historial exhaustivo de trabajos ni permite concluir que no existan otros estados de `job-59`.
- `aviso.eml`: mensaje sintético derivado de la solicitud de exportación. Su contenido informa de solicitud, no de finalización.
- No se adjuntan el estado final del trabajo, un recibo de entrega, el registro del programador, el dispositivo de una persona ni documentación de adquisición de sistemas reales.

Los tres archivos son fuentes separadas para el ejercicio; el correo no es corroboración independiente de la solicitud que lo generó. El lector puede calcular hashes de sus copias locales, pero estos no acreditan origen anterior a esta carpeta.

El [manifiesto](manifiesto.json) fija F-01/F-02/F-03 como fuentes y A-/D-/C- como eventos. H-01/H-02/H-03 son afirmaciones, no eventos. [salida-esperada.txt](salida-esperada.txt) muestra los dos conteos y cinco eventos que debe imprimir `cronologia.py` con los CSV originales; el correo se examina aparte. La carpeta `negativos` contiene copias alteradas expresamente para prueba, nunca fuentes del expediente. `fecha-sin-zona.csv` debe ser rechazado por falta de zona; `trabajo-distinto.csv` debe ordenarse, pero no vincularse a job-59 por cercanía temporal.
