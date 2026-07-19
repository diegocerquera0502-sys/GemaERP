-- Esquema Inicial: PymeControl ERP

-- 1. Categorías de Productos
CREATE TABLE IF NOT EXISTS categorias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL UNIQUE,
    descripcion TEXT
);

-- 2. Unidades de Medida
CREATE TABLE IF NOT EXISTS unidades_medida (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    abreviacion TEXT NOT NULL UNIQUE, -- UND, KG, LT, etc.
    nombre TEXT NOT NULL,
    activo BOOLEAN DEFAULT 1
);

-- 2.1 Colores
CREATE TABLE IF NOT EXISTS colores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    valor TEXT NOT NULL UNIQUE,
    activo BOOLEAN DEFAULT 1
);

-- 2.2 Tallas
CREATE TABLE IF NOT EXISTS tallas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    valor TEXT NOT NULL UNIQUE,
    activo BOOLEAN DEFAULT 1
);

-- 3. Proveedores (Maestro de Proveedores - Estándar SAP/Siesa)
CREATE TABLE IF NOT EXISTS proveedores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo_documento TEXT DEFAULT 'NIT',
    nit TEXT NOT NULL UNIQUE, -- Identificación Tributaria
    digito_verificacion TEXT,
    razon_social TEXT NOT NULL,
    nombre_comercial TEXT,
    telefono TEXT,
    email TEXT,
    direccion TEXT,
    ciudad TEXT,
    lead_time_dias INTEGER DEFAULT 0, -- Tiempo de entrega promedio
    regimen_fiscal TEXT DEFAULT 'NO RESPONSABLE', -- RESPONSABLE IVA, NO RESPONSABLE
    porcentaje_retefuente DECIMAL(5, 2) DEFAULT 0.00,
    porcentaje_reteiva DECIMAL(5, 2) DEFAULT 0.00,
    porcentaje_reteica DECIMAL(5, 2) DEFAULT 0.00,
    responsabilidades_fiscales TEXT DEFAULT 'R-99-PN',
    codigo_ciiu TEXT,
    tipo_persona TEXT DEFAULT 'JURIDICA',
    departamento TEXT DEFAULT 'BOGOTA D.C.',
    condicion_pago TEXT, -- Ej: 'Contado', '30 días'
    activo BOOLEAN DEFAULT 1,
    banco_nombre TEXT,
    banco_tipo_cuenta TEXT DEFAULT 'AHORROS',
    banco_numero_cuenta TEXT,
    id_usuario_crea INTEGER,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    id_usuario_modif INTEGER,
    fecha_modificacion TIMESTAMP
);

-- 4. Productos (Maestro de Ítems Parametrizado)
CREATE TABLE IF NOT EXISTS productos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL UNIQUE,          -- Código de barra o interno único
    referencia TEXT NOT NULL,          -- Referencia de fábrica (Style SAP)
    nombre TEXT NOT NULL,              -- Nombre corto
    descripcion TEXT,                  -- Descripción detallada
    ext_1 TEXT,                        -- Extensión 1: Color / Variante
    ext_2 TEXT,                        -- Extensión 2: Talla / Dimensión
    linea TEXT,                        -- Nivel 1 Jerarquía (Ej: Ropa, Herramientas)
    sub_linea TEXT,                    -- Nivel 2 Jerarquía (Ej: Caballero, Manuales)
    id_categoria INTEGER,              -- Nivel 3 Jerarquía (Tabla categorías)
    id_unidad INTEGER,                 -- UND, KG, etc.
    porcentaje_iva DECIMAL(5, 2) DEFAULT 0.00,
    costo_promedio DECIMAL(18, 2) DEFAULT 0.00,
    precio_venta DECIMAL(18, 2) DEFAULT 0.00,
    punto_reorden INTEGER DEFAULT 0,
    codigo_barras_ean TEXT,
    codigo_unspsc TEXT,
    unidad_medida_dian TEXT DEFAULT '94',
    tipo_item TEXT DEFAULT 'PRODUCTO',
    porcentaje_inc DECIMAL(5, 2) DEFAULT 0.00,
    es_perecedero BOOLEAN DEFAULT 0,
    activo BOOLEAN DEFAULT 1,
    imagen TEXT DEFAULT '/uploads/default_shoe.png',
    id_usuario_crea INTEGER,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    id_usuario_modif INTEGER,
    fecha_modificacion TIMESTAMP,
    FOREIGN KEY (id_categoria) REFERENCES categorias(id),
    FOREIGN KEY (id_unidad) REFERENCES unidades_medida(id)
);

-- 4. Bodegas / Almacenes
CREATE TABLE IF NOT EXISTS bodegas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL UNIQUE,
    ubicacion TEXT,
    id_sucursal INTEGER DEFAULT 1,
    es_virtual BOOLEAN DEFAULT 0,
    activo BOOLEAN DEFAULT 1
);

-- 5. Existencias (Stock por Bodega)
CREATE TABLE IF NOT EXISTS existencias (
    id_producto INTEGER,
    id_bodega INTEGER,
    cantidad DECIMAL(18, 2) DEFAULT 0.00,
    PRIMARY KEY (id_producto, id_bodega),
    FOREIGN KEY (id_producto) REFERENCES productos(id),
    FOREIGN KEY (id_bodega) REFERENCES bodegas(id)
);

-- 6. Kardex (Trazabilidad total)
CREATE TABLE IF NOT EXISTS kardex (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    id_producto INTEGER,
    id_bodega INTEGER,
    tipo_movimiento TEXT CHECK(tipo_movimiento IN ('ENTRADA', 'SALIDA', 'AJUSTE', 'TRASLADO')),
    cantidad DECIMAL(18, 2) NOT NULL,
    costo_unitario DECIMAL(18, 2) NOT NULL,
    documento_referencia TEXT, -- Ejemplo: 'FAC-001', 'OC-50'
    lote TEXT,
    fecha_vencimiento DATE,
    observaciones TEXT,
    FOREIGN KEY (id_producto) REFERENCES productos(id),
    FOREIGN KEY (id_bodega) REFERENCES bodegas(id)
);

