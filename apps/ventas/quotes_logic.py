# -*- coding: utf-8 -*-
"""
Módulo de lógica para gestionar Cotizaciones y Pedidos de Venta (CRM/Preventa).
"""

import sqlite3
import datetime
from core.database_manager import DatabaseManager

class QuotesLogic:
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def crear_documento(self, tipo: str, id_cliente: int, id_usuario: int, items, observaciones: str = "", fecha_vencimiento: str = None):
        """Registra una cotización o un pedido en el sistema de preventa.

        Parameters
        ----------
        tipo: str
            'COTIZACION' o 'PEDIDO'.
        id_cliente: int
        id_usuario: int
        items: list of tuples
            Cada tupla contiene (id_producto, cantidad, precio_unitario, ext_1, ext_2).
        observaciones: str
        fecha_vencimiento: str
            Fecha en formato YYYY-MM-DD o None.
        """
        if tipo not in ('COTIZACION', 'PEDIDO'):
            raise ValueError("El tipo de documento debe ser 'COTIZACION' o 'PEDIDO'.")

        if not items:
            raise ValueError("El documento debe tener al menos un ítem.")

        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Calcular totales del documento
            total_bruto = 0.0
            total_iva = 0.0
            total_neto = 0.0

            for id_p, cant, precio, e1, e2 in items:
                cant = float(cant)
                precio = float(precio)
                cursor.execute("SELECT porcentaje_iva FROM productos WHERE id = ?", (id_p,))
                prod = cursor.fetchone()
                p_iva = prod[0] if prod else 0.0
                subt = cant * precio
                v_iva = subt * (p_iva / 100.0)
                total_bruto += subt
                total_iva += v_iva

            total_neto = total_bruto + total_iva

            if not fecha_vencimiento:
                # Vencimiento por defecto a 15 días
                fecha_vencimiento = (datetime.date.today() + datetime.timedelta(days=15)).strftime("%Y-%m-%d")

            # 2. Insertar cabecera
            cursor.execute("""
                INSERT INTO cotizaciones_pedidos (tipo, id_cliente, id_usuario, fecha_vencimiento, total_bruto, total_iva, total_neto, estado, observaciones)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'BORRADOR', ?)
            """, (tipo.upper(), id_cliente, id_usuario, fecha_vencimiento, total_bruto, total_iva, total_neto, observaciones.upper()))
            id_doc = cursor.lastrowid

            # 3. Insertar detalles
            for id_p, cant, precio, e1, e2 in items:
                cant = float(cant)
                precio = float(precio)
                cursor.execute("SELECT porcentaje_iva FROM productos WHERE id = ?", (id_p,))
                prod = cursor.fetchone()
                p_iva = prod[0] if prod else 0.0
                v_iva = (cant * precio) * (p_iva / 100.0)
                t_linea = (cant * precio) + v_iva

                cursor.execute("""
                    INSERT INTO cotizaciones_pedidos_detalle (id_documento, id_producto, ext_1, ext_2, cantidad, precio_venta_unitario, porcentaje_iva, valor_iva, total_linea)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (id_doc, id_p, e1, e2, cant, precio, p_iva, v_iva, t_linea))

            conn.commit()
            return True, f"{tipo.capitalize()} registrada exitosamente con ID {id_doc}.", id_doc
        except Exception as e:
            conn.rollback()
            return False, f"Error al registrar documento: {str(e)}", None
        finally:
            conn.close()

    def obtener_documentos(self):
        """Retorna la lista de todas las cotizaciones y pedidos."""
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT cp.id, cp.tipo, c.nombre AS cliente, u.nombre AS usuario, cp.fecha, cp.fecha_vencimiento, cp.total_neto, cp.estado, cp.observaciones
            FROM cotizaciones_pedidos cp
            JOIN clientes c ON cp.id_cliente = c.id
            JOIN usuarios u ON cp.id_usuario = u.id
            ORDER BY cp.id DESC
        """
        cursor.execute(query)
        res = cursor.fetchall()
        conn.close()
        return res

    def obtener_detalle_documento(self, id_doc: int):
        """Carga la cabecera y el detalle de un documento específico.

        Returns
        -------
        header: dict or None
        items: list of dicts
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        
        # 1. Cabecera
        cursor.execute("""
            SELECT cp.id, cp.tipo, cp.id_cliente, c.nombre AS cliente_nombre, c.nit AS cliente_nit, 
                   cp.id_usuario, cp.fecha, cp.fecha_vencimiento, cp.total_bruto, cp.total_iva, cp.total_neto, cp.estado, cp.observaciones
            FROM cotizaciones_pedidos cp
            JOIN clientes c ON cp.id_cliente = c.id
            WHERE cp.id = ?
        """, (id_doc,))
        h_row = cursor.fetchone()
        if not h_row:
            conn.close()
            return None, []

        keys = ["id", "tipo", "id_cliente", "cliente_nombre", "cliente_nit", "id_usuario", "fecha", "fecha_vencimiento", "total_bruto", "total_iva", "total_neto", "estado", "observaciones"]
        header = dict(zip(keys, h_row))

        # 2. Detalles
        cursor.execute("""
            SELECT cpd.id_producto, p.sku, p.nombre, cpd.ext_1, cpd.ext_2, cpd.cantidad, cpd.precio_venta_unitario, cpd.porcentaje_iva, cpd.valor_iva, cpd.total_linea
            FROM cotizaciones_pedidos_detalle cpd
            JOIN productos p ON cpd.id_producto = p.id
            WHERE cpd.id_documento = ?
        """, (id_doc,))
        d_rows = cursor.fetchall()
        conn.close()

        items = []
        for r in d_rows:
            items.append({
                "id_producto": r[0],
                "sku": r[1],
                "nombre": r[2],
                "ext_1": r[3],
                "ext_2": r[4],
                "cantidad": r[5],
                "precio_venta_unitario": r[6],
                "porcentaje_iva": r[7],
                "valor_iva": r[8],
                "total_linea": r[9]
            })

        return header, items

    def cambiar_estado(self, id_doc: int, nuevo_estado: str):
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE cotizaciones_pedidos SET estado = ? WHERE id = ?", (nuevo_estado.upper(), id_doc))
            conn.commit()
            return True, f"Estado actualizado a {nuevo_estado}."
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()
