import requests
import random
import time
import sys

BASE_URL = "http://127.0.0.1:8000"
TOKEN = None
HEADERS = {}

C_OK = '\033[92m'
C_WARN = '\033[93m'
C_ERR = '\033[91m'
C_INFO = '\033[94m'
C_END = '\033[0m'

def log(msg, color=C_INFO):
    print(f"{color}{msg}{C_END}")

def wait(ms=500):
    time.sleep(ms/1000.0)

def do_login():
    global TOKEN, HEADERS
    log("Iniciando sesión como ADMIN...", C_INFO)
    try:
        resp = requests.post(f"{BASE_URL}/auth/login", json={"username": "ADMIN", "password": "admin123"})
        if resp.status_code == 200:
            TOKEN = resp.json().get("access_token")
            HEADERS = {"Authorization": f"Bearer {TOKEN}"}
            log(f"  [+] Login Exitoso. Token adquirido.", C_OK)
        else:
            log(f"  [-] Error en Login: {resp.text}", C_ERR)
            sys.exit(1)
    except requests.exceptions.ConnectionError:
        log(f"  [-] NO SE PUDO CONECTAR. Asegúrate de que FastAPI esté corriendo en {BASE_URL}", C_ERR)
        sys.exit(1)

def crear_proveedores():
    log("\n--- Creando 10 Proveedores ---", C_INFO)
    nombres = ["CUEROS ANDINOS", "DISTRIBUIDORA NACIONAL", "CALZADO GOMEZ", "TEXTILES Y MAS", 
               "IMPORTADORA DEL VALLE", "ZAPATEROS UNIDOS", "SUELAS COLOMBIA", "EL TREBOL",
               "MODA ACTIVA", "FABRICA DE ZAPATOS SANTA FE"]
    
    for i, nombre in enumerate(nombres):
        nit = f"900123{i+100}-1"
        data = {
            "tipo_documento": "NIT",
            "nit": nit,
            "razon_social": nombre,
            "nombre_comercial": nombre,
            "direccion": f"Calle Falsa {i}",
            "ciudad": "Bogota",
            "telefono": f"300000000{i}",
            "email": f"contacto@{nombre.replace(' ','').lower()}.com",
            "dias_credito": 30
        }
        resp = requests.post(f"{BASE_URL}/proveedores", json=data, headers=HEADERS)
        if resp.status_code == 200:
            log(f"  [+] Proveedor Creado: {nombre}", C_OK)
        else:
            log(f"  [-] Error al crear proveedor {nombre}: {resp.text}", C_ERR)
        wait(100)
    
    # Obtener IDs de proveedores creados
    resp = requests.get(f"{BASE_URL}/proveedores", headers=HEADERS)
    proveedores_ids = [p["id"] for p in resp.json() if p.get("activo", 1) == 1]
    return proveedores_ids

def crear_productos():
    log("\n--- Creando 20 Productos (Zapatos) ---", C_INFO)
    marcas = ["NIKE", "ADIDAS", "PUMA", "LACOSTE"]
    colores = ["BLANCO", "NEGRO", "AZUL", "ROJO"]
    tallas = ["38", "39", "40", "41", "42"]
    
    for i in range(20):
        marca = random.choice(marcas)
        color = random.choice(colores)
        talla = random.choice(tallas)
        ref = f"{marca}-R{random.randint(1000, 9999)}"
        precio = random.choice([150000, 200000, 250000, 300000])
        costo = int(precio * 0.6)
        
        data = {
            "sku": "[AUTO-GENERADO]",
            "referencia": ref,
            "nombre": f"TENIS {marca} MODELO {i+1}",
            "descripcion": f"Tenis deportivos {color} talla {talla}",
            "color": color,
            "talla": talla,
            "linea": "HOMBRE",
            "sub_linea": marca,
            "id_categoria": 1,
            "id_unidad": 1,
            "porcentaje_iva": 19.0,
            "precio_venta": precio,
            "costo_promedio": costo,
            "punto_reorden": 5
        }
        resp = requests.post(f"{BASE_URL}/productos", json=data, headers=HEADERS)
        if resp.status_code == 200:
            log(f"  [+] Producto Creado: Ref {ref} | {color} | {talla}", C_OK)
        else:
            log(f"  [-] Error al crear producto {ref}: {resp.text}", C_ERR)
        wait(100)
        
    # Obtener IDs de productos creados
    resp = requests.get(f"{BASE_URL}/productos", headers=HEADERS)
    productos_creados = []
    for p in resp.json():
        if p.get("activo", 1) == 1:
            productos_creados.append({"id": p["id"], "costo": 90000, "precio": p["precio_venta"]})
    return productos_creados