-- 7. Log de Auditoría Avanzado
CREATE TABLE IF NOT EXISTS auditoria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tabla_afectada TEXT,
    id_registro INTEGER,
    accion TEXT, -- CREACION, MODIFICACION, APROBACION, ANULACION
    id_usuario INTEGER,
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    datos_anteriores TEXT, -- JSON o String con valores viejos
    datos_nuevos TEXT      -- JSON o String con valores nuevos
);

-- 11. Maestro de Usuarios
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    nombre TEXT NOT NULL,
    rol TEXT DEFAULT 'OPERADOR', -- ADMIN, OPERADOR, AUDITOR
    activo BOOLEAN DEFAULT 1,
    id_sucursal INTEGER DEFAULT 1,
    fecha_cambio_clave TIMESTAMP,
    intentos_fallidos INTEGER DEFAULT 0,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 8. Datos Maestros Iniciales (Seeds)
INSERT OR IGNORE INTO categorias (id, nombre, descripcion) VALUES (1, 'General', 'Categoría por defecto');
INSERT OR IGNORE INTO unidades_medida (id, abreviacion, nombre) VALUES (1, 'UND', 'Unidad');
INSERT OR IGNORE INTO bodegas (id, nombre, ubicacion) VALUES (1, 'Bodega Principal', 'Ubicación General');
INSERT OR IGNORE INTO usuarios (id, username, password, nombre, rol) 
VALUES (1, 'ADMIN', 'admin123', 'Administrador Sistema', 'ADMIN');

-- 9. Órdenes de Compra (Cabecera)
CREATE TABLE IF NOT EXISTS ordenes_compra (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_proveedor INTEGER NOT NULL,
    fecha_orden TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    fecha_entrega DATE,
    fecha_aprobacion TIMESTAMP,
    id_usuario_aprueba INTEGER,
    fecha_anulacion TIMESTAMP,
    id_usuario_anula INTEGER,
    estado TEXT DEFAULT 'ELABORACION', -- ELABORACION, POR APROBACION, APROBADA, ANULADA, RECIBIDA
    total_bruto DECIMAL(18, 2) DEFAULT 0.00,
    total_iva DECIMAL(18, 2) DEFAULT 0.00,
    total_retencion DECIMAL(18, 2) DEFAULT 0.00,
    total_neto DECIMAL(18, 2) DEFAULT 0.00,
    condicion_pago TEXT DEFAULT 'Contado',
    total_reteiva DECIMAL(18, 2) DEFAULT 0.00,
    total_reteica DECIMAL(18, 2) DEFAULT 0.00,
    centro_costo TEXT DEFAULT 'GENERAL',
    moneda TEXT DEFAULT 'COP',
    tasa_cambio_trm DECIMAL(18, 2) DEFAULT 1.00,
    total_inc DECIMAL(18, 2) DEFAULT 0.00,
    observaciones TEXT,
    FOREIGN KEY (id_proveedor) REFERENCES proveedores(id),
    FOREIGN KEY (id_usuario_aprueba) REFERENCES usuarios(id),
    FOREIGN KEY (id_usuario_anula) REFERENCES usuarios(id)
);

-- 10. Detalle de Órdenes de Compra
CREATE TABLE IF NOT EXISTS ordenes_compra_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_orden INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    ext_1 TEXT, -- Variante seleccionada en la compra
    ext_2 TEXT, -- Variante seleccionada en la compra
    cantidad DECIMAL(18, 2) NOT NULL,
    precio_unitario DECIMAL(18, 2) NOT NULL,
    porcentaje_iva DECIMAL(5, 2) DEFAULT 0.00,
    valor_iva DECIMAL(18, 2) DEFAULT 0.00,
    porcentaje_inc DECIMAL(5, 2) DEFAULT 0.00,
    valor_inc DECIMAL(18, 2) DEFAULT 0.00,
    total_linea DECIMAL(18, 2) NOT NULL,
    cantidad_recibida DECIMAL(18, 2) DEFAULT 0.00,
    FOREIGN KEY (id_orden) REFERENCES ordenes_compra(id),
    FOREIGN KEY (id_producto) REFERENCES productos(id)
);

-- 12. Entradas de Almacén (Recepciones)
CREATE TABLE IF NOT EXISTS entradas_almacen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_orden_compra INTEGER,
    id_usuario_recibe INTEGER NOT NULL,
    fecha_entrada TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    numero_factura_prov TEXT,
    total_bruto DECIMAL(18, 2) DEFAULT 0.00,
    total_iva DECIMAL(18, 2) DEFAULT 0.00,
    total_neto DECIMAL(18, 2) DEFAULT 0.00,
    fecha_factura_proveedor DATE,
    tipo_documento_soporte TEXT DEFAULT 'FACTURA_ELECTRONICA',
    observaciones TEXT,
    saldo_pendiente DECIMAL(18, 2) DEFAULT 0.00,
    id_sucursal INTEGER DEFAULT 1,
    FOREIGN KEY (id_orden_compra) REFERENCES ordenes_compra(id),
    FOREIGN KEY (id_usuario_recibe) REFERENCES usuarios(id)
);

