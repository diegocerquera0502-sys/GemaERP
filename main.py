import os
import sys
import datetime
import shutil
import uuid
import re
from typing import List, Optional
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException, Depends, Header, UploadFile, File, Request, Body
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import bcrypt
import jwt

# Configuración de Rutas para importación de módulos
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.database_manager import DatabaseManager
from apps.inventarios.inventory_logic import InventoryLogic
from apps.inventarios.inventory_adjustment_logic import InventoryAdjustmentLogic
from apps.ventas.sales_logic import SalesLogic
from apps.compras.supplier_logic import SupplierLogic
from apps.compras.purchase_order_logic import PurchaseOrderLogic
from apps.usuarios.user_logic import UserLogic
from apps.nomina.payroll_logic import PayrollLogic

app = FastAPI(
    title="JFStore API",
    description="API Backend para el Punto de Venta y Gestión de Inventarios de la Zapatería con Cartera, Roles y Seguridad",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Inicializar Base de Datos e Inyectar Esquema
db_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database")
db_path = os.path.join(db_dir, "gemaerp.db")
schema_path = os.path.join(db_dir, "schema_v1.sql")

if not os.path.exists(db_dir):
    os.makedirs(db_dir)

db = DatabaseManager(db_path)
db.initialize_schema(schema_path)

# Migrar base de datos si ya existe para añadir campos requeridos
try:
    conn = db.connect()
    cursor = conn.cursor()
    # Hilo seguro en SQLite para alter tables
    cursor.execute("ALTER TABLE configuracion ADD COLUMN descontar_insumos_automatica INTEGER DEFAULT 0;")
    conn.commit()
    conn.close()
except Exception:
    pass

try:
    conn = db.connect()
    cursor = conn.cursor()
    cursor.execute("ALTER TABLE ventas_detalle ADD COLUMN notas TEXT;")
    conn.commit()
    conn.close()
except Exception:
    pass

# Instanciar Lógica de Negocio
inv_logic = InventoryLogic(db)
adj_logic = InventoryAdjustmentLogic(db)
sales_logic = SalesLogic(db)
supplier_logic = SupplierLogic(db)
po_logic = PurchaseOrderLogic(db)
user_logic = UserLogic(db)
payroll_logic = PayrollLogic(db)
from apps.inventarios.production_logic import ProductionLogic
prod_logic = ProductionLogic(db)
from apps.ventas.table_orders_logic import TableOrdersLogic
table_orders_logic = TableOrdersLogic(db)
from apps.ia.copilot_logic import ERPCopilot
ia_copilot = ERPCopilot(db)


# =====================================================================
# CONFIGURACIÓN DE SEGURIDAD (JWT y Hashing)
# =====================================================================
import os
SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "GEMAERP_SECRET_JWT_KEY_2026")
ALGORITHM = "HS256"

def hash_password(password: str) -> str:
    # bcrypt requiere bytes para hashear
    password_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password_bytes, salt)
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    if hashed_password.startswith("$2b$") or hashed_password.startswith("$2a$"):
        try:
            return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
        except Exception:
            return False
    # Soporte para contraseñas de demostración en texto plano
    return plain_password == hashed_password

def validar_clave_segura(clave: str) -> bool:
    if len(clave) < 8: return False
    if not re.search(r'[A-Z]', clave): return False
    if not re.search(r'[0-9]', clave): return False
    return True

# =====================================================================
# DEPENDENCIAS DE AUTENTICACIÓN
# =====================================================================
def get_current_user_from_token(authorization: Optional[str] = Header(None)):
    if not authorization:
        raise HTTPException(status_code=401, detail="Token de autorización faltante.")
    
    try:
        token = authorization.split(" ")[1] # Bearer <token>
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido o expirado.")

def require_admin(user: dict = Depends(get_current_user_from_token)):
    if user.get("rol") != "ADMIN":
        raise HTTPException(status_code=403, detail="Acceso denegado. Se requieren privilegios de Administrador.")
    return user

def get_user_bodega(current_user: dict) -> int:
    id_suc = current_user.get("id_sucursal", 1)
    res = db.fetch_one("SELECT id FROM bodegas WHERE id_sucursal = ? ORDER BY id ASC", (id_suc,))
    if res:
        return res["id"]
    return 1 # Fallback


# =====================================================================
# MODELOS PYDANTIC PARA VALIDACIÓN
# =====================================================================
class UserLogin(BaseModel):
    username: str
    password: str

class UserChangePassword(BaseModel):
    clave_actual: str
    nueva_clave: str

class UserCreate(BaseModel):
    username: str
    password: str
    nombre: str
    rol: str # ADMIN, OPERADOR, AUDITOR

class ItemCreate(BaseModel):
    sku: Optional[str] = "[AUTO-GENERADO]"
    referencia: str
    nombre: str
    descripcion: Optional[str] = None
    color: str  # ext_1 en la base de datos
    talla: str  # ext_2 en la base de datos
    linea: Optional[str] = "GENERAL"
    sub_linea: Optional[str] = "GENERAL"
    id_categoria: Optional[int] = 1
    id_unidad: Optional[int] = 1
    porcentaje_iva: Optional[float] = 19.0
    precio_venta: float
    costo_promedio: Optional[float] = 0.0
    punto_reorden: Optional[int] = 5
    imagen: Optional[str] = "/uploads/default_shoe.png"
    tipo_item: Optional[str] = "PRODUCTO"

class ItemUpdate(BaseModel):
    nombre: str
    linea: Optional[str] = "GENERAL"
    sub_linea: Optional[str] = "GENERAL"
    precio_venta: float
    imagen: Optional[str] = None
    color: Optional[str] = None
    talla: Optional[str] = None
    costo_promedio: Optional[float] = None
    tipo_item: Optional[str] = None
    porcentaje_iva: Optional[float] = None
    punto_reorden: Optional[int] = None
    id_unidad: Optional[int] = None
    activo: Optional[bool] = None

# --- MODELOS CAJA Y DEVOLUCIONES ---
class CajaAbrir(BaseModel):
    id_usuario: int
    monto_apertura: float

class CajaCerrar(BaseModel):
    id_caja_turno: int
    monto_declarado: float
    observaciones: Optional[str] = ""

# --- MODELOS CONFIGURACION, PRIVACIDAD Y NOMINA ---
class ConfiguracionUpdate(BaseModel):
    nit: str
    razon_social: str
    nombre_comercial: Optional[str] = None
    iva_defecto: float
    uvt_vigente: float
    impuesto_bolsa: float
    ciudad: Optional[str] = 'BOGOTA'
    direccion: Optional[str] = None
    telefono: Optional[str] = None
    descontar_insumos_automatica: Optional[int] = 0

class ClienteTratamientoDatosUpdate(BaseModel):
    aceptacion_tratamiento_datos: bool

class EmpleadoCreate(BaseModel):
    tipo_documento: Optional[str] = "CC"
    documento: str
    nombre_completo: str
    telefono: Optional[str] = ""
    email: Optional[str] = ""
    direccion: Optional[str] = ""
    banco_nombre: Optional[str] = ""
    banco_tipo_cuenta: Optional[str] = "AHORROS"
    banco_numero_cuenta: Optional[str] = ""
    salario_base: float
    tipo_contrato: Optional[str] = "TERMINO INDEFINIDO"
    fecha_ingreso: str
    riesgo_arl: Optional[str] = "CLASE I"
    activo: Optional[int] = 1

class NominaGenerar(BaseModel):
    mes: int
    anio: int

class NominaLineaUpdate(BaseModel):
    dias_trabajados: int
    horas_extras: float
    otros_devengados: float
    otras_deducciones: float


class TrasladoCreate(BaseModel):
    id_producto: int
    id_bodega_origen: int
    id_bodega_destino: int
    cantidad: float
    observaciones: Optional[str] = ""


class MovimientoCaja(BaseModel):
    id_caja_turno: int
    id_usuario: int
    tipo_movimiento: str # INGRESO, EGRESO
    monto: float
    concepto: str

class DevolucionItem(BaseModel):
    id_producto: int
    cantidad: float
    precio_unitario: float
    ext_1: Optional[str] = None
    ext_2: Optional[str] = None

class DevolucionCreate(BaseModel):
    id_usuario: int
    motivo: str
    items: List[DevolucionItem]

class UserUpdate(BaseModel):
    username: str
    nombre: str
    rol: str
    activo: bool
    password: Optional[str] = None

class AdjustmentItem(BaseModel):
    id_producto: int
    cantidad: float
    costo_unitario: float

class AdjustmentCreate(BaseModel):
    motivo: str
    tipo_movimiento: str # ENTRADA or SALIDA
    id_bodega: int = 1
    observaciones: Optional[str] = ""
    items: List[AdjustmentItem]

class PurchaseOrderItem(BaseModel):
    id_producto: int
    cantidad: float
    precio_unitario: float
    porcentaje_iva: Optional[float] = 19.0

class PurchaseOrderCreate(BaseModel):
    id_proveedor: int
    fecha_entrega: Optional[str] = None
    observaciones: Optional[str] = ""
    condicion_pago: Optional[str] = "Contado"
    items: List[PurchaseOrderItem]

class StockEntryItem(BaseModel):
    id_producto: int
    cantidad_recibida: float
    precio_entrada: float

class StockEntryCreate(BaseModel):
    id_orden_compra: Optional[int] = None
    numero_factura_prov: str
    observaciones: Optional[str] = ""
    items: List[StockEntryItem]

class SaleItem(BaseModel):
    id_producto: int
    cantidad: float
    precio_venta_unitario: float
    porcentaje_iva: Optional[float] = 19.0
    id_bodega: Optional[int] = 1
    color: Optional[str] = None
    talla: Optional[str] = None
    notas: Optional[str] = None

class SaleCreate(BaseModel):
    id_cliente: int = 1
    id_usuario_vende: int = 1
    id_vendedor: int = 1
    medio_pago: str = "EFECTIVO" # EFECTIVO, TARJETA, TRANSFERENCIA, CREDITO, PARCIAL, PUNTOS
    abono_inicial: Optional[float] = 0.0
    abono_puntos: Optional[float] = 0.0
    items: List[SaleItem]
    observaciones: Optional[str] = None
    id_pedido_mesa: Optional[int] = None

class ProductoModificadorCreate(BaseModel):
    nombre: str
    precio_adicional: float
    tipo: str = "ADICION" # 'ADICION' or 'REMOCION'

