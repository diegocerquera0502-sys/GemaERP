import json
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def cleanup_database():
    import sqlite3
    conn = sqlite3.connect("database/apishoes.db")
    cursor = conn.cursor()
    try:
        # Encontrar ID de producto de prueba
        cursor.execute("SELECT id FROM productos WHERE sku = '7709998887771'")
        prod_row = cursor.fetchone()
        if prod_row:
            prod_id = prod_row[0]
            # Borrar dependencias
            cursor.execute("DELETE FROM existencias WHERE id_producto = ?", (prod_id,))
            cursor.execute("DELETE FROM kardex WHERE id_producto = ?", (prod_id,))
            cursor.execute("DELETE FROM ventas_detalle WHERE id_producto = ?", (prod_id,))
            cursor.execute("DELETE FROM productos WHERE id = ?", (prod_id,))

        # Encontrar ID de producto de prueba autogenerado
        cursor.execute("SELECT id FROM productos WHERE referencia = 'SHOE-AUTO-TEST'")
        for auto_row in cursor.fetchall():
            auto_id = auto_row[0]
            cursor.execute("DELETE FROM existencias WHERE id_producto = ?", (auto_id,))
            cursor.execute("DELETE FROM kardex WHERE id_producto = ?", (auto_id,))
            cursor.execute("DELETE FROM ventas_detalle WHERE id_producto = ?", (auto_id,))
            cursor.execute("DELETE FROM productos WHERE id = ?", (auto_id,))
        
        # Encontrar ID de cliente de prueba
        cursor.execute("SELECT id FROM clientes WHERE nit = '1000200300'")
        cli_row = cursor.fetchone()
        if cli_row:
            cli_id = cli_row[0]
            cursor.execute("DELETE FROM clientes_abonos WHERE id_cliente = ?", (cli_id,))
            cursor.execute("DELETE FROM clientes_creditos WHERE id_cliente = ?", (cli_id,))
            cursor.execute("DELETE FROM ventas WHERE id_cliente = ?", (cli_id,))
            cursor.execute("DELETE FROM clientes WHERE id = ?", (cli_id,))
            
        conn.commit()
    except Exception as e:
        print(f"Advertencia en limpieza: {e}")
    finally:
        conn.close()

