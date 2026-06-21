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
git checkout dev              # Cambiar a rama de desarrollo
python main.py                # Levantar servidor
python test_flujo_completo.py # Verificar que todo sigue OK
```
