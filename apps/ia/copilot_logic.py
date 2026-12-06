"""
Copiloto Analítico Conversacional (Fase 1 - Ganador #1 del Benchmark ERP).
Implementa Text-to-SQL seguro de solo lectura con aislamiento por roles (RBAC),
modo Gemini (REST API) y modo local determinístico sin costo ni dependencias externas.
"""

import json
import os
import re
import sqlite3
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import httpx

from apps.ia.tools_agent import IAToolsAgent, parse_offline_action_intent


DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"

# Tablas bloqueadas para cualquier consulta de IA (credenciales / metadatos internos)
ALWAYS_RESTRICTED_TABLES = {
    "usuarios",
    "sqlite_master",
    "sqlite_schema",
    "sqlite_temp_master",
    "sqlite_temp_schema",
}

# Tablas sensibles restringidas únicamente a roles ADMIN o AUDITOR
ADMIN_ONLY_TABLES = {
    "empleados",
    "nominas",
    "nominas_detalle",
    "auditoria",
    "configuracion",
    "comprobantes",
    "comprobantes_detalle",
    "proveedores_pagos",
}

FORBIDDEN_SQL_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "CREATE",
    "REPLACE",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "VACUUM",
    "TRIGGER",
    "EXEC",
    "EXECUTE",
    "TRUNCATE",
    "GRANT",
    "REVOKE",
    "LOAD_EXTENSION",
}

DEFAULT_SUGGESTIONS = [
    "Resumen general del negocio",
    "¿Cuánto hemos vendido hoy y este mes?",
    "Productos con stock bajo o agotado",
    "Top 10 productos más vendidos",
    "Clientes con deuda en cartera",
    "Estado de los últimos turnos de caja",
]


def _normalize_text(text: str) -> str:
    """Quita tildes y pasa a minúsculas para comparar intenciones de forma tolerante."""
    decomposed = unicodedata.normalize("NFD", text or "")
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return without_accents.lower().strip()


def _strip_sql_comments_and_literals(sql: str) -> str:
    """Remueve literales entre comillas simples y comentarios SQL para inspección segura."""
    no_block_comments = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    no_line_comments = re.sub(r"--[^\n]*", " ", no_block_comments)
    # Reemplaza literales '...' (incluyendo '' escapadas) por una cadena vacía segura
    no_literals = re.sub(r"'(?:''|[^'])*'", "''", no_line_comments)
    return no_literals


def validate_readonly_sql(sql: str, user_role: str = "OPERADOR") -> Tuple[bool, str, str]:
    """
    Valida estrictamente que una consulta SQL sea únicamente de lectura (SELECT/WITH),
    sin múltiples sentencias ni acceso a tablas no autorizadas para el rol.

    Retorna: (es_valida, sql_limpio_o_vacio, motivo_error)
    """
    if not sql or not sql.strip():
        return False, "", "La consulta SQL está vacía."

    cleaned = sql.strip()
    # Remover bloque markdown ```sql ... ``` si el modelo lo incluyó
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    # Remover punto y coma final permitido
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()

    sanitized_for_scan = _strip_sql_comments_and_literals(cleaned)

    if ";" in sanitized_for_scan:
        return False, "", "Por seguridad solo se permite una consulta a la vez."

    upper_scan = sanitized_for_scan.strip().upper()
    if not (upper_scan.startswith("SELECT") or upper_scan.startswith("WITH")):
        return False, "", "Por seguridad solo se permiten consultas de lectura (SELECT)."

    tokens = set(re.findall(r"\b[A-Z_]+\b", upper_scan))
    blocked_found = tokens.intersection(FORBIDDEN_SQL_KEYWORDS)
    if blocked_found:
        verbs = ", ".join(sorted(blocked_found))
        return False, "", f"Operación no permitida en modo consulta: {verbs}."

    # Verificar tablas referenciadas (en minúsculas)
    lower_tokens = set(re.findall(r"\b[a-z_][a-z0-9_]*\b", sanitized_for_scan.lower()))
    if lower_tokens.intersection(ALWAYS_RESTRICTED_TABLES):
        return False, "", "Acceso bloqueado: la tabla de usuarios/credenciales es privada."

    role_upper = (user_role or "OPERADOR").upper()
    restricted_for_role = lower_tokens.intersection(ADMIN_ONLY_TABLES)
    if restricted_for_role and role_upper not in ("ADMIN", "AUDITOR"):
        tables_str = ", ".join(sorted(restricted_for_role))
        return (
            False,
            "",
            f"Tu rol ({role_upper}) no tiene permiso para consultar información sensible ({tables_str}).",
        )

    # Garantizar un LIMIT máximo de 100 filas si no viene especificado
    if not re.search(r"\bLIMIT\s+\d+\b", upper_scan):
        cleaned = f"{cleaned}\nLIMIT 100"

    return True, cleaned, ""