-- 13. Detalle de Entradas de Almacén
CREATE TABLE IF NOT EXISTS entradas_almacen_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_entrada INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    id_bodega INTEGER DEFAULT 1,
    ext_1 TEXT,
    ext_2 TEXT,
    cantidad_recibida DECIMAL(18, 2) NOT NULL,
    precio_entrada DECIMAL(18, 2) NOT NULL,
    total_linea DECIMAL(18, 2) NOT NULL,
    cantidad_rechazada DECIMAL(18, 2) DEFAULT 0.00,
    motivo_rechazo TEXT,
    lote TEXT,
    fecha_vencimiento DATE,
    FOREIGN KEY (id_entrada) REFERENCES entradas_almacen(id),
    FOREIGN KEY (id_producto) REFERENCES productos(id),
    FOREIGN KEY (id_bodega) REFERENCES bodegas(id)
);

-- 14. Clientes (Maestro de Clientes)
CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo_documento TEXT DEFAULT 'CC',
    nit TEXT NOT NULL UNIQUE,
    digito_verificacion TEXT,
    nombre TEXT NOT NULL,
    telefono TEXT,
    email TEXT,
    direccion TEXT,
    ciudad TEXT DEFAULT 'BOGOTA',
    responsabilidades_fiscales TEXT DEFAULT 'R-99-PN',
    tipo_persona TEXT DEFAULT 'NATURAL',
    departamento TEXT DEFAULT 'BOGOTA D.C.',
    activo BOOLEAN DEFAULT 1,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    puntos INTEGER DEFAULT 0,
    aceptacion_tratamiento_datos BOOLEAN DEFAULT 0
);

-- 15. Ventas (Cabecera POS)
CREATE TABLE IF NOT EXISTS ventas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_cliente INTEGER NOT NULL,
    id_usuario_vende INTEGER NOT NULL,
    fecha_venta TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total_bruto DECIMAL(18, 2) DEFAULT 0.00,
    total_iva DECIMAL(18, 2) DEFAULT 0.00,
    total_neto DECIMAL(18, 2) DEFAULT 0.00,
    medio_pago TEXT DEFAULT 'EFECTIVO', -- EFECTIVO, TRANSFERENCIA, TARJETA, CREDITO
    estado TEXT DEFAULT 'FINALIZADA', -- FINALIZADA, ANULADA
    observaciones TEXT,
    id_resolucion INTEGER,
    prefijo_factura TEXT,
    numero_factura INTEGER,
    id_caja_turno INTEGER,
    impuesto_bolsas DECIMAL(18, 2) DEFAULT 0.00,
    impuesto_consumo DECIMAL(18, 2) DEFAULT 0.00,
    es_credito BOOLEAN DEFAULT 0,
    estado_dian TEXT DEFAULT 'PENDIENTE', -- PENDIENTE, ENVIADO, APROBADO, RECHAZADA
    cufe TEXT,
    xml_documento TEXT,
    xml_respuesta TEXT,
    fecha_transmision TIMESTAMP,
    saldo_pendiente DECIMAL(18, 2) DEFAULT 0.00,
    id_sucursal INTEGER DEFAULT 1,
    id_vendedor INTEGER DEFAULT 1,
    FOREIGN KEY (id_cliente) REFERENCES clientes(id),
    FOREIGN KEY (id_usuario_vende) REFERENCES usuarios(id)
);

-- 16. Detalle de Ventas
CREATE TABLE IF NOT EXISTS ventas_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_venta INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    id_bodega INTEGER DEFAULT 1,
    ext_1 TEXT,
    ext_2 TEXT,
    cantidad DECIMAL(18, 2) NOT NULL,
    precio_venta_unitario DECIMAL(18, 2) NOT NULL,
    porcentaje_iva DECIMAL(5, 2) DEFAULT 0.00,
    valor_iva DECIMAL(18, 2) DEFAULT 0.00,
    total_linea DECIMAL(18, 2) NOT NULL,
    FOREIGN KEY (id_venta) REFERENCES ventas(id),
    FOREIGN KEY (id_producto) REFERENCES productos(id),
    FOREIGN KEY (id_bodega) REFERENCES bodegas(id)
);

-- Seeds para Ventas
INSERT OR IGNORE INTO clientes (id, nit, nombre, ciudad) VALUES (1, '222222222222', 'CONSUMIDOR FINAL', 'BOGOTA');

-- 17. Contabilidad: Cuentas PUC (Plan Único de Cuentas)
CREATE TABLE IF NOT EXISTS cuentas_puc (
    codigo TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    tipo TEXT CHECK(tipo IN ('ACTIVO', 'PASIVO', 'PATRIMONIO', 'INGRESO', 'GASTO', 'COSTO')),
    naturaleza TEXT CHECK(naturaleza IN ('DEBITO', 'CREDITO'))
);

-- 18. Contabilidad: Comprobantes (Cabecera)
CREATE TABLE IF NOT EXISTS comprobantes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo_comprobante TEXT NOT NULL, -- e.g., 'DIARIO', 'INGRESOS', 'EGRESOS', 'VENTAS', 'COMPRAS'
    numero INTEGER NOT NULL,
    fecha DATE NOT NULL,
    concepto TEXT,
    id_usuario INTEGER,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 19. Contabilidad: Detalle de Comprobantes
CREATE TABLE IF NOT EXISTS comprobantes_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_comprobante INTEGER NOT NULL,
    codigo_cuenta TEXT NOT NULL,
    id_tercero TEXT, -- Opcional: NIT del tercero para exógena
    debito DECIMAL(18, 2) DEFAULT 0.00,
    credito DECIMAL(18, 2) DEFAULT 0.00,
    descripcion TEXT,
    FOREIGN KEY (id_comprobante) REFERENCES comprobantes(id),
    FOREIGN KEY (codigo_cuenta) REFERENCES cuentas_puc(codigo)
);

