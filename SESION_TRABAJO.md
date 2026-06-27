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

1. Reportes avanzados: graficas de ventas por periodo
2. Modulo de devoluciones en UI del POS
3. Toma fisica de inventario desde la UI
4. Exportacion PDF/Excel de reportes
5. Migracion a PostgreSQL para multiusuario

### Comandos para Retomar
```powershell
cd C:\Users\LENOVO\Desktop\APIShoes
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
