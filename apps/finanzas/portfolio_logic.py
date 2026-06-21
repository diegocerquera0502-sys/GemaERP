# -*- coding: utf-8 -*-
"""
Módulo de lógica para la gestión de Cartera (Cuentas por Cobrar CxC y Cuentas por Pagar CxP) con edades de vencimiento.
"""

import sqlite3
import datetime
from core.database_manager import DatabaseManager

class PortfolioLogic:
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def obtener_edades_cxc(self):
        """Retorna el listado consolidado de Cuentas por Cobrar (CxC) de clientes agrupado por edades de vencimiento (FIFO)."""
        conn = self.db.connect()
        cursor = conn.cursor()
        
        # 1. Obtener todas las facturas a crédito con saldo pendiente
        query = """
            SELECT v.id_cliente, c.nombre, c.nit, v.fecha_venta, v.saldo_pendiente
            FROM ventas v
            JOIN clientes c ON v.id_cliente = c.id
            WHERE v.es_credito = 1 AND v.saldo_pendiente > 0
            ORDER BY c.nombre ASC, v.fecha_venta ASC
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()

        clientes_dict = {}
        today = datetime.date.today()

        for id_cli, nombre, nit, fecha_str, saldo in rows:
            # Parsear fecha
            try:
                fecha_v = datetime.datetime.strptime(fecha_str.split()[0], "%Y-%m-%d").date()
            except:
                fecha_v = today
            
            dias_mora = (today - fecha_v).days
            saldo = float(saldo)

            if id_cli not in clientes_dict:
                clientes_dict[id_cli] = {
                    "id_cliente": id_cli,
                    "nombre": nombre,
                    "nit": nit,
                    "total_deuda": 0.0,
                    "al_dia": 0.0,
                    "mora_1_30": 0.0,
                    "mora_31_60": 0.0,
                    "mora_61_90": 0.0,
                    "mora_over_90": 0.0
                }

            clientes_dict[id_cli]["total_deuda"] += saldo
            if dias_mora <= 0:
                clientes_dict[id_cli]["al_dia"] += saldo
            elif 1 <= dias_mora <= 30:
                clientes_dict[id_cli]["mora_1_30"] += saldo
            elif 31 <= dias_mora <= 60:
                clientes_dict[id_cli]["mora_31_60"] += saldo
            elif 61 <= dias_mora <= 90:
                clientes_dict[id_cli]["mora_61_90"] += saldo
            else:
                clientes_dict[id_cli]["mora_over_90"] += saldo

        return list(clientes_dict.values())

    def obtener_edades_cxp(self):
        """Retorna el listado consolidado de Cuentas por Pagar (CxP) a proveedores agrupado por edades de vencimiento."""
        conn = self.db.connect()
        cursor = conn.cursor()
        
        # 1. Obtener todas las entradas de almacén a crédito con saldo pendiente
        # Para simplificar, asumimos que si viene de una orden de compra que no sea 'Contado', es a crédito.
        query = """
            SELECT ea.id, p.id AS id_proveedor, p.razon_social, p.nit, ea.fecha_entrada, ea.saldo_pendiente
            FROM entradas_almacen ea
            JOIN ordenes_compra oc ON ea.id_orden_compra = oc.id
            JOIN proveedores p ON oc.id_proveedor = p.id
            WHERE ea.saldo_pendiente > 0 AND oc.condicion_pago <> 'Contado'
            ORDER BY p.razon_social ASC, ea.fecha_entrada ASC
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()

        prov_dict = {}
        today = datetime.date.today()

        for id_ea, id_prov, razon_social, nit, fecha_str, saldo in rows:
            try:
                fecha_e = datetime.datetime.strptime(fecha_str.split()[0], "%Y-%m-%d").date()
            except:
                fecha_e = today
            
            dias_mora = (today - fecha_e).days
            saldo = float(saldo)

            if id_prov not in prov_dict:
                prov_dict[id_prov] = {
                    "id_proveedor": id_prov,
                    "razon_social": razon_social,
                    "nit": nit,
                    "total_deuda": 0.0,
                    "al_dia": 0.0,
                    "mora_1_30": 0.0,
                    "mora_31_60": 0.0,
                    "mora_61_90": 0.0,
                    "mora_over_90": 0.0
                }

            prov_dict[id_prov]["total_deuda"] += saldo
            if dias_mora <= 0:
                prov_dict[id_prov]["al_dia"] += saldo
            elif 1 <= dias_mora <= 30:
                prov_dict[id_prov]["mora_1_30"] += saldo
            elif 31 <= dias_mora <= 60:
                prov_dict[id_prov]["mora_31_60"] += saldo
            elif 61 <= dias_mora <= 90:
                prov_dict[id_prov]["mora_61_90"] += saldo
            else:
                prov_dict[id_prov]["mora_over_90"] += saldo

        return list(prov_dict.values())

    def registrar_pago_proveedor(self, id_proveedor: int, monto: float, medio_pago: str, id_usuario: int, observaciones: str = ""):
        """Registra un pago a un proveedor, amortizando sus compras a crédito más antiguas (FIFO) y generando el asiento de Egreso."""
        monto = float(monto)
        if monto <= 0:
            return False, "El monto del pago debe ser mayor a cero."

        conn = self.db.connect()
        cursor = conn.cursor()
        
        try:
            # 1. Obtener entradas de almacén a crédito pendientes del proveedor, ordenadas por fecha (FIFO)
            query_pendientes = """
                SELECT ea.id, ea.saldo_pendiente, ea.numero_factura_prov
                FROM entradas_almacen ea
                JOIN ordenes_compra oc ON ea.id_orden_compra = oc.id
                WHERE oc.id_proveedor = ? AND ea.saldo_pendiente > 0 AND oc.condicion_pago <> 'Contado'
                ORDER BY ea.fecha_entrada ASC
            """
            cursor.execute(query_pendientes, (id_proveedor,))
            pendientes = cursor.fetchall()
            
            monto_restante = monto
            facturas_afectadas = []

            for id_ea, saldo_p, fact_num in pendientes:
                saldo_p = float(saldo_p)
                if monto_restante <= 0:
                    break

                if monto_restante >= saldo_p:
                    # Amortizar completamente
                    cursor.execute("UPDATE entradas_almacen SET saldo_pendiente = 0.00 WHERE id = ?", (id_ea,))
                    monto_restante -= saldo_p
                    facturas_afectadas.append(f"Factura #{fact_num or id_ea} (Total amortizado: ${saldo_p:,.2f})")
                else:
                    # Amortizar parcialmente
                    nuevo_saldo = saldo_p - monto_restante
                    cursor.execute("UPDATE entradas_almacen SET saldo_pendiente = ? WHERE id = ?", (nuevo_saldo, id_ea))
                    facturas_afectadas.append(f"Factura #{fact_num or id_ea} (Abono: ${monto_restante:,.2f})")
                    monto_restante = 0.0

            # 2. Insertar cabecera de pago
            cursor.execute("""
                INSERT INTO proveedores_pagos (id_proveedor, monto, medio_pago, id_usuario, observaciones)
                VALUES (?, ?, ?, ?, ?)
            """, (id_proveedor, monto, medio_pago.upper(), id_usuario, observaciones.upper()))
            id_pago = cursor.lastrowid

            # 3. Obtener NIT de proveedor para contabilidad
            cursor.execute("SELECT nit, razon_social FROM proveedores WHERE id = ?", (id_proveedor,))
            prov = cursor.fetchone()
            doc_prov = prov[0] if prov else "11111111111"
            nombre_prov = prov[1] if prov else "PROVEEDOR"

            # 4. Asiento Contable del Pago (Comprobante de Egresos)
            cursor.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM comprobantes WHERE tipo_comprobante = 'EGRESOS'")
            numero_c = cursor.fetchone()[0]
            
            concepto = f"PAGO A PROVEEDOR - {nombre_prov}"
            fecha_c = datetime.date.today().strftime("%Y-%m-%d")
            
            cursor.execute("""
                INSERT INTO comprobantes (tipo_comprobante, numero, fecha, concepto, id_usuario)
                VALUES ('EGRESOS', ?, ?, ?, ?)
            """, (numero_c, fecha_c, concepto, id_usuario))
            id_comprobante = cursor.lastrowid
            
            # Débito: Proveedores Nacionales (220505)
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '220505', ?, ?, 0.0, ?)
            """, (id_comprobante, doc_prov, monto, concepto))
            
            # Crédito: Caja (110505) o Bancos (111005)
            cuenta_cred = '110505' if medio_pago.upper() == 'EFECTIVO' else '111005'
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, ?, ?, 0.0, ?, ?)
            """, (id_comprobante, cuenta_cred, doc_prov, monto, concepto))

            conn.commit()
            msg_exito = f"Pago de ${monto:,.2f} registrado exitosamente. Afectó a: {', '.join(facturas_afectadas)}"
            return True, msg_exito
        except Exception as e:
            conn.rollback()
            return False, f"Error al procesar pago a proveedor: {str(e)}"
        finally:
            conn.close()