-- Seeds para Cuentas PUC
INSERT OR IGNORE INTO cuentas_puc (codigo, nombre, tipo, naturaleza) VALUES 
('110505', 'CAJA GENERAL', 'ACTIVO', 'DEBITO'),
('111005', 'BANCOS NACIONALES', 'ACTIVO', 'DEBITO'),
('130505', 'CLIENTES NACIONALES', 'ACTIVO', 'DEBITO'),
('143505', 'MERCANCIAS NO FABRICADAS POR LA EMPRESA', 'ACTIVO', 'DEBITO'),
('220505', 'PROVEEDORES NACIONALES', 'PASIVO', 'CREDITO'),
('236505', 'RETEFUENTE POR COMPRAS', 'PASIVO', 'CREDITO'),
('236705', 'RETEICA POR COMPRAS', 'PASIVO', 'CREDITO'),
('236805', 'RETEIVA POR COMPRAS', 'PASIVO', 'CREDITO'),
('240805', 'IVA POR PAGAR EN VENTAS', 'PASIVO', 'CREDITO'),
('240810', 'IVA DESCONTABLE EN COMPRAS', 'PASIVO', 'DEBITO'),
('311505', 'APORTES SOCIALES', 'PATRIMONIO', 'CREDITO'),
('413505', 'COMERCIO AL POR MAYOR Y AL POR MENOR', 'INGRESO', 'CREDITO'),
('510506', 'SUELDOS', 'GASTO', 'DEBITO'),
('511595', 'OTROS IMPUESTOS (INC GASTO)', 'GASTO', 'DEBITO'),
('613505', 'COSTO DE VENTAS', 'COSTO', 'DEBITO'),
('135515', 'RETENCION EN LA FUENTE A FAVOR (TARJETAS)', 'ACTIVO', 'DEBITO'),
('135517', 'RETEIVA A FAVOR (TARJETAS)', 'ACTIVO', 'DEBITO'),
('135518', 'RETEICA A FAVOR (TARJETAS)', 'ACTIVO', 'DEBITO'),
('530515', 'GASTO FINANCIERO - COMISIONES BANCARIAS / ADQUIRENTE', 'GASTO', 'DEBITO'),
('417505', 'DEVOLUCIONES EN VENTAS', 'INGRESO', 'DEBITO');


-- 20. Gestión Humana y Nómina: Empleados
CREATE TABLE IF NOT EXISTS empleados (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo_documento TEXT DEFAULT 'CC',
    documento TEXT NOT NULL UNIQUE,
    nombre_completo TEXT NOT NULL,
    telefono TEXT,
    email TEXT,
    direccion TEXT,
    banco_nombre TEXT,
    banco_tipo_cuenta TEXT DEFAULT 'AHORROS',
    banco_numero_cuenta TEXT,
    salario_base DECIMAL(18, 2) DEFAULT 0.00,
    tipo_contrato TEXT DEFAULT 'INDEFINIDO',
    fecha_ingreso DATE NOT NULL,
    fecha_retiro DATE,
    riesgo_arl TEXT DEFAULT 'CLASE I', -- CLASE I a V
    activo BOOLEAN DEFAULT 1
);

-- 21. Gestión Humana y Nómina: Nóminas Mensuales (Cabecera)
CREATE TABLE IF NOT EXISTS nominas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mes INTEGER NOT NULL,
    anio INTEGER NOT NULL,
    fecha_liquidacion DATE NOT NULL,
    estado TEXT DEFAULT 'BORRADOR', -- BORRADOR, LIQUIDADA, TRANSMITIDA
    total_devengados DECIMAL(18, 2) DEFAULT 0.00,
    total_deducciones DECIMAL(18, 2) DEFAULT 0.00,
    total_neto DECIMAL(18, 2) DEFAULT 0.00,
    cune TEXT
);

-- 22. Gestión Humana y Nómina: Detalles de Nómina
CREATE TABLE IF NOT EXISTS nominas_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_nomina INTEGER NOT NULL,
    id_empleado INTEGER NOT NULL,
    dias_trabajados INTEGER DEFAULT 30,
    salario_devengado DECIMAL(18, 2) DEFAULT 0.00,
    auxilio_transporte DECIMAL(18, 2) DEFAULT 0.00,
    horas_extras_recargos DECIMAL(18, 2) DEFAULT 0.00,
    otros_devengados DECIMAL(18, 2) DEFAULT 0.00,
    deduccion_salud DECIMAL(18, 2) DEFAULT 0.00,
    deduccion_pension DECIMAL(18, 2) DEFAULT 0.00,
    deduccion_fsp DECIMAL(18, 2) DEFAULT 0.00,
    otras_deducciones DECIMAL(18, 2) DEFAULT 0.00,
    total_devengado DECIMAL(18, 2) DEFAULT 0.00,
    total_deducido DECIMAL(18, 2) DEFAULT 0.00,
    neto_pagar DECIMAL(18, 2) DEFAULT 0.00,
    ibc DECIMAL(18, 2) DEFAULT 0.00,
    aporte_salud_patron DECIMAL(18, 2) DEFAULT 0.00,
    aporte_pension_patron DECIMAL(18, 2) DEFAULT 0.00,
    aporte_arl_patron DECIMAL(18, 2) DEFAULT 0.00,
    aporte_ccf_patron DECIMAL(18, 2) DEFAULT 0.00,
    provision_cesantias DECIMAL(18, 2) DEFAULT 0.00,
    provision_intereses_cesantias DECIMAL(18, 2) DEFAULT 0.00,
    provision_prima DECIMAL(18, 2) DEFAULT 0.00,
    provision_vacaciones DECIMAL(18, 2) DEFAULT 0.00,
    FOREIGN KEY (id_nomina) REFERENCES nominas(id),
    FOREIGN KEY (id_empleado) REFERENCES empleados(id)
);

