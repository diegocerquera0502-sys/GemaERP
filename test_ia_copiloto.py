"""Pruebas unitarias e integración para el Copiloto Analítico IA (Fase 1)."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from apps.ia.copilot_logic import ERPCopilot, validate_readonly_sql
from core.database_manager import DatabaseManager
import main


class TestSQLValidator(unittest.TestCase):
    def test_allows_select_and_with_and_adds_limit(self):
        ok, sql, err = validate_readonly_sql("SELECT id, nombre FROM productos", "OPERADOR")
        self.assertTrue(ok, err)
        self.assertIn("LIMIT 100", sql)

        ok_with, sql_with, err_with = validate_readonly_sql(
            "WITH t AS (SELECT id FROM ventas LIMIT 5) SELECT * FROM t", "ADMIN"
        )
        self.assertTrue(ok_with, err_with)

    def test_blocks_mutations_and_stacked_queries(self):
        dangerous = [
            "DELETE FROM ventas",
            "DROP TABLE productos",
            "UPDATE productos SET precio_venta = 0",
            "INSERT INTO clientes(nit, nombre) VALUES ('1', 'X')",
            "PRAGMA table_info(usuarios)",
            "SELECT * FROM productos; DROP TABLE ventas",
        ]
        for query in dangerous:
            ok, _, err = validate_readonly_sql(query, "ADMIN")
            self.assertFalse(ok, f"Debió bloquear: {query}")
            self.assertTrue(bool(err))

    def test_blocks_always_restricted_and_rbac_tables(self):
        ok_usr, _, _ = validate_readonly_sql("SELECT username, password FROM usuarios", "ADMIN")
        self.assertFalse(ok_usr)

        ok_op_nomina, _, _ = validate_readonly_sql("SELECT * FROM nominas", "OPERADOR")
        self.assertFalse(ok_op_nomina)

        ok_adm_nomina, _, err = validate_readonly_sql("SELECT * FROM nominas", "ADMIN")
        self.assertTrue(ok_adm_nomina, err)


class TestCopilotEngineAndAPI(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_file = os.path.join(self.tmpdir.name, "test_gemaerp.db")
        self.cfg_file = os.path.join(self.tmpdir.name, "ia_config.json")
        self.db = DatabaseManager(self.db_file)
        schema_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database", "schema_v1.sql")
        self.db.initialize_schema(schema_path)
        self.copilot = ERPCopilot(self.db, config_path=self.cfg_file)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_offline_queries_and_rbac(self):
        res_summary = self.copilot.ask("Resumen general del negocio", user_role="OPERADOR")
        self.assertTrue(res_summary["success"])
        self.assertTrue(res_summary["allowed"])
        self.assertEqual(res_summary["mode"], "local")
        self.assertTrue(len(res_summary["rows"]) == 1)

        res_stock = self.copilot.ask("Productos con stock bajo", user_role="OPERADOR")
        self.assertTrue(res_stock["success"])
        self.assertIn("sql", res_stock)

        res_blocked = self.copilot.ask("Muéstrame la nómina de empleados", user_role="OPERADOR")
        self.assertFalse(res_blocked["allowed"])

        res_admin_ok = self.copilot.ask("Muéstrame la nómina de empleados", user_role="ADMIN")
        self.assertTrue(res_admin_ok["allowed"])

    def test_gemini_mocked_flow_and_auto_retry(self):
        self.copilot.save_config("AIzaFakeTestKey1234567890", model="gemini-2.5-flash")
        status = self.copilot.get_status()
        self.assertTrue(status["gemini_configured"])
        self.assertEqual(status["masked_key"], "AIza...7890")

        # Simular: 1er intento SQL con columna inexistente -> reintento automático -> resumen
        responses = [
            json.dumps({"sql": "SELECT columna_falsa FROM configuracion", "explicacion": "test"}),
            json.dumps({"sql": "SELECT razon_social, ciudad FROM configuracion", "explicacion": "ok"}),
            "La empresa registrada es JFSTORE POS SAS en BOGOTA.",
        ]
        with patch.object(self.copilot, "_call_gemini", side_effect=responses):
            res = self.copilot.ask("¿Cuál es la empresa configurada?", user_role="ADMIN")

        self.assertTrue(res["success"])
        self.assertEqual(res["mode"], "gemini")
        self.assertIn("JFSTORE POS SAS", res["answer"])
        self.assertEqual(len(res["rows"]), 1)

    def test_fastapi_endpoints_auth_and_ask(self):
        client = TestClient(main.app)
        unauth = client.get("/ia/status")
        self.assertEqual(unauth.status_code, 401)

        token_admin = main.jwt.encode(
            {"id": 1, "username": "admin", "rol": "ADMIN", "id_sucursal": 1},
            main.SECRET_KEY,
            algorithm=main.ALGORITHM,
        )
        token_op = main.jwt.encode(
            {"id": 2, "username": "op", "rol": "OPERADOR", "id_sucursal": 1},
            main.SECRET_KEY,
            algorithm=main.ALGORITHM,
        )

        # Usar copilot aislado temporal en main.ia_copilot durante el test HTTP
        with patch.object(main, "ia_copilot", self.copilot):
            r_status = client.get("/ia/status", headers={"Authorization": f"Bearer {token_admin}"})
            self.assertEqual(r_status.status_code, 200)
            self.assertIn("mode", r_status.json())

            r_cfg_op = client.post(
                "/ia/config",
                json={"gemini_api_key": "abc"},
                headers={"Authorization": f"Bearer {token_op}"},
            )
            self.assertEqual(r_cfg_op.status_code, 403)

            r_ask = client.post(
                "/ia/ask",
                json={"question": "Resumen general del negocio"},
                headers={"Authorization": f"Bearer {token_op}"},
            )
            self.assertEqual(r_ask.status_code, 200)
            body = r_ask.json()
            self.assertTrue(body["success"])
            self.assertTrue(body["allowed"])


class TestPhase2HITLTools(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_file = os.path.join(self.tmpdir.name, "test_hitl.db")
        self.cfg_file = os.path.join(self.tmpdir.name, "ia_config.json")
        self.db = DatabaseManager(self.db_file)
        schema_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database", "schema_v1.sql")
        self.db.initialize_schema(schema_path)

        # Sembrar proveedor, bodega secundaria, producto y stock
        self.db.execute_query(
            "INSERT INTO proveedores (nit, razon_social, activo) VALUES (?, ?, 1)",
            ("900111222", "CALZADO PROVEEDOR SAS"),
        )
        self.db.execute_query(
            "INSERT INTO bodegas (nombre, ubicacion, id_sucursal, activo) VALUES (?, ?, 1, 1)",
            ("BODEGA NORTE", "NORTE"),
        )
        self.db.execute_query(
            "INSERT INTO productos (sku, referencia, nombre, ext_1, ext_2, costo_promedio, precio_venta, punto_reorden, activo) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)",
            ("TEN-40", "REF-TEN", "TENIS DEPORTIVO", "NEGRO", "40", 50000.0, 95000.0, 5),
        )
        prod = self.db.fetch_one("SELECT id FROM productos WHERE sku = 'TEN-40'")
        bod1 = self.db.fetch_one("SELECT id FROM bodegas ORDER BY id ASC LIMIT 1")
        self.db.execute_query(
            "INSERT INTO existencias (id_producto, id_bodega, cantidad) VALUES (?, ?, ?)",
            (prod["id"], bod1["id"], 12.0),
        )
        self.copilot = ERPCopilot(self.db, config_path=self.cfg_file)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_purchase_order_draft_rbac_and_approve_writes_audit(self):
        # OPERADOR no debe poder preparar orden de compra
        res_op = self.copilot.ask(
            "Preparar orden de compra de 10 unidades de TEN-40 al proveedor CALZADO",
            current_user={"id": 2, "rol": "OPERADOR"},
        )
        self.assertFalse(res_op["allowed"])
        self.assertIsNone(res_op.get("action_draft"))

        # ADMIN prepara borrador -> no escribe en ordenes_compra todavía
        res_adm = self.copilot.ask(
            "Preparar orden de compra de 10 unidades de TEN-40 al proveedor CALZADO",
            current_user={"id": 1, "rol": "ADMIN"},
        )
        self.assertTrue(res_adm["success"])
        draft = res_adm["action_draft"]
        self.assertIsNotNone(draft)
        self.assertEqual(draft["status"], "PENDIENTE")
        self.assertEqual(len(self.db.fetch_all("SELECT id FROM ordenes_compra")), 0)

        # Aprobar borrador -> crea OC y registra auditoría
        res_app = self.copilot.approve_action(draft["draft_id"], {"id": 1, "rol": "ADMIN"})
        self.assertTrue(res_app["success"])
        self.assertEqual(res_app["status"], "APROBADA")
        self.assertEqual(len(self.db.fetch_all("SELECT id FROM ordenes_compra")), 1)
        audit = self.db.fetch_all("SELECT accion, tabla_afectada FROM auditoria WHERE tabla_afectada = 'ia_acciones'")
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["accion"], "APROBACION_IA")

    def test_quote_draft_reject_does_not_mutate_and_transfer_approve_works(self):
        # Cotización descartada
        res_q = self.copilot.ask(
            "Preparar cotizacion de 2 unidades de TEN-40 para CONSUMIDOR FINAL",
            current_user={"id": 1, "rol": "ADMIN"},
        )
        self.assertTrue(res_q["success"])
        draft_q = res_q["action_draft"]
        res_rej = self.copilot.reject_action(draft_q["draft_id"], {"id": 1, "rol": "ADMIN"})
        self.assertTrue(res_rej["success"])
        self.assertEqual(res_rej["status"], "DESCARTADA")
        self.assertEqual(len(self.db.fetch_all("SELECT id FROM cotizaciones_pedidos")), 0)

        # Traslado vía HTTP FastAPI (Gemini tool_call simulado)
        self.copilot.save_config("AIzaFakeKey123456789")
        tool_resp = json.dumps({
            "tipo": "tool_call",
            "tool_name": "crear_borrador_traslado",
            "args": {
                "producto": "TEN-40",
                "cantidad": 4,
                "bodega_destino": "BODEGA NORTE",
            },
        })
        client = TestClient(main.app)
        token_admin = main.jwt.encode(
            {"id": 1, "username": "admin", "rol": "ADMIN", "id_sucursal": 1},
            main.SECRET_KEY,
            algorithm=main.ALGORITHM,
        )
        with patch.object(main, "ia_copilot", self.copilot):
            with patch.object(self.copilot, "_call_gemini", return_value=tool_resp):
                r_ask = client.post(
                    "/ia/ask",
                    json={"question": "Traslada 4 TEN-40 a BODEGA NORTE"},
                    headers={"Authorization": f"Bearer {token_admin}"},
                )
            self.assertEqual(r_ask.status_code, 200)
            draft_t = r_ask.json()["action_draft"]
            self.assertIsNotNone(draft_t)

            r_app = client.post(
                f"/ia/actions/{draft_t['draft_id']}/approve",
                headers={"Authorization": f"Bearer {token_admin}"},
            )
            self.assertEqual(r_app.status_code, 200)
            self.assertTrue(r_app.json()["success"])

        bod_norte = self.db.fetch_one("SELECT id FROM bodegas WHERE nombre = 'BODEGA NORTE'")
        stock_norte = self.db.fetch_one(
            "SELECT cantidad FROM existencias WHERE id_bodega = ?",
            (bod_norte["id"],),
        )
        self.assertEqual(float(stock_norte["cantidad"]), 4.0)


if __name__ == "__main__":
    unittest.main()