def run_tests():
    print("=== LIMPIANDO DATOS ANTERIORES ===")
    cleanup_database()
    
    print("\n=== INICIANDO VALIDACIÓN INTERNA DE APIShoes (FastAPI TestClient) ===")
    
    # 1. Probar Root
    response = client.get("/api/status")
    print(f"1. Root Endpoint: Status {response.status_code}, Response: {response.json()}")
    if response.status_code != 200:
        print("FAIL: Root no responde")
        return
        
    # 2. Login con credenciales por defecto (ADMIN / admin123)
    print("\n2. Intentando Login con ADMIN...")
    login_payload = {"username": "ADMIN", "password": "admin123"}
    response = client.post("/auth/login", json=login_payload)
    print(f"Response Status: {response.status_code}")
    if response.status_code != 200:
        print(f"FAIL: Login fallido. Detalle: {response.json()}")
        return
    
    res = response.json()
    token = res["access_token"]
    user_info = res["user"]
    print(f"SUCCESS: Login exitoso. Rol: {user_info['rol']}")
    auth_headers = {"Authorization": f"Bearer {token}"}
    
    # 3. Crear un nuevo calzado (Zapato deportivo)
    print("\n3. Creando nuevo zapato...")
    new_shoe = {
        "sku": "7709998887771",
        "referencia": "SHOE-TEST-01",
        "nombre": "TENIS CORREDOR APIShoes",
        "descripcion": "TENIS DE PRUEBA PARA VALIDACION",
        "color": "NEGRO",
        "talla": "42",
        "precio_venta": 150000.0,
        "costo_promedio": 80000.0,  # Esto provocará una entrada automática de stock de 10 pares
        "porcentaje_iva": 19.0
    }
    response = client.post("/productos", json=new_shoe, headers=auth_headers)
    print(f"Response Status: {response.status_code}, Response: {response.json()}")
    if response.status_code != 200:
        print("FAIL: Creación de zapato falló")
        return
    
    # 3b. Crear zapato con SKU auto-generado, marca y género específicos
    print("\n3b. Creando nuevo zapato con SKU auto-generado...")
    auto_shoe = {
        "sku": "[AUTO-GENERADO]",
        "referencia": "SHOE-AUTO-TEST",
        "nombre": "TENIS AUTO TEST NIKE",
        "descripcion": "ZAPATO DE PRUEBA AUTOGENERADO",
        "color": "BLANCO",
        "talla": "38",
        "linea": "HOMBRE",
        "sub_linea": "NIKE",
        "precio_venta": 180000.0,
        "costo_promedio": 90000.0,
        "porcentaje_iva": 19.0,
        "imagen": "/uploads/default_shoe.png"
    }
    response = client.post("/productos", json=auto_shoe, headers=auth_headers)
    print(f"Response Status: {response.status_code}, Response: {response.json()}")
    if response.status_code != 200:
        print("FAIL: Creación de zapato auto-generado falló")
        return
    
    # 4. Obtener listado de productos para verificar que se cargaron ambos
    print("\n4. Consultando lista de productos...")
    response = client.get("/productos", headers=auth_headers)
    print(f"Response Status: {response.status_code}")
    res_p = response.json()
    target_shoe = None
    target_auto_shoe = None
    for p in res_p:
        if p["sku"] == "7709998887771":
            target_shoe = p
        elif p["referencia"] == "SHOE-AUTO-TEST":
            target_auto_shoe = p
            
    if target_shoe:
        print(f"SUCCESS: Zapato deportivo encontrado. ID: {target_shoe['id']}, Stock Inicial: {target_shoe['stock_actual']} (Debe ser 0)")
    else:
        print("FAIL: Zapato deportivo no encontrado en la lista")
        return

    if target_auto_shoe:
        print(f"SUCCESS: Zapato auto-generado encontrado. SKU: {target_auto_shoe['sku']}, Stock Inicial: {target_auto_shoe['stock_actual']} (Debe ser 0)")
        if not target_auto_shoe['sku'].startswith("JFS-"):
            print(f"FAIL: SKU no sigue el patrón autogenerado: {target_auto_shoe['sku']}")
            return
    else:
        print("FAIL: Zapato auto-generado no encontrado en la lista")
        return

    # 4b. Registrar Entrada de Almacén para cargar stock (10 pares a cada uno)
    print("\n4b. Registrando entrada de almacén para cargar stock...")
    entry_payload = {
        "id_orden_compra": None,
        "numero_factura_prov": "FAC-TEST-001",
        "observaciones": "ENTRADA DE PRUEBA EN VALIDACION",
        "items": [
            {
                "id_producto": target_shoe["id"],
                "cantidad_recibida": 10.0,
                "precio_entrada": 80000.0
            },
            {
                "id_producto": target_auto_shoe["id"],
                "cantidad_recibida": 10.0,
                "precio_entrada": 90000.0
            }
        ]
    }
    response = client.post("/compras/entradas", json=entry_payload, headers=auth_headers)
    print(f"Response Status: {response.status_code}, Response: {response.json()}")
    if response.status_code != 200:
        print("FAIL: Entrada de almacén falló")
        return

    # Verificar que el stock haya subido a 10
    response = client.get("/productos", headers=auth_headers)
    res_p = response.json()
    for p in res_p:
        if p["sku"] == "7709998887771":
            target_shoe = p
        elif p["referencia"] == "SHOE-AUTO-TEST":
            target_auto_shoe = p
    print(f"Stock después de entrada - Zapato Deportivo: {target_shoe['stock_actual']}, Zapato Autogenerado: {target_auto_shoe['stock_actual']}")
    if target_shoe["stock_actual"] != 10 or target_auto_shoe["stock_actual"] != 10:
        print("FAIL: El stock no se cargó correctamente a 10")
        return
        
    # 5. Obtener lista de clientes y registrar uno nuevo
    print("\n5. Consultando y creando cliente para crédito...")
    response = client.get("/clientes", headers=auth_headers)
    res_c = response.json()
    print(f"Clientes existentes: {len(res_c)}")
    
    new_customer = {
        "nit": "1000200300",
        "nombre": "ZAPATERO DE PRUEBA",
        "telefono": "3124567890",
        "email": "zapatero@test.com",
        "direccion": "Calle 123",
        "ciudad": "BOGOTA"
    }
    response = client.post("/clientes", json=new_customer, headers=auth_headers)
    print(f"Crear Cliente Status: {response.status_code}, Response: {response.json()}")
    if response.status_code != 200:
        print("FAIL: Creación de cliente falló")
        return
    
    # Obtener ID del nuevo cliente
    response = client.get("/clientes", headers=auth_headers)
    res_c = response.json()
    customer_id = 1
    for c in res_c:
        if c["nit"] == "1000200300":
            customer_id = c["id"]
            break
    print(f"ID del Cliente creado: {customer_id}")

    # 6. Realizar VENTA CONTADO (mayor a 5 UVT, por eso identificamos al cliente real 'customer_id')
    print("\n6. Realizando venta de CONTADO...")
    sale_contado = {
        "id_cliente": customer_id,  # Cliente real identificado para cumplir DIAN
        "id_usuario_vende": user_info["id"],
        "medio_pago": "EFECTIVO",
        "items": [
            {
                "id_producto": target_shoe["id"],
                "cantidad": 2,
                "precio_venta_unitario": 150000.0,
                "color": "NEGRO",
                "talla": "42"
            }
        ]
    }
    response = client.post("/ventas", json=sale_contado, headers=auth_headers)
    print(f"Venta Contado Status: {response.status_code}, Response: {response.json()}")
    if response.status_code != 200:
        print("FAIL: Venta Contado falló")
        return
    
    # 7. Realizar VENTA PARCIAL (Crédito con abono inicial)
    print("\n7. Realizando venta PARCIAL...")
    sale_parcial = {
        "id_cliente": customer_id,
        "id_usuario_vende": user_info["id"],
        "medio_pago": "PARCIAL",
        "abono_inicial": 50000.0,
        "items": [
            {
                "id_producto": target_shoe["id"],
                "cantidad": 1,
                "precio_venta_unitario": 150000.0,
                "color": "NEGRO",
                "talla": "42"
            }
        ]
    }
    response = client.post("/ventas", json=sale_parcial, headers=auth_headers)
    print(f"Venta Parcial Status: {response.status_code}, Response: {response.json()}")
    if response.status_code != 200:
        print("FAIL: Venta Parcial falló")
        return
    
    # 8. Consultar stock del producto para verificar descuento
    print("\n8. Verificando stock final...")
    response = client.get("/productos", headers=auth_headers)
    res_p = response.json()
    final_shoe = None
    for p in res_p:
        if p["sku"] == "7709998887771":
            final_shoe = p
            break
    print(f"Stock inicial: 10, Vendidos: 3 (2 de contado, 1 parcial), Stock final: {final_shoe['stock_actual']}")
    if final_shoe["stock_actual"] == 7:
        print("SUCCESS: Kardex y stock descontado correctamente!")
    else:
        print(f"FAIL: Stock incorrecto: {final_shoe['stock_actual']}")
        return
        
    print("\n=== VALIDACIÓN COMPLETA SIN ERRORES EN EL BACKEND ===")

if __name__ == "__main__":
    run_tests()