-- Seeds para Cuentas PUC Adicionales de Nómina y Personal
INSERT OR IGNORE INTO cuentas_puc (codigo, nombre, tipo, naturaleza) VALUES 
('510527', 'AUXILIO DE TRANSPORTE', 'GASTO', 'DEBITO'),
('510569', 'APORTES A SALUD (EMPLEADOR)', 'GASTO', 'DEBITO'),
('510570', 'APORTES A PENSION (EMPLEADOR)', 'GASTO', 'DEBITO'),
('510568', 'APORTES A ARL', 'GASTO', 'DEBITO'),
('510572', 'APORTES A CAJAS DE COMPENSACION', 'GASTO', 'DEBITO'),
('510530', 'CESANTIAS (GASTO)', 'GASTO', 'DEBITO'),
('510533', 'INTERESES SOBRE CESANTIAS (GASTO)', 'GASTO', 'DEBITO'),
('510536', 'PRIMA DE SERVICIOS (GASTO)', 'GASTO', 'DEBITO'),
('510539', 'VACACIONES (GASTO)', 'GASTO', 'DEBITO'),
('250505', 'SALARIOS POR PAGAR', 'PASIVO', 'CREDITO'),
('237005', 'APORTES A SALUD (POR PAGAR)', 'PASIVO', 'CREDITO'),
('238030', 'APORTES A PENSION (POR PAGAR)', 'PASIVO', 'CREDITO'),
('237006', 'APORTES A ARL (POR PAGAR)', 'PASIVO', 'CREDITO'),
('237010', 'APORTES A CCF (POR PAGAR)', 'PASIVO', 'CREDITO'),
('261005', 'CESANTIAS CONSOLIDADAS', 'PASIVO', 'CREDITO'),
('261010', 'INTERESES SOBRE CESANTIAS CONSOLIDADAS', 'PASIVO', 'CREDITO'),
('261020', 'PRIMAS CONSOLIDADAS', 'PASIVO', 'CREDITO'),
('261015', 'VACACIONES CONSOLIDADAS', 'PASIVO', 'CREDITO'),
('237095', 'OTRAS DEDUCCIONES DE NOMINA', 'PASIVO', 'CREDITO'),
('240820', 'IMPUESTO NACIONAL AL CONSUMO POR PAGAR', 'PASIVO', 'CREDITO'),
('240825', 'IMPUESTO A LAS BOLSAS PLASTICAS POR PAGAR', 'PASIVO', 'CREDITO');

-- 23. Módulo de Cajas: Turnos y Arqueos
CREATE TABLE IF NOT EXISTS cajas_turnos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_usuario INTEGER NOT NULL,
    fecha_apertura TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    fecha_cierre TIMESTAMP,
    monto_apertura DECIMAL(18, 2) DEFAULT 0.00,
    monto_cierre_declarado DECIMAL(18, 2) DEFAULT 0.00,
    monto_cierre_calculado DECIMAL(18, 2) DEFAULT 0.00,
    estado TEXT DEFAULT 'ABIERTA', -- ABIERTA, CERRADA
    observaciones TEXT,
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

-- 24. Módulo Fiscal: Resoluciones de Facturación DIAN
CREATE TABLE IF NOT EXISTS resoluciones_facturacion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    numero_resolucion TEXT NOT NULL UNIQUE,
    prefijo TEXT,
    numero_inicial INTEGER NOT NULL,
    numero_final INTEGER NOT NULL,
    consecutivo_actual INTEGER NOT NULL,
    fecha_vigencia DATE NOT NULL,
    activa BOOLEAN DEFAULT 1
);

-- 25. Módulo de Crédito: Cupos y Saldos de Clientes (Fiar)
CREATE TABLE IF NOT EXISTS clientes_creditos (
    id_cliente INTEGER PRIMARY KEY,
    limite_credito DECIMAL(18, 2) DEFAULT 500000.00,
    saldo_deuda DECIMAL(18, 2) DEFAULT 0.00,
    FOREIGN KEY (id_cliente) REFERENCES clientes(id)
);

-- 26. Módulo de Crédito: Historial de Abonos
CREATE TABLE IF NOT EXISTS clientes_abonos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_cliente INTEGER NOT NULL,
    fecha_abono TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    monto DECIMAL(18, 2) NOT NULL,
    medio_pago TEXT DEFAULT 'EFECTIVO', -- EFECTIVO, TRANSFERENCIA
    id_usuario INTEGER NOT NULL,
    FOREIGN KEY (id_cliente) REFERENCES clientes(id),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

-- Inserción inicial de una Resolución DIAN para demostraciones y pruebas
INSERT OR IGNORE INTO resoluciones_facturacion (id, numero_resolucion, prefijo, numero_inicial, numero_final, consecutivo_actual, fecha_vigencia, activa)
VALUES (1, '187600000001', 'POS', 1, 5000, 1, '2027-12-31', 1);

-- 27. Módulo de Devoluciones: Notas Crédito de Venta (XML UBL 2.1)
CREATE TABLE IF NOT EXISTS devoluciones_ventas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_venta INTEGER NOT NULL,
    fecha_devolucion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    motivo TEXT NOT NULL,
    total_reversado DECIMAL(18, 2) DEFAULT 0.00,
    total_iva_reversado DECIMAL(18, 2) DEFAULT 0.00,
    total_inc_reversado DECIMAL(18, 2) DEFAULT 0.00,
    estado_dian TEXT DEFAULT 'PENDIENTE',
    cude TEXT,
    xml_documento TEXT,
    xml_respuesta TEXT,
    fecha_transmision TIMESTAMP,
    id_usuario INTEGER NOT NULL,
    FOREIGN KEY (id_venta) REFERENCES ventas(id),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS devoluciones_ventas_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_devolucion INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    cantidad DECIMAL(18, 2) NOT NULL,
    precio_unitario DECIMAL(18, 2) NOT NULL,
    valor_iva DECIMAL(18, 2) DEFAULT 0.00,
    valor_inc DECIMAL(18, 2) DEFAULT 0.00,
    total_linea DECIMAL(18, 2) NOT NULL,
    FOREIGN KEY (id_devolucion) REFERENCES devoluciones_ventas(id),
    FOREIGN KEY (id_producto) REFERENCES productos(id)
);