class CustomerCreate(BaseModel):
    nit: str
    nombre: str
    telefono: Optional[str] = ""
    email: Optional[str] = ""
    direccion: Optional[str] = ""
    ciudad: Optional[str] = "BOGOTA"

class SupplierCreate(BaseModel):
    nit: str
    razon_social: str
    telefono: Optional[str] = ""
    email: Optional[str] = ""
    direccion: Optional[str] = ""
    ciudad: Optional[str] = "BOGOTA"
    lead_time_dias: Optional[int] = 0
    tipo_persona: Optional[str] = "JURIDICA"
    digito_verificacion: Optional[str] = "0"
    regimen_fiscal: Optional[str] = "NO RESPONSABLE"
    condicion_pago: Optional[str] = "CONTADO"
    banco_nombre: Optional[str] = ""
    banco_tipo_cuenta: Optional[str] = "AHORROS"
    banco_numero_cuenta: Optional[str] = ""

class ConteoInventarioCreate(BaseModel):
    id_bodega: int = 1
    observaciones: Optional[str] = None
    id_usuario: int

class ConteoDetalleUpdate(BaseModel):
    id_producto: int
    stock_fisico: float

class ConteoUpdateRequest(BaseModel):
    detalles: List[ConteoDetalleUpdate]

class FormulaDetalleCreate(BaseModel):
    id_insumo: int
    cantidad_teorica: float
    porcentaje_merma_insumo: Optional[float] = 0.00

class FormulaCreate(BaseModel):
    id_producto_terminado: int
    nombre: str
    instrucciones: Optional[str] = ""
    detalles: List[FormulaDetalleCreate]

class ProductionOrderCreate(BaseModel):
    id_producto: int
    cantidad_a_producir: float
    costo_mano_obra: Optional[float] = 0.00
    observaciones: Optional[str] = ""

class ProductionOrderProcess(BaseModel):
    consumos_reales: Optional[dict] = None

class TableOrderDetailCreate(BaseModel):
    id_producto: int
    cantidad: float
    precio_unitario: float
    notas: Optional[str] = ""

class TableOrderCreate(BaseModel):
    mesa: str
    items: List[TableOrderDetailCreate]
    observaciones: Optional[str] = ""

class TableOrderStateUpdate(BaseModel):
    estado: str

class TableOrderItemStateUpdate(BaseModel):
    estado_item: str

# =====================================================================
# ENDPOINTS
# =====================================================================

@app.get("/api/status", tags=["General"])
def root():
    return {
        "app": "GemaERP Backend",
        "status": "online",
        "version": "1.0.0"
    }

# --- AUTENTICACIÓN ---

@app.post("/auth/login", tags=["Autenticación"])
def login(credentials: UserLogin):
    """Autentica un usuario y genera un Token JWT. Encripta contraseñas en texto plano al primer login."""
    # Consultar usuario directamente en la base
    user = db.fetch_one(
        "SELECT id, username, password, nombre, rol, activo, id_sucursal, intentos_fallidos, fecha_cambio_clave FROM usuarios WHERE username = ?",
        (credentials.username.upper(),)
    )
    
    if not user:
        raise HTTPException(status_code=400, detail="Usuario o contraseña incorrectos.")
    
    if not user["activo"]:
        raise HTTPException(
            status_code=403, 
            detail="El usuario se encuentra inactivo o bloqueado. Contacte al administrador."
        )
        
    if not verify_password(credentials.password, user["password"]):
        nuevo_intento = (user["intentos_fallidos"] or 0) + 1
        if nuevo_intento >= 5:
            db.execute_query(
                "UPDATE usuarios SET activo = 0, intentos_fallidos = 0 WHERE id = ?",
                (user["id"],)
            )
            raise HTTPException(
                status_code=403,
                detail="Cuenta bloqueada por superar el límite de intentos fallidos. Contacte al administrador."
            )
        else:
            db.execute_query(
                "UPDATE usuarios SET intentos_fallidos = ? WHERE id = ?",
                (nuevo_intento, user["id"])
            )
            raise HTTPException(
                status_code=400,
                detail=f"Usuario o contraseña incorrectos. Intento {nuevo_intento} de 5."
            )
            
    # Restablecer intentos fallidos si ingresa correctamente
    if (user["intentos_fallidos"] or 0) > 0:
        db.execute_query(
            "UPDATE usuarios SET intentos_fallidos = 0 WHERE id = ?",
            (user["id"],)
        )
        
    # Si la contraseña estaba en texto plano, la encriptamos en la base de datos de inmediato
    if not (user["password"].startswith("$2b$") or user["password"].startswith("$2a$")):
        hashed = hash_password(credentials.password)
        db.execute_query(
            "UPDATE usuarios SET password = ? WHERE id = ?",
            (hashed, user["id"])
        )
        print(f"Contraseña migrada de forma segura a Bcrypt para: {user['username']}")

    # Generar Token JWT
    payload = {
        "id": user["id"],
        "username": user["username"],
        "nombre": user["nombre"],
        "rol": user["rol"],
        "id_sucursal": user["id_sucursal"] or 1,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=8)
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    
    debe_cambiar_clave = False
    if not user["fecha_cambio_clave"]:
        debe_cambiar_clave = True
    else:
        try:
            fecha_cambio = datetime.datetime.strptime(user["fecha_cambio_clave"], "%Y-%m-%d %H:%M:%S")
            if (datetime.datetime.now() - fecha_cambio).days >= 90:
                debe_cambiar_clave = True
        except Exception:
            debe_cambiar_clave = True

    return {
        "access_token": token,
        "token_type": "bearer",
        "debe_cambiar_clave": debe_cambiar_clave,
        "user": {
            "id": user["id"],
            "username": user["username"],
            "nombre": user["nombre"],
            "rol": user["rol"]
        }
    }

@app.post("/auth/cambiar_clave", tags=["Autenticación"])
def cambiar_clave(data: UserChangePassword, current_user: dict = Depends(get_current_user_from_token)):
    user = db.fetch_one(
        "SELECT id, password FROM usuarios WHERE id = ?",
        (current_user["id"],)
    )
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
        
    if not verify_password(data.clave_actual, user["password"]):
        raise HTTPException(status_code=400, detail="La contraseña actual es incorrecta.")
        
    if not validar_clave_segura(data.nueva_clave):
        raise HTTPException(status_code=400, detail="La nueva contraseña no cumple con los requisitos de seguridad.")
        
    hashed = hash_password(data.nueva_clave)
    db.execute_query(
        "UPDATE usuarios SET password = ?, fecha_cambio_clave = CURRENT_TIMESTAMP WHERE id = ?",
        (hashed, current_user["id"])
    )
    return {"message": "Contraseña actualizada exitosamente."}

