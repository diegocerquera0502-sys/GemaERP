import json
import sqlite3
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def run_tests():
    print("=== TEST: ACTIVACIÓN / INACTIVACIÓN DE ITEMS DEL PORTAFOLIO ===")
    
    # 1. Login con ADMIN
    login_payload = {"username": "ADMIN", "password": "admin123"}
    resp_login = client.post("/auth/login", json=login_payload)
    assert resp_login.status_code == 200, f"Error en login: {resp_login.text}"
    token = resp_login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("[OK] Login como ADMIN exitoso.")

    # 2. Obtener lista de productos actuales
    resp_prods = client.get("/productos", headers=headers)
    assert resp_prods.status_code == 200, f"Error al obtener productos: {resp_prods.text}"
    prods = resp_prods.json()
    print(f"[INFO] Total productos en sistema: {len(prods)}")
    
    if len(prods) == 0:
        print("[WARN] No hay productos para probar. Creando producto de prueba...")
        sample_prod = {
            "sku": "TEST-INACT-01",
            "referencia": "REF-INACT-01",
            "nombre": "PRODUCTO DE PRUEBA INACTIVAR",
            "linea": "GENERAL",
            "sub_linea": "GENERAL",
            "precio_venta": 25000.0,
            "costo_promedio": 12000.0,
            "porcentaje_iva": 19.0
        }
        r_create = client.post("/productos", json=sample_prod, headers=headers)
        assert r_create.status_code == 200
        ref_test = "REF-INACT-01"
    else:
        ref_test = prods[0]["referencia"]
        
    print(f"[INFO] Referencia seleccionada para prueba: '{ref_test}'")

    # 3. Probar PATCH /productos/referencia/{referencia}/estado para INACTIVAR (apagar)
    print(f"3. Inactivando referencia '{ref_test}'...")
    resp_inact = client.patch(f"/productos/referencia/{ref_test}/estado", json={"activo": False}, headers=headers)
    assert resp_inact.status_code == 200, f"Error al inactivar: {resp_inact.text}"
    print(f"[OK] Respuesta inactivación: {resp_inact.json()['message']}")

    # Validar en base de datos SQLite directamente
    conn = sqlite3.connect("database/gemaerp.db")
    cur = conn.cursor()
    cur.execute("SELECT activo FROM productos WHERE referencia = ?", (ref_test,))
    estados = [row[0] for row in cur.fetchall()]
    conn.close()
    assert all(e == 0 for e in estados), f"Esperado activo=0 para todos, pero se encontró: {estados}"
    print(f"[OK] Base de datos confirma activo=0 para todos los items de '{ref_test}'.")

    # Validar en GET /productos
    prods_after = client.get("/productos", headers=headers).json()
    items_ref = [p for p in prods_after if p["referencia"] == ref_test]
    assert all(p["activo"] is False for p in items_ref), "GET /productos no reflejó activo=False"
    print(f"[OK] GET /productos refleja correctamente activo=False.")

    # 4. Probar PATCH /productos/referencia/{referencia}/estado para REACTIVAR (encender)
    print(f"4. Reactivando referencia '{ref_test}'...")
    resp_act = client.patch(f"/productos/referencia/{ref_test}/estado", json={"activo": True}, headers=headers)
    assert resp_act.status_code == 200, f"Error al reactivar: {resp_act.text}"
    print(f"[OK] Respuesta reactivación: {resp_act.json()['message']}")

    # Validar en base de datos
    conn = sqlite3.connect("database/gemaerp.db")
    cur = conn.cursor()
    cur.execute("SELECT activo FROM productos WHERE referencia = ?", (ref_test,))
    estados_act = [row[0] for row in cur.fetchall()]
    conn.close()
    assert all(e == 1 for e in estados_act), f"Esperado activo=1, se encontró: {estados_act}"
    print(f"[OK] Base de datos confirma activo=1 para '{ref_test}'.")

    # 5. Probar actualización de estado mediante PUT /productos/referencia/{referencia} (Editar Modal)
    print(f"5. Probando inactivación a través de PUT /productos/referencia/{ref_test}...")
    first_item = items_ref[0]
    update_payload = {
        "nombre": first_item["nombre"],
        "linea": first_item["linea"],
        "sub_linea": first_item["sub_linea"],
        "precio_venta": first_item["precio_venta"],
        "activo": False
    }
    resp_put = client.put(f"/productos/referencia/{ref_test}", json=update_payload, headers=headers)
    assert resp_put.status_code == 200, f"Error en PUT: {resp_put.text}"
    
    conn = sqlite3.connect("database/gemaerp.db")
    cur = conn.cursor()
    cur.execute("SELECT activo FROM productos WHERE referencia = ?", (ref_test,))
    estados_put = [row[0] for row in cur.fetchall()]
    conn.close()
    assert all(e == 0 for e in estados_put), f"Esperado activo=0 tras PUT, se encontró: {estados_put}"
    print(f"[OK] PUT /productos/referencia actualizó activo=0 con éxito.")

    # Restaurar a activo=True para dejar la base de datos limpia
    resp_restore = client.patch(f"/productos/referencia/{ref_test}/estado", json={"activo": True}, headers=headers)
    assert resp_restore.status_code == 200
    print(f"[OK] Referencia restaurada a activo=1 para finalizar.")

    print("\n=== TODAS LAS VALIDACIONES DE INACTIVACIÓN/ACTIVACIÓN PASARON AL 100% ===")

if __name__ == "__main__":
    run_tests()