-- 28. Módulo de Pasarela de Pagos: Configuración de Datáfono
CREATE TABLE IF NOT EXISTS config_datafono (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    adquirente TEXT DEFAULT 'CREDI BANCO',
    merchant_id TEXT,
    terminal_id TEXT,
    puerto_com TEXT DEFAULT 'COM3',
    ip_datafono TEXT,
    porcentaje_comision DECIMAL(5, 2) DEFAULT 1.50,
    porcentaje_retefuente DECIMAL(5, 2) DEFAULT 1.50,
    porcentaje_reteiva DECIMAL(5, 2) DEFAULT 15.00,
    porcentaje_reteica DECIMAL(5, 3) DEFAULT 0.400,
    activa BOOLEAN DEFAULT 1
);

-- 29. CRM: Cotizaciones y Pedidos de Venta (Pre-Venta)
CREATE TABLE IF NOT EXISTS cotizaciones_pedidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT CHECK(tipo IN ('COTIZACION', 'PEDIDO')),
    id_cliente INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    fecha_vencimiento DATE,
    total_bruto DECIMAL(18, 2) DEFAULT 0.00,
    total_iva DECIMAL(18, 2) DEFAULT 0.00,
    total_neto DECIMAL(18, 2) DEFAULT 0.00,
    estado TEXT DEFAULT 'BORRADOR', -- BORRADOR, ENVIADA, FACTURADA, ANULADA
    observaciones TEXT,
    FOREIGN KEY (id_cliente) REFERENCES clientes(id),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS cotizaciones_pedidos_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_documento INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    ext_1 TEXT,
    ext_2 TEXT,
    cantidad DECIMAL(18, 2) NOT NULL,
    precio_venta_unitario DECIMAL(18, 2) NOT NULL,
    porcentaje_iva DECIMAL(5, 2) DEFAULT 0.00,
    valor_iva DECIMAL(18, 2) DEFAULT 0.00,
    total_linea DECIMAL(18, 2) NOT NULL,
    FOREIGN KEY (id_documento) REFERENCES cotizaciones_pedidos(id),
    FOREIGN KEY (id_producto) REFERENCES productos(id)
);

-- 30. Cartera: Pagos a Proveedores (Cuentas por Pagar - CxP)
CREATE TABLE IF NOT EXISTS proveedores_pagos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_proveedor INTEGER NOT NULL,
    fecha_pago TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    monto DECIMAL(18, 2) NOT NULL,
    medio_pago TEXT DEFAULT 'EFECTIVO', -- EFECTIVO, TRANSFERENCIA
    id_usuario INTEGER NOT NULL,
    observaciones TEXT,
    FOREIGN KEY (id_proveedor) REFERENCES proveedores(id),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

-- 31. Multi-Sedes y Multi-Bodegas
CREATE TABLE IF NOT EXISTS sucursales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL UNIQUE,
    direccion TEXT,
    telefono TEXT,
    ciudad TEXT DEFAULT 'BOGOTA',
    activa BOOLEAN DEFAULT 1,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Semilla de sucursal principal
INSERT OR IGNORE INTO sucursales (id, codigo, nombre, ciudad) VALUES (1, 'SEDE-01', 'SEDE PRINCIPAL', 'BOGOTA');

-- 32. Ajustes de Inventario y Conteos Físicos (Fase G)
CREATE TABLE IF NOT EXISTS inventario_ajustes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    motivo TEXT NOT NULL, 
    observaciones TEXT,
    tipo_movimiento TEXT CHECK(tipo_movimiento IN ('ENTRADA', 'SALIDA')),
    id_bodega INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,
    FOREIGN KEY (id_bodega) REFERENCES bodegas(id),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS inventario_ajustes_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_ajuste INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    cantidad DECIMAL(18, 2) NOT NULL,
    costo_unitario DECIMAL(18, 2) NOT NULL,
    total_linea DECIMAL(18, 2) NOT NULL,
    FOREIGN KEY (id_ajuste) REFERENCES inventario_ajustes(id),
    FOREIGN KEY (id_producto) REFERENCES productos(id)
);

CREATE TABLE IF NOT EXISTS inventario_conteos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    id_bodega INTEGER NOT NULL,
    id_categoria INTEGER, 
    observaciones TEXT,
    estado TEXT DEFAULT 'BORRADOR', 
    id_usuario INTEGER NOT NULL,
    fecha_procesado TIMESTAMP,
    FOREIGN KEY (id_bodega) REFERENCES bodegas(id),
    FOREIGN KEY (id_categoria) REFERENCES categorias(id),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS inventario_conteos_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_conteo INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    stock_teorico DECIMAL(18, 2) NOT NULL, 
    stock_fisico DECIMAL(18, 2) DEFAULT 0.00, 
    diferencia DECIMAL(18, 2) DEFAULT 0.00, 
    FOREIGN KEY (id_conteo) REFERENCES inventario_conteos(id),
    FOREIGN KEY (id_producto) REFERENCES productos(id)
);

