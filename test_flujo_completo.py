"""
JFSTORE - TEST DE FLUJO COMPLETO ERP
Valida: Login -> Crear Proveedor -> Crear Item -> Crear OC -> Aprobar OC -> Entrada Almacen -> Venta POS
"""
import sqlite3
from datetime import date, timedelta
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)
OK, FAIL, INFO = "[OK]", "[FAIL]", "[INFO]"
SEP = "-" * 65


def stock_en_db(id_producto):
    conn = sqlite3.connect("database/apishoes.db")
    cur = conn.cursor()
    cur.execute(
        "SELECT COALESCE(cantidad,0) FROM existencias WHERE id_producto=? AND id_bodega=1",
        (id_producto,)
    )
    row = cur.fetchone()
    conn.close()
    return int(row[0]) if row else 0


def cleanup():
    conn = sqlite3.connect("database/apishoes.db")
    cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM proveedores WHERE nit=?", ("900TEST001",))
        prov = cur.fetchone()
        if prov:
            pid = prov[0]
            cur.execute(
                "DELETE FROM ordenes_compra_detalle WHERE id_orden IN "
                "(SELECT id FROM ordenes_compra WHERE id_proveedor=?)", (pid,)
            )
            cur.execute("DELETE FROM ordenes_compra WHERE id_proveedor=?", (pid,))
            cur.execute("DELETE FROM proveedores WHERE id=?", (pid,))
        cur.execute("SELECT id FROM productos WHERE sku=?", ("TEST-FLUJO-001",))
        prod = cur.fetchone()
        if prod:
            prx = prod[0]
            for tbl in ["entradas_almacen_detalle", "kardex", "existencias",
                        "ventas_detalle", "ordenes_compra_detalle"]:
                cur.execute(f"DELETE FROM {tbl} WHERE id_producto=?", (prx,))
            cur.execute("DELETE FROM productos WHERE id=?", (prx,))
        cur.execute(
            "SELECT id FROM entradas_almacen WHERE numero_factura_prov=?",
            ("FAC-FLUJO-TEST-001",)
        )
        for row in cur.fetchall():
            cur.execute("DELETE FROM entradas_almacen_detalle WHERE id_entrada=?", (row[0],))
            cur.execute("DELETE FROM entradas_almacen WHERE id=?", (row[0],))
        conn.commit()
        print(f"  {INFO} Base de datos limpiada de registros de prueba anteriores.")
    except Exception as e:
        print(f"  {INFO} Limpieza parcial: {e}")
    finally:
        conn.close()


