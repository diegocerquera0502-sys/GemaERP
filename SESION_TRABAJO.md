# JFStore - Registro de Sesiones de Trabajo

## Sesion 1 — 21 Junio 2026

### Estado al Inicio
- Proyecto recien construido, servidor levantando correctamente
- Frontend SPA operativo con dark mode

### Problemas Encontrados y Resueltos

#### Error de acceso al login
- Causa: Token JWT expirado / problema de validacion en checkLoginStatus
- Fix: Revisado checkLoginStatus en app.js, validacion de localStorage correcta

#### Error de conexion al crear Proveedor
- Causa 1: Parametro incorrecto lead_time_dias en vez de lead_time (main.py L524)
- Causa 2: Campo nombre_comercial NOT NULL no se estaba pasando (main.py L524)
- Causa 3: GET /proveedores devolvia tuplas crudas, frontend esperaba dicts
- Fix: Corregidos 3 bugs simultaneos en main.py

#### SQLite database is locked en Entradas de Almacen
- Causa: registrar_movimiento abria nueva conexion mientras habia transaccion activa
- Fix: Cursor injection en inventory_logic.py - se pasa cursor existente

### Archivos Modificados en esta Sesion
- main.py: Fix registrar_proveedor (args + formato respuesta GET)
- apps/inventarios/inventory_logic.py: Cursor injection en registrar_movimiento

### Tests Ejecutados
- test_flujo_completo.py: 7/7 pasos [OK] - FLUJO COMPLETO VALIDADO
- validate_pos.py: Validacion de POS y ventas

### Estado al Cerrar
- Flujo ERP completo 100% funcional y validado
- Git inicializado con commit inicial en rama main
- Rama dev creada para desarrollo futuro
- README.md y documentos de contexto creados

---

## Sesion 2 — 24 Junio 2026 (Actual)

### Problemas Encontrados y Resueltos

#### Problema de Maquetación en Tabla de Proveedores y Usuarios
- Causa: CSS de `display: flex` aplicado directamente sobre la celda `<td>` rompía el borde inferior en algunas filas.
- Fix: Modificado `app.js` para envolver los botones de acción dentro de un `<div>` interno transparente, restaurando la estructura de la celda de tabla.

#### Visualización del Detalle de Ajustes Manuales (El Ojo)
- Petición: Se solicitaba un botón de ojo en el módulo de ajustes para ver las referencias afectadas.
- Fix: Se creó el endpoint `GET /inventario/ajustes/{id}` en `main.py` y se vinculó al botón de ojo en el frontend (`app.js`) para desplegar un modal con el detalle.

#### Falta de Actualización del Módulo de Inventarios
- Causa: Tras realizar una Entrada de Almacén o un Ajuste, el inventario visual no reflejaba los cambios automáticamente debido a que `loadProducts()` dependía de la caché estática en IndexedDB.
- Fix: Se añadió el parámetro `forceSync` a `loadProducts(true)` y se mandó llamar forzosamente a la sincronización tras confirmar entradas, traslados, ajustes y recepciones para invalidar la caché del navegador.

### Archivos Modificados
- `frontend/app.js`: Maquetación de tablas, lógica modal de Ajustes, corrección de caché de `loadProducts`.
- `frontend/index.html`: Se agregó la cabecera "Acciones" a la tabla de ajustes.
- `main.py`: Se agregó el endpoint para detalles de ajustes.

### Estado al Cerrar
- Los problemas visuales y de actualización en vivo fueron solucionados.
- Cambios consolidados y fusionados en rama `main`.

---

## Proxima Sesion — Por Hacer

1. 🚨 **URGENTE: Implementar Plan de Acción de Ciberseguridad** (Blindaje de secretos en .env, Privacidad Legal de Clientes y Anti-fuerza bruta). Ver CIBERSEGURIDAD.md.
1. Reportes avanzados: graficas de ventas por periodo
2. Modulo de devoluciones en UI del POS
3. Toma fisica de inventario desde la UI
4. Exportacion PDF/Excel de reportes
5. Migracion a PostgreSQL para multiusuario

### Comandos para Retomar
```powershell
cd C:\Users\LENOVO\Desktop\GemaERP
git status                    # Ver cambios pendientes
python main.py                # Levantar servidor
```

## Sesion 3 — 26 Junio 2026