INSERT OR IGNORE INTO cuentas_puc (codigo, nombre, tipo, naturaleza) VALUES
('519595', 'GASTOS DIVERSOS - MERMAS Y AVERIAS', 'GASTO', 'DEBITO'),
('429595', 'INGRESOS DIVERSOS - SOBRANTES DE INVENTARIO', 'INGRESO', 'CREDITO');

CREATE TABLE IF NOT EXISTS manufactura_recetas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_producto_terminado INTEGER NOT NULL,
    nombre TEXT NOT NULL,
    descripcion TEXT,
    costo_estimado_mano_obra DECIMAL(18, 2) DEFAULT 0.00,
    costo_estimado_cif DECIMAL(18, 2) DEFAULT 0.00,
    activo BOOLEAN DEFAULT 1,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_producto_terminado) REFERENCES productos(id)
);

CREATE TABLE IF NOT EXISTS manufactura_recetas_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_receta INTEGER NOT NULL,
    id_materia_prima INTEGER NOT NULL,
    cantidad DECIMAL(18, 4) NOT NULL,
    FOREIGN KEY (id_receta) REFERENCES manufactura_recetas(id),
    FOREIGN KEY (id_materia_prima) REFERENCES productos(id)
);

CREATE TABLE IF NOT EXISTS manufactura_ordenes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_receta INTEGER NOT NULL,
    cantidad_a_producir DECIMAL(18, 2) NOT NULL,
    costo_mano_obra_real DECIMAL(18, 2) DEFAULT 0.00,
    costo_cif_real DECIMAL(18, 2) DEFAULT 0.00,
    costo_total_acumulado DECIMAL(18, 2) DEFAULT 0.00,
    estado TEXT DEFAULT 'BORRADOR', -- BORRADOR, EN_PROCESO, TERMINADO, ANULADO
    fecha_inicio TIMESTAMP,
    fecha_fin TIMESTAMP,
    id_bodega_materia_prima INTEGER DEFAULT 1,
    id_bodega_producto_terminado INTEGER DEFAULT 1,
    id_usuario INTEGER NOT NULL,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_receta) REFERENCES manufactura_recetas(id),
    FOREIGN KEY (id_bodega_materia_prima) REFERENCES bodegas(id),
    FOREIGN KEY (id_bodega_producto_terminado) REFERENCES bodegas(id),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

INSERT OR IGNORE INTO cuentas_puc (codigo, nombre, tipo, naturaleza) VALUES
('140505', 'INVENTARIO - MATERIAS PRIMAS', 'ACTIVO', 'DEBITO'),
('143005', 'INVENTARIO - PRODUCTOS TERMINADOS', 'ACTIVO', 'DEBITO'),
('720505', 'MANO DE OBRA DIRECTA - COSTO DE PRODUCCION', 'COSTO', 'DEBITO'),
('730505', 'COSTOS INDIRECTOS DE FABRICACION - CIF', 'COSTO', 'DEBITO');

-- =====================================================
-- MÓDULO DE PLANEACIÓN MRP (Material Requirements Planning)
-- Plan Maestro de Producción + Cálculo de Necesidades
-- =====================================================

-- Plan Maestro de Producción (MPS - Master Production Schedule)
CREATE TABLE IF NOT EXISTS mrp_plan_maestro (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL,
    descripcion TEXT,
    periodo TEXT NOT NULL,
    fecha_inicio DATE NOT NULL,
    fecha_fin DATE NOT NULL,
    estado TEXT DEFAULT 'BORRADOR',
    id_usuario INTEGER NOT NULL,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

-- Líneas del Plan Maestro
CREATE TABLE IF NOT EXISTS mrp_plan_maestro_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_plan INTEGER NOT NULL,
    id_receta INTEGER NOT NULL,
    cantidad_planificada DECIMAL(18,2) NOT NULL DEFAULT 0,
    fecha_entrega DATE,
    prioridad INTEGER DEFAULT 2,
    observaciones TEXT,
    FOREIGN KEY (id_plan) REFERENCES mrp_plan_maestro(id),
    FOREIGN KEY (id_receta) REFERENCES manufactura_recetas(id)
);

-- Corridas MRP (encabezado del cálculo)
CREATE TABLE IF NOT EXISTS mrp_corridas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_plan INTEGER NOT NULL,
    fecha_corrida TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    id_usuario INTEGER NOT NULL,
    id_bodega INTEGER NOT NULL DEFAULT 1,
    estado TEXT DEFAULT 'CALCULADO',
    observaciones TEXT,
    FOREIGN KEY (id_plan) REFERENCES mrp_plan_maestro(id),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id),
    FOREIGN KEY (id_bodega) REFERENCES bodegas(id)
);

-- Detalle de la Corrida MRP (necesidades por materia prima)
CREATE TABLE IF NOT EXISTS mrp_corridas_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_corrida INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    id_bodega INTEGER NOT NULL DEFAULT 1,
    cantidad_requerida DECIMAL(18,2) DEFAULT 0,
    cantidad_en_stock DECIMAL(18,2) DEFAULT 0,
    cantidad_neta_comprar DECIMAL(18,2) DEFAULT 0,
    lead_time_dias INTEGER DEFAULT 0,
    fecha_requerida DATE,
    estado TEXT DEFAULT 'PENDIENTE',
    FOREIGN KEY (id_corrida) REFERENCES mrp_corridas(id),
    FOREIGN KEY (id_producto) REFERENCES productos(id),
    FOREIGN KEY (id_bodega) REFERENCES bodegas(id)
);

