import json
import sqlite3
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def cleanup_database():
    conn = sqlite3.connect("database/gemaerp.db")
    cursor = conn.cursor()
    try:
        # Borrar registros de prueba
        cursor.execute("DELETE FROM producto_modificadores")
        cursor.execute("DELETE FROM formulas_detalle")
        cursor.execute("DELETE FROM formulas")
        
        # Obtener IDs de productos creados para la prueba
        cursor.execute("SELECT id FROM productos WHERE sku IN ('TST-BURGER', 'TST-PAN', 'TST-CARNE')")
        prod_ids = [r[0] for r in cursor.fetchall()]
        if prod_ids:
            placeholders = ",".join("?" for _ in prod_ids)
            cursor.execute(f"DELETE FROM existencias WHERE id_producto IN ({placeholders})", prod_ids)
            cursor.execute(f"DELETE FROM kardex WHERE id_producto IN ({placeholders})", prod_ids)
            cursor.execute(f"DELETE FROM ventas_detalle WHERE id_producto IN ({placeholders})", prod_ids)
            cursor.execute(f"DELETE FROM productos WHERE id IN ({placeholders})", prod_ids)
            
        cursor.execute("DELETE FROM ventas WHERE observaciones = 'TEST HAMBURGUESERIA'")
        conn.commit()
    except Exception as e:
        print(f"Error en limpieza: {e}")
    finally:
        conn.close()