def run():
    print("")
    print("=" * 65)
    print("  JFSTORE - VALIDACION DEL FLUJO COMPLETO ERP")
    print("=" * 65)
    cleanup()
    errores = []
    stock10 = 0
    stock9 = 0

    # ── PASO 0: LOGIN ────────────────────────────────────────────────
    print(f"\n{SEP}\n  PASO 0: LOGIN CON ADMIN\n{SEP}")
    r = client.post("/auth/login", json={"username": "ADMIN", "password": "admin123"})
    if r.status_code != 200:
        print(f"  {FAIL} Login fallido: {r.json()}")
        return
    token = r.json()["access_token"]
    user = r.json()["user"]
    auth = {"Authorization": f"Bearer {token}"}
    print(f"  {OK} Usuario: {user['username']} | Rol: {user['rol']}")

    # ── PASO 1: PROVEEDOR ────────────────────────────────────────────
    print(f"\n{SEP}\n  PASO 1: CREAR PROVEEDOR\n{SEP}")
    r = client.post("/proveedores", json={
        "nit": "900TEST001",
        "razon_social": "CALZADO TEST SAS",
        "telefono": "6017001234",
        "email": "test@calzadotest.com",
        "direccion": "CALLE 1 2-3",
        "ciudad": "BOGOTA",
        "lead_time_dias": 5
    }, headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code != 200:
        print(f"  {FAIL} No se pudo crear el proveedor.")
        errores.append("PASO 1")
        return
    print(f"  {OK} Proveedor CALZADO TEST SAS creado.")

    r_provs = client.get("/proveedores", headers=auth)
    # obtener_proveedores returns tuples: (id, nit, razon_social, ...)
    provs_data = r_provs.json()
    proveedor_id = None
    for p in provs_data:
        if isinstance(p, list) and len(p) > 1 and p[1] == "900TEST001":
            proveedor_id = p[0]
            break
        elif isinstance(p, dict) and p.get("nit") == "900TEST001":
            proveedor_id = p["id"]
            break
    if not proveedor_id:
        print(f"  {FAIL} No se obtuvo ID del proveedor.")
        return
    print(f"  {OK} ID del proveedor: {proveedor_id}")

    # ── PASO 2: ITEM ─────────────────────────────────────────────────
    print(f"\n{SEP}\n  PASO 2: CREAR ITEM CON STOCK 0\n{SEP}")
    r = client.post("/productos", json={
        "sku": "TEST-FLUJO-001",
        "referencia": "REF-TEST-FLUJO",
        "nombre": "TENIS TEST FLUJO COMPLETO",
        "descripcion": "PRODUCTO PRUEBA ERP",
        "color": "NEGRO",
        "talla": "40",
        "linea": "HOMBRE",
        "sub_linea": "GENERAL",
        "precio_venta": 200000.0,
        "costo_promedio": 0.0,
        "porcentaje_iva": 19.0
    }, headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code != 200:
        print(f"  {FAIL} No se pudo crear el item.")
        errores.append("PASO 2")
        return

    r_prods = client.get("/productos", headers=auth)
    producto_id = next(
        (p["id"] for p in r_prods.json() if p.get("sku") == "TEST-FLUJO-001"), None
    )
    if not producto_id:
        print(f"  {FAIL} No se encontro el producto.")
        return

    stock0 = stock_en_db(producto_id)
    print(f"  {OK} Item creado. ID: {producto_id}")
    tag0 = OK if stock0 == 0 else FAIL
    nota0 = "(correcto)" if stock0 == 0 else "(ERROR: se esperaba 0)"
    print(f"  {tag0} Stock inicial: {stock0} {nota0}")
    if stock0 != 0:
        errores.append("PASO 2: stock inicial")

    # ── PASO 3: ORDEN DE COMPRA ──────────────────────────────────────
    print(f"\n{SEP}\n  PASO 3: CREAR OC con 10 unidades\n{SEP}")
    fecha_entrega = (date.today() + timedelta(days=7)).strftime("%Y-%m-%d")
    r = client.post("/compras/ordenes", json={
        "id_proveedor": proveedor_id,
        "fecha_entrega": fecha_entrega,
        "observaciones": "OC PRUEBA FLUJO",
        "condicion_pago": "Contado",
        "items": [{
            "id_producto": producto_id,
            "cantidad": 10.0,
            "precio_unitario": 120000.0,
            "porcentaje_iva": 19.0
        }]
    }, headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code != 200:
        print(f"  {FAIL} No se pudo crear la OC.")
        errores.append("PASO 3")
        return

    r_ocs = client.get("/compras/ordenes", headers=auth)
    oc_id = next(
        (oc["id"] for oc in r_ocs.json()
         if "CALZADO TEST" in str(oc.get("proveedor", ""))), None
    )
    if not oc_id:
        print(f"  {FAIL} No se encontro la OC.")
        return
    print(f"  {OK} OC creada. ID: OC-{oc_id}")

    # ── PASO 4: APROBAR OC ───────────────────────────────────────────
    print(f"\n{SEP}\n  PASO 4: APROBAR OC-{oc_id}\n{SEP}")
    r = client.post(f"/compras/ordenes/{oc_id}/aprobar", headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code != 200:
        print(f"  {FAIL} No se pudo aprobar la OC.")
        errores.append("PASO 4")
        return
    print(f"  {OK} OC-{oc_id} aprobada correctamente.")

    # ── PASO 5: ENTRADA DE ALMACEN ───────────────────────────────────
    print(f"\n{SEP}\n  PASO 5: ENTRADA DE ALMACEN (10 unidades)\n{SEP}")
    r = client.post("/compras/entradas", json={
        "id_orden_compra": oc_id,
        "numero_factura_prov": "FAC-FLUJO-TEST-001",
        "observaciones": "ENTRADA PRUEBA FLUJO",
        "items": [{
            "id_producto": producto_id,
            "cantidad_recibida": 10.0,
            "precio_entrada": 120000.0
        }]
    }, headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code != 200:
        print(f"  {FAIL} No se pudo registrar la entrada.")
        errores.append("PASO 5")
    else:
        stock10 = stock_en_db(producto_id)
        tag10 = OK if stock10 == 10 else FAIL
        nota10 = "(correcto)" if stock10 == 10 else "(ERROR: se esperaba 10)"
        print(f"  {tag10} Stock tras entrada: {stock10} {nota10}")
        if stock10 != 10:
            errores.append("PASO 5: stock")

        r_det = client.get(f"/compras/ordenes/{oc_id}", headers=auth)
        estado_oc = r_det.json()["header"].get("estado", "?")
        if estado_oc == "RECIBIDA":
            print(f"  {OK} OC-{oc_id} cambio a estado RECIBIDA")
        else:
            print(f"  {FAIL} OC estado: {estado_oc} (se esperaba RECIBIDA)")
            errores.append("PASO 5: estado OC")

    # ── PASO 6: VENTA POS ────────────────────────────────────────────
    print(f"\n{SEP}\n  PASO 6: VENTA POS (1 unidad)\n{SEP}")
    r = client.post("/ventas", json={
        "id_cliente": 1,
        "id_usuario_vende": user["id"],
        "medio_pago": "EFECTIVO",
        "items": [{
            "id_producto": producto_id,
            "cantidad": 1,
            "precio_venta_unitario": 200000.0,
            "color": "NEGRO",
            "talla": "40"
        }],
        "observaciones": "VENTA PRUEBA FLUJO"
    }, headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code != 200:
        print(f"  {FAIL} No se pudo registrar la venta.")
        errores.append("PASO 6")
    else:
        print(f"  {OK} {r.json()['message']}")
        stock9 = stock_en_db(producto_id)
        tag9 = OK if stock9 == 9 else FAIL
        nota9 = "(correcto: 10 - 1 = 9)" if stock9 == 9 else "(ERROR: se esperaba 9)"
        print(f"  {tag9} Stock tras venta: {stock9} {nota9}")
        if stock9 != 9:
            errores.append("PASO 6: stock")

    # ── RESUMEN ──────────────────────────────────────────────────────
    print("")
    print("=" * 65)
    print("  RESUMEN FINAL DEL FLUJO")
    print("=" * 65)
    tabla = [
        ("LOGIN con ADMIN",                       "PASO 0"),
        ("Crear Proveedor (CALZADO TEST SAS)",     "PASO 1"),
        ("Crear Item (TENIS TEST FLUJO COMPLETO)", "PASO 2"),
        ("Crear OC (10 uds a $120,000 c/u)",       "PASO 3"),
        ("Aprobar OC",                             "PASO 4"),
        ("Entrada Almacen (10 uds -> stock=10)",   "PASO 5"),
        ("Venta POS (1 ud -> stock=9)",            "PASO 6"),
    ]
    for desc, tag in tabla:
        resultado = f"{FAIL} FALLO" if any(tag in e for e in errores) else f"{OK} OK"
        print(f"  {desc:<44} {resultado}")

    print("")
    print(f"  Stock inicial:              0 unidades")
    print(f"  Stock tras Entrada (ENT):  {stock10} unidades")
    print(f"  Stock tras Venta  (POS):   {stock9} unidades")
    print("")
    if not errores:
        print("  [OK] FLUJO COMPLETO VALIDADO SIN ERRORES!")
    else:
        print(f"  [FAIL] Errores encontrados en: {', '.join(errores)}")
    print("=" * 65)


if __name__ == "__main__":
    run()