def proceso_compras(proveedores, productos):
    log("\n--- Simulando Compras (OC -> Aprobacion -> Entrada) ---", C_INFO)
    
    lotes = [productos[0:7], productos[7:14], productos[14:20]]
    
    for idx, lote in enumerate(lotes):
        if not lote: continue
        id_prov = random.choice(proveedores)
        items_oc = []
        for p in lote:
            items_oc.append({
                "id_producto": p["id"],
                "cantidad": random.randint(10, 30),
                "precio_unitario": p["costo"],
                "porcentaje_iva": 19.0
            })
            
        data_oc = {
            "id_proveedor": id_prov,
            "fecha_esperada": "2026-12-31",
            "notas": f"OC de Simulacion #{idx+1}",
            "items": items_oc
        }
        
        import re
        resp = requests.post(f"{BASE_URL}/compras/ordenes", json=data_oc, headers=HEADERS)
        if resp.status_code == 200:
            msg = resp.json().get("message", "")
            match = re.search(r"OC-(\d+)", msg)
            oc_id = int(match.group(1)) if match else None
            
            if not oc_id:
                log(f"  [-] Error: No se pudo extraer ID de OC del mensaje: {msg}", C_ERR)
                continue
                
            log(f"  [+] OC Creada: ID {oc_id} al Proveedor {id_prov}", C_OK)
            
            resp_apr = requests.post(f"{BASE_URL}/compras/ordenes/{oc_id}/aprobar", headers=HEADERS)
            if resp_apr.status_code == 200:
                log(f"    -> OC {oc_id} APROBADA.", C_OK)
                
                data_ent = {
                    "id_orden_compra": oc_id,
                    "numero_factura_prov": f"FACT-SIM-{oc_id}",
                    "observaciones": "Entrada automatica desde simulador",
                    "items": [{"id_producto": it["id_producto"], "cantidad_recibida": it["cantidad"], "precio_entrada": it["precio_unitario"]} for it in items_oc]
                }
                resp_ent = requests.post(f"{BASE_URL}/compras/entradas", json=data_ent, headers=HEADERS)
                if resp_ent.status_code == 200:
                    ent_msg = resp_ent.json().get("message", "")
                    ent_match = re.search(r"ENT-(\d+)", ent_msg)
                    ent_id = int(ent_match.group(1)) if ent_match else "Ok"
                    log(f"    -> Entrada Registrada: ID {ent_id}. Stock Aumentado.", C_OK)
                else:
                    log(f"    [-] Error en entrada: {resp_ent.text}", C_ERR)
            else:
                log(f"    [-] Error al aprobar OC {oc_id}: {resp_apr.text}", C_ERR)
        else:
            log(f"  [-] Error al crear OC: {resp.text}", C_ERR)
        wait(500)

