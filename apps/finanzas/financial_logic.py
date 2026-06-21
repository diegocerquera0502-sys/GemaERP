import sqlite3
import datetime

class FinancialLogic:
    def __init__(self, db_manager):
        self.db = db_manager

    def obtener_cuentas_puc(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT codigo, nombre, tipo, naturaleza FROM cuentas_puc ORDER BY codigo ASC")
        res = cursor.fetchall()
        conn.close()
        return res

    def registrar_cuenta_puc(self, codigo, nombre, tipo, naturaleza):
        codigo = codigo.strip()
        nombre = nombre.strip().upper()
        
        if not codigo.isdigit():
            return False, "El código de la cuenta debe ser numérico."
        if len(codigo) < 1:
            return False, "El código de la cuenta no puede estar vacío."
        
        query = "INSERT INTO cuentas_puc (codigo, nombre, tipo, naturaleza) VALUES (?, ?, ?, ?)"
        success, msg = self.db.execute_transaction([(query, (codigo, nombre, tipo, naturaleza))])
        if success:
            return True, f"Cuenta contable {codigo} - {nombre} creada exitosamente."
        else:
            return False, f"Error al registrar cuenta: {msg}"

    def obtener_comprobantes(self, tipo=None):
        conn = self.db.connect()
        cursor = conn.cursor()
        if tipo:
            cursor.execute("SELECT id, tipo_comprobante, numero, fecha, concepto, id_usuario FROM comprobantes WHERE tipo_comprobante = ? ORDER BY id DESC", (tipo,))
        else:
            cursor.execute("SELECT id, tipo_comprobante, numero, fecha, concepto, id_usuario FROM comprobantes ORDER BY id DESC")
        res = cursor.fetchall()
        conn.close()
        return res

    def obtener_detalle_comprobante(self, id_comprobante):
        conn = self.db.connect()
        cursor = conn.cursor()
        
        # 1. Cabecera
        cursor.execute("SELECT id, tipo_comprobante, numero, fecha, concepto, id_usuario FROM comprobantes WHERE id = ?", (id_comprobante,))
        header_row = cursor.fetchone()
        header = {
            "id": header_row[0],
            "tipo_comprobante": header_row[1],
            "numero": header_row[2],
            "fecha": header_row[3],
            "concepto": header_row[4],
            "id_usuario": header_row[5]
        } if header_row else None
        
        # 2. Líneas de detalle
        cursor.execute("""
            SELECT cd.id, cd.codigo_cuenta, c.nombre, cd.id_tercero, cd.debito, cd.credito, cd.descripcion
            FROM comprobantes_detalle cd
            JOIN cuentas_puc c ON cd.codigo_cuenta = c.codigo
            WHERE cd.id_comprobante = ?
            ORDER BY cd.id ASC
        """, (id_comprobante,))
        items = cursor.fetchall()
        
        conn.close()
        return header, items

    def crear_comprobante_manual(self, tipo_comprobante, fecha, concepto, lineas, id_usuario):
        """
        lineas: lista de tuplas/diccionarios (codigo_cuenta, id_tercero, debito, credito, descripcion)
        """
        total_debito = sum(float(l[2] or 0.0) for l in lineas)
        total_credito = sum(float(l[3] or 0.0) for l in lineas)
        
        if abs(total_debito - total_credito) > 0.01:
            return False, f"Error de Partida Doble: La suma de Débitos ({total_debito:,.2f}) no coincide con Créditos ({total_credito:,.2f})."
        
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Obtener siguiente número de comprobante para este tipo
            cursor.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM comprobantes WHERE tipo_comprobante = ?", (tipo_comprobante.upper(),))
            numero = cursor.fetchone()[0]
            
            # 2. Insertar cabecera
            cursor.execute("""
                INSERT INTO comprobantes (tipo_comprobante, numero, fecha, concepto, id_usuario)
                VALUES (?, ?, ?, ?, ?)
            """, (tipo_comprobante.upper(), numero, fecha, concepto.upper(), id_usuario))
            id_comprobante = cursor.lastrowid
            
            # 3. Insertar líneas
            for codigo_cuenta, id_tercero, debito, credito, descripcion in lineas:
                # Validar existencia de la cuenta
                cursor.execute("SELECT COUNT(*) FROM cuentas_puc WHERE codigo = ?", (codigo_cuenta,))
                if cursor.fetchone()[0] == 0:
                    raise ValueError(f"La cuenta contable '{codigo_cuenta}' no está registrada en el PUC.")
                
                cursor.execute("""
                    INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (id_comprobante, codigo_cuenta, id_tercero, float(debito or 0.0), float(credito or 0.0), descripcion.upper() if descripcion else ''))
            
            conn.commit()
            return True, f"Comprobante contable {tipo_comprobante.upper()}-{numero} registrado correctamente."
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()

    def contabilizar_venta_tx(self, cursor, id_venta, total_bruto, total_iva, total_neto, medio_pago, id_cliente, id_usuario, impuesto_bolsas=0.0, impuesto_consumo=0.0, es_credito=0):
        """
        Contabiliza una venta dentro de una transacción activa (recibe el cursor).
        """
        # 1. Obtener siguiente número
        cursor.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM comprobantes WHERE tipo_comprobante = 'VENTAS'")
        numero = cursor.fetchone()[0]
        
        fecha_hoy = datetime.date.today().strftime("%Y-%m-%d")
        concepto = f"VENTA POS FACTURA #{id_venta}"
        
        # 2. Insertar cabecera
        cursor.execute("""
            INSERT INTO comprobantes (tipo_comprobante, numero, fecha, concepto, id_usuario)
            VALUES ('VENTAS', ?, ?, ?, ?)
        """, (numero, fecha_hoy, concepto, id_usuario))
        id_comprobante = cursor.lastrowid
        
        # 2. Líneas de asiento
        # Línea 1: Manejo de débito según medio de pago
        if medio_pago.upper() == 'TARJETA':
            # Obtener configuración del datáfono
            cursor.execute("""
                SELECT porcentaje_comision, porcentaje_retefuente, porcentaje_reteiva, porcentaje_reteica
                FROM config_datafono WHERE activa = 1 LIMIT 1
            """)
            cfg = cursor.fetchone()
            pct_com = cfg['porcentaje_comision'] if cfg else 0.0
            pct_rf = cfg['porcentaje_retefuente'] if cfg else 0.0
            pct_riva = cfg['porcentaje_reteiva'] if cfg else 0.0
            pct_rica = cfg['porcentaje_reteica'] if cfg else 0.0
            
            # Cálculos
            comision = total_bruto * (pct_com / 100.0)
            rete_fuente = total_bruto * (pct_rf / 100.0)
            rete_iva = total_iva * (pct_riva / 100.0)
            rete_ica = total_neto * (pct_rica / 100.0)
            
            # Débito neto al banco
            cuenta_banco = '111005'  # Bancos
            neto_deposito = total_neto - comision - rete_fuente - rete_iva - rete_ica
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, ?, ?, ?, 0.0, ?)
            """, (id_comprobante, cuenta_banco, str(id_cliente), float(neto_deposito), concepto))
            
            # Débito comisión
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '530515', ?, ?, 0.0, ?)
            """, (id_comprobante, str(id_cliente), float(comision), concepto))
            
            # Débito retenciones
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '135515', ?, ?, 0.0, ?)
            """, (id_comprobante, str(id_cliente), float(rete_fuente), concepto))
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '135517', ?, ?, 0.0, ?)
            """, (id_comprobante, str(id_cliente), float(rete_iva), concepto))
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '135518', ?, ?, 0.0, ?)
            """, (id_comprobante, str(id_cliente), float(rete_ica), concepto))
        else:
            #  Línea 1: Recaudo o Cuenta por Cobrar
            # Si es crédito, va a la 130505. Si no, Caja (110505) o Bancos (111005) si es transferencia/tarjeta.
            if int(es_credito or 0) == 1 or medio_pago.upper() == 'CREDITO':
                cuenta_debito = '130505'
            else:
                cuenta_debito = '110505' if medio_pago.upper() == 'EFECTIVO' else '111005'
            
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, ?, ?, ?, 0.0, ?)
            """, (id_comprobante, cuenta_debito, str(id_cliente), float(total_neto), concepto))
        
        # Línea 2: Comercio al por mayor y al por menor (413505) - Ingreso (Crédito)
        cursor.execute("""
            INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
            VALUES (?, '413505', ?, 0.0, ?, ?)
        """, (id_comprobante, str(id_cliente), float(total_bruto), concepto))
        
        # Línea 3: IVA por pagar en Ventas (240805) - Pasivo (Crédito) si aplica
        if total_iva > 0:
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '240805', ?, 0.0, ?, ?)
            """, (id_comprobante, str(id_cliente), float(total_iva), concepto))

        # Línea 4: Impuesto Nacional al Consumo por Pagar (240820) - Pasivo (Crédito) si aplica
        if impuesto_consumo > 0:
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '240820', ?, 0.0, ?, ?)
            """, (id_comprobante, str(id_cliente), float(impuesto_consumo), concepto))

        # Línea 5: Impuesto a las Bolsas Plásticas por Pagar (240825) - Pasivo (Crédito) si aplica
        if impuesto_bolsas > 0:
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '240825', ?, 0.0, ?, ?)
            """, (id_comprobante, str(id_cliente), float(impuesto_bolsas), concepto))

    def contabilizar_entrada_tx(self, cursor, id_entrada, total_bruto, total_iva, total_inc, total_neto, id_proveedor, id_usuario, id_oc):
        """
        Contabiliza una entrada de almacén y calcula las retenciones de la OC de manera proporcional.
        """
        # 1. Calcular retenciones proporcionales si viene de OC
        rete_fuente = 0.0
        rete_iva = 0.0
        rete_ica = 0.0
        
        if id_oc:
            cursor.execute("""
                SELECT total_bruto, total_retencion, total_reteiva, total_reteica 
                FROM ordenes_compra WHERE id = ?
            """, (id_oc,))
            oc = cursor.fetchone()
            if oc:
                total_bruto_po = float(oc[0] or 0.0)
                total_rete_po = float(oc[1] or 0.0)
                total_reteiva_po = float(oc[2] or 0.0)
                total_reteica_po = float(oc[3] or 0.0)
                
                factor = total_bruto / total_bruto_po if total_bruto_po > 0 else 1.0
                rete_fuente = total_rete_po * factor
                rete_iva = total_reteiva_po * factor
                rete_ica = total_reteica_po * factor
        
        # El valor neto a proveedores es la suma de los valores físicos menos las retenciones calculadas
        cuenta_proveedores_val = total_bruto + total_iva + total_inc - rete_fuente - rete_iva - rete_ica
        
        # 2. Siguiente número de comprobante
        cursor.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM comprobantes WHERE tipo_comprobante = 'COMPRAS'")
        numero = cursor.fetchone()[0]
        
        fecha_hoy = datetime.date.today().strftime("%Y-%m-%d")
        concepto = f"COMPRA ENTRADA ALMACEN #{id_entrada} (OC-{id_oc if id_oc else 'S/N'})"
        
        # 3. Registrar Cabecera
        cursor.execute("""
            INSERT INTO comprobantes (tipo_comprobante, numero, fecha, concepto, id_usuario)
            VALUES ('COMPRAS', ?, ?, ?, ?)
        """, (numero, fecha_hoy, concepto, id_usuario))
        id_comprobante = cursor.lastrowid
        
        # 4. Registrar detalles
        # Línea Débito: Inventario / Mercancías (143505)
        cursor.execute("""
            INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
            VALUES (?, '143505', ?, ?, 0.0, ?)
        """, (id_comprobante, str(id_proveedor), float(total_bruto), concepto))
        
        # Línea Débito: IVA Descontable (240810) si aplica
        if total_iva > 0:
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '240810', ?, ?, 0.0, ?)
            """, (id_comprobante, str(id_proveedor), float(total_iva), concepto))
            
        # Línea Débito: INC Gasto/Costo (511595) si aplica
        if total_inc > 0:
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '511595', ?, ?, 0.0, ?)
            """, (id_comprobante, str(id_proveedor), float(total_inc), concepto))
            
        # Líneas Crédito: Retenciones
        if rete_fuente > 0:
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '236505', ?, 0.0, ?, ?)
            """, (id_comprobante, str(id_proveedor), float(rete_fuente), "RETEFUENTE PROPORCIONAL COMPRA"))
            
        if rete_iva > 0:
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '236805', ?, 0.0, ?, ?)
            """, (id_comprobante, str(id_proveedor), float(rete_iva), "RETEIVA PROPORCIONAL COMPRA"))
            
        if rete_ica > 0:
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '236705', ?, 0.0, ?, ?)
            """, (id_comprobante, str(id_proveedor), float(rete_ica), "RETEICA PROPORCIONAL COMPRA"))
            
        # Línea Crédito: Proveedores (220505)
        cursor.execute("""
            INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
            VALUES (?, '220505', ?, 0.0, ?, ?)
        """, (id_comprobante, str(id_proveedor), float(cuenta_proveedores_val), concepto))

    def obtener_balance_prueba(self, fecha_inicio, fecha_fin):
        """
        Retorna una lista de diccionarios con el balance de prueba de cada cuenta del PUC.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        
        # 1. Obtener todas las cuentas del PUC
        cursor.execute("SELECT codigo, nombre, tipo, naturaleza FROM cuentas_puc ORDER BY codigo ASC")
        cuentas = cursor.fetchall()
        
        balance = []
        for codigo, nombre, tipo, naturaleza in cuentas:
            # 2. Calcular saldo inicial (antes de fecha_inicio)
            cursor.execute("""
                SELECT SUM(cd.debito), SUM(cd.credito)
                FROM comprobantes_detalle cd
                JOIN comprobantes c ON cd.id_comprobante = c.id
                WHERE cd.codigo_cuenta = ? AND c.fecha < ?
            """, (codigo, fecha_inicio))
            prev = cursor.fetchone()
            prev_deb = float(prev[0] or 0.0)
            prev_cre = float(prev[1] or 0.0)
            
            if naturaleza == 'DEBITO':
                saldo_inicial = prev_deb - prev_cre
            else:
                saldo_inicial = prev_cre - prev_deb
                
            # 3. Calcular movimientos del periodo (entre fecha_inicio y fecha_fin inclusive)
            cursor.execute("""
                SELECT SUM(cd.debito), SUM(cd.credito)
                FROM comprobantes_detalle cd
                JOIN comprobantes c ON cd.id_comprobante = c.id
                WHERE cd.codigo_cuenta = ? AND c.fecha BETWEEN ? AND ?
            """, (codigo, fecha_inicio, fecha_fin))
            curr = cursor.fetchone()
            curr_deb = float(curr[0] or 0.0)
            curr_cre = float(curr[1] or 0.0)
            
            # 4. Calcular saldo final
            if naturaleza == 'DEBITO':
                saldo_final = saldo_inicial + curr_deb - curr_cre
            else:
                saldo_final = saldo_inicial + curr_cre - curr_deb
                
            # Solo incluimos cuentas que tengan saldo inicial, movimientos, o saldo final
            if abs(saldo_inicial) > 0.009 or abs(curr_deb) > 0.009 or abs(curr_cre) > 0.009 or abs(saldo_final) > 0.009:
                balance.append({
                    "codigo": codigo,
                    "nombre": nombre,
                    "naturaleza": naturaleza,
                    "saldo_inicial": saldo_inicial,
                    "debitos": curr_deb,
                    "creditos": curr_cre,
                    "saldo_final": saldo_final
                })
        
        conn.close()
        return balance

    def obtener_estado_resultados(self, fecha_inicio, fecha_fin):
        """
        Retorna el estado de resultados detallado (Ingresos, Gastos, Costos) y la utilidad neta.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        
        # Obtener sumas por grupo de cuentas
        # Clase 4: Ingresos (Naturaleza Crédito por defecto)
        cursor.execute("""
            SELECT cp.codigo, cp.nombre, SUM(cd.credito - cd.debito) as saldo
            FROM comprobantes_detalle cd
            JOIN comprobantes c ON cd.id_comprobante = c.id
            JOIN cuentas_puc cp ON cd.codigo_cuenta = cp.codigo
            WHERE cp.tipo = 'INGRESO' AND c.fecha BETWEEN ? AND ?
            GROUP BY cp.codigo
        """, (fecha_inicio, fecha_fin))
        ingresos_items = [{"codigo": r[0], "nombre": r[1], "saldo": float(r[2] or 0.0)} for r in cursor.fetchall()]
        total_ingresos = sum(x["saldo"] for x in ingresos_items)
        
        # Clase 5: Gastos (Naturaleza Débito)
        cursor.execute("""
            SELECT cp.codigo, cp.nombre, SUM(cd.debito - cd.credito) as saldo
            FROM comprobantes_detalle cd
            JOIN comprobantes c ON cd.id_comprobante = c.id
            JOIN cuentas_puc cp ON cd.codigo_cuenta = cp.codigo
            WHERE cp.tipo = 'GASTO' AND c.fecha BETWEEN ? AND ?
            GROUP BY cp.codigo
        """, (fecha_inicio, fecha_fin))
        gastos_items = [{"codigo": r[0], "nombre": r[1], "saldo": float(r[2] or 0.0)} for r in cursor.fetchall()]
        total_gastos = sum(x["saldo"] for x in gastos_items)
        
        # Clase 6: Costos (Naturaleza Débito)
        cursor.execute("""
            SELECT cp.codigo, cp.nombre, SUM(cd.debito - cd.credito) as saldo
            FROM comprobantes_detalle cd
            JOIN comprobantes c ON cd.id_comprobante = c.id
            JOIN cuentas_puc cp ON cd.codigo_cuenta = cp.codigo
            WHERE cp.tipo = 'COSTO' AND c.fecha BETWEEN ? AND ?
            GROUP BY cp.codigo
        """, (fecha_inicio, fecha_fin))
        costos_items = [{"codigo": r[0], "nombre": r[1], "saldo": float(r[2] or 0.0)} for r in cursor.fetchall()]
        total_costos = sum(x["saldo"] for x in costos_items)
        
        conn.close()
        
        utilidad_operacional = total_ingresos - total_costos
        utilidad_neta = utilidad_operacional - total_gastos
        
        return {
            "ingresos": ingresos_items,
            "total_ingresos": total_ingresos,
            "costos": costos_items,
            "total_costos": total_costos,
            "utilidad_operacional": utilidad_operacional,
            "gastos": gastos_items,
            "total_gastos": total_gastos,
            "utilidad_neta": utilidad_neta
        }

    def obtener_balance_general(self, fecha_corte):
        """
        Retorna Activos, Pasivos, Patrimonio e integra la utilidad acumulada.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        
        # Calcular Activos (Clase 1, Naturaleza Débito)
        cursor.execute("""
            SELECT cp.codigo, cp.nombre, SUM(cd.debito - cd.credito) as saldo
            FROM comprobantes_detalle cd
            JOIN comprobantes c ON cd.id_comprobante = c.id
            JOIN cuentas_puc cp ON cd.codigo_cuenta = cp.codigo
            WHERE cp.tipo = 'ACTIVO' AND c.fecha <= ?
            GROUP BY cp.codigo
        """, (fecha_corte,))
        activos_items = [{"codigo": r[0], "nombre": r[1], "saldo": float(r[2] or 0.0)} for r in cursor.fetchall()]
        total_activos = sum(x["saldo"] for x in activos_items)
        
        # Calcular Pasivos (Clase 2, Naturaleza Crédito)
        cursor.execute("""
            SELECT cp.codigo, cp.nombre, SUM(cd.credito - cd.debito) as saldo
            FROM comprobantes_detalle cd
            JOIN comprobantes c ON cd.id_comprobante = c.id
            JOIN cuentas_puc cp ON cd.codigo_cuenta = cp.codigo
            WHERE cp.tipo = 'PASIVO' AND c.fecha <= ?
            GROUP BY cp.codigo
        """, (fecha_corte,))
        pasivos_items = [{"codigo": r[0], "nombre": r[1], "saldo": float(r[2] or 0.0)} for r in cursor.fetchall()]
        total_pasivos = sum(x["saldo"] for x in pasivos_items)
        
        # Calcular Patrimonio (Clase 3, Naturaleza Crédito)
        cursor.execute("""
            SELECT cp.codigo, cp.nombre, SUM(cd.credito - cd.debito) as saldo
            FROM comprobantes_detalle cd
            JOIN comprobantes c ON cd.id_comprobante = c.id
            JOIN cuentas_puc cp ON cd.codigo_cuenta = cp.codigo
            WHERE cp.tipo = 'PATRIMONIO' AND c.fecha <= ?
            GROUP BY cp.codigo
        """, (fecha_corte,))
        patrimonio_items = [{"codigo": r[0], "nombre": r[1], "saldo": float(r[2] or 0.0)} for r in cursor.fetchall()]
        total_patrimonio_base = sum(x["saldo"] for x in patrimonio_items)
        
        # La utilidad acumulada del ejercicio es (Ingresos - Costos - Gastos) hasta la fecha de corte
        cursor.execute("""
            SELECT SUM(CASE WHEN cp.tipo = 'INGRESO' THEN cd.credito - cd.debito ELSE 0.0 END) as ing,
                   SUM(CASE WHEN cp.tipo = 'COSTO' THEN cd.debito - cd.credito ELSE 0.0 END) as cos,
                   SUM(CASE WHEN cp.tipo = 'GASTO' THEN cd.debito - cd.credito ELSE 0.0 END) as gas
            FROM comprobantes_detalle cd
            JOIN comprobantes c ON cd.id_comprobante = c.id
            JOIN cuentas_puc cp ON cd.codigo_cuenta = cp.codigo
            WHERE cp.tipo IN ('INGRESO', 'COSTO', 'GASTO') AND c.fecha <= ?
        """, (fecha_corte,))
        pyg = cursor.fetchone()
        ing = float(pyg[0] or 0.0)
        cos = float(pyg[1] or 0.0)
        gas = float(pyg[2] or 0.0)
        utilidad_ejercicio = ing - cos - gas
        
        total_patrimonio = total_patrimonio_base + utilidad_ejercicio
        
        conn.close()
        
        return {
            "activos": activos_items,
            "total_activos": total_activos,
            "pasivos": pasivos_items,
            "total_pasivos": total_pasivos,
            "patrimonio": patrimonio_items,
            "total_patrimonio_base": total_patrimonio_base,
            "utilidad_ejercicio": utilidad_ejercicio,
            "total_patrimonio": total_patrimonio
        }
