"""
Agente de Herramientas con Aprobación Humana (Fase 2 - Ganador #2: 8/9 votos del mercado).
Implementa Function Calling seguro con borradores previos (Human-in-the-Loop) y registro
obligatorio en la tabla `auditoria` antes de impactar módulos oficiales de GemaERP.
"""

import json
import re
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from apps.compras.purchase_order_logic import PurchaseOrderLogic
from apps.inventarios.inventory_logic import InventoryLogic
from apps.ventas.quotes_logic import QuotesLogic


DRAFT_TTL_SECONDS = 3600  # 1 hora de vigencia para aprobar un borrador


class IAToolsAgent:
    """Gestiona borradores operativos propuestos por IA y su aprobación humana (HITL)."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.po_logic = PurchaseOrderLogic(db_manager)
        self.inv_logic = InventoryLogic(db_manager)
        self.quotes_logic = QuotesLogic(db_manager)
        self._pending_drafts: Dict[str, Dict[str, Any]] = {}

    def _cleanup_expired(self) -> None:
        now = time.time()
        expired = [
            did for did, d in self._pending_drafts.items()
            if (now - d.get("created_at", now)) > DRAFT_TTL_SECONDS
        ]
        for did in expired:
            self._pending_drafts.pop(did, None)

    def _resolve_product(self, query_text: str) -> Optional[Dict[str, Any]]:
        clean = (query_text or "").strip()
        if not clean:
            return None
        if clean.isdigit():
            row = self.db.fetch_one(
                "SELECT id, sku, nombre, ext_1, ext_2, costo_promedio, precio_venta, porcentaje_iva "
                "FROM productos WHERE id = ? AND activo = 1",
                (int(clean),),
            )
            if row:
                return row
        row = self.db.fetch_one(
            "SELECT id, sku, nombre, ext_1, ext_2, costo_promedio, precio_venta, porcentaje_iva "
            "FROM productos WHERE activo = 1 AND (UPPER(sku) = UPPER(?) OR UPPER(referencia) = UPPER(?)) LIMIT 1",
            (clean, clean),
        )
        if row:
            return row
        like = f"%{clean}%"
        return self.db.fetch_one(
            "SELECT id, sku, nombre, ext_1, ext_2, costo_promedio, precio_venta, porcentaje_iva "
            "FROM productos WHERE activo = 1 AND (UPPER(nombre) LIKE UPPER(?) OR UPPER(sku) LIKE UPPER(?)) "
            "ORDER BY id ASC LIMIT 1",
            (like, like),
        )

    def _resolve_supplier(self, query_text: Optional[str]) -> Optional[Dict[str, Any]]:
        clean = (query_text or "").strip()
        if clean:
            if clean.isdigit():
                row = self.db.fetch_one(
                    "SELECT id, nit, razon_social FROM proveedores WHERE id = ? AND activo = 1",
                    (int(clean),),
                )
                if row:
                    return row
            like = f"%{clean}%"
            row = self.db.fetch_one(
                "SELECT id, nit, razon_social FROM proveedores WHERE activo = 1 "
                "AND (nit = ? OR UPPER(razon_social) LIKE UPPER(?) OR UPPER(COALESCE(nombre_comercial,'')) LIKE UPPER(?)) "
                "LIMIT 1",
                (clean, like, like),
            )
            if row:
                return row
        return self.db.fetch_one(
            "SELECT id, nit, razon_social FROM proveedores WHERE activo = 1 ORDER BY id ASC LIMIT 1"
        )

    def _resolve_customer(self, query_text: Optional[str]) -> Optional[Dict[str, Any]]:
        clean = (query_text or "").strip()
        if clean:
            if clean.isdigit():
                row = self.db.fetch_one(
                    "SELECT id, nit, nombre FROM clientes WHERE id = ? AND activo = 1",
                    (int(clean),),
                )
                if row:
                    return row
            like = f"%{clean}%"
            row = self.db.fetch_one(
                "SELECT id, nit, nombre FROM clientes WHERE activo = 1 "
                "AND (nit = ? OR UPPER(nombre) LIKE UPPER(?)) LIMIT 1",
                (clean, like),
            )
            if row:
                return row
        return self.db.fetch_one(
            "SELECT id, nit, nombre FROM clientes WHERE activo = 1 ORDER BY id ASC LIMIT 1"
        )

    def _resolve_warehouse(self, query_text: Optional[str]) -> Optional[Dict[str, Any]]:
        clean = (query_text or "").strip()
        if not clean:
            return None
        if clean.isdigit():
            row = self.db.fetch_one(
                "SELECT id, nombre FROM bodegas WHERE id = ? AND activo = 1",
                (int(clean),),
            )
            if row:
                return row
        like = f"%{clean}%"
        return self.db.fetch_one(
            "SELECT id, nombre FROM bodegas WHERE activo = 1 AND UPPER(nombre) LIKE UPPER(?) ORDER BY id ASC LIMIT 1",
            (like,),
        )

    def prepare_draft(
        self, tool_name: str, args: Dict[str, Any], current_user: Dict[str, Any]
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """Valida argumentos contra la BD real y genera un borrador pendiente de aprobación."""
        self._cleanup_expired()
        user_id = int(current_user.get("id") or 1)
        user_role = (current_user.get("rol") or "OPERADOR").upper()

        if tool_name == "crear_borrador_orden_compra":
            return self._draft_purchase_order(args, user_id, user_role)
        if tool_name == "crear_borrador_traslado":
            return self._draft_transfer(args, user_id, user_role)
        if tool_name == "crear_borrador_cotizacion":
            return self._draft_quote(args, user_id, user_role)

        return False, f"Herramienta no soportada: {tool_name}", None

    def _draft_purchase_order(
        self, args: Dict[str, Any], user_id: int, user_role: str
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        if user_role != "ADMIN":
            return (
                False,
                f"Tu rol ({user_role}) no tiene permiso para crear Órdenes de Compra (requiere ADMIN).",
                None,
            )

        warnings: List[str] = []
        supplier_q = args.get("proveedor")
        supplier = self._resolve_supplier(supplier_q)
        if not supplier:
            return (
                False,
                "No hay proveedores activos registrados en GemaERP para generar la orden de compra.",
                None,
            )
        if not supplier_q:
            warnings.append(f"No indicaste proveedor; se preseleccionó '{supplier['razon_social']}'.")

        raw_items = args.get("items") or []
        resolved_items: List[Dict[str, Any]] = []

        # Modo inteligente: si pide reabastecer stock bajo y no pasó ítems específicos
        if not raw_items and args.get("desde_stock_bajo"):
            low_rows = self.db.fetch_all(
                "SELECT p.id, p.sku, p.nombre, p.ext_1, p.ext_2, p.costo_promedio, p.porcentaje_iva, "
                "p.punto_reorden, COALESCE(SUM(e.cantidad), 0) AS stock_actual "
                "FROM productos p "
                "LEFT JOIN existencias e ON e.id_producto = p.id "
                "WHERE p.activo = 1 "
                "GROUP BY p.id "
                "HAVING stock_actual <= MAX(p.punto_reorden, 0) "
                "ORDER BY stock_actual ASC LIMIT 10"
            )
            for row in low_rows:
                reorden = float(row.get("punto_reorden") or 0)
                stock_act = float(row.get("stock_actual") or 0)
                sugerida = max(5.0, (reorden * 2.0) - stock_act if reorden > 0 else 10.0)
                resolved_items.append(
                    {
                        "id_producto": row["id"],
                        "sku": row["sku"],
                        "nombre": row["nombre"],
                        "ext_1": row.get("ext_1") or "GENERAL",
                        "ext_2": row.get("ext_2") or "38",
                        "cantidad": round(sugerida, 2),
                        "precio_unitario": float(row.get("costo_promedio") or 0.0),
                        "porcentaje_iva": float(row.get("porcentaje_iva") or 0.0),
                    }
                )
        else:
            for item in raw_items:
                prod_q = str(item.get("producto") or item.get("sku") or item.get("id_producto") or "")
                prod = self._resolve_product(prod_q)
                if not prod:
                    return False, f"No encontré el producto '{prod_q}' en el catálogo activo.", None
                qty = float(item.get("cantidad") or 0)
                if qty <= 0:
                    return False, f"La cantidad para '{prod['nombre']}' debe ser mayor a 0.", None
                unit_cost = item.get("precio_unitario")
                if unit_cost is None:
                    unit_cost = float(prod.get("costo_promedio") or 0.0)
                resolved_items.append(
                    {
                        "id_producto": prod["id"],
                        "sku": prod["sku"],
                        "nombre": prod["nombre"],
                        "ext_1": prod.get("ext_1") or "GENERAL",
                        "ext_2": prod.get("ext_2") or "38",
                        "cantidad": qty,
                        "precio_unitario": float(unit_cost),
                        "porcentaje_iva": float(prod.get("porcentaje_iva") or 0.0),
                    }
                )

        if not resolved_items:
            return (
                False,
                "No encontré productos con stock bajo ni ítems válidos para armar el borrador de compra.",
                None,
            )

        total_est = sum(
            it["cantidad"] * it["precio_unitario"] * (1 + it["porcentaje_iva"] / 100.0)
            for it in resolved_items
        )
        observaciones = (args.get("observaciones") or "Generada con Copiloto IA (HITL)").strip()

        draft_id = str(uuid.uuid4())
        summary_lines = [
            f"Proveedor: {supplier['razon_social']} (NIT: {supplier['nit']})",
            f"Ítems ({len(resolved_items)}): "
            + ", ".join(f"{it['cantidad']}x {it['nombre']} ({it['sku']})" for it in resolved_items[:5]),
            f"Total estimado (con IVA): ${total_est:,.2f}",
            "Estado inicial al aprobar: POR APROBACION",
        ]
        draft = {
            "draft_id": draft_id,
            "tool_name": "crear_borrador_orden_compra",
            "title": "Borrador de Orden de Compra",
            "requires_role": "ADMIN",
            "user_id": user_id,
            "created_at": time.time(),
            "status": "PENDIENTE",
            "summary_lines": summary_lines,
            "warnings": warnings,
            "payload": {
                "id_proveedor": supplier["id"],
                "proveedor_nombre": supplier["razon_social"],
                "items": resolved_items,
                "observaciones": observaciones,
            },
        }
        self._pending_drafts[draft_id] = draft
        return True, "Preparé el borrador de Orden de Compra. Revísalo y haz clic en Aprobar para guardarlo.", draft

    def _draft_transfer(
        self, args: Dict[str, Any], user_id: int, user_role: str
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        prod_q = str(args.get("producto") or args.get("sku") or args.get("id_producto") or "")
        prod = self._resolve_product(prod_q)
        if not prod:
            return False, f"No encontré el producto '{prod_q}' para el traslado.", None

        qty = float(args.get("cantidad") or 0)
        if qty <= 0:
            return False, "La cantidad a trasladar debe ser mayor a 0.", None

        bodegas = self.db.fetch_all("SELECT id, nombre FROM bodegas WHERE activo = 1 ORDER BY id ASC")
        if len(bodegas) < 2:
            return (
                False,
                "Necesitas al menos 2 bodegas activas en GemaERP para hacer un traslado entre bodegas.",
                None,
            )

        origen = self._resolve_warehouse(args.get("bodega_origen")) or bodegas[0]
        destino = self._resolve_warehouse(args.get("bodega_destino")) or bodegas[1]
        if origen["id"] == destino["id"]:
            return False, "La bodega de origen y destino no pueden ser la misma.", None

        stock_row = self.db.fetch_one(
            "SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = ?",
            (prod["id"], origen["id"]),
        )
        stock_origen = float(stock_row["cantidad"]) if stock_row else 0.0
        warnings: List[str] = []
        if stock_origen < qty:
            return (
                False,
                f"Stock insuficiente en '{origen['nombre']}': disponible {stock_origen}, solicitado {qty}.",
                None,
            )

        observaciones = (args.get("observaciones") or "Traslado asistido por Copiloto IA").strip()
        draft_id = str(uuid.uuid4())
        summary_lines = [
            f"Producto: {prod['nombre']} (SKU: {prod['sku']})",
            f"Cantidad: {qty} (disponible en origen: {stock_origen})",
            f"Origen: {origen['nombre']} → Destino: {destino['nombre']}",
        ]
        draft = {
            "draft_id": draft_id,
            "tool_name": "crear_borrador_traslado",
            "title": "Borrador de Traslado entre Bodegas",
            "requires_role": user_role,
            "user_id": user_id,
            "created_at": time.time(),
            "status": "PENDIENTE",
            "summary_lines": summary_lines,
            "warnings": warnings,
            "payload": {
                "id_producto": prod["id"],
                "producto_nombre": prod["nombre"],
                "cantidad": qty,
                "id_bodega_origen": origen["id"],
                "id_bodega_destino": destino["id"],
                "observaciones": observaciones,
            },
        }
        self._pending_drafts[draft_id] = draft
        return True, "Preparé el borrador de traslado entre bodegas. Confirma para ejecutar el movimiento.", draft

    def _draft_quote(
        self, args: Dict[str, Any], user_id: int, user_role: str
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        customer = self._resolve_customer(args.get("cliente"))
        if not customer:
            return False, "No encontré ningún cliente activo en GemaERP.", None

        warnings: List[str] = []
        if not args.get("cliente"):
            warnings.append(f"No especificaste cliente; se usará '{customer['nombre']}'.")

        raw_items = args.get("items") or []
        if not raw_items:
            # Si no indicó producto, tomar el primer producto activo con precio > 0 como ejemplo rápido o pedirlo
            return False, "Indica qué producto y cantidad quieres incluir en la cotización.", None

        resolved_items: List[Dict[str, Any]] = []
        for item in raw_items:
            prod_q = str(item.get("producto") or item.get("sku") or item.get("id_producto") or "")
            prod = self._resolve_product(prod_q)
            if not prod:
                return False, f"No encontré el producto '{prod_q}' en el catálogo.", None
            qty = float(item.get("cantidad") or 1)
            if qty <= 0:
                return False, f"La cantidad para '{prod['nombre']}' debe ser mayor a 0.", None
            price = item.get("precio_unitario")
            if price is None:
                price = float(prod.get("precio_venta") or 0.0)
            resolved_items.append(
                {
                    "id_producto": prod["id"],
                    "sku": prod["sku"],
                    "nombre": prod["nombre"],
                    "ext_1": prod.get("ext_1") or "",
                    "ext_2": prod.get("ext_2") or "",
                    "cantidad": qty,
                    "precio_unitario": float(price),
                    "porcentaje_iva": float(prod.get("porcentaje_iva") or 0.0),
                }
            )

        total_est = sum(
            it["cantidad"] * it["precio_unitario"] * (1 + it["porcentaje_iva"] / 100.0)
            for it in resolved_items
        )
        observaciones = (args.get("observaciones") or "Cotización generada con Copiloto IA").strip()

        draft_id = str(uuid.uuid4())
        summary_lines = [
            f"Cliente: {customer['nombre']} (Doc: {customer['nit']})",
            f"Ítems ({len(resolved_items)}): "
            + ", ".join(f"{it['cantidad']}x {it['nombre']} (${it['precio_unitario']:,.0f})" for it in resolved_items[:5]),
            f"Total estimado (con IVA): ${total_est:,.2f}",
        ]
        draft = {
            "draft_id": draft_id,
            "tool_name": "crear_borrador_cotizacion",
            "title": "Borrador de Cotización de Venta",
            "requires_role": user_role,
            "user_id": user_id,
            "created_at": time.time(),
            "status": "PENDIENTE",
            "summary_lines": summary_lines,
            "warnings": warnings,
            "payload": {
                "id_cliente": customer["id"],
                "cliente_nombre": customer["nombre"],
                "items": resolved_items,
                "observaciones": observaciones,
            },
        }
        self._pending_drafts[draft_id] = draft
        return True, "Preparé el borrador de cotización. Revísalo y haz clic en Aprobar para registrarla.", draft

    def _log_hitl_audit(self, user_id: int, tool_name: str, summary: str) -> None:
        self.db.execute_query(
            "INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos) "
            "VALUES (?, ?, ?, ?, ?)",
            ("ia_acciones", 0, "APROBACION_IA", user_id, f"{tool_name}: {summary}"),
        )

    def approve_draft(self, draft_id: str, current_user: Dict[str, Any]) -> Dict[str, Any]:
        """Ejecuta un borrador pendiente tras la confirmación humana explícita."""
        self._cleanup_expired()
        draft = self._pending_drafts.get(draft_id)
        if not draft:
            return {"success": False, "allowed": True, "message": "El borrador expiró o no existe."}
        if draft["status"] != "PENDIENTE":
            return {"success": False, "allowed": True, "message": f"Este borrador ya fue procesado ({draft['status']})."}

        user_id = int(current_user.get("id") or 1)
        user_role = (current_user.get("rol") or "OPERADOR").upper()
        if draft["user_id"] != user_id and user_role != "ADMIN":
            return {"success": False, "allowed": False, "message": "Solo quien creó el borrador o un ADMIN puede aprobarlo."}

        tool = draft["tool_name"]
        payload = draft["payload"]

        if tool == "crear_borrador_orden_compra":
            if user_role != "ADMIN":
                return {"success": False, "allowed": False, "message": "Requiere rol ADMIN para aprobar Órdenes de Compra."}
            items_tuples = [
                (
                    it["id_producto"],
                    it["cantidad"],
                    it["precio_unitario"],
                    it["ext_1"],
                    it["ext_2"],
                    it["porcentaje_iva"],
                    0.0,
                )
                for it in payload["items"]
            ]
            ok, msg = self.po_logic.crear_orden_compra(
                id_proveedor=payload["id_proveedor"],
                items=items_tuples,
                observaciones=payload["observaciones"],
                id_usuario=user_id,
            )
            if not ok:
                return {"success": False, "allowed": True, "message": f"Error creando orden de compra: {msg}"}
            draft["status"] = "APROBADA"
            self._log_hitl_audit(user_id, tool, msg)
            return {"success": True, "allowed": True, "status": "APROBADA", "message": f"¡Aprobado! {msg}"}

        if tool == "crear_borrador_traslado":
            ok, msg = self.inv_logic.realizar_traslado(
                id_producto=payload["id_producto"],
                cantidad=payload["cantidad"],
                id_bodega_origen=payload["id_bodega_origen"],
                id_bodega_destino=payload["id_bodega_destino"],
                id_usuario=user_id,
                observaciones=payload["observaciones"],
            )
            if not ok:
                return {"success": False, "allowed": True, "message": f"Error en traslado: {msg}"}
            draft["status"] = "APROBADA"
            self._log_hitl_audit(user_id, tool, f"{payload['producto_nombre']} x{payload['cantidad']}")
            return {"success": True, "allowed": True, "status": "APROBADA", "message": f"¡Aprobado! {msg}"}

        if tool == "crear_borrador_cotizacion":
            items_tuples = [
                (it["id_producto"], it["cantidad"], it["precio_unitario"], it["ext_1"], it["ext_2"])
                for it in payload["items"]
            ]
            ok, msg, doc_id = self.quotes_logic.crear_documento(
                tipo="COTIZACION",
                id_cliente=payload["id_cliente"],
                id_usuario=user_id,
                items=items_tuples,
                observaciones=payload["observaciones"],
            )
            if not ok:
                return {"success": False, "allowed": True, "message": f"Error creando cotización: {msg}"}
            draft["status"] = "APROBADA"
            self._log_hitl_audit(user_id, tool, f"COT-{doc_id} ({payload['cliente_nombre']})")
            return {"success": True, "allowed": True, "status": "APROBADA", "message": f"¡Aprobado! {msg}", "id_documento": doc_id}

        return {"success": False, "allowed": True, "message": "Acción desconocida."}

    def reject_draft(self, draft_id: str, current_user: Dict[str, Any]) -> Dict[str, Any]:
        draft = self._pending_drafts.get(draft_id)
        if not draft:
            return {"success": False, "message": "El borrador expiró o no existe."}
        user_id = int(current_user.get("id") or 1)
        user_role = (current_user.get("rol") or "OPERADOR").upper()
        if draft["user_id"] != user_id and user_role != "ADMIN":
            return {"success": False, "message": "No tienes permiso para descartar este borrador."}
        draft["status"] = "DESCARTADA"
        return {"success": True, "status": "DESCARTADA", "message": "Borrador descartado. No se modificó la base de datos."}


def parse_offline_action_intent(question: str) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Detecta intenciones operativas comunes en español sin requerir API Key externa."""
    q = (question or "").strip()
    lower = q.lower()

    # 1. Borrador de orden de compra para stock bajo
    if any(k in lower for k in ("orden de compra", "reabastecer", "borrador de compra", "comprar stock")):
        if "stock bajo" in lower or "agotado" in lower or "reorden" in lower or "faltante" in lower:
            prov_match = re.search(r"proveedor\s+([A-Za-z0-9_\-\s]+)$", q, re.IGNORECASE)
            return "crear_borrador_orden_compra", {
                "desde_stock_bajo": True,
                "proveedor": prov_match.group(1).strip() if prov_match else None,
            }
        # Ej: "preparar orden de compra de 10 unidades de SKU-1 al proveedor Nike"
        m = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:unidades|pares|uds)?\s*(?:de\s+)?([A-Za-z0-9_\-\s]+?)(?:\s+(?:al|a|con)\s+proveedor\s+(.+))?$",
            q,
            re.IGNORECASE,
        )
        if m:
            return "crear_borrador_orden_compra", {
                "proveedor": m.group(3).strip() if m.group(3) else None,
                "items": [{"cantidad": float(m.group(1)), "producto": m.group(2).strip()}],
            }

    # 2. Borrador de traslado entre bodegas
    if "traslad" in lower or "mover stock" in lower or "pasar stock" in lower:
        m = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:unidades|pares|uds)?\s*(?:de\s+)?([A-Za-z0-9_\-\s]+?)\s+de\s+([A-Za-z0-9_\-\s]+?)\s+(?:a|hacia|para)\s+([A-Za-z0-9_\-\s]+)$",
            q,
            re.IGNORECASE,
        )
        if m:
            return "crear_borrador_traslado", {
                "cantidad": float(m.group(1)),
                "producto": m.group(2).strip(),
                "bodega_origen": m.group(3).strip(),
                "bodega_destino": m.group(4).strip(),
            }

    # 3. Borrador de cotización
    if "cotiz" in lower:
        m = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:unidades|pares|uds)?\s*(?:de\s+)?([A-Za-z0-9_\-\s]+?)(?:\s+(?:para|a|cliente)\s+(.+))?$",
            q,
            re.IGNORECASE,
        )
        if m:
            return "crear_borrador_cotizacion", {
                "cliente": m.group(3).strip() if m.group(3) else None,
                "items": [{"cantidad": float(m.group(1)), "producto": m.group(2).strip()}],
            }

    return None