@app.post("/auth/register", tags=["Autenticación"])
def registrar_usuario(new_user: UserCreate, current_user: dict = Depends(require_admin)):
    """Permite al administrador registrar un nuevo usuario con contraseña cifrada."""
    if not validar_clave_segura(new_user.password):
        raise HTTPException(status_code=400, detail="La contraseña debe tener al menos 8 caracteres, 1 mayúscula y 1 número.")
    hashed_pwd = hash_password(new_user.password)
    
    ok, msg = user_logic.crear_usuario(
        username=new_user.username.upper(),
        password=hashed_pwd,
        nombre=new_user.nombre.upper(),
        rol=new_user.rol.upper()
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

# --- INVENTARIO ---

@app.get("/productos", tags=["Inventario"])
def obtener_productos():
    """Obtiene el listado completo de productos."""
    try:
        prods = inv_logic.obtener_lista_productos()
        # Mapeo de ext_1 y ext_2 a color y talla
        formatted = []
        for r in prods:
            formatted.append({
                "id": r[0],
                "sku": r[1],
                "referencia": r[2],
                "nombre": r[3],
                "linea": r[4],
                "color": r[5],
                "talla": r[6],
                "precio_venta": r[7],
                "porcentaje_iva": r[8],
                "sub_linea": r[11] if len(r) > 11 else "GENERAL",
                "imagen": r[12] if len(r) > 12 else "/uploads/default_shoe.png",
                "activo": bool(r[13]) if len(r) > 13 else True,
                "tipo_item": r[14] if len(r) > 14 else "PRODUCTO",
                "id_unidad": r[15] if len(r) > 15 else 1,
                "unidad_medida": r[16] if len(r) > 16 and r[16] else "UND",
                "stock_actual": 0 # Se calcula abajo
            })
            
        # Cruzar existencias
        existencias = db.fetch_all("SELECT id_producto, cantidad FROM existencias WHERE id_bodega = 1")
        stock_map = {e["id_producto"]: e["cantidad"] for e in existencias}
        
        for p in formatted:
            p["stock_actual"] = int(stock_map.get(p["id"], 0))
            
        return formatted
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/productos/matriz", tags=["Inventario"])
def obtener_matriz_productos():
    """Obtiene el inventario agrupado por referencia para la vista matricial."""
    try:
        conn = db.connect()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.referencia, p.nombre, p.linea, p.sub_linea, p.precio_venta, p.imagen,
                   SUM(COALESCE(e.cantidad, 0)) as total_stock, MAX(p.sku) as sku,
                   MAX(u.abreviacion) as unidad_medida
            FROM productos p
            LEFT JOIN existencias e ON p.id = e.id_producto AND e.id_bodega = 1
            LEFT JOIN unidades_medida u ON p.id_unidad = u.id
            WHERE p.activo = 1
            GROUP BY p.referencia, p.nombre, p.linea, p.sub_linea, p.precio_venta, p.imagen
        """)
        rows = cursor.fetchall()
        
        cursor.execute("""
            SELECT p.id, p.referencia, p.ext_1 as color, p.ext_2 as talla, COALESCE(e.cantidad, 0) as stock
            FROM productos p
            LEFT JOIN existencias e ON p.id = e.id_producto AND e.id_bodega = 1
            WHERE p.activo = 1
        """)
        variants_raw = cursor.fetchall()
        conn.close()
        
        variants_map = {}
        for vr in variants_raw:
            ref = vr[1]
            if ref not in variants_map:
                variants_map[ref] = []
            variants_map[ref].append({
                "id": vr[0],
                "color": vr[2] or "N/A",
                "talla": vr[3] or "N/A",
                "stock": vr[4]
            })

        formatted = []
        for r in rows:
            ref = r[0]
            formatted.append({
                "referencia": ref,
                "nombre": r[1],
                "linea": r[2],
                "sub_linea": r[3] or "GENERAL",
                "precio_venta": r[4],
                "imagen": r[5] or "/uploads/default_shoe.png",
                "total_stock": r[6],
                "sku": r[7],
                "unidad_medida": r[8] if len(r) > 8 and r[8] else "UND",
                "variantes": variants_map.get(ref, [])
            })
        return formatted
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/productos/next-sku", tags=["Inventario"])
def obtener_siguiente_sku():
    """Genera y devuelve el siguiente SKU disponible."""
    try:
        next_id = inv_logic.obtener_siguiente_id()
        return {"sku": f"JFS-{next_id:06d}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/productos", tags=["Inventario"])
def crear_producto(item: ItemCreate):
    """Crea un nuevo zapato y le inicializa stock en Bodega Principal si tiene costo > 0."""
    try:
        # Generación automática de SKU
        generated_sku = item.sku.strip() if item.sku else ""
        if not generated_sku or generated_sku.upper() == "[AUTO-GENERADO]":
            next_id = inv_logic.obtener_siguiente_id()
            generated_sku = f"JFS-{next_id:06d}"

        ok, msg = inv_logic.registrar_producto(
            sku=generated_sku,
            referencia=item.referencia,
            nombre=item.nombre.upper(),
            descripcion=item.descripcion.upper() if item.descripcion else "",
            ext_1=item.color.upper(),
            ext_2=item.talla,
            linea=item.linea.upper(),
            sub_linea=item.sub_linea.upper(),
            id_categoria=item.id_categoria,
            id_unidad=item.id_unidad,
            precio_venta=item.precio_venta,
            punto_reorden=item.punto_reorden,
            porcentaje_iva=item.porcentaje_iva,
            id_usuario=1,
            imagen=item.imagen or "/uploads/default_shoe.png",
            tipo_item=item.tipo_item.upper() if item.tipo_item else "PRODUCTO"
        )
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
            
        return {"success": True, "message": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/productos/upload-image", tags=["Inventario"])
def subir_imagen_producto(file: UploadFile = File(...)):
    """Guarda una imagen en la carpeta uploads y retorna su ruta relativa."""
    try:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ['.png', '.jpg', '.jpeg', '.gif', '.webp']:
            raise HTTPException(status_code=400, detail="Formato de archivo no admitido (solo png, jpg, jpeg, gif, webp).")
            
        filename = f"shoe_{uuid.uuid4().hex}{ext}"
        uploads_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "uploads")
        if not os.path.exists(uploads_dir):
            os.makedirs(uploads_dir)
            
        dest_path = os.path.join(uploads_dir, filename)
        with open(dest_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        return {"url": f"/uploads/{filename}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al subir imagen: {str(e)}")

@app.put("/productos/referencia/{referencia}", tags=["Inventario"])
def actualizar_referencia_maestro(referencia: str, item: ItemUpdate, current_user: dict = Depends(require_admin)):
    """Actualiza la información base (maestro) de todos los productos que compartan la misma referencia."""
    try:
        # Validar si existe la referencia
        row = db.fetch_one("SELECT COUNT(*) as total FROM productos WHERE referencia = ?", (referencia,))
        if not row or row["total"] == 0:
            raise HTTPException(status_code=404, detail="Referencia no encontrada.")
            
        params = [
            item.nombre.upper(),
            item.linea.upper() if item.linea else "GENERAL",
            item.sub_linea.upper() if item.sub_linea else "GENERAL",
            item.precio_venta
        ]
        
        query = """
            UPDATE productos 
            SET nombre = ?, linea = ?, sub_linea = ?, precio_venta = ?
        """
        
        if item.imagen:
            query += ", imagen = ?"
            params.append(item.imagen)
            
        if item.color:
            query += ", ext_1 = ?"
            params.append(item.color.upper())
            
        if item.talla:
            query += ", ext_2 = ?"
            params.append(item.talla)
            
        if item.costo_promedio is not None:
            query += ", costo_promedio = ?"
            params.append(item.costo_promedio)
            
        if item.porcentaje_iva is not None:
            query += ", porcentaje_iva = ?"
            params.append(item.porcentaje_iva)
            
        if item.punto_reorden is not None:
            query += ", punto_reorden = ?"
            params.append(item.punto_reorden)
            
        if item.tipo_item:
            query += ", tipo_item = ?"
            params.append(item.tipo_item.upper())
            
        if item.id_unidad is not None:
            query += ", id_unidad = ?"
            params.append(item.id_unidad)
            
        if item.activo is not None:
            query += ", activo = ?"
            params.append(1 if item.activo else 0)
            
        query += " WHERE referencia = ?"
        params.append(referencia)
        
        res = db.execute_query(query, tuple(params))
        if not res:
            raise HTTPException(status_code=400, detail="No se pudo actualizar la referencia.")
            
        return {"success": True, "message": "Referencia maestra actualizada correctamente."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/productos/{id}", tags=["Inventario"])
def desactivar_producto(id: int, current_user: dict = Depends(require_admin)):
    """Desactiva un producto del inventario (baja logica)."""
    res = db.execute_query("UPDATE productos SET activo = 0 WHERE id = ?", (id,))
    if not res:
        raise HTTPException(status_code=400, detail="No se pudo desactivar el producto.")
    return {"success": True, "message": "Producto desactivado correctamente."}

@app.patch("/productos/{id}/estado", tags=["Inventario"])
def cambiar_estado_producto(id: int, body: dict, current_user: dict = Depends(require_admin)):
    """Activa o inactiva un producto. Body: {activo: true/false}"""
    activo = body.get("activo", False)
    res = db.execute_query("UPDATE productos SET activo = ? WHERE id = ?", (1 if activo else 0, id))
    if not res:
        raise HTTPException(status_code=400, detail="No se pudo cambiar el estado del producto.")
    estado = "activado" if activo else "inactivado"
    return {"success": True, "message": f"Producto {estado} correctamente."}

@app.patch("/productos/referencia/{referencia}/estado", tags=["Inventario"])
def cambiar_estado_referencia(referencia: str, body: dict, current_user: dict = Depends(require_admin)):
    """Activa o inactiva todos los productos que pertenecen a una referencia. Body: {activo: true/false}"""
    activo = body.get("activo", False)
    res = db.execute_query("UPDATE productos SET activo = ? WHERE referencia = ?", (1 if activo else 0, referencia))
    if not res:
        raise HTTPException(status_code=400, detail="No se pudo cambiar el estado de la referencia.")
    estado = "activada" if activo else "inactivada"
    return {"success": True, "message": f"Referencia {estado} correctamente en el catálogo."}

@app.post("/inventario/traslados", tags=["Inventario"])
def registrar_traslado(data: TrasladoCreate, current_user: dict = Depends(get_current_user_from_token)):
    """Registra un traslado de inventario entre bodegas."""
    ok, msg = inv_logic.realizar_traslado(
        id_producto=data.id_producto,
        cantidad=data.cantidad,
        id_bodega_origen=data.id_bodega_origen,
        id_bodega_destino=data.id_bodega_destino,
        id_usuario=current_user["id"],
        observaciones=data.observaciones or ""
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.get("/productos/{id}/movimientos", tags=["Inventario"])
def obtener_movimientos_producto(id: int, current_user: dict = Depends(get_current_user_from_token)):
    """Retorna el Kardex completo (entradas y salidas) de un producto especifico."""
    try:
        conn = db.connect()
        cursor = conn.cursor()
        query = """
            SELECT
                k.fecha,
                k.tipo_movimiento,
                k.documento_referencia,
                k.cantidad,
                k.costo_unitario,
                k.observaciones
            FROM kardex k
            WHERE k.id_producto = ?
            ORDER BY k.fecha ASC, k.id ASC
        """
        cursor.execute(query, (id,))
        rows = cursor.fetchall()
        conn.close()

        movimientos = []
        running_stock = 0.0
        for r in rows:
            fecha, tipo, doc_ref, cantidad, costo_unitario, observaciones = r
            cantidad = float(cantidad)
            costo_unitario = float(costo_unitario)
            
            # Determine direction of stock change
            if tipo == 'ENTRADA':
                running_stock += cantidad
            elif tipo == 'SALIDA':
                running_stock -= cantidad
            elif tipo == 'AJUSTE':
                if 'SALIDA' in (observaciones or '').upper():
                    running_stock -= cantidad
                else:
                    running_stock += cantidad
            elif tipo == 'TRASLADO':
                if 'SALIDA' in (observaciones or '').upper() or 'DESDE' in (observaciones or '').upper():
                    running_stock -= cantidad
                else:
                    running_stock += cantidad
            
            movimientos.append({
                "fecha":            fecha,
                "tipo":             tipo,
                "documento":        doc_ref or "",
                "numero_doc":       "",
                "cantidad":         cantidad,
                "costo_unitario":   costo_unitario,
                "costo_total":      cantidad * costo_unitario,
                "saldo_cantidad":   running_stock,
                "saldo_valor":      running_stock * costo_unitario,
                "observaciones":    observaciones or ""
            })
        return movimientos
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/productos/{id}", tags=["Inventario"])
def obtener_producto_detalle(id: int):
    """Retorna el detalle completo de un producto por su ID."""
    try:
        row = db.fetch_one(
            "SELECT id, sku, referencia, nombre, descripcion, ext_1 as color, ext_2 as talla, "
            "linea, sub_linea, precio_venta, costo_promedio, porcentaje_iva, punto_reorden, activo, imagen "
            "FROM productos WHERE id = ?", (id,)
        )
        if not row:
            raise HTTPException(status_code=404, detail="Producto no encontrado.")
        return dict(row)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- PRODUCT MODIFIERS ---
@app.get("/productos/{id}/modificadores", tags=["Inventario"])
def obtener_modificadores_producto(id: int):
    try:
        rows = db.fetch_all("SELECT id, producto_id, nombre, precio_adicional, tipo FROM producto_modificadores WHERE producto_id = ?", (id,))
        return [dict(r) for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/productos/{id}/modificadores", tags=["Inventario"])
def crear_modificador_producto(id: int, data: ProductoModificadorCreate, current_user: dict = Depends(require_admin)):
    try:
        db.execute_query(
            "INSERT INTO producto_modificadores (producto_id, nombre, precio_adicional, tipo) VALUES (?, ?, ?, ?)",
            (id, data.nombre.upper(), data.precio_adicional, data.tipo.upper())
        )
        return {"success": True, "message": "Modificador registrado exitosamente."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/productos/modificadores/{id_modificador}", tags=["Inventario"])
def eliminar_modificador_producto(id_modificador: int, current_user: dict = Depends(require_admin)):
    try:
        db.execute_query("DELETE FROM producto_modificadores WHERE id = ?", (id_modificador,))
        return {"success": True, "message": "Modificador eliminado exitosamente."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- VENTAS POS ---

@app.post("/ventas", tags=["Ventas POS"])
def registrar_venta(venta: SaleCreate, current_user: dict = Depends(get_current_user_from_token)):
    """Procesa una venta POS. Soporta pagos de contado, crédito total, o pagos parciales con cartera."""
    try:
        # 1. Asegurar turno de caja abierto
        user_id = current_user["id"]
        turno = sales_logic.obtener_turno_activo(id_usuario=user_id)
        if not turno:
            raise HTTPException(status_code=400, detail="No hay un turno de caja abierto. Debe abrir caja antes de facturar.")

        # 2. Formatear items a tuplas requeridas por sales_logic: (id_p, cant, precio, ext_1, ext_2, notas)
        items_tuplas = []
        for it in venta.items:
            items_tuplas.append((
                it.id_producto,
                it.cantidad,
                it.precio_venta_unitario,
                it.color or "",
                it.talla or "",
                it.notas or ""
            ))
            
        # 3. Determinar método de pago contable real
        # Si es parcial, se causa primero como crédito total y luego se registra el abono inmediatamente
        medio_pago_efectivo = venta.medio_pago
        if venta.medio_pago == 'PARCIAL':
            medio_final = 'CREDITO'
        else:
            medio_final = venta.medio_pago

        # 4. Procesar en Base de Datos (Atómico)
        success, res = sales_logic.procesar_venta(
            id_cliente=venta.id_cliente,
            id_usuario=user_id,
            id_vendedor=venta.id_vendedor,
            medio_pago=medio_final,
            items=items_tuplas,
            observaciones=venta.observaciones or "",
            abono_inicial=venta.abono_inicial,
            abono_puntos=venta.abono_puntos,
            id_sucursal=1 # Por defecto
        )
        
        if not success:
            raise HTTPException(status_code=400, detail=res)
            
        if success and venta.id_pedido_mesa:
            table_orders_logic.marcar_pedido_facturado(venta.id_pedido_mesa)
            
        # 4. Si fue un pago PARCIAL y tiene abono inicial, procesar abono inmediatamente
        if venta.medio_pago == 'PARCIAL' and venta.abono_inicial > 0:
            # El abono amortizará automáticamente la factura que acabamos de crear (FIFO)
            ok_abono, msg_abono = sales_logic.registrar_abono_cliente(
                id_cliente=venta.id_cliente,
                monto=venta.abono_inicial,
                medio_pago='EFECTIVO', # Se asume abono inicial en efectivo en caja
                id_usuario=user_id
            )
            if not ok_abono:
                print(f"Error al registrar abono parcial de la venta: {msg_abono}")
                
        return {"success": True, "message": "Venta procesada con éxito", "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =====================================================================
# MÓDULO CAJA Y DEVOLUCIONES
# =====================================================================

@app.get("/ventas/caja/estado/{id_usuario}", tags=["Caja"])
def estado_caja(id_usuario: int):
    try:
        conn = db.connect()
        import sqlite3
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT id, monto_apertura, fecha_apertura FROM cajas_turnos WHERE id_usuario = ? AND estado = 'ABIERTA'", (id_usuario,))
        row = cursor.fetchone()
        if row:
            # Calcular gastos
            cursor.execute("SELECT SUM(monto) FROM cajas_movimientos WHERE id_caja_turno = ? AND tipo_movimiento = 'EGRESO'", (row['id'],))
            egresos = cursor.fetchone()[0] or 0.0
            
            cursor.execute("SELECT SUM(monto) FROM cajas_movimientos WHERE id_caja_turno = ? AND tipo_movimiento = 'INGRESO'", (row['id'],))
            ingresos = cursor.fetchone()[0] or 0.0
            
            return {
                "abierta": True, 
                "id_turno": row['id'], 
                "monto_apertura": float(row['monto_apertura']), 
                "fecha_apertura": row['fecha_apertura'],
                "egresos": float(egresos),
                "ingresos": float(ingresos)
            }
        return {"abierta": False}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ventas/caja/abrir", tags=["Caja"])
def abrir_caja(body: CajaAbrir):
    try:
        ok, msg = sales_logic.abrir_turno_caja(body.id_usuario, body.monto_apertura)
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"success": True, "message": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ventas/caja/cerrar", tags=["Caja"])
def cerrar_caja(body: CajaCerrar):
    try:
        ok, msg = sales_logic.cerrar_turno_caja(body.id_caja_turno, body.monto_declarado, body.observaciones)
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"success": True, "message": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ventas/caja/movimiento", tags=["Caja"])
def movimiento_caja(body: MovimientoCaja):
    try:
        db.execute_query('''
            INSERT INTO cajas_movimientos (id_caja_turno, id_usuario, tipo_movimiento, monto, concepto)
            VALUES (?, ?, ?, ?, ?)
        ''', (body.id_caja_turno, body.id_usuario, body.tipo_movimiento.upper(), body.monto, body.concepto))
        return {"success": True, "message": f"{body.tipo_movimiento} registrado correctamente."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/ventas/caja/movimientos/{id_caja_turno}", tags=["Caja"])
def obtener_movimientos_caja(id_caja_turno: int):
    try:
        return db.fetch_all('''
            SELECT m.*, u.nombre as usuario_nombre
            FROM cajas_movimientos m
            LEFT JOIN usuarios u ON m.id_usuario = u.id
            WHERE m.id_caja_turno = ?
            ORDER BY m.fecha DESC
        ''', (id_caja_turno,))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ventas/{id_venta}/devolucion", tags=["Ventas POS"])
def registrar_devolucion_api(id_venta: int, body: DevolucionCreate):
    try:
        items_tuple = [(i.id_producto, i.cantidad, i.precio_unitario, i.ext_1, i.ext_2) for i in body.items]
        ok, msg = sales_logic.registrar_devolucion(id_venta, items_tuple, body.motivo, body.id_usuario)
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"success": True, "message": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/ventas/{id_venta}/detalle", tags=["Ventas POS"])
def obtener_detalle_venta(id_venta: int):
    try:
        return db.fetch_all("SELECT * FROM ventas_detalle WHERE id_venta = ?", (id_venta,))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/ventas", tags=["Ventas POS"])
def obtener_ventas():
    """Obtiene el historial de ventas recientes en la zapatería."""
    try:
        raw_ventas = sales_logic.obtener_ventas_recientes()
        formatted = []
        for r in raw_ventas:
            formatted.append({
                "id": r[0],
                "cliente": r[1],
                "fecha": r[2],
                "total": r[3],
                "medio_pago": r[4],
                "estado": r[5],
                "prefijo": r[6],
                "numero": r[7],
                "estado_dian": r[8],
                "cufe": r[9],
                "asesor": r[10] if len(r) > 10 else "ADMIN"
            })
        return formatted
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- CLIENTES ---

@app.get("/clientes", tags=["Clientes"])
def obtener_clientes(activo: Optional[int] = None):
    """Obtiene la lista de clientes. Param opcional: activo=1 solo activos, activo=0 solo inactivos."""
    try:
        conn = db.connect()
        cursor = conn.cursor()
        if activo is None:
            cursor.execute(
                "SELECT id, nit, nombre, telefono, email, ciudad, direccion, "
                "activo FROM clientes ORDER BY nombre ASC"
            )
        else:
            cursor.execute(
                "SELECT id, nit, nombre, telefono, email, ciudad, direccion, "
                "activo FROM clientes WHERE activo=? ORDER BY nombre ASC",
                (activo,)
            )
        rows = cursor.fetchall()
        conn.close()
        result = []
        for r in rows:
            result.append({
                "id": r[0], "nit": r[1], "nombre": r[2],
                "telefono": r[3] or "", "email": r[4] or "",
                "ciudad": r[5] or "", "direccion": r[6] or "",
                "activo": bool(r[7])
            })
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/clientes", tags=["Clientes"])
def registrar_cliente(cli: CustomerCreate, current_user: dict = Depends(get_current_user_from_token)):
    """Registra un nuevo cliente en el sistema."""
    ok, msg = sales_logic.registrar_cliente(
        nit=cli.nit,
        nombre=cli.nombre.upper(),
        telefono=cli.telefono,
        email=cli.email,
        direccion=cli.direccion.upper(),
        ciudad=cli.ciudad.upper()
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.put("/clientes/{id}", tags=["Clientes"])
def actualizar_cliente(id: int, cli: CustomerCreate, current_user: dict = Depends(require_admin)):
    """Actualiza un cliente existente."""
    ok, msg = sales_logic.actualizar_cliente(
        id_cliente=id,
        nit=cli.nit,
        nombre=cli.nombre.upper() if cli.nombre else "",
        telefono=cli.telefono,
        email=cli.email,
        direccion=cli.direccion.upper() if cli.direccion else "",
        ciudad=cli.ciudad.upper() if cli.ciudad else ""
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.delete("/clientes/{id}", tags=["Clientes"])
def desactivar_cliente(id: int, current_user: dict = Depends(require_admin)):
    """Desactiva un cliente (baja logica)."""
    if id == 1:
        raise HTTPException(status_code=400, detail="No se puede desactivar el Consumidor Final.")
    res = db.execute_query("UPDATE clientes SET activo = 0 WHERE id = ?", (id,))
    if not res:
        raise HTTPException(status_code=400, detail="No se pudo desactivar el cliente.")
    return {"success": True, "message": "Cliente desactivado correctamente."}

@app.patch("/clientes/{id}/estado", tags=["Clientes"])
def cambiar_estado_cliente(id: int, body: dict, current_user: dict = Depends(require_admin)):
    """Activa o inactiva un cliente. Body: {activo: true/false}"""
    if id == 1:
        raise HTTPException(status_code=400, detail="No se puede modificar el Consumidor Final.")
    activo = body.get("activo", False)
    res = db.execute_query("UPDATE clientes SET activo = ? WHERE id = ?", (1 if activo else 0, id))
    if not res:
        raise HTTPException(status_code=400, detail="No se pudo cambiar el estado del cliente.")
    estado = "activado" if activo else "inactivado"
    return {"success": True, "message": f"Cliente {estado} correctamente."}



# --- PROVEEDORES ---

@app.get("/proveedores", tags=["Proveedores"])
def obtener_proveedores():
    """Obtiene la lista de proveedores registrados."""
    try:
        raw = supplier_logic.obtener_proveedores()
        formatted = []
        for r in raw:
            formatted.append({
                "id":                    r[0],
                "nit":                   r[1],
                "razon_social":          r[2],
                "telefono":              r[3],
                "ciudad":                r[4],
                "lead_time_dias":        r[5],
                "porcentaje_retefuente": r[6],
                "porcentaje_reteiva":    r[7],
                "porcentaje_reteica":    r[8],
                "activo":                bool(r[9]) if len(r) > 9 else True,
                "email":                 r[10] if len(r) > 10 else "",
                "direccion":             r[11] if len(r) > 11 else "",
                "tipo_persona":          r[12] if len(r) > 12 else "JURIDICA",
                "digito_verificacion":   r[13] if len(r) > 13 else "0",
                "regimen_fiscal":        r[14] if len(r) > 14 else "NO RESPONSABLE",
                "condicion_pago":        r[15] if len(r) > 15 else "CONTADO",
                "banco_nombre":          r[16] if len(r) > 16 else "",
                "banco_tipo_cuenta":     r[17] if len(r) > 17 else "AHORROS",
                "banco_numero_cuenta":   r[18] if len(r) > 18 else "",
            })
        return formatted
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@app.post("/proveedores", tags=["Proveedores"])
def registrar_proveedor(prov: SupplierCreate, current_user: dict = Depends(require_admin)):
    """Registra un nuevo proveedor en el sistema."""
    ok, msg = supplier_logic.registrar_proveedor(
        nit=prov.nit,
        razon_social=prov.razon_social.upper(),
        nombre_comercial=prov.razon_social.upper(),
        telefono=prov.telefono,
        email=prov.email,
        direccion=prov.direccion.upper(),
        ciudad=prov.ciudad.upper(),
        lead_time=prov.lead_time_dias,
        id_usuario=current_user["id"],
        tipo_persona=prov.tipo_persona.upper(),
        digito_verificacion=prov.digito_verificacion,
        regimen_fiscal=prov.regimen_fiscal.upper(),
        condicion_pago=prov.condicion_pago,
        banco_nombre=prov.banco_nombre.upper() if prov.banco_nombre else None,
        banco_tipo_cuenta=prov.banco_tipo_cuenta.upper() if prov.banco_tipo_cuenta else "AHORROS",
        banco_numero_cuenta=prov.banco_numero_cuenta if prov.banco_numero_cuenta else None
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.put("/proveedores/{id}", tags=["Proveedores"])
def actualizar_proveedor(id: int, prov: SupplierCreate, current_user: dict = Depends(require_admin)):
    """Actualiza un proveedor existente."""
    data = {
        "nit": prov.nit,
        "razon_social": prov.razon_social.upper(),
        "nombre_comercial": prov.razon_social.upper(),
        "telefono": prov.telefono,
        "email": prov.email,
        "direccion": prov.direccion.upper(),
        "ciudad": prov.ciudad.upper(),
        "lead_time_dias": prov.lead_time_dias,
        "tipo_persona": prov.tipo_persona.upper(),
        "digito_verificacion": prov.digito_verificacion,
        "regimen_fiscal": prov.regimen_fiscal.upper(),
        "condicion_pago": prov.condicion_pago,
        "banco_nombre": prov.banco_nombre.upper() if prov.banco_nombre else None,
        "banco_tipo_cuenta": prov.banco_tipo_cuenta.upper() if prov.banco_tipo_cuenta else "AHORROS",
        "banco_numero_cuenta": prov.banco_numero_cuenta if prov.banco_numero_cuenta else None
    }
    ok, msg = supplier_logic.actualizar_proveedor(id, data, id_usuario=current_user["id"])
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": "Proveedor actualizado correctamente."}

@app.delete("/proveedores/{id}", tags=["Proveedores"])
def desactivar_proveedor(id: int, current_user: dict = Depends(require_admin)):
    """Desactiva un proveedor (baja logica)."""
    res = db.execute_query("UPDATE proveedores SET activo = 0 WHERE id = ?", (id,))
    if not res:
        raise HTTPException(status_code=400, detail="No se pudo desactivar el proveedor.")
    return {"success": True, "message": "Proveedor desactivado correctamente."}

@app.patch("/proveedores/{id}/estado", tags=["Proveedores"])
def cambiar_estado_proveedor(id: int, body: dict, current_user: dict = Depends(require_admin)):
    """Activa o inactiva un proveedor. Body: {activo: true/false}"""
    activo = body.get("activo", False)
    res = db.execute_query("UPDATE proveedores SET activo = ? WHERE id = ?", (1 if activo else 0, id))
    if not res:
        raise HTTPException(status_code=400, detail="No se pudo cambiar el estado del proveedor.")
    estado = "activado" if activo else "inactivado"
    return {"success": True, "message": f"Proveedor {estado} correctamente."}

# --- MAESTROS / CARACTERISTICAS ---

@app.get("/maestros/caracteristicas", tags=["Maestros"])
def obtener_caracteristicas():
    """Obtiene catalogos maestros: categorias, unidades, bodegas y sucursales."""
    try:
        conn = db.connect()
        cursor = conn.cursor()
        
        cursor.execute("SELECT id, nombre, descripcion FROM categorias ORDER BY nombre ASC")
        categorias = [{"id": r[0], "nombre": r[1], "descripcion": r[2]} for r in cursor.fetchall()]
        
        cursor.execute("SELECT id, abreviacion, nombre FROM unidades_medida ORDER BY nombre ASC")
        unidades = [{"id": r[0], "codigo": r[1], "nombre": r[2]} for r in cursor.fetchall()]
        
        cursor.execute("SELECT id, nombre, ubicacion FROM bodegas ORDER BY nombre ASC")
        bodegas = [{"id": r[0], "nombre": r[1], "ubicacion": r[2]} for r in cursor.fetchall()]
        
        cursor.execute("SELECT id, codigo, nombre, ciudad, activa FROM sucursales ORDER BY nombre ASC")
        sucursales = [{"id": r[0], "codigo": r[1], "nombre": r[2], "ciudad": r[3], "activa": bool(r[4])} for r in cursor.fetchall()]
        
        conn.close()
        
        return {
            "categorias": categorias,
            "unidades": unidades,
            "bodegas": bodegas,
            "sucursales": sucursales
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- REPORTES ---

@app.get("/reportes/dashboard", tags=["Reportes"])
def dashboard_reportes():
    """Genera consolidados de ventas de hoy, stock de productos y facturas emitidas."""
    try:
        fecha_hoy = datetime.date.today().strftime("%Y-%m-%d")
        
        # 1. Ventas de hoy
        ventas_hoy = db.fetch_one(
            "SELECT SUM(total_neto) as total FROM ventas WHERE DATE(fecha_venta) = ? AND estado = 'FINALIZADA'",
            (fecha_hoy,)
        )
        total_ventas = float(ventas_hoy["total"] or 0.0) if ventas_hoy else 0.0
        
        # 2. Total de pares en stock
        stock = db.fetch_one("SELECT SUM(cantidad) as total FROM existencias WHERE id_bodega = 1")
        total_stock = int(stock["total"] or 0) if stock else 0
        
        # 3. Transacciones emitidas hoy
        tx = db.fetch_one("SELECT COUNT(*) as total FROM ventas WHERE DATE(fecha_venta) = ?", (fecha_hoy,))
        total_tx = int(tx["total"] or 0) if tx else 0
        
        return {
            "ventas_hoy": total_ventas,
            "stock_pares": total_stock,
            "transacciones_hoy": total_tx
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/reportes/asesores", tags=["Reportes"])
def reportes_asesores(current_user: dict = Depends(require_admin)):
    """Retorna ventas consolidadas por cajero/asesor."""
    try:
        query = """
        SELECT u.nombre AS asesor, COUNT(v.id) AS transacciones, COALESCE(SUM(v.total_neto), 0.0) AS total_ventas
        FROM ventas v
        JOIN usuarios u ON v.id_usuario_vende = u.id
        WHERE v.estado = 'FINALIZADA'
        GROUP BY u.id, u.nombre
        ORDER BY total_ventas DESC
        """
        return db.fetch_all(query)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/reportes/caja_movimientos", tags=["Reportes"])
def reporte_caja_movimientos():
    try:
        conn = db.connect()
        import sqlite3
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('''
            SELECT m.*, u.nombre as usuario_nombre
            FROM cajas_movimientos m
            LEFT JOIN usuarios u ON m.id_usuario = u.id
            ORDER BY m.fecha DESC
            LIMIT 100
        ''')
        return [dict(row) for row in cursor.fetchall()]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- USUARIOS ADMIN ---

@app.get("/usuarios", tags=["Usuarios Admin"])
def obtener_usuarios(current_user: dict = Depends(require_admin)):
    """Retorna el listado completo de usuarios."""
    try:
        return user_logic.obtener_usuarios()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/usuarios", tags=["Usuarios Admin"])
def crear_usuario(new_user: UserCreate, current_user: dict = Depends(require_admin)):
    """Permite registrar un nuevo usuario con perfil y contraseña encriptada."""
    if not validar_clave_segura(new_user.password):
        raise HTTPException(status_code=400, detail="La contraseña debe tener al menos 8 caracteres, 1 mayúscula y 1 número.")
        
    hashed_pwd = hash_password(new_user.password)
    ok, msg = user_logic.crear_usuario(
        username=new_user.username.upper(),
        password=hashed_pwd,
        nombre=new_user.nombre.upper(),
        rol=new_user.rol.upper()
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.put("/usuarios/{id}", tags=["Usuarios Admin"])
def actualizar_usuario(id: int, user_data: UserUpdate, current_user: dict = Depends(require_admin)):
    """Actualiza datos, rol y estado activo de un usuario."""
    pwd = user_data.password
    if pwd and pwd.strip() != "":
        if not validar_clave_segura(pwd.strip()):
            raise HTTPException(status_code=400, detail="La nueva contraseña debe tener al menos 8 caracteres, 1 mayúscula y 1 número.")
        pwd = hash_password(pwd.strip())
    else:
        pwd = None
    ok, msg = user_logic.actualizar_usuario(
        id_usuario=id,
        username=user_data.username.upper(),
        password_opt=pwd,
        nombre=user_data.nombre.upper(),
        rol=user_data.rol.upper(),
        activo=user_data.activo
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.delete("/usuarios/{id}", tags=["Usuarios Admin"])
def desactivar_usuario(id: int, current_user: dict = Depends(require_admin)):
    """Desactiva un usuario lógicamente."""
    if id == 1:
        raise HTTPException(status_code=400, detail="No se puede desactivar el usuario administrador principal.")
    ok, msg = user_logic.cambiar_estado_activo(id, False)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

# --- AJUSTES DE INVENTARIO ---

@app.get("/inventario/ajustes", tags=["Inventario Ajustes"])
def obtener_ajustes(current_user: dict = Depends(require_admin)):
    """Obtiene la lista de ajustes de inventario registrados."""
    try:
        return adj_logic.obtener_ajustes()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/inventario/ajustes/{id_ajuste}", tags=["Inventario Ajustes"])
def obtener_detalle_ajuste(id_ajuste: int, current_user: dict = Depends(require_admin)):
    """Obtiene el detalle de los productos de un ajuste de inventario."""
    try:
        return adj_logic.obtener_detalle_ajuste(id_ajuste)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/inventario/ajustes", tags=["Inventario Ajustes"])
def registrar_ajuste(adj: AdjustmentCreate, current_user: dict = Depends(require_admin)):
    """Crea un ajuste de inventario manual e impacta stock, Kardex y PUC."""
    try:
        items_tuples = [(it.id_producto, it.cantidad, it.costo_unitario) for it in adj.items]
        ok, msg = adj_logic.registrar_ajuste(
            motivo=adj.motivo,
            tipo_movimiento=adj.tipo_movimiento,
            id_bodega=adj.id_bodega,
            id_usuario=current_user["id"],
            items=items_tuples,
            observaciones=adj.observaciones
        )
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"success": True, "message": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- COMPRAS Y RECEPCIONES ---

@app.get("/compras/ordenes", tags=["Compras"])
def obtener_ordenes(current_user: dict = Depends(require_admin)):
    """Lista las órdenes de compra."""
    try:
        raw_orders = po_logic.obtener_ordenes()
        formatted = []
        for r in raw_orders:
            formatted.append({
                "id": r[0],
                "proveedor": r[1],
                "fecha_orden": r[2],
                "fecha_entrega": r[3],
                "total_neto": r[4],
                "estado": r[5]
            })
        return formatted
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/compras/ordenes/{id}", tags=["Compras"])
def obtener_detalle_orden(id: int, current_user: dict = Depends(require_admin)):
    """Obtiene el detalle y cabecera de una orden de compra."""
    try:
        header, items = po_logic.obtener_detalle_orden(id)
        if not header:
            raise HTTPException(status_code=404, detail="Orden de compra no encontrada.")
        formatted_items = []
        for it in items:
            formatted_items.append({
                "cantidad": it[0],
                "sku": it[1],
                "nombre": it[2],
                "precio_unitario": it[3],
                "total_linea": it[4],
                "porcentaje_iva": it[5],
                "valor_iva": it[6],
                "cantidad_recibida": it[9] if len(it) > 9 else 0,
                "id_producto": it[10] if len(it) > 10 else 0,
                "color": it[11] if len(it) > 11 else "N/A",
                "talla": it[12] if len(it) > 12 else "N/A"
            })
        return {"header": header, "items": formatted_items}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/compras/ordenes", tags=["Compras"])
def crear_orden_compra(po: PurchaseOrderCreate, current_user: dict = Depends(require_admin)):
    """Registra una nueva orden de compra."""
    try:
        items_tuples = [
            (it.id_producto, it.cantidad, it.precio_unitario, "GENERAL", "38", it.porcentaje_iva, 0.0)
            for it in po.items
        ]
        ok, msg = po_logic.crear_orden_compra(
            id_proveedor=po.id_proveedor,
            items=items_tuples,
            fecha_entrega=po.fecha_entrega,
            observaciones=po.observaciones,
            id_usuario=current_user["id"],
            condicion_pago=po.condicion_pago
        )
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"success": True, "message": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/compras/ordenes/{id}/aprobar", tags=["Compras"])
def aprobar_orden_compra(id: int, current_user: dict = Depends(require_admin)):
    """Aprueba una orden de compra."""
    try:
        ok, msg = po_logic.aprobar_orden_compra(id, current_user["id"])
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"success": True, "message": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/compras/ordenes/{id}/completar", tags=["Compras"])
def completar_orden_compra(id: int, current_user: dict = Depends(require_admin)):
    """Da por finalizada/completada una orden de compra manualmente."""
    try:
        success = po_logic.completar_orden_compra(id, current_user['id'])
        if not success:
            raise HTTPException(status_code=400, detail="No se pudo completar la orden. Verifique el estado.")
        return {"message": "Orden de compra completada exitosamente."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/compras/ordenes/{id}/anular", tags=["Compras"])
def anular_orden_compra(id: int, current_user: dict = Depends(require_admin)):
    """Anula una orden de compra."""
    try:
        ok, msg = po_logic.anular_orden_compra(id, current_user["id"])
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"success": True, "message": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/compras/entradas", tags=["Compras"])
def registrar_entrada(entry: StockEntryCreate, current_user: dict = Depends(require_admin)):
    """Registra una entrada de almacén, incrementa stock físico y registra en Kardex."""
    try:
        # 1. Calcular totales
        tot_bruto = 0.0
        tot_iva = 0.0
        for it in entry.items:
            prod = db.fetch_one("SELECT porcentaje_iva FROM productos WHERE id = ?", (it.id_producto,))
            iva_p = float(prod["porcentaje_iva"]) if prod else 19.0
            item_total = it.cantidad_recibida * it.precio_entrada
            item_iva = item_total * (iva_p / 100.0)
            tot_bruto += item_total
            tot_iva += item_iva
        tot_neto = tot_bruto + tot_iva

        conn = db.connect()
        cursor = conn.cursor()
        try:
            # 2. Insertar cabecera entradas_almacen
            cursor.execute("""
                INSERT INTO entradas_almacen (id_orden_compra, id_usuario_recibe, numero_factura_prov, total_bruto, total_iva, total_neto, observaciones)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (entry.id_orden_compra, current_user["id"], entry.numero_factura_prov, tot_bruto, tot_iva, tot_neto, entry.observaciones))
            id_entrada = cursor.lastrowid

            # 3. Insertar detalles e incrementar stock
            for it in entry.items:
                tot_linea = it.cantidad_recibida * it.precio_entrada
                cursor.execute("""
                    INSERT INTO entradas_almacen_detalle (id_entrada, id_producto, cantidad_recibida, precio_entrada, total_linea)
                    VALUES (?, ?, ?, ?, ?)
                """, (id_entrada, it.id_producto, it.cantidad_recibida, it.precio_entrada, tot_linea))

                # Llamar a registrar_movimiento para actualizar existencias y kardex
                ok_mov, msg_mov = inv_logic.registrar_movimiento(
                    id_producto=it.id_producto,
                    id_bodega=1,
                    tipo="ENTRADA",
                    cantidad=it.cantidad_recibida,
                    costo_unitario=it.precio_entrada,
                    documento_ref=f"ENT-{id_entrada}",
                    observaciones=f"Entrada Almacén. Factura {entry.numero_factura_prov}",
                    cursor=cursor
                )
                if not ok_mov:
                    raise Exception(f"Error al registrar movimiento: {msg_mov}")

                # Acumular cantidad_recibida si está vinculada a una OC
                if entry.id_orden_compra:
                    cursor.execute("""
                        UPDATE ordenes_compra_detalle 
                        SET cantidad_recibida = cantidad_recibida + ? 
                        WHERE id_orden = ? AND id_producto = ?
                    """, (it.cantidad_recibida, entry.id_orden_compra, it.id_producto))

            # 4. Si hay id_orden_compra, evaluar y cambiar su estado
            if entry.id_orden_compra:
                cursor.execute("SELECT cantidad, cantidad_recibida FROM ordenes_compra_detalle WHERE id_orden = ?", (entry.id_orden_compra,))
                po_lines = cursor.fetchall()
                all_completed = True
                for line in po_lines:
                    if line[1] < line[0]:
                        all_completed = False
                        break
                
                nuevo_estado = "COMPLETADA" if all_completed else "PARCIAL"
                cursor.execute("UPDATE ordenes_compra SET estado = ? WHERE id = ?", (nuevo_estado, entry.id_orden_compra,))

            conn.commit()
            return {"success": True, "message": f"Entrada ENT-{id_entrada} registrada correctamente."}
        except Exception as inner_e:
            conn.rollback()
            raise inner_e
        finally:
            conn.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/compras/entradas", tags=["Compras"])