def proceso_ventas(productos):
    log("\n--- Simulando Ventas POS ---", C_INFO)
    
    for i in range(5):
        prods_venta = random.sample(productos, 1)
        total_venta = 0
        items_venta = []
        for p in prods_venta:
            qty = 1
            items_venta.append({
                "id_producto": p["id"],
                "cantidad": qty,
                "precio_venta_unitario": p["precio"],
                "porcentaje_iva": 19.0
            })
            total_venta += (p["precio"] * qty)
            
        data_venta = {
            "id_cliente": 2,
            "id_bodega": 1,
            "id_vendedor": 1,
            "metodo_pago": "EFECTIVO",
            "monto_efectivo": total_venta,
            "monto_transferencia": 0,
            "monto_credito": 0,
            "notas": f"Venta simulador #{i+1}",
            "items": items_venta
        }
        
        resp = requests.post(f"{BASE_URL}/ventas", json=data_venta, headers=HEADERS)
        if resp.status_code == 200:
            v_id = resp.json().get("id_venta")
            log(f"  [+] Venta Creada: ID {v_id} | Total: ${total_venta:,.2f} COP. Stock Descontado.", C_OK)
        else:
            log(f"  [-] Error en venta: {resp.text}", C_ERR)
        wait(200)

def proceso_ajustes(productos):
    log("\n--- Simulando Ajustes Manuales ---", C_INFO)
    
    p1 = random.choice(productos)
    data_neg = {
        "id_bodega": 1,
        "tipo_movimiento": "SALIDA",
        "motivo": "Daño en bodega",
        "items": [{"id_producto": p1["id"], "cantidad": 1, "costo_unitario": p1["costo"]}]
    }
    resp = requests.post(f"{BASE_URL}/inventario/ajustes", json=data_neg, headers=HEADERS)
    if resp.status_code == 200:
        log(f"  [+] Ajuste SALIDA creado para Producto ID {p1['id']}. (-1 par)", C_OK)
    else:
        log(f"  [-] Error en ajuste salida: {resp.text}", C_ERR)
        
    wait(200)
    
    p2 = random.choice(productos)
    data_pos = {
        "id_bodega": 1,
        "tipo_movimiento": "ENTRADA",
        "motivo": "Sobrante fisico",
        "items": [{"id_producto": p2["id"], "cantidad": 2, "costo_unitario": p2["costo"]}]
    }
    resp2 = requests.post(f"{BASE_URL}/inventario/ajustes", json=data_pos, headers=HEADERS)
    if resp2.status_code == 200:
        log(f"  [+] Ajuste INGRESO creado para Producto ID {p2['id']}. (+2 pares)", C_OK)
    else:
        log(f"  [-] Error en ajuste ingreso: {resp2.text}", C_ERR)

def validacion_final():
    log("\n--- Validacion de Integridad de Datos ---", C_INFO)
    resp = requests.get(f"{BASE_URL}/reportes/dashboard", headers=HEADERS)
    if resp.status_code == 200:
        data = resp.json()
        log(f"  [+] VENTAS HOY: ${data.get('ventas_hoy', 0):,.2f}", C_OK)
        log(f"  [+] PRODUCTOS ACTIVOS: {data.get('productos_activos', 0)}", C_OK)
        log(f"  [+] ALERTAS STOCK BAJO: {data.get('alertas_stock', 0)}", C_WARN)
    else:
        log(f"  [-] Error leyendo dashboard.", C_ERR)

def main():
    log("==========================================", C_INFO)
    log("  SIMULADOR DE CARGA HUMANA - APISHOES", C_INFO)
    log("==========================================\n", C_INFO)
    
    do_login()
    prov_ids = crear_proveedores()
    prod_info = crear_productos()
    
    if not prov_ids or not prod_info:
        log("No se pudo crear base. Cancelando simulacion.", C_ERR)
        return
        
    proceso_compras(prov_ids, prod_info)
    proceso_ventas(prod_info)
    proceso_ajustes(prod_info)
    
    validacion_final()
    
    log("\n==========================================", C_INFO)
    log("  SIMULACION COMPLETADA EXITOSAMENTE", C_OK)
    log("  Abre tu navegador y revisa el sistema.", C_INFO)
    log("==========================================\n", C_INFO)

if __name__ == "__main__":
    main()
