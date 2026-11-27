# Cobertura H-07

H-07 es un flujo binario inventado para practicar lectura de bytes, offsets, comprobación de registros y rechazo de datos corruptos. `captura.bin` se genera de forma determinista con `generar_h07.py`; `examinar_h07.py` muestra la salida esperada. Ninguno de los dos scripts adquiere sistemas o analiza formatos reales.

H07-01 tiene 512 bytes y tres cadenas con una estructura de registro creada para este libro. Los dos primeros CRC32 coinciden; el tercero se alteró intencionalmente. CRC32 detecta ese error accidental dentro del formato didáctico, pero no autentica procedencia ni protege contra falsificación deliberada. El SHA-256 del manifiesto identifica los bytes exactos del archivo educativo, no una máquina de origen.

El texto `state=running` es un valor dentro del flujo, no prueba que el proceso se ejecutó. El texto `task=weekly-scan` no vincula por sí solo la tarea con ese proceso. El registro de conexión del offset 320 se rechaza: no puede citarse como conexión observada. No hay captura real de memoria o disco, reloj de adquisición, mapa de páginas, sectores inaccesibles, tabla de procesos de un sistema ni cadena de custodia externa.