def obtener_entradas(current_user: dict = Depends(require_admin)):
    """Obtiene la lista de entradas de almacén registradas."""
    try:
        query = """
        SELECT e.id, e.id_orden_compra, e.fecha_entrada, e.numero_factura_prov, e.total_neto, u.nombre AS usuario_recibe,
               p.razon_social AS proveedor
        FROM entradas_almacen e
        JOIN usuarios u ON e.id_usuario_recibe = u.id
        LEFT JOIN ordenes_compra oc ON e.id_orden_compra = oc.id
        LEFT JOIN proveedores p ON oc.id_proveedor = p.id
        ORDER BY e.id DESC
        """
        return db.fetch_all(query)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/compras/entradas/{id}", tags=["Compras"])
def obtener_detalle_entrada(id: int, current_user: dict = Depends(require_admin)):
    """Obtiene el detalle y cabecera de una entrada de almacén."""
    try:
        # 1. Cabecera
        q_header = """
        SELECT e.*, u.nombre AS usuario_recibe 
        FROM entradas_almacen e
        JOIN usuarios u ON e.id_usuario_recibe = u.id
        WHERE e.id = ?
        """
        header = db.fetch_one(q_header, (id,))
        if not header:
            raise HTTPException(status_code=404, detail="Entrada no encontrada.")
            
        # 2. Detalles (LEFT JOIN con productos por si se borraron)
        q_items = """
        SELECT d.cantidad_recibida, p.sku, p.nombre, d.precio_entrada, d.total_linea, p.ext_1 AS color, p.ext_2 AS talla
        FROM entradas_almacen_detalle d
        LEFT JOIN productos p ON d.id_producto = p.id
        WHERE d.id_entrada = ?
        """
        items = db.fetch_all(q_items, (id,))
        
        return {"header": header, "items": items}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/compras/informes/ordenes_detallado", tags=["Compras"])