def run_tests():
    print("=== INICIANDO LIMPIEZA DE BASE DE DATOS ===")
    cleanup_database()
    
    print("\n=== AUTENTICACIÓN CON ADMIN ===")
    login_payload = {"username": "ADMIN", "password": "admin123"}
    response = client.post("/auth/login", json=login_payload)
    if response.status_code != 200:
        print(f"FAIL: Login fallido: {response.json()}")
        return False
        
    res = response.json()
    token = res["access_token"]
    auth_headers = {"Authorization": f"Bearer {token}"}
    print("SUCCESS: Login exitoso.")

    print("\n=== CREANDO PRODUCTOS DE PRUEBA ===")
    # 1. Pan (Insumo)
    pan_payload = {
        "sku": "TST-PAN",
        "referencia": "PAN-01",
        "nombre": "PAN DE HAMBURGUESA",
        "descripcion": "PAN AJONJOLI",
        "color": "BEIGE",
        "talla": "UNICO",
        "precio_venta": 800.0,
        "costo_promedio": 400.0,
        "porcentaje_iva": 0.0
    }
    client.post("/productos", json=pan_payload, headers=auth_headers)
    
    # 2. Carne (Insumo)
    carne_payload = {
        "sku": "TST-CARNE",
        "referencia": "CARNE-150",
        "nombre": "CARNE DE RES 150G",
        "descripcion": "CARNE MOLIDA PARRILLA",
        "color": "ROJO",
        "talla": "150G",
        "precio_venta": 5000.0,
        "costo_promedio": 3000.0,
        "porcentaje_iva": 0.0
    }
    client.post("/productos", json=carne_payload, headers=auth_headers)
    
    # 3. Hamburguesa Especial (Producto terminado)
    burger_payload = {
        "sku": "TST-BURGER",
        "referencia": "BURGER-ESP",
        "nombre": "HAMBURGUESA ESPECIAL TEST",
        "descripcion": "HAMBURGUESA CON MODIFICADORES",
        "color": "MIX",
        "talla": "STND",
        "precio_venta": 15000.0,
        "costo_promedio": 8000.0,
        "porcentaje_iva": 8.0  # Impuesto al consumo de restaurantes en Colombia es usualmente 8%
    }
    resp_burger = client.post("/productos", json=burger_payload, headers=auth_headers)
    
    # Obtener IDs
    conn = sqlite3.connect("database/gemaerp.db")
    cursor = conn.cursor()
    
    cursor.execute("SELECT id FROM productos WHERE sku = 'TST-PAN'")
    pan_id = cursor.fetchone()[0]
    
    cursor.execute("SELECT id FROM productos WHERE sku = 'TST-CARNE'")
    carne_id = cursor.fetchone()[0]
    
    cursor.execute("SELECT id FROM productos WHERE sku = 'TST-BURGER'")
    burger_id = cursor.fetchone()[0]
    
    conn.close()
    
    print(f"Productos creados. IDs -> Pan: {pan_id}, Carne: {carne_id}, Hamburguesa: {burger_id}")

    print("\n=== CARGANDO STOCK INICIAL DE INSUMOS ===")
    # Registrar stock para los insumos (Bodega 1)
    conn = sqlite3.connect("database/gemaerp.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO existencias (id_producto, id_bodega, cantidad) VALUES (?, 1, 100.0)", (pan_id,))
    cursor.execute("INSERT OR REPLACE INTO existencias (id_producto, id_bodega, cantidad) VALUES (?, 1, 50.0)", (carne_id,))
    cursor.execute("INSERT OR REPLACE INTO existencias (id_producto, id_bodega, cantidad) VALUES (?, 1, 0.0)", (burger_id,)) # Hamburguesa final tiene 0 inicial
    conn.commit()
    conn.close()
    print("Stock inicial cargado.")

    print("\n=== CREANDO FÓRMULA / RECETA ===")
    # Crear receta para Hamburguesa
    conn = sqlite3.connect("database/gemaerp.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO formulas (id_producto_terminado, nombre, instrucciones) VALUES (?, 'RECETA HAMBURGUESA', 'Parrilla')", (burger_id,))
    formula_id = cursor.lastrowid
    
    # 1 unidad de pan y 1 unidad de carne
    cursor.execute("INSERT INTO formulas_detalle (id_formula, id_insumo, cantidad_teorica) VALUES (?, ?, 1.0)", (formula_id, pan_id))
    cursor.execute("INSERT INTO formulas_detalle (id_formula, id_insumo, cantidad_teorica) VALUES (?, ?, 1.0)", (formula_id, carne_id))
    conn.commit()
    conn.close()
    print(f"Fórmula #{formula_id} registrada con éxito.")

    print("\n=== CONFIGURANDO MODIFICADOR / ADICIÓN DE COSTO ===")
    # Registrar modificador: Tocino (+ 3000 COP)
    mod_payload = {
        "nombre": "ADICION TOCINETA",
        "precio_adicional": 3000.0,
        "tipo": "ADICION"
    }
    resp_mod = client.post(f"/productos/{burger_id}/modificadores", json=mod_payload, headers=auth_headers)
    print(f"Registro modificador: {resp_mod.json()}")
    if resp_mod.status_code != 200:
        print("FAIL: No se pudo crear modificador.")
        return False

    print("\n=== PRUEBA 1: COMPRA CON DESCUENTO DE RECETA ACTIVADO ===")
    # 1. Habilitar descontar_insumos_automatica
    config_update = {
        "nit": "900000000-1",
        "razon_social": "JFSTORE POS SAS",
        "nombre_comercial": "JFSTORE",
        "iva_defecto": 19.0,
        "uvt_vigente": 50000.0,
        "impuesto_bolsa": 100.0,
        "ciudad": "BOGOTA",
        "descontar_insumos_automatica": 1
    }
    client.put("/configuracion", json=config_update, headers=auth_headers)
    
    # Verificar que el flag de config cambió en la DB
    conn = sqlite3.connect("database/gemaerp.db")
    cursor = conn.cursor()
    cursor.execute("SELECT descontar_insumos_automatica FROM configuracion WHERE id = 1")
    flag = cursor.fetchone()[0]
    conn.close()
    print(f"Flag descontar_insumos_automatica en DB: {flag} (Debe ser 1)")
    if flag != 1:
        print("FAIL: Configuración no se actualizó.")
        return False

    # 2. Registrar venta POS de Hamburguesa con Adición de Tocino (Total cobro: 15,000 + 3,000 = 18,000 COP)
    # Mandamos notas: "+ ADICION TOCINETA"
    sale_payload = {
        "id_cliente": 1,
        "id_usuario_vende": 1,
        "id_vendedor": 1,
        "medio_pago": "EFECTIVO",
        "items": [
            {
                "id_producto": burger_id,
                "cantidad": 2.0, # Vendemos 2 hamburguesas
                "precio_venta_unitario": 18000.0, # Precio con adición
                "porcentaje_iva": 8.0,
                "id_bodega": 1,
                "notas": "+ ADICION TOCINETA"
            }
        ],
        "observaciones": "TEST HAMBURGUESERIA"
    }
    
    resp_sale = client.post("/ventas", json=sale_payload, headers=auth_headers)
    print(f"Respuesta venta: {resp_sale.json()}")
    if resp_sale.status_code != 200:
        print("FAIL: Error al registrar venta POS.")
        return False

    # 3. Validar existencias de insumos (Debieron restarse 2 panes y 2 carnes)
    conn = sqlite3.connect("database/gemaerp.db")
    cursor = conn.cursor()
    
    cursor.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = 1", (pan_id,))
    stock_pan_final = cursor.fetchone()[0]
    
    cursor.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = 1", (carne_id,))
    stock_carne_final = cursor.fetchone()[0]
    
    conn.close()
    
    print(f"Stock Pan (Inicial: 100) -> Final: {stock_pan_final} (Debe ser 98.0)")
    print(f"Stock Carne (Inicial: 50) -> Final: {stock_carne_final} (Debe ser 48.0)")
    
    if stock_pan_final != 98.0 or stock_carne_final != 48.0:
        print("FAIL: No se descontaron las cantidades correctas de insumos mediante receta automática.")
        return False
    print("SUCCESS: Descuento automático de insumos en venta directa comprobado.")

    print("\n=== PRUEBA 2: COMPRA CON DESCUENTO DE RECETA DESACTIVADO ===")
    # Desactivar descontar_insumos_automatica
    config_update["descontar_insumos_automatica"] = 0
    client.put("/configuracion", json=config_update, headers=auth_headers)
    
    # Vender otra hamburguesa
    sale_payload["items"][0]["cantidad"] = 1.0
    resp_sale2 = client.post("/ventas", json=sale_payload, headers=auth_headers)
    print(f"Respuesta segunda venta: {resp_sale2.json()}")
    
    # Validar existencias de insumos (Debieron quedarse iguales: 98 y 48)
    conn = sqlite3.connect("database/gemaerp.db")
    cursor = conn.cursor()
    
    cursor.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = 1", (pan_id,))
    stock_pan_final2 = cursor.fetchone()[0]
    
    cursor.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = 1", (carne_id,))
    stock_carne_final2 = cursor.fetchone()[0]
    
    conn.close()
    
    print(f"Stock Pan (Prueba 2) -> Final: {stock_pan_final2} (Debe ser 98.0)")
    print(f"Stock Carne (Prueba 2) -> Final: {stock_carne_final2} (Debe ser 48.0)")
    
    if stock_pan_final2 != 98.0 or stock_carne_final2 != 48.0:
        print("FAIL: Se descontaron los insumos a pesar de estar desactivado el flag.")
        return False
    print("SUCCESS: Desactivación de descuento automático comprobada.")
    
    # Limpiar datos de prueba al terminar con éxito
    cleanup_database()
    print("\n=== VALIDACIÓN COMPLETA SIN ERRORES ===")
    return True

if __name__ == "__main__":
    success = run_tests()
    if not success:
        exit(1)