-- 25. Cajas Movimientos
CREATE TABLE IF NOT EXISTS cajas_movimientos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_caja_turno INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,
    tipo_movimiento TEXT NOT NULL,
    monto DECIMAL(18, 2) NOT NULL,
    concepto TEXT,
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 33. Módulo de Configuración General de la Empresa
CREATE TABLE IF NOT EXISTS configuracion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nit TEXT NOT NULL,
    razon_social TEXT NOT NULL,
    nombre_comercial TEXT,
    iva_defecto DECIMAL(5,2) DEFAULT 19.00,
    uvt_vigente DECIMAL(10,2) DEFAULT 50000.00,
    impuesto_bolsa DECIMAL(5,2) DEFAULT 100.00,
    ciudad TEXT DEFAULT 'BOGOTA',
    direccion TEXT,
    telefono TEXT,
    descontar_insumos_automatica INTEGER DEFAULT 0
);

INSERT OR IGNORE INTO configuracion (id, nit, razon_social, iva_defecto, uvt_vigente, impuesto_bolsa, ciudad)
VALUES (1, '900000000-1', 'JFSTORE POS SAS', 19.00, 50000.00, 100.00, 'BOGOTA');

-- 34. Índices para Optimización y Agilización de Consultas (Rendimiento 10k+)
CREATE INDEX IF NOT EXISTS idx_productos_sku ON productos(sku);
CREATE INDEX IF NOT EXISTS idx_productos_referencia ON productos(referencia);
CREATE INDEX IF NOT EXISTS idx_ventas_fecha ON ventas(fecha_venta);
CREATE INDEX IF NOT EXISTS idx_ventas_cliente ON ventas(id_cliente);
CREATE INDEX IF NOT EXISTS idx_kardex_producto_fecha ON kardex(id_producto, fecha);
CREATE INDEX IF NOT EXISTS idx_clientes_nit ON clientes(nit);

-- 35. Módulo de Producción y Transformación (Fórmulas / Recetas)
CREATE TABLE IF NOT EXISTS formulas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_producto_terminado INTEGER NOT NULL,
    nombre TEXT NOT NULL,
    porcentaje_merma_global DECIMAL(5,2) DEFAULT 0.00,
    instrucciones TEXT,
    activo BOOLEAN DEFAULT 1,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_producto_terminado) REFERENCES productos(id)
);

CREATE TABLE IF NOT EXISTS formulas_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_formula INTEGER NOT NULL,
    id_insumo INTEGER NOT NULL,
    cantidad_teorica DECIMAL(18,4) NOT NULL, -- cantidad en unidad de medida (ej: 0.25 kg)
    porcentaje_merma_insumo DECIMAL(5,2) DEFAULT 0.00,
    FOREIGN KEY (id_formula) REFERENCES formulas(id),
    FOREIGN KEY (id_insumo) REFERENCES productos(id)
);

CREATE TABLE IF NOT EXISTS ordenes_produccion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_producto INTEGER NOT NULL, -- Producto terminado a fabricar
    cantidad_a_producir DECIMAL(18,2) NOT NULL,
    costo_total_insumos DECIMAL(18,2) DEFAULT 0.00,
    costo_mano_obra DECIMAL(18,2) DEFAULT 0.00,
    costo_total DECIMAL(18,2) DEFAULT 0.00,
    estado TEXT DEFAULT 'ELABORACION', -- ELABORACION, COMPLETADA, ANULADA
    observaciones TEXT,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    fecha_completado TIMESTAMP,
    id_usuario_crea INTEGER DEFAULT 1,
    FOREIGN KEY (id_producto) REFERENCES productos(id)
);

CREATE TABLE IF NOT EXISTS ordenes_produccion_insumos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_orden INTEGER NOT NULL,
    id_insumo INTEGER NOT NULL,
    cantidad_teorica DECIMAL(18,4) NOT NULL,
    cantidad_real DECIMAL(18,4) NOT NULL,
    costo_unitario DECIMAL(18,2) DEFAULT 0.00,
    FOREIGN KEY (id_orden) REFERENCES ordenes_produccion(id),
    FOREIGN KEY (id_insumo) REFERENCES productos(id)
);

CREATE INDEX IF NOT EXISTS idx_formulas_producto ON formulas(id_producto_terminado);
CREATE INDEX IF NOT EXISTS idx_ordenes_produccion_producto ON ordenes_produccion(id_producto);

CREATE TABLE IF NOT EXISTS pedidos_mesas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mesa TEXT NOT NULL,
    estado TEXT CHECK(estado IN ('PENDIENTE', 'PREPARANDO', 'LISTO', 'ENTREGADO', 'FACTURADO', 'ANULADO')) DEFAULT 'PENDIENTE',
    id_usuario INTEGER NOT NULL,
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total DECIMAL(18,2) DEFAULT 0.00,
    observaciones TEXT,
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS pedidos_mesas_detalle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_pedido INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    cantidad DECIMAL(18,2) NOT NULL,
    precio_unitario DECIMAL(18,2) NOT NULL,
    estado_item TEXT CHECK(estado_item IN ('PENDIENTE', 'PREPARANDO', 'LISTO', 'ENTREGADO')) DEFAULT 'PENDIENTE',
    notas TEXT,
    FOREIGN KEY (id_pedido) REFERENCES pedidos_mesas(id),
    FOREIGN KEY (id_producto) REFERENCES productos(id)
);

CREATE INDEX IF NOT EXISTS idx_pedidos_mesas_estado ON pedidos_mesas(estado);

-- 35. Modificadores y adiciones de productos
CREATE TABLE IF NOT EXISTS producto_modificadores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    producto_id INTEGER NOT NULL,
    nombre TEXT NOT NULL,
    precio_adicional DECIMAL(18,2) DEFAULT 0.00,
    tipo TEXT CHECK(tipo IN ('ADICION', 'REMOCION')) DEFAULT 'ADICION',
    FOREIGN KEY (producto_id) REFERENCES productos(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_modificadores_producto ON producto_modificadores(producto_id);