def obtener_informe_ordenes_detallado(current_user: dict = Depends(require_admin)):
    try:
        q = """
        SELECT oc.id AS OC_Num, p.razon_social AS Proveedor, oc.fecha_orden, oc.estado,
               prod.sku, prod.nombre, prod.ext_1 AS color, prod.ext_2 AS talla,
               d.cantidad, d.precio_unitario, d.porcentaje_iva, d.total_linea, d.cantidad_recibida
        FROM ordenes_compra_detalle d
        JOIN ordenes_compra oc ON d.id_orden = oc.id
        LEFT JOIN proveedores p ON oc.id_proveedor = p.id
        LEFT JOIN productos prod ON d.id_producto = prod.id
        ORDER BY oc.id DESC, prod.nombre ASC
        """
        return db.fetch_all(q)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/compras/informes/entradas_detallado", tags=["Compras"])
def obtener_informe_entradas_detallado(current_user: dict = Depends(require_admin)):
    try:
        q = """
        SELECT e.id AS Entrada_Num, e.id_orden_compra AS OC_Ref, p.razon_social AS Proveedor, 
               e.fecha_entrada, e.numero_factura_prov,
               prod.sku, prod.nombre, prod.ext_1 AS color, prod.ext_2 AS talla,
               d.cantidad_recibida, d.precio_entrada, d.total_linea
        FROM entradas_almacen_detalle d
        JOIN entradas_almacen e ON d.id_entrada = e.id
        LEFT JOIN ordenes_compra oc ON e.id_orden_compra = oc.id
        LEFT JOIN proveedores p ON oc.id_proveedor = p.id
        LEFT JOIN productos prod ON d.id_producto = prod.id
        ORDER BY e.id DESC, prod.nombre ASC
        """
        return db.fetch_all(q)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =====================================================================