### Mejoras Funcionales y Arquitectónicas
- **Creación de Matriz de Zapatos**: Se modificó la creación de productos para manejar una referencia padre y generar combinaciones de Talla/Color bajo un mismo SKU base con extensión (Ej. `JFS-000010-38-NEGRO`).
- **Separación Maestro vs Inventario**:
  - Se dividió el módulo en `Maestro de Zapatos` (catálogo y edición base) y `Stock y Existencias` (logística operativa y visualización de matrices).
  - El maestro de zapatos permite editar un SKU base y propaga cambios a todas las variantes.
- **Filtro de Órdenes de Compra**: Las listas desplegables de Tallas y Colores en la creación de O.C. ahora actúan como un filtro reactivo a los atributos creados en el SKU maestro.
- **Corrección de IVA en Órdenes de Compra**: Se heredó correctamente el `% de IVA` y Costo Promedio del maestro de ítems hacia la orden de compra.
- **Corrección Tipográfica**: Actualización en base de datos de 'REEBOOK' a 'REEBOK'.

### Archivos Modificados
- `frontend/app.js`: Lógicas separadas de renderMaestroTable y renderMatrixInventoryTable. 
- `frontend/index.html`: Nuevas pestañas de navegación para Maestro e Inventario.
- `main.py`: Nuevos endpoints (ej. `/productos/referencia/{referencia}`, sub-variantes, etc).
- `apps/inventarios/inventory_logic.py`: Actualización de lógicas para matrices y actualización masiva por referencia.

### Estado al Cerrar
- UI más limpia, con separación clara de catálogo de productos (creación/edición) vs módulo de inventario (existencias físicas).
- Sistema de variantes operativo.

---

## Sesion 4 — 27 Junio 2026

### Mejoras Funcionales y Arquitectónicas
- **Gestión de Caja en POS**: Bloqueo estricto del módulo POS si el cajero no tiene un turno de caja abierto.
- **Bug Fix Crítico (Error 500)**: Se corrigió la consulta de base de datos en `estado_caja` (`main.py`) inyectando `conn.row_factory = sqlite3.Row` para evitar el crasheo `tuple indices must be integers`.
- **Caché de Navegador**: Se añadió bypass de caché en el fetch de estado de caja para evitar que el UI se quede pegado mostrando "Caja Cerrada" a pesar del éxito en la base de datos.
- **Auditoría de Movimientos Menores**: 
  - Se modificó la tabla `cajas_movimientos` agregando `id_usuario`.
  - Se implementó una mini-tabla dentro del panel de Caja para mostrar los gastos/ingresos ingresados en el turno en tiempo real.
  - Se añadió un reporte gerencial "Auditoría de Gastos de Caja" para visualizar de manera histórica y cruzada todos los gastos (quién y en qué).
- **Corrección Fórmula de Arqueo**: Se integró el conteo de *Ingresos Extra* y *Egresos* al cálculo de Cierre de Caja.

### Archivos Modificados
- `main.py`: Nuevos endpoints para reporte de movimientos de caja y corrección de sqlite3.Row.
- `database/schema_v1.sql`: Actualización de tabla `cajas_movimientos` con `id_usuario`.
- `apps/ventas/sales_logic.py`: Fórmula de cálculo de cierre de caja.
- `frontend/app.js`: Lógica de validación, fetch sin caché y actualización de UI de Caja y Reportes.
- `frontend/index.html`: Nueva tabla en `#tab-reportes`.

### Estado al Cerrar
- POS completamente blindado a las políticas de Arqueo de Caja.
- Auditoría 100% visible para control de gastos menores.

---

## Sesion 5 — 28 Junio 2026

### Mejoras Funcionales y Reportes
- **Generación de Reportes Excel**:
  - Módulo de Órdenes & Entradas: Pestaña de reportes para exportar Órdenes de Compra y Entradas de Almacén a Excel (usando la librería XLSX).
  - Módulo de Inventario: Nueva pestaña "Informes" con opción "Stock Detallado (Items)" para exportar el catálogo completo desglosado por variante y con stock real.
- **Control de Acceso (RBAC) en Maestro de Zapatos**:
  - Restricción confirmada: La columna "Acciones" (con botones Matriz y Editar) es invisible (100% oculta) para usuarios Asesores, Operarios y Auditores, garantizando que nadie sin rol ADMIN pueda modificar datos base ni acceder a los botones internos del catálogo.
- **Mejoras Visuales Generales**:
  - Arreglos de estilos en la tabla principal y carga dinámica de las pestañas internas de los módulos, imitando la experiencia Single Page Application.

