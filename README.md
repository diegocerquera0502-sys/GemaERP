# GemaERP — ERP para Calzado

> Sistema ERP simplificado desarrollado con FastAPI (Python) + SQLite + Frontend SPA.

## Arranque Rapido

```powershell
cd C:\Users\LENOVO\Desktop\GemaERP
python main.py
```

Accede a: http://127.0.0.1:8001
- Usuario: ADMIN | Clave: admin123

## Flujo de Negocio ERP

```
Proveedor -> Item (stock=0) -> OC (10 uds) -> Aprobar OC -> Entrada Almacen (stock=10) -> Venta POS (stock=9)
```

## Tests

```powershell
python test_flujo_completo.py   # Flujo ERP completo
python validate_pos.py          # Validacion POS y ventas
```

## Ramas Git

- main  : Codigo estable y validado
- dev   : Desarrollo activo

## Tecnologias

- Backend:  FastAPI + SQLite + JWT + bcrypt
- Frontend: HTML5 + CSS3 + JavaScript (SPA)
- Tests:    FastAPI TestClient + Python

## Modulos

- Inventario: Productos, Kardex, Existencias por bodega
- Compras:    Proveedores, OC, Entradas de almacen
- Ventas:     POS, Credito, Factura DIAN
- Finanzas:   Contabilidad PUC, Cartera
- Usuarios:   RBAC (ADMIN / OPERADOR / AUDITOR)
\n## Novedades Recientes\n- **Variantes y Matrices**: Soporte para tallas y colores bajo una misma referencia base.\n- **Catálogo Independiente**: Maestro de Zapatos separado de Stock Operativo.\n- **Inventarios Cíclicos**: Módulo de conteo físico, conciliación y ajustes de stock automáticos.

---
Prueba de sincronizacion GemaERP (listo para subir a GitHub)