# INVENTARIOS CÍCLICOS / CONTEOS FÍSICOS
# =====================================================================
@app.get("/inventario/conteos")
def get_conteos(current_user: dict = Depends(get_current_user_from_token)):
    q = """
        SELECT c.*, u.username, b.nombre as bodega_nombre
        FROM inventario_conteos c
        JOIN usuarios u ON c.id_usuario = u.id
        JOIN bodegas b ON c.id_bodega = b.id
        ORDER BY c.id DESC
    """
    return db.fetch_all(q)

@app.post("/inventario/conteos")
def create_conteo(conteo: ConteoInventarioCreate, current_user: dict = Depends(get_current_user_from_token)):
    try:
        ok, msg = adj_logic.crear_conteo_fisico(conteo.id_bodega, 0, conteo.id_usuario, conteo.observaciones)
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        
        # Extract the new conteo_id from the message string (e.g. "... físico #12 creada ...")
        import re
        m = re.search(r'#(\d+)', msg)
        conteo_id = int(m.group(1)) if m else None
        return {"message": "Conteo creado exitosamente", "id": conteo_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/inventario/conteos/{id}")
def get_conteo_detalle(id: int, current_user: dict = Depends(get_current_user_from_token)):
    q_c = """
        SELECT c.*, u.username, b.nombre as bodega_nombre
        FROM inventario_conteos c
        JOIN usuarios u ON c.id_usuario = u.id
        JOIN bodegas b ON c.id_bodega = b.id
        WHERE c.id = ?
    """
    conteo = db.fetch_one(q_c, (id,))
    if not conteo:
        raise HTTPException(status_code=404, detail="Conteo no encontrado")
        
    q_d = """
        SELECT d.*, p.sku, p.referencia, p.nombre, p.linea, p.sub_linea as marca, p.ext_1 as color, p.ext_2 as talla, p.ext_1, p.ext_2
        FROM inventario_conteos_detalle d
        JOIN productos p ON d.id_producto = p.id
        WHERE d.id_conteo = ?
        ORDER BY p.referencia ASC, p.ext_2 ASC
    """
    detalle = db.fetch_all(q_d, (id,))
    return {"conteo": conteo, "detalles": detalle}

@app.put("/inventario/conteos/{id}")
def update_conteo_progreso(id: int, request: ConteoUpdateRequest, current_user: dict = Depends(get_current_user_from_token)):
    try:
        for det in request.detalles:
            q = """
                UPDATE inventario_conteos_detalle 
                SET stock_fisico = ?, diferencia = ? - stock_teorico
                WHERE id_conteo = ? AND id_producto = ?
            """
            db.execute_query(q, (det.stock_fisico, det.stock_fisico, id, det.id_producto))
        return {"message": "Progreso guardado"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/inventario/conteos/{id}/procesar")
def procesar_conteo(id: int, current_user: dict = Depends(get_current_user_from_token)):
    try:
        ok, msg = adj_logic.procesar_conteo_fisico(id, current_user['id'])
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"message": "Conteo procesado y stock actualizado correctamente"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==========================================
# MAESTROS DINÁMICOS
# ==========================================

def get_maestros_endpoint(table, name):
    @app.get(f"/maestros/{name}", tags=["Maestros"])
    def get_list():
        # db is global
        return db.fetch_all(f"SELECT * FROM {table} ORDER BY id ASC")

    @app.post(f"/maestros/{name}", tags=["Maestros"])
    def create_item(data: dict = Body(...)):
        try:
            # db is global
            
            # Extract fields excluding 'id' and 'activo'/'activa'
            fields = []
            values = []
            for k, v in data.items():
                if k not in ['id', 'activo', 'activa']:
                    fields.append(k)
                    values.append(v)
            
            if not fields:
                raise Exception("No data provided")
                
            cols = ", ".join(fields)
            placeholders = ", ".join(["?"] * len(values))
            
            db.execute_query(f"INSERT INTO {table} ({cols}) VALUES ({placeholders})", tuple(values))
            return {"message": "Registro creado exitosamente"}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.put(f"/maestros/{name}/{{id}}/toggle", tags=["Maestros"])
    def toggle_item(id: int):
        try:
            # db is global
            col = "activa" if table == "sucursales" else "activo"
            current = db.fetch_all(f"SELECT {col} FROM {table} WHERE id = ?", (id,))
            if not current:
                raise Exception("Registro no encontrado")
            new_val = 0 if current[0][col] else 1
            db.execute_query(f"UPDATE {table} SET {col} = ? WHERE id = ?", (new_val, id))
            return {"message": "Estado actualizado", "new_status": new_val}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

get_maestros_endpoint("bodegas", "bodegas")
get_maestros_endpoint("sucursales", "sucursales")
get_maestros_endpoint("unidades_medida", "unidades")
get_maestros_endpoint("colores", "colores")
get_maestros_endpoint("tallas", "tallas")

# =====================================================================
# ENDPOINTS ADICIONALES (CONFIGURACIÓN, PRIVACIDAD Y NÓMINA)
# =====================================================================

# 1. Configuración General
@app.get("/configuracion", tags=["Configuración"])
def obtener_configuracion(current_user: dict = Depends(get_current_user_from_token)):
    try:
        config = db.fetch_one("SELECT * FROM configuracion WHERE id = 1")
        if not config:
            raise HTTPException(status_code=404, detail="Configuración no encontrada.")
        return config
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/configuracion", tags=["Configuración"])
def actualizar_configuracion(data: ConfiguracionUpdate, current_user: dict = Depends(require_admin)):
    try:
        query = """
            UPDATE configuracion SET
                nit = ?, razon_social = ?, nombre_comercial = ?, 
                iva_defecto = ?, uvt_vigente = ?, impuesto_bolsa = ?, 
                ciudad = ?, direccion = ?, telefono = ?,
                descontar_insumos_automatica = ?
            WHERE id = 1
        """
        params = (
            data.nit.upper(), data.razon_social.upper(), 
            data.nombre_comercial.upper() if data.nombre_comercial else None,
            data.iva_defecto, data.uvt_vigente, data.impuesto_bolsa,
            data.ciudad.upper() if data.ciudad else 'BOGOTA',
            data.direccion.upper() if data.direccion else None,
            data.telefono,
            data.descontar_insumos_automatica
        )
        db.execute_query(query, params)
        return {"success": True, "message": "Configuración actualizada correctamente."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 2. Privacidad (Habeas Data)
@app.patch("/clientes/{id}/tratamiento_datos", tags=["Clientes"])
def actualizar_tratamiento_datos(id: int, data: ClienteTratamientoDatosUpdate, current_user: dict = Depends(get_current_user_from_token)):
    try:
        db.execute_query(
            "UPDATE clientes SET aceptacion_tratamiento_datos = ? WHERE id = ?",
            (int(data.aceptacion_tratamiento_datos), id)
        )
        return {"success": True, "message": "Estado de tratamiento de datos actualizado."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/clientes/{id}/anonimizar", tags=["Clientes"])
def anonimizar_cliente(id: int, current_user: dict = Depends(require_admin)):
    if id == 1:
        raise HTTPException(status_code=400, detail="No se puede anonimizar al Consumidor Final.")
    try:
        query = """
            UPDATE clientes SET
                nit = 'ANONIMO_' || id,
                nombre = 'CLIENTE ANONIMIZADO LEGAL',
                telefono = '0000000',
                email = 'anonimo@jfstore.com',
                direccion = 'ANONIMO',
                ciudad = 'ANONIMO',
                aceptacion_tratamiento_datos = 0,
                activo = 0
            WHERE id = ?
        """
        db.execute_query(query, (id,))
        return {"success": True, "message": "Cliente anonimizado legalmente conforme a la Ley 1581."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 3. Nómina: Empleados
@app.get("/empleados", tags=["Nómina"])
def obtener_empleados(current_user: dict = Depends(get_current_user_from_token)):
    try:
        raw = payroll_logic.obtener_empleados()
        formatted = []
        for r in raw:
            formatted.append({
                "id": r[0],
                "tipo_documento": r[1],
                "documento": r[2],
                "nombre_completo": r[3],
                "telefono": r[4] or "",
                "email": r[5] or "",
                "direccion": r[6] or "",
                "banco_nombre": r[7] or "",
                "banco_tipo_cuenta": r[8] or "AHORROS",
                "banco_numero_cuenta": r[9] or "",
                "salario_base": float(r[10]),
                "tipo_contrato": r[11],
                "fecha_ingreso": str(r[12]),
                "fecha_retiro": str(r[13]) if r[13] else "",
                "riesgo_arl": r[14],
                "activo": bool(r[15])
            })
        return formatted
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/empleados", tags=["Nómina"])
def crear_empleado(data: EmpleadoCreate, current_user: dict = Depends(require_admin)):
    success, msg = payroll_logic.registrar_empleado(
        data.tipo_documento, data.documento, data.nombre_completo,
        data.telefono, data.email, data.direccion,
        data.banco_nombre, data.banco_tipo_cuenta, data.banco_numero_cuenta,
        data.salario_base, data.tipo_contrato, data.fecha_ingreso,
        data.riesgo_arl, data.activo
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.put("/empleados/{id}", tags=["Nómina"])
def actualizar_empleado(id: int, data: EmpleadoCreate, current_user: dict = Depends(require_admin)):
    success, msg = payroll_logic.actualizar_empleado(
        id, data.tipo_documento, data.documento, data.nombre_completo,
        data.telefono, data.email, data.direccion,
        data.banco_nombre, data.banco_tipo_cuenta, data.banco_numero_cuenta,
        data.salario_base, data.tipo_contrato, data.fecha_ingreso,
        None, data.riesgo_arl, data.activo
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

# 4. Nómina: Períodos y Liquidación
@app.get("/nominas", tags=["Nómina"])
def obtener_nominas(current_user: dict = Depends(get_current_user_from_token)):
    try:
        raw = payroll_logic.obtener_nominas()
        formatted = []
        for r in raw:
            formatted.append({
                "id": r[0],
                "mes": r[1],
                "anio": r[2],
                "fecha_liquidacion": str(r[3]),
                "estado": r[4],
                "total_devengados": float(r[5] or 0.0),
                "total_deducciones": float(r[6] or 0.0),
                "total_neto": float(r[7] or 0.0)
            })
        return formatted
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/nominas", tags=["Nómina"])
def generar_periodo_nomina(data: NominaGenerar, current_user: dict = Depends(require_admin)):
    success_or_id, msg_or_id = payroll_logic.generar_periodo_nomina(data.mes, data.anio)
    if not success_or_id:
        raise HTTPException(status_code=400, detail=msg_or_id)
    return {"success": True, "id_nomina": msg_or_id}

@app.get("/nominas/{id}", tags=["Nómina"])
def obtener_detalle_nomina(id: int, current_user: dict = Depends(get_current_user_from_token)):
    cabecera, detalles = payroll_logic.obtener_detalle_nomina_periodo(id)
    if not cabecera:
        raise HTTPException(status_code=404, detail="Nómina no encontrada.")
    return {"cabecera": cabecera, "detalles": detalles}

@app.put("/nominas/detalle/{id_detalle}", tags=["Nómina"])
def actualizar_linea_nomina(id_detalle: int, data: NominaLineaUpdate, current_user: dict = Depends(require_admin)):
    success, msg = payroll_logic.actualizar_linea_nomina(
        id_detalle, data.dias_trabajados, data.horas_extras,
        data.otros_devengados, data.otras_deducciones
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.post("/nominas/{id}/liquidar", tags=["Nómina"])
def liquidar_y_contabilizar_nomina(id: int, current_user: dict = Depends(require_admin)):
    success, msg = payroll_logic.liquidar_y_contabilizar_nomina(id, id_usuario=current_user["id"])
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}


# --- RECETAS Y PRODUCCIÓN ---

@app.post("/formulas", tags=["Producción"])
def crear_formula(data: FormulaCreate, current_user: dict = Depends(require_admin)):
    detalles = [
        {
            "id_insumo": d.id_insumo,
            "cantidad_teorica": d.cantidad_teorica,
            "porcentaje_merma_insumo": d.porcentaje_merma_insumo
        }
        for d in data.detalles
    ]
    success, msg = prod_logic.crear_formula(
        data.id_producto_terminado,
        data.nombre,
        data.instrucciones,
        detalles
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.get("/formulas", tags=["Producción"])
def obtener_formulas(current_user: dict = Depends(get_current_user_from_token)):
    raw = prod_logic.obtener_formulas()
    return [
        {
            "id": r[0],
            "id_producto_terminado": r[1],
            "nombre": r[2],
            "instrucciones": r[3],
            "activo": r[4],
            "producto_nombre": r[5],
            "sku": r[6]
        }
        for r in raw
    ]

@app.get("/formulas/producto/{id_prod}", tags=["Producción"])
def obtener_formula_por_producto(id_prod: int, current_user: dict = Depends(get_current_user_from_token)):
    formula = prod_logic.obtener_formula_por_producto(id_prod)
    if not formula:
        raise HTTPException(status_code=404, detail="Receta no encontrada para este producto.")
    return formula

@app.get("/formulas/{id_formula}", tags=["Producción"])
def obtener_formula_por_id(id_formula: int, current_user: dict = Depends(get_current_user_from_token)):
    formula = prod_logic.obtener_formula_por_id(id_formula)
    if not formula:
        raise HTTPException(status_code=404, detail="Receta no encontrada.")
    return formula

@app.put("/formulas/{id_formula}", tags=["Producción"])
def actualizar_formula(id_formula: int, data: FormulaCreate, current_user: dict = Depends(require_admin)):
    detalles = [
        {
            "id_insumo": d.id_insumo,
            "cantidad_teorica": d.cantidad_teorica,
            "porcentaje_merma_insumo": d.porcentaje_merma_insumo
        }
        for d in data.detalles
    ]
    success, msg = prod_logic.actualizar_formula(
        id_formula,
        data.id_producto_terminado,
        data.nombre,
        data.instrucciones,
        detalles
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.delete("/formulas/{id_formula}", tags=["Producción"])
def eliminar_formula(id_formula: int, current_user: dict = Depends(require_admin)):
    success, msg = prod_logic.eliminar_formula(id_formula)
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.post("/produccion/ordenes", tags=["Producción"])
def crear_orden_produccion(data: ProductionOrderCreate, current_user: dict = Depends(get_current_user_from_token)):
    success, msg = prod_logic.crear_orden_produccion(
        data.id_producto,
        data.cantidad_a_producir,
        data.costo_mano_obra,
        data.observaciones,
        id_usuario=current_user["id"]
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.get("/produccion/ordenes", tags=["Producción"])
def obtener_ordenes_produccion(current_user: dict = Depends(get_current_user_from_token)):
    raw = prod_logic.obtener_ordenes_produccion()
    return [
        {
            "id": r[0],
            "id_producto": r[1],
            "cantidad_a_producir": r[2],
            "costo_total_insumos": float(r[3] or 0.00),
            "costo_mano_obra": float(r[4] or 0.00),
            "costo_total": float(r[5] or 0.00),
            "estado": r[6],
            "observaciones": r[7],
            "fecha_creacion": str(r[8]),
            "fecha_completado": str(r[9]) if r[9] else None,
            "producto_nombre": r[10],
            "sku": r[11]
        }
        for r in raw
    ]

@app.get("/produccion/ordenes/{id}", tags=["Producción"])
def obtener_detalle_orden_produccion(id: int, current_user: dict = Depends(get_current_user_from_token)):
    det = prod_logic.obtener_detalle_orden_produccion(id)
    if not det:
        raise HTTPException(status_code=404, detail="Orden de producción no encontrada.")
    return det

@app.post("/produccion/ordenes/{id}/procesar", tags=["Producción"])
def procesar_orden_produccion(id: int, data: ProductionOrderProcess, current_user: dict = Depends(require_admin)):
    success, msg = prod_logic.procesar_orden_produccion(
        id,
        consumos_reales=data.consumos_reales,
        id_usuario=current_user["id"]
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.post("/produccion/ordenes/{id}/anular", tags=["Producción"])
def anular_orden_produccion(id: int, current_user: dict = Depends(require_admin)):
    success, msg = prod_logic.anular_orden_produccion(id, id_usuario=current_user["id"])
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}


# --- PEDIDOS DE MESA / RESTAURANTE ---

@app.post("/pedidos/mesas", tags=["Restaurante"])
def crear_pedido_mesa(data: TableOrderCreate, current_user: dict = Depends(get_current_user_from_token)):
    items = [
        {
            "id_producto": item.id_producto,
            "cantidad": item.cantidad,
            "precio_unitario": item.precio_unitario,
            "notas": item.notas
        }
        for item in data.items
    ]
    success, msg = table_orders_logic.crear_pedido_mesa(
        data.mesa,
        id_usuario=current_user["id"],
        items=items,
        observaciones=data.observaciones
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.get("/pedidos/mesas/activos", tags=["Restaurante"])
def obtener_pedidos_activos(current_user: dict = Depends(get_current_user_from_token)):
    return table_orders_logic.obtener_pedidos_activos()

@app.get("/pedidos/mesas/{id}", tags=["Restaurante"])
def obtener_detalle_pedido(id: int, current_user: dict = Depends(get_current_user_from_token)):
    res = table_orders_logic.obtener_detalle_pedido(id)
    if not res:
        raise HTTPException(status_code=404, detail="Pedido de mesa no encontrado.")
    return res

@app.post("/pedidos/mesas/{id}/estado", tags=["Restaurante"])
def actualizar_estado_pedido(id: int, data: TableOrderStateUpdate, current_user: dict = Depends(get_current_user_from_token)):
    success, msg = table_orders_logic.actualizar_estado_pedido(id, data.estado)
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}

@app.post("/pedidos/mesas/{id}/items/{id_item}/estado", tags=["Restaurante"])
def actualizar_estado_item(id: int, id_item: int, data: TableOrderItemStateUpdate, current_user: dict = Depends(get_current_user_from_token)):
    success, msg = table_orders_logic.actualizar_estado_item(id, id_item, data.estado_item)
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}


# --- COPILOTO ANALÍTICO IA (FASE 1: TEXT-TO-SQL SOLO LECTURA) ---

class IAAskRequest(BaseModel):
    question: str

class IAConfigRequest(BaseModel):
    gemini_api_key: str
    model: Optional[str] = None

@app.get("/ia/status", tags=["Inteligencia Artificial"])
def ia_status(current_user: dict = Depends(get_current_user_from_token)):
    return ia_copilot.get_status()

@app.post("/ia/config", tags=["Inteligencia Artificial"])
def ia_save_config(data: IAConfigRequest, current_user: dict = Depends(require_admin)):
    return ia_copilot.save_config(data.gemini_api_key, model=data.model)

@app.post("/ia/ask", tags=["Inteligencia Artificial"])
def ia_ask(data: IAAskRequest, current_user: dict = Depends(get_current_user_from_token)):
    return ia_copilot.ask(
        data.question,
        user_role=current_user.get("rol", "OPERADOR"),
        current_user=current_user,
    )

@app.post("/ia/actions/{draft_id}/approve", tags=["Inteligencia Artificial"])
def ia_approve_action(draft_id: str, current_user: dict = Depends(get_current_user_from_token)):
    return ia_copilot.approve_action(draft_id, current_user)

@app.post("/ia/actions/{draft_id}/reject", tags=["Inteligencia Artificial"])
def ia_reject_action(draft_id: str, current_user: dict = Depends(get_current_user_from_token)):
    return ia_copilot.reject_action(draft_id, current_user)


# Servir archivos estáticos del frontend en la raíz
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8001, reload=True)

# Trigger reload
