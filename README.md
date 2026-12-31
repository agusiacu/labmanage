# LabManage

Aplicación web local para gestionar los insumos, protocolos y personal de un laboratorio. Está hecha con Python, Flask y SQLite.

Nació como un proyecto educativo de consola para practicar Python. Esa versión sigue disponible en el historial del repositorio.

## Qué permite hacer

- **Inventario:** registrar usos, ingresos, descartes y correcciones de stock.
- **Alertas:** ver qué está vencido, qué vence en los próximos 30 días y qué llegó al stock mínimo. Lo vencido no se puede usar.
- **Protocolos:** consultar y editar los pasos y las temperaturas, y reponer todos sus insumos juntos.
- **Historial:** saber quién movió qué insumo, cuándo y cuánto.
- **Estadísticas:** comparar el consumo por protocolo, por insumo y por mes.
- **Personal:** guardar los datos del equipo, con búsqueda.
- **Exportación:** descargar insumos, movimientos y personal en CSV para Excel.

## Instalación

Necesitás Python 3.11 o superior. En Windows, desde la carpeta del proyecto:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python main.py
```

En Linux o macOS, usá `.venv/bin/python` en lugar de `.venv\Scripts\python`.

Se abre el navegador en `http://127.0.0.1:5000`. La primera vez vas a crear la cuenta de administrador. Para cerrar la aplicación, presioná Ctrl+C en la consola.

| Opción | Para qué sirve |
| --- | --- |
| `--puerto 5001` | Usar otro puerto |
| `--sin-navegador` | Iniciar sin abrir el navegador |
| `--restablecer-clave USUARIO` | Cambiar una contraseña olvidada desde la consola |

## Permisos

| Acción | Operador | Administrador |
| --- | :---: | :---: |
| Ver inventario, protocolos, historial y estadísticas | Sí | Sí |
| Registrar usos e ingresos | Sí | Sí |
| Ver nombre y contacto del personal | Sí | Sí |
| Descartar o corregir stock | No | Sí |
| Crear, editar y dar de baja insumos y protocolos | No | Sí |
| Ver y editar todos los datos del personal | No | Sí |
| Gestionar usuarios | No | Sí |

## Datos y respaldo

Todo se guarda en la carpeta `instance/`, que no se sube al repositorio:

- `labmanage.db` es la base de datos.
- `clave_secreta` firma las sesiones. No la compartas.

Para hacer un respaldo, cerrá la aplicación y copiá esa carpeta. Para guardarla en otro lugar, definí la variable de entorno `LABMANAGE_DATOS` con la ruta.

La base se crea con los datos de ejemplo de `labmanage/datos_iniciales/`, que vienen de la versión de consola. Como el repositorio puede ser público, no pongas ahí datos de personas reales.

## Cómo se manejan los vencimientos

Cada insumo tiene una sola fecha de vencimiento. Si ingresás stock con otra fecha mientras queda stock anterior, se conserva la más próxima. Si el stock está vencido, un administrador tiene que descartarlo antes de reponer.

## Seguridad

- Las contraseñas se guardan con hash (scrypt), nunca en texto plano.
- Después de 5 intentos fallidos, la cuenta se bloquea por 15 minutos.
- El servidor solo acepta conexiones desde la misma computadora. Para usarlo en red hacen falta un servidor de producción y HTTPS.

## Desarrollo

```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

| Ubicación | Contenido |
| --- | --- |
| `labmanage/servicios/` | Reglas del negocio, sin dependencias de la web |
| `labmanage/rutas/` | Páginas y formularios |
| `labmanage/templates/` y `static/` | Interfaz |
| `labmanage/esquema.sql` | Tablas de la base |
| `labmanage/migracion.py` | Importación de los JSON originales |
| `tests/` | Tests automáticos |