### Archivos Modificados
- `frontend/index.html`: Modificación de pestañas para compras e inventarios, librería XLSX.
- `frontend/app.js`: Lógica de exportación de Excel, toggle de reportes en Inventarios y ajuste de RBAC.
- `main.py`: Nuevas validaciones.

### Estado al Cerrar
- Los módulos de reporte en formato Excel están 100% operativos.
- Preparado el terreno (commits limpios y documentados) para la inminente implementación del módulo de "Inventarios Selectivos/Cíclicos" en Ajustes Manuales.


---

## Sesion 6 — 28 Junio 2026

### Implementación del Módulo de Inventarios Cíclicos / Selectivos
- **Activación de Base de Datos**: Se habilitaron las tablas inventario_conteos e inventario_conteos_detalle para registrar los conteos físicos del almacén.
- **Backend (API)**:
  - Se crearon endpoints en main.py para listar conteos, obtener detalles teóricos, guardar progreso físico y procesar/generar ajustes automáticos.
  - El sistema detecta sobrantes y faltantes automáticamente y crea movimientos de tipo Ajuste Manual en la tabla inventario_ajustes y inventario_ajustes_detalle.
- **Frontend (UI)**:
  - Se añadió la pestaña Inventarios Selectivos / Cíclicos dentro de Ajustes Manuales.
  - Se construyó una ventana modal interactiva (Hoja de Trabajo) que permite digitar el stock físico y calcula la diferencia matemática en tiempo real, coloreándola de verde (sobrante) o rojo (faltante).
  - Bugfix: Se refactorizaron los listeners del frontend a un esquema de Delegación de Eventos (event delegation) en el body y se usaron clases CSS (.active) para hacer a prueba de balas el despliegue del modal ante bloqueadores estrictos de navegador y caché.

### Archivos Modificados
- main.py: Nuevos endpoints de /inventario/conteos.
- rontend/index.html: Nueva estructura HTML para el modal y pestañas.
- rontend/app.js: Lógica completa de creación, guardado, edición, procesamiento de conteos cíclicos y refactorización a event delegation.

### Estado al Cerrar
- El módulo de Auditoría Física y Conteo de Inventarios está completado al 100%, operando sin errores y sincronizado permanentemente con el Stock Teórico del maestro de productos.

---

## Sesion 7 — 29 Junio 2026

### Implementación del Plan de Ciberseguridad y Pruebas de Estrés
- **Políticas de Contraseñas (Caducidad y Fuerza Mínima)**:
  - Se modificó la base de datos `usuarios` para incluir la columna `fecha_cambio_clave`.
  - Se configuró la API (FastAPI) para detectar cuentas con credenciales obsoletas o iniciales, forzando un flag `debe_cambiar_clave`.
  - Se implementó un modal no-bypasseable en el Frontend (`app.js`, `index.html`) que intercepta el login exitoso y exige la actualización de la contraseña si esta caducó o es insegura.
- **Validación Criptográfica y UX**:
  - Se programó la validación estricta de mayúsculas, minúsculas, números y longitud.
  - Se implementó un control en el campo de contraseña ("Ojito") ocultando el control nativo obsoleto de Microsoft Edge (`::-ms-reveal`) e inyectando lógica limpia en JavaScript.
- **Pruebas de Estrés y Alta Concurrencia**:
  - Se construyó un script avanzado de Python (`stress_test.py`) con `concurrent.futures` simulando 3 administradores paralelos.
  - Se comprobó la creación concurrente de 30 proveedores, 15 productos, Órdenes de Compra y Entradas de Kardex al mismo tiempo.
  - **Bug Fix Crítico (SQLite Thread Safety)**: Bajo alta presión, SQLite rechazó las operaciones lanzando `SQLite objects created in a thread can only be used in that same thread`. Se reestructuró `core/database_manager.py` eliminando el anti-patrón de conexiones globales (`self.conn`) y garantizando una nueva conexión en cada hilo de Request con `check_same_thread=False` y modo WAL activado, asegurando estabilidad industrial.
- **Validación Matemática Perfecta**:
  - Se auditó mediante scripts locales el 100% del `Kardex` (Entradas, Salidas y Ajustes positivos/negativos) contra la tabla de `existencias`. **Cero discrepancias (100% de integridad)** comprobando la eficiencia de las reglas de negocio, incluyendo la prevención exitosa de lavado de activos (bloqueo automático de 5 UVT sobre consumos anónimos durante las pruebas de estrés).

