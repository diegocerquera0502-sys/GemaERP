# -*- coding: utf-8 -*-
"""
Módulo de lógica para gestionar devoluciones (Notas de Crédito) de ventas.
Implementa registro de devoluciones, actualización de stock, Kardex y asientos contables reversos.
"""

import sqlite3
import datetime
from core.database_manager import DatabaseManager

class ReturnsLogic:
    """Clase para manejar devoluciones de ventas y emisión de notas de crédito."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def registrar_devolucion(self, id_venta: int, items_devolucion, motivo: str, id_usuario: int):
        """Registra una devolución de venta.

        Parameters
        ----------
        id_venta: int
            Identificador de la venta original.
        items_devolucion: iterable of tuples
            Cada tupla contiene (id_producto, cantidad, precio_unitario, ext_1, ext_2).
        motivo: str
            Texto descriptivo del motivo de la devolución.
        id_usuario: int
            Usuario que registra la devolución.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Verificar existencia de la venta y obtener datos necesarios
            cursor.execute("SELECT id_cliente, medio_pago, total_bruto, total_iva, total_neto, impuesto_bolsas, impuesto_consumo FROM ventas WHERE id = ?", (id_venta,))
            venta = cursor.fetchone()
            if not venta:
                raise ValueError(f"Venta con ID {id_venta} no encontrada.")
            id_cliente, medio_pago, total_bruto_venta, total_iva_venta, total_neto_venta, impuesto_bolsas_venta, impuesto_consumo_venta = venta

            # 2. Calcular totales de la devolución a partir de los items
            total_bruto_dev = 0.0
            total_iva_dev = 0.0
            total_inc_dev = 0.0
            for id_p, cant, precio, e1, e2 in items_devolucion:
                cant = float(cant)
                precio = float(precio)
                cursor.execute("SELECT porcentaje_iva, porcentaje_inc FROM productos WHERE id = ?", (id_p,))
                prod = cursor.fetchone()
                p_iva = prod[0] if prod else 0.0
                p_inc = prod[1] if prod else 0.0
                subtotal = cant * precio
                v_iva = subtotal * (p_iva / 100.0)
                v_inc = subtotal * (p_inc / 100.0)
                total_bruto_dev += subtotal
                total_iva_dev += v_iva
                total_inc_dev += v_inc

            # 3. Insertar cabecera de devolución
            cursor.execute("""
                INSERT INTO devoluciones_ventas (id_venta, motivo, total_reversado, total_iva_reversado, total_inc_reversado, id_usuario)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (id_venta, motivo, total_bruto_dev, total_iva_dev, total_inc_dev, id_usuario))
            id_devolucion = cursor.lastrowid

            # 4. Insertar detalle de devolución y actualizar stock / kardex
            for id_p, cant, precio, e1, e2 in items_devolucion:
                cant = float(cant)
                precio = float(precio)
                # Obtener datos del producto para cálculos y costo promedio
                cursor.execute("SELECT porcentaje_iva, porcentaje_inc, costo_promedio FROM productos WHERE id = ?", (id_p,))
                prod = cursor.fetchone()
                p_iva = prod[0] if prod else 0.0
                p_inc = prod[1] if prod else 0.0
                costo_u = prod[2] if prod else 0.0
                v_iva = (cant * precio) * (p_iva / 100.0)
                v_inc = (cant * precio) * (p_inc / 100.0)
                total_linea = (cant * precio) + v_iva + v_inc

                # Detalle de devolución
                cursor.execute("""
                    INSERT INTO devoluciones_ventas_detalle (id_devolucion, id_producto, cantidad, precio_unitario, valor_iva, valor_inc, total_linea)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (id_devolucion, id_p, cant, precio, v_iva, v_inc, total_linea))

                # Obtener o crear Bodega de Averías/Cuarentena virtual
                cursor.execute("SELECT id FROM bodegas WHERE nombre = 'BODEGA DE AVERIAS'")
                row_bod = cursor.fetchone()
                if row_bod:
                    id_bodega_devolucion = row_bod[0]
                else:
                    cursor.execute("""
                        INSERT INTO bodegas (nombre, ubicacion, es_virtual, activo)
                        VALUES ('BODEGA DE AVERIAS', 'SECCIÓN DE PRODUCTOS DEVUELTOS/DEFECTUOSOS', 1, 1)
                    """)
                    id_bodega_devolucion = cursor.lastrowid

                # Incrementar stock físico en la bodega de averías
                cursor.execute("""
                    INSERT INTO existencias (id_producto, id_bodega, cantidad)
                    VALUES (?, ?, ?)
                    ON CONFLICT(id_producto, id_bodega) DO UPDATE SET cantidad = cantidad + ?
                """, (id_p, id_bodega_devolucion, cant, cant))

                # Registrar movimiento en Kardex (ENTRADA) en la bodega de averías
                cursor.execute("""
                    INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
                    VALUES (?, ?, 'ENTRADA', ?, ?, ?, ?)
                """, (id_p, id_bodega_devolucion, cant, costo_u, f"DEV-{id_devolucion}", f"Devolución Venta ID {id_venta} - Ingreso a Averías"))

            # 5. Contabilizar asientos reversos de la devolución en un nuevo Comprobante Diario
            cursor.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM comprobantes WHERE tipo_comprobante = 'DIARIO'")
            numero_c = cursor.fetchone()[0]
            concepto = f"NOTA CREDITO DEVOLUCION VENTA #{id_venta} - NC-{id_devolucion}"
            fecha_c = datetime.date.today().strftime("%Y-%m-%d")
            
            cursor.execute("""
                INSERT INTO comprobantes (tipo_comprobante, numero, fecha, concepto, id_usuario)
                VALUES ('DIARIO', ?, ?, ?, ?)
            """, (numero_c, fecha_c, concepto, id_usuario))
            id_comprobante = cursor.lastrowid

            # Determinar la cuenta de crédito que se debe revertir (misma que origen del cobro)
            if medio_pago.upper() == 'EFECTIVO':
                cuenta_credito = '110505'  # Caja
            elif medio_pago.upper() == 'TARJETA':
                cuenta_credito = '111005'  # Bancos
            else:  # Crédito u otros
                cuenta_credito = '130505'  # Cuentas por Cobrar (Clientes)

            # Débito: Devoluciones en Ventas (417505)
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, '417505', ?, ?, 0.0, ?)
            """, (id_comprobante, str(id_cliente), total_bruto_dev, f"Devolución Venta ID {id_venta}"))

            if total_iva_dev > 0:
                cursor.execute("""
                    INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                    VALUES (?, '240805', ?, ?, 0.0, ?)
                """, (id_comprobante, str(id_cliente), total_iva_dev, f"Devolución IVA Venta ID {id_venta}"))

            if total_inc_dev > 0:
                cursor.execute("""
                    INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                    VALUES (?, '240820', ?, ?, 0.0, ?)
                """, (id_comprobante, str(id_cliente), total_inc_dev, f"Devolución Inc Consumido Venta ID {id_venta}"))

            # Crédito: Reversa del cobro original (por el valor neto devuelto)
            total_neto_dev = total_bruto_dev + total_iva_dev + total_inc_dev
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, ?, ?, 0.0, ?, ?)
            """, (id_comprobante, cuenta_credito, str(id_cliente), total_neto_dev, f"Reversión cobro venta ID {id_venta}"))

            conn.commit()
            return True, f"Devolución registrada con ID {id_devolucion}."
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()

    def transmitir_nota_credito_dian(self, id_devolucion: int):
        """Simula la transmisión de la Nota de Crédito a la DIAN.
        En una implementación real se generaría el XML UBL 2.1, cálculo del CUDE y envío al WS.
        Aquí simplemente marcamos la nota como transmitida.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # Generar datos simulados
            cude = f"CUDE-{id_devolucion:06d}"  # placeholder
            xml_doc = f"<NotaCredito id='{id_devolucion}' />"  # placeholder XML
            xml_resp = f"<ApplicationResponse id='resp-{id_devolucion}' />"
            fecha_tx = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            cursor.execute("""
                UPDATE devoluciones_ventas
                SET estado_dian = 'ENVIADA', cude = ?, xml_documento = ?, xml_respuesta = ?, fecha_transmision = ?
                WHERE id = ?
            """, (cude, xml_doc, xml_resp, fecha_tx, id_devolucion))
            conn.commit()
            return True, f"Nota de crédito {id_devolucion} transmitida a DIAN (simulado)."
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()