class ERPCopilot:
    """Copiloto Analítico para GemaERP con soporte Gemini y motor local de respaldo."""

    def __init__(self, db_manager, config_path: Optional[str] = None):
        self.db = db_manager
        base_dir = os.path.dirname(os.path.abspath(self.db.db_path)) if self.db.db_path else "database"
        self.config_path = config_path or os.path.join(base_dir, "ia_config.json")
        self.tools_agent = IAToolsAgent(db_manager)

    def _load_local_config(self) -> Dict[str, Any]:
        if not os.path.exists(self.config_path):
            return {}
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def get_api_key(self) -> str:
        env_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
        if env_key:
            return env_key
        cfg = self._load_local_config()
        return (cfg.get("gemini_api_key") or "").strip()

    def get_model(self) -> str:
        cfg = self._load_local_config()
        return (cfg.get("model") or os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()

    def save_config(self, gemini_api_key: str, model: Optional[str] = None) -> Dict[str, Any]:
        clean_key = (gemini_api_key or "").strip()
        clean_model = (model or self.get_model() or DEFAULT_GEMINI_MODEL).strip()
        os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
        payload = {"gemini_api_key": clean_key, "model": clean_model}
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        return self.get_status()

    def get_status(self) -> Dict[str, Any]:
        key = self.get_api_key()
        masked = ""
        if key:
            masked = f"{key[:4]}...{key[-4:]}" if len(key) > 8 else "****"
        return {
            "gemini_configured": bool(key),
            "masked_key": masked,
            "model": self.get_model(),
            "mode": "gemini" if key else "local",
        }

    def execute_readonly_query(self, sql: str, user_role: str = "OPERADOR") -> Dict[str, Any]:
        """Valida y ejecuta una consulta SQL en modo estrictamente solo lectura."""
        valid, safe_sql, err = validate_readonly_sql(sql, user_role=user_role)
        if not valid:
            return {"ok": False, "allowed": False, "error": err, "columns": [], "rows": [], "sql": sql}

        if self.db.is_postgres:
            rows = self.db.fetch_all(safe_sql)
            columns = list(rows[0].keys()) if rows else []
            return {"ok": True, "allowed": True, "columns": columns, "rows": rows[:100], "sql": safe_sql}

        abs_path = os.path.abspath(self.db.db_path)
        conn = None
        try:
            conn = sqlite3.connect(f"file:{abs_path}?mode=ro", uri=True, timeout=10.0)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(safe_sql)
            raw_rows = cursor.fetchmany(100)
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            rows = []
            for r in raw_rows:
                row_dict = {}
                for col in columns:
                    val = r[col]
                    if isinstance(val, (bytes, bytearray)):
                        val = "<binario>"
                    row_dict[col] = val
                rows.append(row_dict)
            return {"ok": True, "allowed": True, "columns": columns, "rows": rows, "sql": safe_sql}
        except Exception as exc:
            return {"ok": False, "allowed": True, "error": str(exc), "columns": [], "rows": [], "sql": safe_sql}
        finally:
            if conn is not None:
                conn.close()

    def _schema_context(self, user_role: str) -> str:
        base_schema = """
Tablas principales de GemaERP (SQLite):
- categorias(id, nombre, descripcion)
- productos(id, sku, referencia, nombre, descripcion, ext_1 /*color*/, ext_2 /*talla*/, linea, sub_linea, id_categoria, porcentaje_iva, costo_promedio, precio_venta, punto_reorden, tipo_item, activo)
- bodegas(id, nombre, ubicacion, id_sucursal, es_virtual, activo)
- existencias(id_producto, id_bodega, cantidad)
- kardex(id, fecha, id_producto, id_bodega, tipo_movimiento /*ENTRADA,SALIDA,AJUSTE,TRASLADO*/, cantidad, costo_unitario, documento_referencia, observaciones)
- proveedores(id, nit, razon_social, nombre_comercial, telefono, email, ciudad, lead_time_dias, condicion_pago, activo)
- ordenes_compra(id, id_proveedor, fecha_orden, fecha_entrega, estado /*ELABORACION,POR APROBACION,APROBADA,ANULADA,RECIBIDA*/, total_bruto, total_iva, total_neto, condicion_pago)
- ordenes_compra_detalle(id, id_orden, id_producto, ext_1, ext_2, cantidad, precio_unitario, total_linea, cantidad_recibida)
- entradas_almacen(id, id_orden_compra, fecha_entrada, numero_factura_prov, total_neto, saldo_pendiente)
- clientes(id, tipo_documento, nit, nombre, telefono, email, ciudad, activo, puntos)
- clientes_creditos(id_cliente, limite_credito, saldo_deuda)
- clientes_abonos(id, id_cliente, monto, fecha_abono, observaciones)
- ventas(id, id_cliente, id_usuario_vende, fecha_venta, total_bruto, total_iva, total_neto, medio_pago /*EFECTIVO,TRANSFERENCIA,TARJETA,CREDITO*/, estado /*FINALIZADA,ANULADA*/, es_credito, estado_dian, saldo_pendiente, id_sucursal)
- ventas_detalle(id, id_venta, id_producto, id_bodega, ext_1, ext_2, cantidad, precio_venta_unitario, total_linea)
- devoluciones_ventas(id, id_venta_original, fecha, motivo, total_devuelto)
- cajas_turnos(id, id_usuario, fecha_apertura, fecha_cierre, monto_apertura, monto_cierre_declarado, monto_cierre_calculado, estado /*ABIERTA,CERRADA*/)
- cajas_movimientos(id, id_caja_turno, tipo_movimiento, monto, concepto, fecha)
- formulas(id, id_producto_terminado, nombre, activo)
- ordenes_produccion(id, id_producto, cantidad_a_producir, costo_total, estado)
- pedidos_mesas(id, mesa, estado, total, fecha_creacion)
""".strip()

        if (user_role or "").upper() in ("ADMIN", "AUDITOR"):
            base_schema += """
- empleados(id, documento, nombre, cargo, salario_base, activo)
- nominas(id, periodo, fecha_inicio, fecha_fin, total_neto, estado)
- auditoria(id, tabla_afectada, id_registro, accion, id_usuario, fecha)
- cuentas_puc(codigo, nombre, tipo_cuenta, naturaleza)
"""
        return base_schema

    def _call_gemini(self, prompt: str, json_mode: bool = False) -> str:
        api_key = self.get_api_key()
        model = self.get_model()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        generation_config: Dict[str, Any] = {"temperature": 0.1}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }
        with httpx.Client(timeout=25.0) as client:
            resp = client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()

        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini no devolvió candidatos de respuesta.")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(part.get("text", "") for part in parts).strip()
        if not text:
            raise ValueError("Gemini devolvió una respuesta vacía.")
        return text

    def _sanitize_draft_for_client(self, draft: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not draft:
            return None
        return {
            "draft_id": draft["draft_id"],
            "tool_name": draft["tool_name"],
            "title": draft["title"],
            "requires_role": draft["requires_role"],
            "status": draft["status"],
            "summary_lines": draft["summary_lines"],
            "warnings": draft["warnings"],
        }

    def approve_action(self, draft_id: str, current_user: Dict[str, Any]) -> Dict[str, Any]:
        return self.tools_agent.approve_draft(draft_id, current_user)

    def reject_action(self, draft_id: str, current_user: Dict[str, Any]) -> Dict[str, Any]:
        return self.tools_agent.reject_draft(draft_id, current_user)

    def _ask_with_gemini(
        self, question: str, user_role: str, current_user: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        schema = self._schema_context(user_role)
        sql_prompt = (
            "Eres el Copiloto Analítico y Operativo de GemaERP (SQLite).\n"
            "Decide si el usuario quiere CONSULTAR datos o PREPARAR un borrador operativo:\n"
            "A) Si es CONSULTA de lectura: genera UNA sola consulta SQLite SELECT/WITH.\n"
            "   - Nunca uses INSERT, UPDATE, DELETE, DROP, ALTER, PRAGMA.\n"
            "   - Nunca consultes la tabla 'usuarios'. Usa alias claros en español.\n"
            "   - Para fechas de hoy usa DATE('now', 'localtime').\n"
            '   - Responde JSON: {"tipo": "sql", "sql": "...", "explicacion": "..."}\n'
            "B) Si pide CREAR/PREPARAR un borrador operativo (orden de compra, traslado o cotización):\n"
            "   - Herramientas permitidas:\n"
            '     1. crear_borrador_orden_compra: {"proveedor": "nombre o null", "desde_stock_bajo": true/false, "items": [{"producto": "sku o nombre", "cantidad": 10}], "observaciones": "..."}\n'
            '     2. crear_borrador_traslado: {"producto": "sku o nombre", "cantidad": 5, "bodega_origen": "...", "bodega_destino": "...", "observaciones": "..."}\n'
            '     3. crear_borrador_cotizacion: {"cliente": "nombre o null", "items": [{"producto": "sku o nombre", "cantidad": 2}], "observaciones": "..."}\n'
            '   - Responde JSON: {"tipo": "tool_call", "tool_name": "...", "args": {...}}\n\n'
            f"{schema}\n\nPregunta del usuario: {question}"
        )

        raw = self._call_gemini(sql_prompt, json_mode=True)
        parsed = json.loads(raw)

        if parsed.get("tipo") == "tool_call" and parsed.get("tool_name"):
            user_ctx = current_user or {"id": 1, "rol": user_role}
            ok, msg, draft = self.tools_agent.prepare_draft(
                parsed["tool_name"], parsed.get("args") or {}, user_ctx
            )
            return {
                "success": ok,
                "allowed": "no tiene permiso" not in msg.lower(),
                "mode": "gemini",
                "answer": msg,
                "sql": "",
                "columns": [],
                "rows": [],
                "action_draft": self._sanitize_draft_for_client(draft),
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        sql_candidate = (parsed.get("sql") or "").strip()

        exec_res = self.execute_readonly_query(sql_candidate, user_role=user_role)
        if not exec_res["allowed"]:
            return {
                "success": True,
                "allowed": False,
                "mode": "gemini",
                "answer": exec_res["error"],
                "sql": "",
                "columns": [],
                "rows": [],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        # Reintento único automático si SQLite reportó error de sintaxis/columna
        if not exec_res["ok"]:
            retry_prompt = (
                f"{sql_prompt}\n\n"
                f"La consulta anterior falló con este error de SQLite: {exec_res['error']}\n"
                f"Consulta fallida: {sql_candidate}\n"
                "Corrige la consulta SQL y responde solo el JSON."
            )
            raw_retry = self._call_gemini(retry_prompt, json_mode=True)
            parsed_retry = json.loads(raw_retry)
            sql_candidate = (parsed_retry.get("sql") or "").strip()
            exec_res = self.execute_readonly_query(sql_candidate, user_role=user_role)

        if not exec_res["ok"]:
            return {
                "success": False,
                "allowed": exec_res["allowed"],
                "mode": "gemini",
                "answer": f"No pude ejecutar la consulta generada: {exec_res['error']}",
                "sql": exec_res["sql"],
                "columns": [],
                "rows": [],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        rows_preview = exec_res["rows"][:25]
        summary_prompt = (
            "Eres un asistente empresarial claro y directo para dueños de negocio (no programadores).\n"
            f"Pregunta original: {question}\n"
            f"Resultados obtenidos ({len(exec_res['rows'])} filas): {json.dumps(rows_preview, ensure_ascii=False)}\n"
            "Resume la respuesta en español sencillo en máximo 4 líneas, resaltando cifras clave en formato moneda cuando aplique. "
            "Si hay 0 filas, indícalo claramente sin inventar datos."
        )
        try:
            answer_text = self._call_gemini(summary_prompt, json_mode=False)
        except Exception:
            answer_text = self._format_rows_summary(exec_res["rows"])

        return {
            "success": True,
            "allowed": True,
            "mode": "gemini",
            "answer": answer_text,
            "sql": exec_res["sql"],
            "columns": exec_res["columns"],
            "rows": exec_res["rows"],
            "suggestions": DEFAULT_SUGGESTIONS,
        }

    def _format_rows_summary(self, rows: List[Dict[str, Any]]) -> str:
        if not rows:
            return "No encontré registros que coincidan con tu consulta."
        if len(rows) == 1 and len(rows[0]) <= 5:
            parts = [f"{k}: {v}" for k, v in rows[0].items()]
            return "Resultado encontrado: " + " | ".join(parts)
        return f"Encontré {len(rows)} registro(s). Revisa el detalle en la tabla de abajo."

    def _ask_offline(
        self, question: str, user_role: str, current_user: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        intent = parse_offline_action_intent(question)
        if intent:
            tool_name, args = intent
            user_ctx = current_user or {"id": 1, "rol": user_role}
            ok, msg, draft = self.tools_agent.prepare_draft(tool_name, args, user_ctx)
            return {
                "success": ok,
                "allowed": "no tiene permiso" not in msg.lower(),
                "mode": "local",
                "answer": msg,
                "sql": "",
                "columns": [],
                "rows": [],
                "action_draft": self._sanitize_draft_for_client(draft),
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        norm = _normalize_text(question)
        role_upper = (user_role or "OPERADOR").upper()

        # Protección RBAC también en modo local
        if any(w in norm for w in ("clave", "contrasena", "password", "usuarios", "usuario")):
            return {
                "success": True,
                "allowed": False,
                "mode": "local",
                "answer": "Acceso bloqueado: la tabla de usuarios y credenciales es privada por seguridad.",
                "sql": "",
                "columns": [],
                "rows": [],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        if any(w in norm for w in ("nomina", "salario", "sueldo", "empleado", "auditoria")):
            if role_upper not in ("ADMIN", "AUDITOR"):
                return {
                    "success": True,
                    "allowed": False,
                    "mode": "local",
                    "answer": f"Tu rol ({role_upper}) no tiene permiso para consultar información de nómina o auditoría.",
                    "sql": "",
                    "columns": [],
                    "rows": [],
                    "suggestions": DEFAULT_SUGGESTIONS,
                }
            sql = (
                "SELECT id, nombre, cargo, ROUND(salario_base, 2) AS salario_base, activo "
                "FROM empleados ORDER BY id DESC LIMIT 20"
            )
            res = self.execute_readonly_query(sql, user_role=user_role)
            return {
                "success": res["ok"],
                "allowed": True,
                "mode": "local",
                "answer": f"Listado de empleados registrados ({len(res['rows'])} resultado(s)).",
                "sql": res["sql"],
                "columns": res["columns"],
                "rows": res["rows"],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        if any(w in norm for w in ("stock bajo", "agotado", "agotados", "reorden", "sin stock", "faltante")):
            sql = (
                "SELECT p.sku, p.nombre, COALESCE(p.ext_1, '') AS color, COALESCE(p.ext_2, '') AS talla, "
                "COALESCE(b.nombre, 'Principal') AS bodega, COALESCE(e.cantidad, 0) AS stock_actual, "
                "p.punto_reorden "
                "FROM productos p "
                "LEFT JOIN existencias e ON e.id_producto = p.id "
                "LEFT JOIN bodegas b ON b.id = e.id_bodega "
                "WHERE p.activo = 1 AND COALESCE(e.cantidad, 0) <= MAX(p.punto_reorden, 0) "
                "ORDER BY stock_actual ASC, p.nombre ASC LIMIT 25"
            )
            res = self.execute_readonly_query(sql, user_role=user_role)
            return {
                "success": res["ok"],
                "allowed": True,
                "mode": "local",
                "answer": f"Encontré {len(res['rows'])} producto(s) con stock agotado o en punto de reorden.",
                "sql": res["sql"],
                "columns": res["columns"],
                "rows": res["rows"],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        if any(w in norm for w in ("top", "mas vendido", "mas vendidos", "ranking", "estrella")):
            sql = (
                "SELECT p.sku, p.nombre, COALESCE(p.ext_2, '') AS talla, "
                "ROUND(SUM(vd.cantidad), 2) AS unidades_vendidas, "
                "ROUND(SUM(vd.total_linea), 2) AS total_vendido "
                "FROM ventas_detalle vd "
                "JOIN ventas v ON v.id = vd.id_venta "
                "JOIN productos p ON p.id = vd.id_producto "
                "WHERE v.estado != 'ANULADA' "
                "GROUP BY p.id, p.sku, p.nombre, p.ext_2 "
                "ORDER BY unidades_vendidas DESC LIMIT 10"
            )
            res = self.execute_readonly_query(sql, user_role=user_role)
            return {
                "success": res["ok"],
                "allowed": True,
                "mode": "local",
                "answer": (
                    f"Top {len(res['rows'])} productos más vendidos en ventas finalizadas."
                    if res["rows"]
                    else "Aún no hay ventas registradas para calcular el ranking de productos."
                ),
                "sql": res["sql"],
                "columns": res["columns"],
                "rows": res["rows"],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        if any(w in norm for w in ("cartera", "deuda", "deben", "fiado", "credito", "abono")):
            sql = (
                "SELECT c.nit, c.nombre, c.telefono, "
                "ROUND(cc.limite_credito, 2) AS limite_credito, "
                "ROUND(cc.saldo_deuda, 2) AS saldo_deuda "
                "FROM clientes_creditos cc "
                "JOIN clientes c ON c.id = cc.id_cliente "
                "WHERE cc.saldo_deuda > 0 "
                "ORDER BY cc.saldo_deuda DESC LIMIT 25"
            )
            res = self.execute_readonly_query(sql, user_role=user_role)
            total_deuda = sum(float(r.get("saldo_deuda") or 0) for r in res["rows"])
            return {
                "success": res["ok"],
                "allowed": True,
                "mode": "local",
                "answer": f"Hay {len(res['rows'])} cliente(s) con saldo pendiente por un total de ${total_deuda:,.2f}.",
                "sql": res["sql"],
                "columns": res["columns"],
                "rows": res["rows"],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        if any(w in norm for w in ("caja", "turno", "arqueo", "efectivo")):
            sql = (
                "SELECT id AS turno_id, estado, fecha_apertura, fecha_cierre, "
                "ROUND(monto_apertura, 2) AS apertura, "
                "ROUND(monto_cierre_calculado, 2) AS cierre_calculado, "
                "ROUND(monto_cierre_declarado, 2) AS cierre_declarado "
                "FROM cajas_turnos ORDER BY id DESC LIMIT 10"
            )
            res = self.execute_readonly_query(sql, user_role=user_role)
            return {
                "success": res["ok"],
                "allowed": True,
                "mode": "local",
                "answer": f"Mostrando los últimos {len(res['rows'])} turno(s) de caja.",
                "sql": res["sql"],
                "columns": res["columns"],
                "rows": res["rows"],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        if any(w in norm for w in ("compra", "ordenes", "orden", "proveedor", "proveedores")):
            sql = (
                "SELECT oc.id AS orden_id, pr.razon_social AS proveedor, oc.estado, "
                "oc.fecha_orden, ROUND(oc.total_neto, 2) AS total_neto "
                "FROM ordenes_compra oc "
                "JOIN proveedores pr ON pr.id = oc.id_proveedor "
                "ORDER BY oc.id DESC LIMIT 20"
            )
            res = self.execute_readonly_query(sql, user_role=user_role)
            return {
                "success": res["ok"],
                "allowed": True,
                "mode": "local",
                "answer": f"Encontré {len(res['rows'])} orden(es) de compra registradas.",
                "sql": res["sql"],
                "columns": res["columns"],
                "rows": res["rows"],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        if any(w in norm for w in ("venta", "ventas", "vendido", "vendimos", "factur", "hoy", "mes")):
            sql = (
                "SELECT medio_pago, COUNT(*) AS cantidad_ventas, "
                "ROUND(SUM(total_neto), 2) AS total_vendido "
                "FROM ventas "
                "WHERE estado != 'ANULADA' "
                "GROUP BY medio_pago ORDER BY total_vendido DESC"
            )
            res = self.execute_readonly_query(sql, user_role=user_role)
            total = sum(float(r.get("total_vendido") or 0) for r in res["rows"])
            return {
                "success": res["ok"],
                "allowed": True,
                "mode": "local",
                "answer": f"Resumen de ventas acumuladas por medio de pago: ${total:,.2f} en total.",
                "sql": res["sql"],
                "columns": res["columns"],
                "rows": res["rows"],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        if any(w in norm for w in ("inventario", "existencia", "bodega", "stock", "producto")):
            sql = (
                "SELECT b.nombre AS bodega, COUNT(DISTINCT e.id_producto) AS referencias, "
                "ROUND(COALESCE(SUM(e.cantidad), 0), 2) AS unidades_totales, "
                "ROUND(COALESCE(SUM(e.cantidad * p.costo_promedio), 0), 2) AS valor_costo "
                "FROM bodegas b "
                "LEFT JOIN existencias e ON e.id_bodega = b.id "
                "LEFT JOIN productos p ON p.id = e.id_producto "
                "GROUP BY b.id, b.nombre ORDER BY unidades_totales DESC"
            )
            res = self.execute_readonly_query(sql, user_role=user_role)
            return {
                "success": res["ok"],
                "allowed": True,
                "mode": "local",
                "answer": f"Resumen de existencias distribuido en {len(res['rows'])} bodega(s).",
                "sql": res["sql"],
                "columns": res["columns"],
                "rows": res["rows"],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        # Resumen ejecutivo general por defecto
        sql = (
            "SELECT "
            "(SELECT COUNT(*) FROM productos WHERE activo = 1) AS productos_activos, "
            "(SELECT ROUND(COALESCE(SUM(cantidad), 0), 2) FROM existencias) AS unidades_inventario, "
            "(SELECT COUNT(*) FROM ventas WHERE estado != 'ANULADA') AS ventas_totales, "
            "(SELECT ROUND(COALESCE(SUM(total_neto), 2), 2) FROM ventas WHERE estado != 'ANULADA') AS monto_ventas, "
            "(SELECT COUNT(*) FROM ordenes_compra WHERE estado IN ('ELABORACION', 'POR APROBACION', 'APROBADA')) AS ordenes_compra_abiertas, "
            "(SELECT ROUND(COALESCE(SUM(saldo_deuda), 0), 2) FROM clientes_creditos) AS cartera_por_cobrar"
        )
        res = self.execute_readonly_query(sql, user_role=user_role)
        row = res["rows"][0] if res["rows"] else {}
        extra_note = (
            " (Modo Local activo: para preguntas libres más complejas configura tu API Key de Gemini en el ícono de engranaje)."
            if not self.get_api_key()
            else ""
        )
        return {
            "success": res["ok"],
            "allowed": True,
            "mode": "local",
            "answer": (
                f"Resumen general de GemaERP: {row.get('productos_activos', 0)} productos activos, "
                f"{row.get('unidades_inventario', 0)} unidades en inventario, "
                f"{row.get('ventas_totales', 0)} ventas (${float(row.get('monto_ventas') or 0):,.2f}) y "
                f"${float(row.get('cartera_por_cobrar') or 0):,.2f} en cartera.{extra_note}"
            ),
            "sql": res["sql"],
            "columns": res["columns"],
            "rows": res["rows"],
            "suggestions": DEFAULT_SUGGESTIONS,
        }

    def ask(
        self,
        question: str,
        user_role: str = "OPERADOR",
        current_user: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Responde una pregunta o prepara un borrador operativo (HITL) usando Gemini o modo local."""
        clean_q = (question or "").strip()
        user_ctx = current_user or {"id": 1, "rol": user_role}
        effective_role = user_ctx.get("rol") or user_role

        if not clean_q:
            return {
                "success": False,
                "allowed": True,
                "mode": self.get_status()["mode"],
                "answer": "Escribe una pregunta para consultar tu ERP.",
                "sql": "",
                "columns": [],
                "rows": [],
                "suggestions": DEFAULT_SUGGESTIONS,
            }

        if self.get_api_key():
            try:
                return self._ask_with_gemini(clean_q, user_role=effective_role, current_user=user_ctx)
            except Exception as exc:
                fallback = self._ask_offline(clean_q, user_role=effective_role, current_user=user_ctx)
                fallback["answer"] = (
                    f"[Respaldo local porque Gemini no respondió: {exc}] " + fallback["answer"]
                )
                return fallback

        return self._ask_offline(clean_q, user_role=effective_role, current_user=user_ctx)