### Archivos Modificados
- `core/database_manager.py`: Refactorización de conexión Thread-Safe para SQLite/PostgreSQL.
- `main.py`: Nuevos endpoints de `/auth/update-password` y validación de `fecha_cambio_clave`.
- `frontend/app.js`: Interceptor de login, modal de seguridad y control visual de contraseñas.
- `frontend/index.html`: UI del modal rojo de obligatoriedad y ofuscación de MS-Edge.
- `frontend/styles.css`: CSS del modal y ojito.
- `database/schema_v1.sql`: Tablas adaptadas.

### Estado al Cerrar
- Las ramas de Git `main`, `dev`, y `dev-experimentos` han sido sincronizadas al commit más reciente.
- Sistema a prueba de balas en ciberseguridad transaccional e integridad matemática de la base de datos bajo ataque concurrente.

---

## Sesion 8 — 19 Julio 2026 (Actual)

### Mejoras Funcionales, Limpieza de Base de Datos y Unificación de Módulos (Subtabs)
- **Limpieza de Transacciones de Base de Datos (Listo para Producción)**:
  - Se eliminó todo el historial transaccional de la base de datos SQLite (`gemaerp.db`), incluyendo ventas, compras, nómina, movimientos de inventario y comandas de restaurante.
  - Se mantuvieron las semillas maestras (cuentas PUC, turnos de caja, bodegas) y clientes anónimos requeridos (`CONSUMIDOR FINAL` NIT `222222222222` y `CLIENTES VARIOS` NIT `999999999`).
  - Se reiniciaron las secuencias de base de datos (`sqlite_sequence`) y contadores consecutivos para iniciar desde `1`.
- **Migración a Unidades Gastronómicas (Gramos y Millilitros)**:
  - Se migraron los insumos clave (Harina de Trigo, Azúcar Refinada a `GR` y Leche Entera a `ML`), reescalando sus inventarios físicos y costos promedio ponderados correspondientes para evitar decimales incómodos en la formulación de recetas.
- **Campos Tributarios y Bancarios en Proveedores**:
  - Se implementó la selección de Tipo de Persona (Natural/Jurídica), DV (Dígito de Verificación), Régimen Fiscal, Condición de Pago y datos bancarios de tesorería (Banco, Tipo y Número de Cuenta) tanto en backend como frontend.
- **Unificación de Módulos (Diseño SPA por Pestañas Secundarias)**:
  - **POS (Punto de Venta)**: Agrupación de Facturación POS, Toma Pedidos (Tablet), Cocina KDS y Clientes bajo pestañas internas del POS, removiendo los accesos directos independientes de la barra lateral.
  - **Stock y Existencias**: Agrupación de Inventario Actual, Ajustes Stock, Traslados y Reportes bajo pestañas internas, removiendo los accesos directos redundantes.
  - **Maestro de Items**: Agrupación de Lista de Items y Recetas & Cocina (Fórmulas e Iniciar Producción) bajo pestañas internas del Maestro.
  - **Configuración**: Agrupación de Datos de la Sede y Asesores & Acceso bajo pestañas internas de Configuración.
- **Análisis de Adaptabilidad Móvil**:
  - Se realizó una investigación robusta en la web sobre patrones adaptativos en ERPs (SAP Fiori, NetSuite, Dynamics 365, Odoo) y se identificaron los 6 principales gaps de UX móvil en GemaERP, documentando soluciones de CSS y JS en `mobile_erp_analysis.md`.

### Archivos Modificados
- `frontend/index.html`: Estructura unificada de sub-pestañas internas en POS, Stock, Maestro y Configuración, incremento de versión de hojas de estilo.
- `frontend/app.js`: Manejo dinámico de clics de subtabs, recarga reactiva de datos al navegar desde la barra lateral, limpieza de RBAC para pestañas consolidadas.
- `frontend/styles.css`: Clases de visualización y animación para sub-panes.
- `mobile_erp_analysis.md`: Reporte de adaptabilidad móvil y blueprints.
- `task.md`: Registro de tareas con lista de pendientes de responsividad móvil.

### Estado al Cerrar
- El sistema de comanderos, KDS, inventarios y administración de GemaERP se encuentra 100% unificado en una experiencia Single Page Application limpia y optimizada.
- El servidor de desarrollo y la base de datos se encuentran activos y validados sin errores de backend.
