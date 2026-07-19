import sqlite3
import datetime
from core.database_manager import DatabaseManager

class SalesLogic:
    UVT_VIGENTE = 50000.00 # UVT 2026 aproximada

    def __init__(self, db_manager):
        self.db = db_manager

    def obtener_clientes(self, activo=True):
        conn = self.db.connect()
        cursor = conn.cursor()
        query = "SELECT id, nit, nombre, ciudad FROM clientes WHERE activo = ?"
        cursor.execute(query, (1 if activo else 0,))
        res = cursor.fetchall()
        conn.close()
        return res

    def obtener_lista_productos_con_stock(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT p.id, p.sku, p.referencia, p.nombre, p.linea, p.ext_1, p.ext_2, 
                   p.precio_venta, p.porcentaje_iva, COALESCE(e.cantidad, 0) AS stock,
                   p.porcentaje_inc, 0 AS impuesto_bolsas_aplica
            FROM productos p
            LEFT JOIN existencias e ON p.id = e.id_producto AND e.id_bodega = 1
            WHERE p.activo = 1
        """
        cursor.execute(query)
        res = cursor.fetchall()
        conn.close()
        return res

    def registrar_cliente(self, nit, nombre, telefono="", email="", direccion="", ciudad="BOGOTA", tipo_documento="CC", digito_verificacion="", responsabilidades_fiscales='R-99-PN', tipo_persona='NATURAL', departamento='BOGOTA D.C.'):
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO clientes (nit, nombre, telefono, email, direccion, ciudad, tipo_documento, digito_verificacion, responsabilidades_fiscales, tipo_persona, departamento) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (nit.upper(), nombre.upper(), telefono, email, direccion.upper(), ciudad.upper(), tipo_documento.upper(), digito_verificacion, responsabilidades_fiscales, tipo_persona, departamento))
            conn.commit()
            return True, "Cliente registrado exitosamente"
        except sqlite3.IntegrityError:
            return False, "El NIT ya existe en el sistema"
        finally:
            conn.close()

    def actualizar_cliente(self, id_cliente, nit, nombre, telefono="", email="", direccion="", ciudad="BOGOTA"):
        if id_cliente == 1:
            return False, "No se puede editar el Consumidor Final."
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                UPDATE clientes 
                SET nit=?, nombre=?, telefono=?, email=?, direccion=?, ciudad=?
                WHERE id=?
            """, (
                nit.upper() if nit else "", 
                nombre.upper() if nombre else "", 
                telefono, 
                email, 
                direccion.upper() if direccion else "", 
                ciudad.upper() if ciudad else "", 
                id_cliente
            ))
            conn.commit()
            return True, "Cliente actualizado exitosamente"
        except sqlite3.IntegrityError:
            return False, "El NIT ya está en uso por otro cliente"
        finally:
            conn.close()

    # --- MÓDULO DE CAJA (TURNOS) ---
    def obtener_turno_activo(self, id_usuario):
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, id_usuario, fecha_apertura, monto_apertura, estado 
            FROM cajas_turnos 
            WHERE id_usuario = ? AND estado = 'ABIERTA'
        """, (id_usuario,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return {
                "id": row[0],
                "id_usuario": row[1],
                "fecha_apertura": row[2],
                "monto_apertura": row[3],
                "estado": row[4]
            }
        return None

    def abrir_turno_caja(self, id_usuario, monto_apertura):
        turno = self.obtener_turno_activo(id_usuario)
        if turno:
            return False, "Ya tienes un turno de caja abierto activo."
        
        query = """
            INSERT INTO cajas_turnos (id_usuario, monto_apertura, estado)
            VALUES (?, ?, 'ABIERTA')
        """
        success, msg = self.db.execute_transaction([(query, (id_usuario, float(monto_apertura)))])
        if success:
            return True, "Turno de caja abierto exitosamente."
        else:
            return False, f"Error al abrir caja: {msg}"

    def calcular_ventas_turno(self, id_caja_turno):
        conn = self.db.connect()
        cursor = conn.cursor()
        # Sumar ventas en efectivo del turno
        cursor.execute("SELECT SUM(total_neto) FROM ventas WHERE id_caja_turno = ? AND medio_pago = 'EFECTIVO' AND estado = 'FINALIZADA'", (id_caja_turno,))
        tot_efectivo = cursor.fetchone()[0] or 0.0
        # Sumar otras formas de pago para fines informativos
        cursor.execute("SELECT SUM(total_neto) FROM ventas WHERE id_caja_turno = ? AND medio_pago = 'TRANSFERENCIA' AND estado = 'FINALIZADA'", (id_caja_turno,))
        tot_transfer = cursor.fetchone()[0] or 0.0
        cursor.execute("SELECT SUM(total_neto) FROM ventas WHERE id_caja_turno = ? AND medio_pago = 'CREDITO' AND estado = 'FINALIZADA'", (id_caja_turno,))
        tot_credito = cursor.fetchone()[0] or 0.0
        conn.close()
        return float(tot_efectivo), float(tot_transfer), float(tot_credito)

    def cerrar_turno_caja(self, id_caja_turno, monto_cierre_declarado, observaciones=""):
        # 1. Obtener monto apertura
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT monto_apertura, estado FROM cajas_turnos WHERE id = ?", (id_caja_turno,))
        caja = cursor.fetchone()
        if not caja:
            conn.close()
            return False, "El turno de caja especificado no existe."
        if caja[1] == 'CERRADA':
            conn.close()
            return False, "El turno de caja ya se encuentra cerrado."
        
        monto_ap = float(caja[0])
        conn.close()
        
        # 2. Calcular ventas en efectivo y movimientos manuales
        tot_ef, _, _ = self.calcular_ventas_turno(id_caja_turno)
        
        conn_mov = self.db.connect()
        cursor_mov = conn_mov.cursor()
        cursor_mov.execute("SELECT SUM(monto) FROM cajas_movimientos WHERE id_caja_turno = ? AND tipo_movimiento = 'INGRESO'", (id_caja_turno,))
        tot_ingresos = cursor_mov.fetchone()[0] or 0.0
        
        cursor_mov.execute("SELECT SUM(monto) FROM cajas_movimientos WHERE id_caja_turno = ? AND tipo_movimiento = 'EGRESO'", (id_caja_turno,))
        tot_egresos = cursor_mov.fetchone()[0] or 0.0
        conn_mov.close()

        monto_calculado = monto_ap + tot_ef + float(tot_ingresos) - float(tot_egresos)
        
        fecha_hoy = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        query = """
            UPDATE cajas_turnos SET
                fecha_cierre = ?,
                monto_cierre_declarado = ?,
                monto_cierre_calculado = ?,
                estado = 'CERRADA',
                observaciones = ?
            WHERE id = ?
        """
        params = (fecha_hoy, float(monto_cierre_declarado), monto_calculado, observaciones.upper(), id_caja_turno)
        success, msg = self.db.execute_transaction([(query, params)])
        if success:
            diferencia = float(monto_cierre_declarado) - monto_calculado
            return True, f"Caja cerrada. Calculado: ${monto_calculado:,.2f} | Declarado: ${float(monto_cierre_declarado):,.2f} | Diferencia: ${diferencia:,.2f}"
        else:
            return False, f"Error al cerrar turno de caja: {msg}"

    # --- MÓDULO DE CRÉDITO A CLIENTES (FIAR) ---
    def obtener_credito_cliente(self, id_cliente):
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT limite_credito, saldo_deuda FROM clientes_creditos WHERE id_cliente = ?", (id_cliente,))
        row = cursor.fetchone()
        if not row:
            # Si no existe, crear registro por defecto
            cursor.close()
            cursor = conn.cursor()
            cursor.execute("INSERT OR IGNORE INTO clientes_creditos (id_cliente, limite_credito, saldo_deuda) VALUES (?, 500000.00, 0.00)", (id_cliente,))
            conn.commit()
            limite, deuda = 500000.00, 0.00
        else:
            limite, deuda = float(row[0]), float(row[1])
        conn.close()
        return limite, deuda

    def registrar_abono_cliente(self, id_cliente, monto, medio_pago, id_usuario):
        monto = float(monto)
        if monto <= 0:
            return False, "El monto del abono debe ser mayor a cero."
            
        limite, deuda = self.obtener_credito_cliente(id_cliente)
        if monto > deuda:
            return False, f"El abono no puede superar la deuda actual (${deuda:,.2f})."
            
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Insertar abono
            fecha_hoy = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute("""
                INSERT INTO clientes_abonos (id_cliente, fecha_abono, monto, medio_pago, id_usuario)
                VALUES (?, ?, ?, ?, ?)
            """, (id_cliente, fecha_hoy, monto, medio_pago.upper(), id_usuario))
            
            # 2. Reducir deuda
            cursor.execute("""
                UPDATE clientes_creditos SET saldo_deuda = saldo_deuda - ? WHERE id_cliente = ?
            """, (monto, id_cliente))

            # 2b. Amortizar facturas con saldo pendiente (FIFO)
            cursor.execute("""
                SELECT id, saldo_pendiente FROM ventas
                WHERE id_cliente = ? AND es_credito = 1 AND saldo_pendiente > 0
                ORDER BY fecha_venta ASC
            """, (id_cliente,))
            ventas_pendientes = cursor.fetchall()
            
            monto_restante = monto
            for id_v, saldo_p in ventas_pendientes:
                saldo_p = float(saldo_p)
                if monto_restante <= 0:
                    break
                if monto_restante >= saldo_p:
                    cursor.execute("UPDATE ventas SET saldo_pendiente = 0.00 WHERE id = ?", (id_v,))
                    monto_restante -= saldo_p
                else:
                    cursor.execute("UPDATE ventas SET saldo_pendiente = ? WHERE id = ?", (saldo_p - monto_restante, id_v))
                    monto_restante = 0.0
            
            # 3. Obtener NIT de cliente para el asiento contable
            cursor.execute("SELECT nit, nombre FROM clientes WHERE id = ?", (id_cliente,))
            cli = cursor.fetchone()
            doc_cli = cli[0] if cli else "222222222222"
            nombre_cli = cli[1] if cli else "CLIENTE"
            
            # 4. Asiento Contable del Abono
            cursor.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM comprobantes WHERE tipo_comprobante = 'INGRESOS'")
            numero_c = cursor.fetchone()[0]
            
            concepto = f"ABONO DE CLIENTE A DEUDA FIADO - {nombre_cli}"
            fecha_c = datetime.date.today().strftime("%Y-%m-%d")
            
            # Cabecera comprobante
            cursor.execute("""
                INSERT INTO comprobantes (tipo_comprobante, numero, fecha, concepto, id_usuario)
                VALUES ('INGRESOS', ?, ?, ?, ?)
            """, (numero_c, fecha_c, concepto, id_usuario))
            id_comprobante = cursor.lastrowid
            
            # Débito: Caja o Banco
            cuenta_deb = '110505' if medio_pago.upper() == 'EFECTIVO' else '111005'
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, ?, ?, ?, 0.0, ?)
            """, (id_comprobante, cuenta_deb, doc_cli, monto, concepto))
            
            # Crédito: Clientes (130505)
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '130505', ?, 0.0, ?, ?)
            """, (id_comprobante, doc_cli, monto, concepto))
            
            # Auditoría
            cursor.execute("""
                INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos)
                VALUES ('clientes_abonos', ?, 'CREACION', ?, ?)
            """, (id_cliente, id_usuario, f"Abono de cliente: {monto}"))
            
            conn.commit()
            return True, f"Abono de ${monto:,.2f} registrado exitosamente. Deuda restante: ${(deuda - monto):,.2f}."
        except Exception as e:
            conn.rollback()
            return False, f"Error al procesar abono: {str(e)}"
        finally:
            conn.close()

    def obtener_abonos_cliente(self, id_cliente):
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, fecha_abono, monto, medio_pago, id_usuario 
            FROM clientes_abonos 
            WHERE id_cliente = ? 
            ORDER BY id DESC
        """, (id_cliente,))
        res = cursor.fetchall()
        conn.close()
        return res

    # --- PROCESO DE VENTAS POS ---
    def procesar_venta(self, id_cliente, id_usuario, medio_pago, items, observaciones="", abono_inicial=0.0, num_bolsas=0, id_sucursal=1, id_vendedor=1, abono_puntos=0.0):
        """
        Procesa una venta POS con validación de 5 UVT, arqueo de turnos de caja, resoluciones DIAN
        y cobro a crédito de clientes de manera atómica con partida doble en el PUC.
        """
        conn = self.db.connect()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            # 1. Validar Turno de Caja Abierto
            cursor.execute("SELECT id FROM cajas_turnos WHERE id_usuario = ? AND estado = 'ABIERTA'", (id_usuario,))
            turno_row = cursor.fetchone()
            if not turno_row:
                raise ValueError("No hay un turno de caja abierto para este usuario.")
            id_caja_turno = turno_row['id']

            # Determine warehouse (bodega) to download stock from
            cursor.execute("SELECT id FROM bodegas WHERE id_sucursal = ? AND es_virtual = 0 LIMIT 1", (id_sucursal,))
            bod_row = cursor.fetchone()
            id_bodega_descarga = bod_row['id'] if bod_row else 1

            # Verificar descarga automática de insumos (Backflush)
            cursor.execute("SELECT COALESCE(descontar_insumos_automatica, 0) FROM configuracion WHERE id = 1")
            config_row = cursor.fetchone()
            descontar_insumos_auto = config_row[0] if config_row else 0

            # 2. Calcular e ingresar impuestos y acumulados del detalle
            total_bruto = 0.0
            total_iva = 0.0
            total_inc_consumo = 0.0
            
            for item in items:
                id_p = item[0]
                cant = float(item[1])
                precio = float(item[2])
                cursor.execute("SELECT porcentaje_iva, porcentaje_inc FROM productos WHERE id = ?", (id_p,))
                prod = cursor.fetchone()
                p_iva = prod['porcentaje_iva'] if prod else 0.0
                p_inc = prod['porcentaje_inc'] if (prod and 'porcentaje_inc' in prod.keys()) else 0.0
                
                subt = cant * precio
                v_iva = subt * (p_iva / 100.0)
                v_inc = subt * (p_inc / 100.0)
                
                total_bruto += subt
                total_iva += v_iva
                total_inc_consumo += v_inc

            # Calcular Impuesto a las bolsas (tarifa de $100 COP por bolsa en 2026)
            impuesto_bolsas = float(num_bolsas or 0) * 100.0
            total_neto = total_bruto + total_iva + total_inc_consumo + impuesto_bolsas

            # 3. Validación Legal Colombiana de las 5 UVT
            if total_neto >= (5 * self.UVT_VIGENTE):
                # Consultar NIT del cliente
                cursor.execute("SELECT nit FROM clientes WHERE id = ?", (id_cliente,))
                cli_nit = cursor.fetchone()
                if not cli_nit or cli_nit['nit'] == '222222222222':
                    raise ValueError(f"Toda venta mayor o igual a 5 UVT requiere identificación.")

            # 4. Validación y Asignación de Resolución DIAN
            cursor.execute("""
                SELECT id, prefijo, consecutivo_actual, numero_final 
                FROM resoluciones_facturacion 
                WHERE activa = 1 AND consecutivo_actual <= numero_final 
                ORDER BY id ASC LIMIT 1
            """)
            res_dian = cursor.fetchone()
            if not res_dian:
                raise ValueError("No existe ninguna resolución de facturación DIAN parametrizada activa.")
            
            id_resolucion = res_dian['id']
            prefijo = res_dian['prefijo']
            consecutivo = res_dian['consecutivo_actual']
            
            # Incrementar consecutivo en la resolución
            cursor.execute("""
                UPDATE resoluciones_facturacion SET consecutivo_actual = consecutivo_actual + 1 WHERE id = ?
            """, (id_resolucion,))

            # 5. Validación de cupo si la venta es a Crédito (Fiar)
            es_credito = 0
            if medio_pago.upper() == 'CREDITO':
                if id_cliente == 1:
                    raise ValueError("No está permitido fiar al cliente genérico.")
                
                cursor.execute("SELECT limite_credito, saldo_deuda FROM clientes_creditos WHERE id_cliente = ?", (id_cliente,))
                cred_row = cursor.fetchone()
                if not cred_row:
                    cursor.execute("INSERT INTO clientes_creditos (id_cliente, limite_credito, saldo_deuda) VALUES (?, 500000.00, 0.00)", (id_cliente,))
                    limite, deuda = 500000.00, 0.00
                else:
                    limite, deuda = float(cred_row['limite_credito']), float(cred_row['saldo_deuda'])
                
                if deuda + total_neto > limite:
                    raise ValueError(f"Cupo de crédito excedido.")
                
                # Actualizar deuda en la base
                cursor.execute("""
                    UPDATE clientes_creditos SET saldo_deuda = saldo_deuda + ? WHERE id_cliente = ?
                """, (total_neto, id_cliente))
                es_credito = 1

            # 6. Insertar Cabecera de Venta
            cursor.execute("""
                INSERT INTO ventas (
                    id_cliente, id_usuario_vende, id_vendedor, total_bruto, total_iva, total_neto, medio_pago, 
                    observaciones, id_resolucion, prefijo_factura, numero_factura, id_caja_turno, 
                    impuesto_bolsas, impuesto_consumo, es_credito, saldo_pendiente, id_sucursal
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                id_cliente, id_usuario, id_vendedor, total_bruto, total_iva, total_neto, medio_pago.upper(), 
                observaciones.upper(), id_resolucion, prefijo, consecutivo, id_caja_turno, 
                impuesto_bolsas, total_inc_consumo, es_credito, (total_neto if es_credito else 0.0), 
                id_sucursal
            ))
            id_venta = cursor.lastrowid

            # 7. Procesar Detalles, Descarga de Stock y Kardex
            for item in items:
                id_p = item[0]
                cant = float(item[1])
                precio = float(item[2])
                e1 = item[3]
                e2 = item[4]
                notas_item = item[5] if len(item) > 5 else None
                
                cursor.execute("SELECT porcentaje_iva, porcentaje_inc, costo_promedio FROM productos WHERE id = ?", (id_p,))
                p_data = cursor.fetchone()
                p_iva = p_data['porcentaje_iva']
                p_inc = p_data['porcentaje_inc'] if (p_data and 'porcentaje_inc' in p_data.keys()) else 0.0
                costo_u = p_data['costo_promedio']
                
                v_iva = (cant * precio) * (p_iva / 100.0)
                v_inc = (cant * precio) * (p_inc / 100.0)
                t_linea = (cant * precio) + v_iva + v_inc

                # Detalle
                cursor.execute("""
                    INSERT INTO ventas_detalle (id_venta, id_producto, ext_1, ext_2, cantidad, precio_venta_unitario, porcentaje_iva, valor_iva, total_linea, notas)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (id_venta, id_p, e1, e2, cant, precio, p_iva, v_iva, t_linea, notas_item))

                # Descargar stock
                cursor.execute("""
                    INSERT INTO existencias (id_producto, id_bodega, cantidad)
                    VALUES (?, ?, ?)
                    ON CONFLICT(id_producto, id_bodega) DO UPDATE SET
                    cantidad = cantidad - ?
                """, (id_p, id_bodega_descarga, -cant, cant))
                
                # Kardex
                cursor.execute("""
                    INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
                    VALUES (?, ?, 'SALIDA', ?, ?, ?, ?)
                """, (id_p, id_bodega_descarga, cant, costo_u, f"{prefijo}-{consecutivo}", f"Venta POS Factura: {prefijo}-{consecutivo}"))

                # Descarga automática de insumos (Backflush) si está activa y tiene fórmula
                if descontar_insumos_auto == 1:
                    cursor.execute("SELECT id FROM formulas WHERE id_producto_terminado = ? AND activo = 1 LIMIT 1", (id_p,))
                    formula_row = cursor.fetchone()
                    if formula_row:
                        id_formula = formula_row['id']
                        cursor.execute("SELECT id_insumo, cantidad_teorica FROM formulas_detalle WHERE id_formula = ?", (id_formula,))
                        insumos_receta = cursor.fetchall()
                        for ins in insumos_receta:
                            id_insumo = ins['id_insumo']
                            cant_teorica = float(ins['cantidad_teorica'])
                            cant_insumo_total = cant * cant_teorica
                            
                            # Obtener costo del insumo
                            cursor.execute("SELECT costo_promedio FROM productos WHERE id = ?", (id_insumo,))
                            costo_insumo_row = cursor.fetchone()
                            costo_insumo = float(costo_insumo_row['costo_promedio'] or 0.00) if (costo_insumo_row and 'costo_promedio' in costo_insumo_row.keys()) else 0.00
                            
                            # Descontar del inventario de insumos
                            cursor.execute("""
                                INSERT INTO existencias (id_producto, id_bodega, cantidad)
                                VALUES (?, ?, ?)
                                ON CONFLICT(id_producto, id_bodega) DO UPDATE SET
                                cantidad = cantidad - ?
                            """, (id_insumo, id_bodega_descarga, -cant_insumo_total, cant_insumo_total))
                            
                            # Insertar movimiento en Kardex para el insumo
                            cursor.execute("""
                                INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
                                VALUES (?, ?, 'SALIDA', ?, ?, ?, ?)
                            """, (id_insumo, id_bodega_descarga, cant_insumo_total, costo_insumo, f"{prefijo}-{consecutivo}", f"Consumo Auto-BOM Venta: {prefijo}-{consecutivo}"))

            # 8. Registro de Auditoría
            cursor.execute("""
                INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos)
                VALUES (?, ?, ?, ?, ?)
            """, ('ventas', id_venta, 'CREACION', id_usuario, f"Venta: {prefijo}-{consecutivo} | Total: {total_neto}"))

            # 9. Contabilización Automática
            from apps.finanzas.financial_logic import FinancialLogic
            fin_logic = FinancialLogic(self.db)
            fin_logic.contabilizar_venta_tx(
                cursor, id_venta, total_bruto, total_iva, total_neto, 
                medio_pago, id_cliente, id_usuario, impuesto_bolsas, total_inc_consumo, es_credito
            )

            # 11. Calcular Puntos para el Cliente (1 punto por cada 1000 pesos)
            if id_cliente != 1:
                puntos_ganados = int(total_neto // 1000)
                puntos_usados = int(abono_puntos)
                cursor.execute("""
                    UPDATE clientes 
                    SET puntos = puntos + ? - ?
                    WHERE id = ?
                """, (puntos_ganados, puntos_usados, id_cliente))

            conn.commit()
            
            # 10. Transmisión Electrónica Sincrónica a la DIAN (Fase C)
            try:
                from apps.ventas.dian_logic import DianLogic
                dian_logic = DianLogic(self.db)
                success_dian, estado_dian, msg_dian = dian_logic.transmitir_a_dian(id_venta)
                if success_dian:
                    return True, f"Venta #{prefijo}-{consecutivo} procesada, contabilizada y transmitida exitosamente a la DIAN."
                else:
                    return True, f"Venta #{prefijo}-{consecutivo} procesada y contabilizada localmente. Transmisión DIAN pendiente: {msg_dian}"
            except Exception as ed:
                return True, f"Venta #{prefijo}-{consecutivo} procesada y contabilizada localmente. Contingencia DIAN: {str(ed)}"

        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()

    def obtener_ventas_recientes(self):
        """Retorna lista de ventas recientes."""
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT v.id, c.nombre, v.fecha_venta, v.total_neto, v.medio_pago, v.estado, v.prefijo_factura, v.numero_factura, v.estado_dian, v.cufe, u.nombre AS asesor
            FROM ventas v
            JOIN clientes c ON v.id_cliente = c.id
            LEFT JOIN usuarios u ON v.id_usuario_vende = u.id
            ORDER BY v.id DESC LIMIT 50
        """
        cursor.execute(query)
        res = cursor.fetchall()
        conn.close()
        return res

    def registrar_devolucion(self, id_venta, items_devolucion, motivo, id_usuario):
        """Registra una devolución usando ReturnsLogic.
        Parameters
        ----------
        id_venta: int
            ID de la venta original.
        items_devolucion: iterable of tuples (id_producto, cantidad, precio, ext_1, ext_2)
        motivo: str
        id_usuario: int
        """
        from apps.ventas.returns_logic import ReturnsLogic
        returns_logic = ReturnsLogic(self.db)
        success, msg = returns_logic.registrar_devolucion(id_venta, items_devolucion, motivo, id_usuario)
        return success, msg

    def buscar_producto_por_barcode(self, barcode):
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT p.id, p.sku, p.referencia, p.nombre, p.linea, p.ext_1, p.ext_2, 
                   p.precio_venta, p.porcentaje_iva, COALESCE(e.cantidad, 0) AS stock,
                   p.porcentaje_inc, 0 AS impuesto_bolsas_aplica
            FROM productos p
            LEFT JOIN existencias e ON p.id = e.id_producto AND e.id_bodega = 1
            WHERE p.activo = 1 AND (p.sku = ? OR p.codigo_barras_ean = ?)
        """
        cursor.execute(query, (barcode, barcode))
        prod = cursor.fetchone()
        conn.close()
        return prod

    def obtener_config_datafono(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT adquirente, merchant_id, terminal_id, puerto_com, ip_datafono, 
                   porcentaje_comision, porcentaje_retefuente, porcentaje_reteiva, porcentaje_reteica
            FROM config_datafono LIMIT 1
        """)
        row = cursor.fetchone()
        conn.close()
        if not row:
            return {}
        keys = ["adquirente", "merchant_id", "terminal_id", "puerto_com", "ip_datafono",
                "porcentaje_comision", "porcentaje_retefuente", "porcentaje_reteiva", "porcentaje_reteica"]
        return dict(zip(keys, row))

    def actualizar_config_datafono(self, adquirente, merchant_id, terminal_id, puerto_com, ip_datafono, porcentaje_comision, porcentaje_retefuente, porcentaje_reteiva, porcentaje_reteica):
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT COUNT(*) FROM config_datafono")
            count = cursor.fetchone()[0]
            if count == 0:
                cursor.execute("""
                    INSERT INTO config_datafono (adquirente, merchant_id, terminal_id, puerto_com, ip_datafono, 
                                                 porcentaje_comision, porcentaje_retefuente, porcentaje_reteiva, porcentaje_reteica, activa)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """, (adquirente.upper(), merchant_id, terminal_id, puerto_com, ip_datafono, 
                      porcentaje_comision, porcentaje_retefuente, porcentaje_reteiva, porcentaje_reteica))
            else:
                cursor.execute("""
                    UPDATE config_datafono SET
                        adquirente = ?, merchant_id = ?, terminal_id = ?, puerto_com = ?, ip_datafono = ?,
                        porcentaje_comision = ?, porcentaje_retefuente = ?, porcentaje_reteiva = ?, porcentaje_reteica = ?
                    WHERE id = 1
                """, (adquirente.upper(), merchant_id, terminal_id, puerto_com, ip_datafono,
                      porcentaje_comision, porcentaje_retefuente, porcentaje_reteiva, porcentaje_reteica))
            conn.commit()
            return True, "Configuración del datáfono actualizada exitosamente."
        except Exception as e:
            conn.rollback()
            return False, f"Error al actualizar la configuración: {str(e)}"
        finally:
            conn.close()













